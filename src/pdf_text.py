"""Extractor puro de texto con coordenadas (x, y) para PDFs de Alpaca/Plata.

No requiere dependencias externas (pypdf/pdfplumber): usa únicamente la
biblioteca estándar de Python (re, zlib) para descomprimir flujos FlateDecode
y decodificar fuentes con tablas ToUnicode CMap.
"""
from __future__ import annotations

import re
import zlib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class TextToken:
    """Fragmento de texto extraído de una página PDF con su posición."""

    page: int
    x: float
    y: float
    text: str


def _parse_tounicode(data: bytes) -> dict[int, str]:
    txt = data.decode("latin1", "ignore")
    cmap: dict[int, str] = {}
    for block in re.finditer(r"beginbfchar(.*?)endbfchar", txt, re.S):
        for src, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block.group(1)):
            cmap[int(src, 16)] = bytes.fromhex(dst).decode("utf-16-be", "ignore")
    for block in re.finditer(r"beginbfrange(.*?)endbfrange", txt, re.S):
        for start_hex, end_hex, target_hex in re.findall(
            r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block.group(1)
        ):
            ia, ib, it = int(start_hex, 16), int(end_hex, 16), int(target_hex, 16)
            for k in range(ia, ib + 1):
                cmap[k] = chr(it + (k - ia))
    return cmap


def _decode_hex_string(hex_str: str, cmap: dict[int, str]) -> str:
    raw = bytes.fromhex(hex_str)
    if not raw:
        return ""
    if cmap:
        return "".join(
            cmap.get(int.from_bytes(raw[i : i + 2], "big"), "?")
            for i in range(0, len(raw), 2)
        )
    return raw.decode("latin1", "ignore")


def _decode_literal_string(lit: bytes) -> str:
    # Desescapa secuencias básicas de cadenas literales PDF (...)
    out = bytearray()
    i = 0
    n = len(lit)
    while i < n:
        ch = lit[i]
        if ch == 0x5C and i + 1 < n:  # backslash
            nxt = lit[i + 1]
            escapes = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12}
            if nxt in escapes:
                out.append(escapes[nxt])
                i += 2
            elif 0x30 <= nxt <= 0x37:
                oct_digits = lit[i + 1 : i + 4]
                m = re.match(rb"[0-7]{1,3}", oct_digits)
                if m:
                    out.append(int(m.group(0), 8) & 0xFF)
                    i += 1 + len(m.group(0))
                else:
                    out.append(nxt)
                    i += 2
            else:
                out.append(nxt)
                i += 2
        else:
            out.append(ch)
            i += 1
    return out.decode("latin1", "ignore")


def _parse_pdf_objects(pdf_bytes: bytes) -> tuple[dict[int, bytes], dict[int, bytes]]:
    raw_objs: dict[int, bytes] = {}
    streams: dict[int, bytes] = {}
    for m in re.finditer(rb"(\d+)\s+0\s+obj\b(.*?)endobj", pdf_bytes, re.S):
        num = int(m.group(1))
        body = m.group(2)
        raw_objs[num] = body
        sm = re.search(rb"<<(.*?)>>\s*stream\r?\n", body, re.S)
        if not sm:
            continue
        hdr = sm.group(1)
        data_start = sm.end()
        lm = re.search(rb"/Length\s+(\d+)(?!\s+\d+\s+R)", hdr)
        if lm:
            length = int(lm.group(1))
            raw = body[data_start : data_start + length]
        else:
            end_pos = body.find(b"endstream", data_start)
            raw = body[data_start:end_pos].rstrip(b"\r\n") if end_pos != -1 else body[data_start:]

        if b"/FlateDecode" in hdr:
            try:
                streams[num] = zlib.decompress(raw)
            except zlib.error:
                # Respaldo: intenta recortar saltos de línea o usar decompobj
                try:
                    streams[num] = zlib.decompress(raw.strip(b"\r\n"))
                except zlib.error:
                    try:
                        streams[num] = zlib.decompressobj().decompress(raw)
                    except zlib.error:
                        continue
        else:
            streams[num] = raw
    return raw_objs, streams


