"""Importador de estados de cuenta mensuales (Alpaca/Plata) y conciliación con movements.

Uso:
  # Vista previa de un estado de cuenta mensual y conciliación (dry-run)
  .\\.venv\\Scripts\\python.exe -m src.import_statement_reconcile "data\\private\\2026-12 dic\\diciembre 2026.pdf"

  # Importar estado de cuenta y marcar coincidencias como 'reconciled' (crea respaldo previo)
  .\\.venv\\Scripts\\python.exe -m src.import_statement_reconcile "data\\private\\2026-12 dic\\diciembre 2026.pdf" --commit

  # También insertar en movements filas statement_only (dividendos, intereses, comisiones, etc.)
  .\\.venv\\Scripts\\python.exe -m src.import_statement_reconcile "data\\private\\2026-12 dic\\diciembre 2026.pdf" --commit --apply-missing

  # Reporte rápido de conciliación de un mes ya existente en la BD (sin PDF)
  .\\.venv\\Scripts\\python.exe -m src.import_statement_reconcile --reconcile-only --period 2026-12
"""
from __future__ import annotations

import argparse
import calendar
import hashlib
import re
import shutil
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from src.pdf_text import extract_page_lines

DEFAULT_DB = Path("data/trading.db")
DEFAULT_ACCOUNT_ID = 1

MONTH_ES = {
    "ene": 1, "enero": 1, "feb": 2, "febrero": 2, "mar": 3, "marzo": 3,
    "abr": 4, "abril": 4, "may": 5, "mayo": 5, "jun": 6, "junio": 6,
    "jul": 7, "julio": 7, "ago": 8, "agosto": 8, "sep": 9, "septiembre": 9,
    "oct": 10, "octubre": 10, "nov": 11, "noviembre": 11, "dic": 12, "diciembre": 12,
}
MONTH_EN = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

ISO_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
US_DATE_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
EN_DATE_RE = re.compile(r"\b([A-Za-z]{3})\s+(\d{1,2}),?\s+(\d{4})\b")
MONEY_RE = re.compile(r"-?\$?\s*\d[\d,]*\.\d{2}")