def _find_page_content_objs(raw_objs: dict[int, bytes]) -> list[tuple[int, dict[bytes, int]]]:
    """Devuelve [(content_obj_num, {font_name: font_obj_num}), ...] en orden de página."""
    pages_obj: int | None = None
    for num, body in raw_objs.items():
        if re.search(rb"/Type\s*/Pages\b", body):
            # Toma la raíz /Pages (sin /Parent)
            if not re.search(rb"/Parent\s+\d+\s+0\s+R", body):
                pages_obj = num
                break

    page_nums: list[int] = []

    def walk(node_num: int) -> None:
        body = raw_objs.get(node_num, b"")
        if re.search(rb"/Type\s*/Page\b(?!s)", body):
            page_nums.append(node_num)
            return
        kids = re.search(rb"/Kids\s*\[(.*?)\]", body, re.S)
        if kids:
            for km in re.finditer(rb"(\d+)\s+0\s+R", kids.group(1)):
                walk(int(km.group(1)))

    if pages_obj is not None:
        walk(pages_obj)
    else:
        page_nums = sorted(
            num for num, body in raw_objs.items() if re.search(rb"/Type\s*/Page\b(?!s)", body)
        )

    result: list[tuple[int, dict[bytes, int]]] = []
    for pnum in page_nums:
        body = raw_objs.get(pnum, b"")
        cm = re.search(rb"/Contents\s+(\d+)\s+0\s+R", body)
        if not cm:
            continue
        content_num = int(cm.group(1))
        font_map: dict[bytes, int] = {}
        fblock = re.search(rb"/Font\s*<<(.*?)>>", body, re.S)
        if fblock:
            for fm in re.finditer(rb"/(F\d+)\s+(\d+)\s+0\s+R", fblock.group(1)):
                font_map[fm.group(1)] = int(fm.group(2))
        result.append((content_num, font_map))
    return result


def extract_pdf_tokens(pdf_path: str | Path) -> list[list[TextToken]]:
    """Extrae tokens de texto con coordenadas aproximadas (x, y) por página."""
    pdf_bytes = Path(pdf_path).read_bytes()
    raw_objs, streams = _parse_pdf_objects(pdf_bytes)

    font_cmaps_by_obj: dict[int, dict[int, str]] = {}
    for num, body in raw_objs.items():
        tu = re.search(rb"/ToUnicode\s+(\d+)\s+0\s+R", body)
        if tu:
            tu_num = int(tu.group(1))
            if tu_num in streams:
                font_cmaps_by_obj[num] = _parse_tounicode(streams[tu_num])

    token_re = re.compile(
        rb"\b(q|Q)\b"
        rb"|(-?[\d.]+)\s+(-?[\d.]+)\s+(-?[\d.]+)\s+(-?[\d.]+)\s+(-?[\d.]+)\s+(-?[\d.]+)\s+cm"
        rb"|/(F\d+)\s+[\d.\-]+\s+Tf"
        rb"|(-?[\d.]+)\s+(-?[\d.]+)\s+(-?[\d.]+)\s+(-?[\d.]+)\s+(-?[\d.]+)\s+(-?[\d.]+)\s+Tm"
        rb"|(-?[\d.]+)\s+(-?[\d.]+)\s+(?:Td|TD)"
        rb"|(-?[\d.]+)\s+TL"
        rb"|(T\*)"
        rb"|<([0-9A-Fa-f]+)>\s*Tj"
        rb"|\(([^)]*(?:\\.[^)]*)*)\)\s*Tj"
        rb"|\[([^\]]+)\]\s*TJ"
    )

    pages_tokens: list[list[TextToken]] = []
    for page_idx, (content_num, font_map) in enumerate(_find_page_content_objs(raw_objs), 1):
        data = streams.get(content_num, b"")
        cur_font = b""
        tm_x, tm_y = 0.0, 0.0
        line_x, line_y = 0.0, 0.0
        leading = 0.0
        # Mantiene pila de estado gráfico (CTM Y) para corregir páginas invertidas de Skia/PDF
        ctm_d, ctm_f = 1.0, 0.0
        ctm_stack: list[tuple[float, float]] = []
        tokens: list[TextToken] = []

        for m in token_re.finditer(data):
            if m.group(1) == b"q":
                ctm_stack.append((ctm_d, ctm_f))
            elif m.group(1) == b"Q":
                if ctm_stack:
                    ctm_d, ctm_f = ctm_stack.pop()
            elif m.group(2) is not None:
                d_val = float(m.group(5))
                f_val = float(m.group(7))
                ctm_f = ctm_d * f_val + ctm_f
                ctm_d = ctm_d * d_val
            elif m.group(8):
                cur_font = m.group(8)
            elif m.group(9) is not None:
                tm_x, tm_y = float(m.group(13)), float(m.group(14))
                line_x, line_y = tm_x, tm_y
            elif m.group(15) is not None:
                dx, dy = float(m.group(15)), float(m.group(16))
                line_x += dx
                line_y += dy
                tm_x, tm_y = line_x, line_y
            elif m.group(17) is not None:
                leading = float(m.group(17))
            elif m.group(18) is not None:
                line_y -= leading
                tm_x, tm_y = line_x, line_y
            else:
                cmap = font_cmaps_by_obj.get(font_map.get(cur_font, -1), {})
                text = ""
                if m.group(19) is not None:
                    text = _decode_hex_string(m.group(19).decode(), cmap)
                elif m.group(20) is not None:
                    text = _decode_literal_string(m.group(20))
                elif m.group(21) is not None:
                    parts: list[str] = []
                    for part in re.finditer(
                        rb"<([0-9A-Fa-f]+)>|\(([^)]*(?:\\.[^)]*)*)\)", m.group(21)
                    ):
                        if part.group(1):
                            parts.append(_decode_hex_string(part.group(1).decode(), cmap))
                        elif part.group(2):
                            parts.append(_decode_literal_string(part.group(2)))
                    text = "".join(parts)
                if text:
                    eff_y = ctm_d * tm_y + ctm_f
                    tokens.append(TextToken(page=page_idx, x=tm_x, y=eff_y, text=text))
        pages_tokens.append(tokens)
    return pages_tokens