@dataclass
class StatementEntry:
    page_number: int
    section: str
    row_number: int
    raw_text: str
    trade_date: str | None
    movement_type: str  # BUY, SELL, DIVIDEND, INTEREST, FEE, WITHHOLDING, CASH_IN, CASH_OUT, INTERNAL_TRANSFER, UNKNOWN
    ticker: str | None
    quantity_nanos: int | None
    price_decimal: str | None
    amount_minor: int | None
    commission_minor: int | None
    external_ref: str | None


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _to_minor(val: Decimal) -> int:
    return int((val * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _to_nanos(val: Decimal) -> int:
    return int((abs(val) * Decimal("1000000000")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _parse_money(text: str) -> Decimal | None:
    cleaned = text.replace("$", "").replace(",", "").strip()
    if not cleaned:
        return None
    if cleaned.startswith("(") and cleaned.endswith(")"):
        cleaned = "-" + cleaned[1:-1]
    try:
        return Decimal(cleaned)
    except Exception:
        return None


def _parse_date_any(text: str) -> str | None:
    m = ISO_DATE_RE.search(text)
    if m:
        return m.group(1)
    m = US_DATE_RE.search(text)
    if m:
        return f"{int(m.group(3)):04d}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    m = EN_DATE_RE.search(text)
    if m:
        mon = MONTH_EN.get(m.group(1).lower())
        if mon:
            return f"{int(m.group(3)):04d}-{mon:02d}-{int(m.group(2)):02d}"
    return None


def infer_period(pdf_path: Path, pages: list[list[str]]) -> tuple[str, str]:
    """Infiere (period_start, period_end) desde el nombre del archivo o la portada."""
    stem = pdf_path.stem.lower()
    # Ej: "noviembre 2026", "nov-2026", "2026-12"
    m = re.search(r"([a-záéíóú]+)[_\-\s]+(20\d{2})", stem)
    if m and m.group(1) in MONTH_ES:
        year = int(m.group(2))
        month = MONTH_ES[m.group(1)]
        last_day = calendar.monthrange(year, month)[1]
        return f"{year:04d}-{month:02d}-01", f"{year:04d}-{month:02d}-{last_day:02d}"

    m = re.search(r"(20\d{2})[_\-\s]+(\d{1,2})", stem)
    if m:
        year, month = int(m.group(1)), int(m.group(2))
        if 1 <= month <= 12:
            last_day = calendar.monthrange(year, month)[1]
            return f"{year:04d}-{month:02d}-01", f"{year:04d}-{month:02d}-{last_day:02d}"

    # Fallback: busca rango de fechas en la primera página
    if pages:
        first_text = " ".join(pages[0])
        dates = sorted({d for m in re.finditer(r"(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4}|[A-Za-z]{3}\s+\d{1,2},?\s+\d{4})", first_text) if (d := _parse_date_any(m.group(1)))})
        if len(dates) >= 2:
            return dates[0], dates[-1]
        if len(dates) == 1:
            y, mo, _ = map(int, dates[0].split("-"))
            last_day = calendar.monthrange(y, mo)[1]
            return f"{y:04d}-{mo:02d}-01", f"{y:04d}-{mo:02d}-{last_day:02d}"

    raise ValueError(f"No se pudo inferir el periodo mensual de {pdf_path.name}; usa --period YYYY-MM.")


PLATA_TRADE_RE = re.compile(
    r"^(?P<date>[A-Z][a-z]{2}\s+\d{1,2},\s+\d{4})\s+"
    r"\d{1,2}:\d{2}\s*[ap]\.m\.\s+"
    r"(?P<tipo>Compra|Venta)\s+"
    r"(?P<ticker>[A-Z0-9.\-]+)\s+"
    r"(?P<qty>\d[\d,]*(?:\.\d+)?)\s+"
    r"USD\s+(?P<price>\d[\d,]*(?:\.\d+)?)\s+"
    r"USD\s+(?P<gross>\d[\d,]*(?:\.\d+)?)\s+"
    r"USD\s+(?P<comm>\d[\d,]*(?:\.\d+)?)"
    r"(?:\s+USD\s+(?P<tax>\d[\d,]*(?:\.\d+)?))?",
    re.I,
)

PLATA_CASH_RE = re.compile(
    r"^(?P<date>[A-Z][a-z]{2}\s+\d{1,2},\s+\d{4})\s+"
    r"\d{1,2}:\d{2}\s*[ap]\.m\.\s+"
    r"(?P<tipo>Dep[oó]sito|Retiro|Dividendo|Inter[eé]s|Comisi[oó]n|Retenci[oó]n|Transferencia)"
    r"(?:\s+(?P<ticker>[A-Z0-9.\-]+))?\s+"
    r"USD\s+(?P<amt>-?\d[\d,]*(?:\.\d+)?)"
    r"(?:\s+USD\s+(?P<comm>\d[\d,]*(?:\.\d+)?))?"
    r"(?:\s+USD\s+(?P<tax>\d[\d,]*(?:\.\d+)?))?",
    re.I,
)

SPANISH_TYPE_MAP = {
    "compra": "BUY",
    "venta": "SELL",
    "depósito": "CASH_IN",
    "deposito": "CASH_IN",
    "retiro": "CASH_OUT",
    "dividendo": "DIVIDEND",
    "interés": "INTEREST",
    "interes": "INTEREST",
    "comisión": "FEE",
    "comision": "FEE",
    "retención": "WITHHOLDING",
    "retencion": "WITHHOLDING",
    "transferencia": "INTERNAL_TRANSFER",
}


def _classify_movement(raw_upper: str) -> str:
    if any(k in raw_upper for k in ("DIVIDEND", "DIVIDENDO", "DIV ")):
        if "WITHHOLD" in raw_upper or "TAX" in raw_upper or "NRA" in raw_upper or "RETENC" in raw_upper:
            return "WITHHOLDING"
        return "DIVIDEND"
    if any(k in raw_upper for k in ("WITHHOLD", "NRA TAX", "BACKUP TAX", "RETENC")):
        return "WITHHOLDING"
    if "INTEREST" in raw_upper or "INTERES" in raw_upper or "INTERÉS" in raw_upper or "INT " in raw_upper:
        return "INTEREST"
    if any(k in raw_upper for k in ("JOURNAL", "TRANSFER", "TRANSFERENCIA", "JNLC", "JNLS")):
        return "INTERNAL_TRANSFER"
    if any(k in raw_upper for k in ("DEPOSIT", "DEPÓSITO", "DEPOSITO", "ACH DEP", "WIRE IN", "CSD")):
        return "CASH_IN"
    if any(k in raw_upper for k in ("WITHDRAW", "RETIRO", "ACH W/D", "WIRE OUT", "CSW")):
        return "CASH_OUT"
    if any(k in raw_upper for k in ("FEE", "COMISION", "COMISIÓN", "ADR FEE", "REG FEE", "CAT FEE")):
        return "FEE"
    if re.search(r"\bBUY\b|\bBOT\b|\bBOUGHT\b|\bCOMPRA\b", raw_upper):
        return "BUY"
    if re.search(r"\bSELL\b|\bSLD\b|\bSOLD\b|\bVENTA\b", raw_upper):
        return "SELL"
    return "UNKNOWN"


def parse_statement_pdf(pdf_path: Path) -> tuple[str, str, list[StatementEntry]]:
    """Extrae periodo y filas (trades y movimientos de caja) de un estado de cuenta mensual Plata/Alpaca."""
    pages = extract_page_lines(pdf_path)
    period_start, period_end = infer_period(pdf_path, pages)

    entries: list[StatementEntry] = []
    cur_section = "ACTIVITY"
    in_plata_movements = False
    row_counter: dict[tuple[int, str], int] = {}

    for page_num, lines in enumerate(pages, 1):
        for ln in lines:
            up = ln.upper()
            if "DESGLOSE DEL PORTAFOLIO" in up:
                cur_section = "POSITIONS"
                in_plata_movements = False
                continue
            if "DESGLOSE DE MOVIMIENTOS" in up:
                cur_section = "MOVEMENTS"
                in_plata_movements = True
                continue
            if "TRADES" in up and len(ln) <= 30:
                cur_section = "TRADES"
                continue
            if "ACCOUNT ACTIVITY" in up or "CASH ACTIVITY" in up:
                cur_section = "ACTIVITY"
                continue
            if "POSITIONS" in up and len(ln) <= 25:
                cur_section = "POSITIONS"
                continue
            if "DISCLOSURES" in up and len(ln) <= 30:
                return period_start, period_end, entries

            if cur_section == "POSITIONS":
                continue

            # 1) Formato exacto de Plata en español: Compra / Venta
            tm = PLATA_TRADE_RE.match(ln)
            if tm:
                date_val = _parse_date_any(tm.group("date"))
                mtype = SPANISH_TYPE_MAP[tm.group("tipo").lower()]
                ticker = tm.group("ticker").upper()
                qty_nanos = _to_nanos(Decimal(tm.group("qty").replace(",", "")))
                price_dec = f"{Decimal(tm.group('price').replace(',', '')):.6f}"
                gross_minor = _to_minor(Decimal(tm.group("gross").replace(",", "")))
                comm_minor = _to_minor(Decimal(tm.group("comm").replace(",", "")))
                key = (page_num, cur_section)
                row_counter[key] = row_counter.get(key, 0) + 1
                entries.append(
                    StatementEntry(
                        page_number=page_num,
                        section=cur_section,
                        row_number=row_counter[key],
                        raw_text=ln,
                        trade_date=date_val,
                        movement_type=mtype,
                        ticker=ticker,
                        quantity_nanos=qty_nanos,
                        price_decimal=price_dec,
                        amount_minor=-gross_minor if mtype == "BUY" else gross_minor,
                        commission_minor=comm_minor,
                        external_ref=None,
                    )
                )
                continue

            # 2) Formato exacto de Plata en español: Depósito / Retiro / Dividendo / Interés / Comisión / Retención
            cm = PLATA_CASH_RE.match(ln)
            if cm:
                date_val = _parse_date_any(cm.group("date"))
                mtype = SPANISH_TYPE_MAP[cm.group("tipo").lower()]
                ticker = cm.group("ticker").upper() if cm.group("ticker") else None
                amt_dec = Decimal(cm.group("amt").replace(",", ""))
                amt_minor = _to_minor(amt_dec)
                if mtype in ("CASH_OUT", "FEE", "WITHHOLDING") and amt_minor > 0:
                    amt_minor = -amt_minor
                comm_minor = _to_minor(Decimal(cm.group("comm").replace(",", ""))) if cm.group("comm") else 0
                key = (page_num, cur_section)
                row_counter[key] = row_counter.get(key, 0) + 1
                entries.append(
                    StatementEntry(
                        page_number=page_num,
                        section=cur_section,
                        row_number=row_counter[key],
                        raw_text=ln,
                        trade_date=date_val,
                        movement_type=mtype,
                        ticker=ticker if mtype == "DIVIDEND" else None,
                        quantity_nanos=None,
                        price_decimal=None,
                        amount_minor=amt_minor,
                        commission_minor=comm_minor,
                        external_ref=None,
                    )
                )
                continue

            if in_plata_movements:
                continue

            # 3) Respaldo genérico en inglés (estados Alpaca)
            date_val = _parse_date_any(ln)
            if not date_val:
                continue
            mtype = _classify_movement(up)
            if mtype == "UNKNOWN":
                continue

            ticker = None
            stop_words = {
                "BUY", "SELL", "USD", "DIV", "INT", "FEE", "TAX", "NRA", "ACH",
                "BOT", "SLD", "CASH", "WIRE", "ETF", "CORP", "LLC", "INC", "NET",
                "QTY", "SEC", "TAF", "DEP", "JNLC", "JNLS", "CSD", "CSW",
            }
            for cand in re.findall(r"\b([A-Z]{1,5})\b", up):
                if cand not in stop_words:
                    ticker = cand
                    break

            money_hits = [p for h in MONEY_RE.findall(ln) if (p := _parse_money(h)) is not None]
            amount_minor = _to_minor(money_hits[-1]) if money_hits else None

            qty_nanos = None
            price_dec = None
            comm_minor = None
            if mtype in ("BUY", "SELL"):
                nums = [Decimal(n.replace(",", "")) for n in re.findall(r"-?\d[\d,]*\.\d+|-?\d[\d,]*", ln)]
                filtered = [x for x in nums if not (2020 <= x <= 2035 and x == int(x))]
                if len(filtered) >= 2:
                    qty_nanos = _to_nanos(filtered[0])
                    price_dec = f"{abs(filtered[1]):.6f}"
                if len(money_hits) >= 3:
                    comm_minor = abs(_to_minor(money_hits[-2]))

            key = (page_num, cur_section)
            row_counter[key] = row_counter.get(key, 0) + 1
            entries.append(
                StatementEntry(
                    page_number=page_num,
                    section=cur_section,
                    row_number=row_counter[key],
                    raw_text=ln,
                    trade_date=date_val,
                    movement_type=mtype,
                    ticker=ticker if mtype in ("BUY", "SELL", "DIVIDEND") else None,
                    quantity_nanos=qty_nanos,
                    price_decimal=price_dec,
                    amount_minor=amount_minor,
                    commission_minor=comm_minor,
                    external_ref=None,
                )
            )

    return period_start, period_end, entries


def backup_db(db_path: Path) -> Path:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = db_path.parent / f"trading_backup_{ts}.db"
    shutil.copy2(db_path, backup_path)
    return backup_path


def reconcile_period_db(db_path: Path, period: str, account_id: int = DEFAULT_ACCOUNT_ID) -> None:
    """Muestra resumen de conciliación de un mes YYYY-MM desde trading.db."""
    year, month = map(int, period.split("-"))
    last_day = calendar.monthrange(year, month)[1]
    start, end = f"{year:04d}-{month:02d}-01", f"{year:04d}-{month:02d}-{last_day:02d}"

    conn = sqlite3.connect(db_path)
    print(f"=== Estado de conciliación {period} ({start} .. {end}) ===")
    stmt = conn.execute(
        """
        SELECT statement_id, file_name, import_status, reconciliation_status
        FROM statements
        WHERE account_id = ? AND period_start <= ? AND period_end >= ?
        ORDER BY statement_id DESC
        """,
        (account_id, end, start),
    ).fetchall()
    print(f"Estados de cuenta registrados: {stmt if stmt else 'Ninguno aún'}")

    by_status = conn.execute(
        """
        SELECT reconciliation_status, COUNT(*), COALESCE(SUM(net_cash_impact_minor), 0)
        FROM movements
        WHERE account_id = ? AND trade_date BETWEEN ? AND ?
        GROUP BY reconciliation_status
        """,
        (account_id, start, end),
    ).fetchall()
    for st, cnt, net_minor in by_status:
        print(f"  {st:<18}: {cnt:>4} movs | impacto neto caja: ${net_minor/100:,.2f}")

    pending = conn.execute(
        """
        SELECT movement_id, trade_date, movement_type, ticker, quantity_nanos,
               gross_amount_minor, commission_minor, net_cash_impact_minor
        FROM movements
        WHERE account_id = ? AND trade_date BETWEEN ? AND ?
          AND reconciliation_status = 'daily_only'
        ORDER BY trade_date, movement_id
        """,
        (account_id, start, end),
    ).fetchall()
    print(f"\nPendientes 'daily_only' en {period}: {len(pending)}")
    for r in pending[:20]:
        qty = (r[4] or 0) / 1_000_000_000
        print(
            f"  #{r[0]} {r[1]} {r[2]:<4} {str(r[3] or '-'):<6} qty={qty:.6f} "
            f"gross=${r[5]/100:.2f} comm=${r[6]/100:.2f} net=${r[7]/100:.2f}"
        )
    if len(pending) > 20:
        print(f"  ... y {len(pending) - 20} movimiento(s) más.")
    conn.close()


def run_import_and_reconcile(
    pdf_path: Path,
    db_path: Path,
    account_id: int,
    period_override: str | None,
    commit: bool,
    apply_missing: bool,
) -> int:
    period_start, period_end, entries = parse_statement_pdf(pdf_path)
    if period_override:
        y, mo = map(int, period_override.split("-"))
        last_day = calendar.monthrange(y, mo)[1]
        period_start, period_end = f"{y:04d}-{mo:02d}-01", f"{y:04d}-{mo:02d}-{last_day:02d}"

    sha = _sha256_file(pdf_path)
    print(f"PDF: {pdf_path.name} | Periodo: {period_start} .. {period_end} | SHA256: {sha[:12]}...")
    print(f"Filas extraídas candidatas: {len(entries)}")

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")

    existing_stmt = conn.execute(
        "SELECT statement_id, file_name, reconciliation_status FROM statements WHERE file_sha256 = ?",
        (sha,),
    ).fetchone()
    if existing_stmt:
        print(f"AVISO: este PDF ya está registrado en statements (statement_id={existing_stmt[0]}, {existing_stmt[1]}, {existing_stmt[2]}).")

    daily_rows = conn.execute(
        """
        SELECT movement_id, trade_date, movement_type, ticker, quantity_nanos,
               gross_amount_minor, commission_minor, net_cash_impact_minor,
               reconciliation_status
        FROM movements
        WHERE account_id = ? AND trade_date BETWEEN ? AND ?
        ORDER BY trade_date, movement_id
        """,
        (account_id, period_start, period_end),
    ).fetchall()

    # Emparejamiento trade-a-trade (solo contra daily_only no conciliados todavía)
    unmatched_daily = {r[0]: r for r in daily_rows if r[8] == "daily_only"}
    matched_pairs: list[tuple[StatementEntry, int]] = []
    unmatched_stmt: list[StatementEntry] = []

    for ent in entries:
        if ent.movement_type in ("BUY", "SELL") and ent.ticker and ent.quantity_nanos is not None:
            found_id = None
            for mid, d in unmatched_daily.items():
                if (
                    d[1] == ent.trade_date
                    and d[2] == ent.movement_type
                    and d[3] == ent.ticker
                    and d[4] == ent.quantity_nanos
                ):
                    found_id = mid
                    break
            if found_id is not None:
                matched_pairs.append((ent, found_id))
                unmatched_daily.pop(found_id)
                continue
        unmatched_stmt.append(ent)

    print(f"\nResultado conciliación:")
    print(f"  Coincidencias exactas (daily <-> statement): {len(matched_pairs)}")
    print(f"  Pendientes en BD (daily_only sin match):     {len(unmatched_daily)}")
    print(f"  Solo en estado de cuenta (statement_only):   {len(unmatched_stmt)}")

    if unmatched_stmt:
        print("\nMuestra de filas statement_only (revisa antes de usar --apply-missing):")
        for e in unmatched_stmt[:20]:
            amt = f"${e.amount_minor/100:.2f}" if e.amount_minor is not None else "-"
            print(f"  p{e.page_number} {e.trade_date} {e.movement_type:<17} {str(e.ticker or '-'):<6} {amt} | {e.raw_text[:80]}")

    if not commit:
        conn.close()
        print("\n[DRY-RUN] Nada fue modificado. Usa --commit para guardar statement, statement_rows y conciliaciones.")
        return 0

    if existing_stmt:
        conn.close()
        print("ABORTADO: el estado de cuenta ya existe (mismo SHA256). Usa --reconcile-only para revisarlo.")
        return 1

    conn.close()
    backup_path = backup_db(db_path)
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")

    with conn:
        cur = conn.execute(
            """
            INSERT INTO statements (
                account_id, period_start, period_end, file_name, file_sha256,
                currency, import_status, reconciliation_status
            ) VALUES (?, ?, ?, ?, ?, 'USD', 'imported', ?)
            """,
            (
                account_id,
                period_start,
                period_end,
                pdf_path.name,
                sha,
                "quantity_cash_checked" if not unmatched_daily and not unmatched_stmt else "pending",
            ),
        )
        statement_id = cur.lastrowid

        entry_to_source_row: dict[tuple[int, str, int], int] = {}
        for ent in entries:
            rcur = conn.execute(
                """
                INSERT INTO statement_rows (
                    statement_id, page_number, section, row_number, raw_text,
                    raw_entry_type, raw_symbol, raw_quantity, raw_price,
                    raw_amount, raw_commission, external_reference, review_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    statement_id,
                    ent.page_number,
                    ent.section,
                    ent.row_number,
                    ent.raw_text,
                    ent.movement_type,
                    ent.ticker,
                    str(ent.quantity_nanos / 1_000_000_000) if ent.quantity_nanos is not None else None,
                    ent.price_decimal,
                    f"{ent.amount_minor/100:.2f}" if ent.amount_minor is not None else None,
                    f"{ent.commission_minor/100:.2f}" if ent.commission_minor is not None else None,
                    ent.external_ref,
                    "matched" if any(e is ent for e, _ in matched_pairs) else "pending",
                ),
            )
            entry_to_source_row[(ent.page_number, ent.section, ent.row_number)] = rcur.lastrowid

        for ent, movement_id in matched_pairs:
            srid = entry_to_source_row[(ent.page_number, ent.section, ent.row_number)]
            conn.execute(
                """
                UPDATE movements
                SET statement_id = ?, source_row_id = ?,
                    reconciliation_status = 'reconciled',
                    statement_price_decimal = COALESCE(?, statement_price_decimal),
                    updated_at = datetime('now')
                WHERE movement_id = ?
                """,
                (statement_id, srid, ent.price_decimal, movement_id),
            )

        inserted_missing = 0
        if apply_missing:
            existing_tickers = {r[0] for r in conn.execute("SELECT ticker FROM instruments").fetchall()}
            for ent in unmatched_stmt:
                if ent.amount_minor is None:
                    continue
                if ent.ticker and ent.ticker not in existing_tickers:
                    continue
                srid = entry_to_source_row[(ent.page_number, ent.section, ent.row_number)]
                dedup = f"stmt:{statement_id}:p{ent.page_number}:{ent.section}:{ent.row_number}"
                gross = abs(ent.amount_minor)
                comm = ent.commission_minor or 0
                conn.execute(
                    """
                    INSERT OR IGNORE INTO movements (
                        account_id, daily_source_file, statement_id, source_row_id,
                        reconciliation_status, trade_date, movement_type, ticker,
                        quantity_nanos, statement_price_decimal, gross_amount_minor,
                        commission_minor, other_fees_minor, net_cash_impact_minor,
                        currency, notes, dedup_key, status
                    ) VALUES (?, NULL, ?, ?, 'statement_only', ?, ?, ?, ?, ?, ?, ?, 0, ?, 'USD', ?, ?, 'active')
                    """,
                    (
                        account_id,
                        statement_id,
                        srid,
                        ent.trade_date,
                        ent.movement_type,
                        ent.ticker,
                        ent.quantity_nanos,
                        ent.price_decimal,
                        gross,
                        comm,
                        ent.amount_minor,
                        f"Statement {pdf_path.name} | {ent.raw_text[:120]}",
                        dedup,
                    ),
                )
                inserted_missing += 1

    fk_issues = conn.execute("PRAGMA foreign_key_check").fetchall()
    conn.close()
    print(f"\nRespaldo creado: {backup_path}")
    print(f"statement_id={statement_id} | filas guardadas={len(entries)} | conciliadas={len(matched_pairs)} | statement_only insertadas={inserted_missing}")
    print(f"PRAGMA foreign_key_check: {fk_issues}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Importa estados de cuenta mensuales y concilia con movements.")
    parser.add_argument("pdf", type=Path, nargs="?", help="Ruta al PDF mensual (ej. diciembre 2026.pdf).")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--account-id", type=int, default=DEFAULT_ACCOUNT_ID)
    parser.add_argument("--period", help="Periodo YYYY-MM (para --reconcile-only o si el nombre no trae mes).")
    parser.add_argument("--reconcile-only", action="store_true", help="Solo muestra el reporte de conciliación del mes.")
    parser.add_argument("--commit", action="store_true", help="Guarda en la BD (crea respaldo previo).")
    parser.add_argument("--apply-missing", action="store_true", help="Inserta también filas statement_only en movements.")
    parser.add_argument("--dump-text", action="store_true", help="Muestra el texto extraído por página y sale.")
    args = parser.parse_args()

    if args.reconcile_only:
        if not args.period:
            parser.error("--reconcile-only requiere --period YYYY-MM")
        reconcile_period_db(args.db, args.period, args.account_id)
        return 0

    if not args.pdf:
        parser.error("Indica la ruta del PDF mensual o usa --reconcile-only --period YYYY-MM.")

    if not args.pdf.is_file():
        print(f"No existe el archivo: {args.pdf}")
        return 1

    if args.dump_text:
        for idx, lines in enumerate(extract_page_lines(args.pdf), 1):
            print(f"--- Página {idx} ---")
            for ln in lines:
                print(" ", ln)
        return 0

    return run_import_and_reconcile(
        args.pdf, args.db, args.account_id, args.period, args.commit, args.apply_missing
    )


if __name__ == "__main__":
    raise SystemExit(main())