def group_tokens_by_line(
    tokens: list[TextToken], y_tolerance: float = 1.5
) -> list[tuple[float, list[TextToken]]]:
    """Agrupa tokens de una página en filas ordenadas de arriba a abajo y de izquierda a derecha."""
    if not tokens:
        return []
    sorted_tokens = sorted(tokens, key=lambda t: (-t.y, t.x))
    rows: list[tuple[float, list[TextToken]]] = []
    for tok in sorted_tokens:
        if rows and abs(rows[-1][0] - tok.y) <= y_tolerance:
            rows[-1][1].append(tok)
        else:
            rows.append((tok.y, [tok]))
    for _, row in rows:
        row.sort(key=lambda t: t.x)
    return rows


def _extract_with_pypdf(pdf_path: str | Path) -> list[list[str]] | None:
    """Usa pypdf (si está instalado) para manejar PDF 1.5/1.6 (/ObjStm) y Skia/PDF con exactitud."""
    try:
        from pypdf import PdfReader
    except ImportError:
        return None

    reader = PdfReader(str(pdf_path))
    pages: list[list[str]] = []
    for page in reader.pages:
        try:
            text = page.extract_text(extraction_mode="layout") or ""
        except Exception:
            text = page.extract_text() or ""
        lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.splitlines() if ln.strip()]
        pages.append(lines)
    return pages


def extract_page_lines(pdf_path: str | Path, y_tolerance: float = 1.5) -> list[list[str]]:
    """Devuelve lista de páginas, cada una como lista de líneas de texto ordenadas visualmente."""
    pypdf_pages = _extract_with_pypdf(pdf_path)
    if pypdf_pages is not None:
        return pypdf_pages

    result: list[list[str]] = []
    for tokens in extract_pdf_tokens(pdf_path):
        lines: list[str] = []
        for _, row in group_tokens_by_line(tokens, y_tolerance=y_tolerance):
            joined = " ".join(t.text.strip() for t in row if t.text.strip())
            # Normaliza espacios múltiples dentro de un mismo renglón
            joined = re.sub(r"\s+", " ", joined).strip()
            if joined:
                lines.append(joined)
        result.append(lines)
    return result
