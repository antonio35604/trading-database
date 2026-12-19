"""Importador sencillo de confirmaciones diarias PDF (Alpaca/Plata) a movements.

Uso:
  # Vista previa (dry-run, no modifica la BD)
  .\\.venv\\Scripts\\python.exe -m src.import_daily_pdf "data\\private\\2026-12 dic\\Operaciones del 17 de diciembre de 2026.pdf"

  # Importar realmente (crea respaldo automático antes de insertar)
  .\\.venv\\Scripts\\python.exe -m src.import_daily_pdf "data\\private\\2026-12 dic\\Operaciones del 17 de diciembre de 2026.pdf" --commit

  # Importar todos los PDFs diarios de una carpeta (salta duplicados)
  .\\.venv\\Scripts\\python.exe -m src.import_daily_pdf "data\\private\\2026-12 dic" --commit
"""
from __future__ import annotations

import argparse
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

UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
ORDER_ID_RE = re.compile(r"ORDER\s*ID\s*:\s*([0-9a-f\-]{36})", re.I)
SYMBOL_RE = re.compile(r"SYMBOL\s*:\s*([A-Z0-9.\-]+)")
DATE_RE = re.compile(r"\b([A-Z][a-z]{2})\s+(\d{1,2}),\s*(\d{4})\b")
TIME_RE = re.compile(r"\b(\d{1,2}:\d{2}:\d{2}\s*[AP]M)\s*\((EST|EDT|ET)\)", re.I)
NUM_RE = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
MONTHS = {
    "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
    "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12,
}


@dataclass
class DailyTrade:
    source_file: str
    order_id: str
    ticker: str
    movement_type: str  # BUY | SELL
    quantity_nanos: int
    price_decimal: str
    gross_minor: int
    commission_minor: int
    other_fees_minor: int
    net_cash_impact_minor: int
    trade_date: str
    trade_time_et: str | None
    settle_date: str | None
    capacity: str | None
    venue: str | None
    currency: str = "USD"
    dedup_key: str = ""

    def __post_init__(self) -> None:
        if not self.dedup_key:
            self.dedup_key = self.order_id


def _to_iso_date(text: str) -> str | None:
    m = DATE_RE.search(text)
    if not m:
        return None
    mon = MONTHS.get(m.group(1))
    if not mon:
        return None
    return f"{int(m.group(3)):04d}-{mon:02d}-{int(m.group(2)):02d}"


def _to_minor(val: Decimal) -> int:
    return int((val * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _to_nanos(val: Decimal) -> int:
    return int((abs(val) * Decimal("1000000000")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def parse_daily_pdf(pdf_path: Path) -> list[DailyTrade]:
    """Parsea todas las ejecuciones BUY/SELL de un PDF diario de Alpaca/Plata."""
    pages = extract_page_lines(pdf_path)
    full_lines: list[str] = []
    for page_lines in pages:
        joined_page = " ".join(page_lines)
        # Detiene el parseo al llegar a la página de comisiones vacías o disclosures
        if "DISCLOSURES" in joined_page and "ORDER ID" not in joined_page:
            break
        if "No Fees found." in joined_page and "BUY/SELL" not in joined_page:
            break
        full_lines.extend(page_lines)

    # Con pypdf (extraction_mode="layout") los números ya salen completos y alineados.
    clean_lines = [re.sub(r"\s+", " ", ln).strip() for ln in full_lines if ln.strip()]
    joined_all = "\n".join(clean_lines)

    trades: list[DailyTrade] = []
    cur_order_id: str | None = None
    cur_ticker: str | None = None

    # Recorre las líneas buscando ORDER ID / SYMBOL y bloques de ejecución
    i = 0
    while i < len(clean_lines):
        ln = clean_lines[i]
        om = ORDER_ID_RE.search(ln)
        if om:
            cur_order_id = om.group(1).lower()
            sm_full = re.search(r"SYMBOL\s*:\s*([A-Z0-9.\-\s]+?)(?=\s+(?:BUY/SELL|ORDER\s*ID)|$)", ln)
            if sm_full:
                cand = re.sub(r"\s+", "", sm_full.group(1)).upper()
                if cand:
                    cur_ticker = cand
            i += 1
            continue
        if "SYMBOL:" in ln or ln.startswith("SYMBOL"):
            sm_full = re.search(r"SYMBOL\s*:\s*([A-Z0-9.\-\s]+?)(?=\s+(?:BUY/SELL|ORDER\s*ID)|$)", ln)
            if sm_full:
                cand = re.sub(r"\s+", "", sm_full.group(1)).upper()
                if cand:
                    cur_ticker = cand
            elif i + 1 < len(clean_lines):
                # A veces el ticker viene solo en la línea siguiente
                nxt = re.sub(r"\s+", "", clean_lines[i + 1]).upper()
                if re.match(r"^[A-Z0-9.\-]{1,6}$", nxt):
                    cur_ticker = nxt
                    i += 1
            i += 1
            continue

        # Detecta una fila de ejecución: empieza con "buy" o "sell" seguido de qty, currency, price, gross, ..., net, date
        # Permite signo negativo en gross (BUY) y un espacio dentro de qty (ej. "-0.7312471 12")
        row_m = re.match(
            r"^(buy|sell)\s+(-?\d[\d,]*(?:\.\d+(?:\s+\d+)?)?)\s+(USD|[A-Z]{3})\s+(\d[\d,]*(?:\.\d+)?)\s+(-?\d[\d,]*(?:\.\d+)?)(.*)$",
            ln,
            re.I,
        )
        if row_m and cur_order_id and cur_ticker:
            side = row_m.group(1).upper()
            qty = Decimal(row_m.group(2).replace(",", "").replace(" ", ""))
            currency = row_m.group(3).upper()
            price = Decimal(row_m.group(4).replace(",", ""))
            gross = abs(Decimal(row_m.group(5).replace(",", "")))
            tail = row_m.group(6)

            # Busca comisiones y monto neto en tail o en las siguientes 1-2 líneas
            search_chunk = tail
            look = i + 1
            while look < len(clean_lines) and look <= i + 3 and "TRADE TIME" not in clean_lines[look]:
                if re.match(r"^(buy|sell)\s", clean_lines[look], re.I) or ORDER_ID_RE.search(clean_lines[look]):
                    break
                search_chunk += " " + clean_lines[look]
                look += 1

            trade_date = _to_iso_date(search_chunk) or _to_iso_date(joined_all) or ""
            comm_m = re.search(r"commission\s*:\s*(-?\d[\d,]*(?:\.\d+)?)", search_chunk, re.I)
            date_m = DATE_RE.search(search_chunk)
            before_date = search_chunk[: date_m.start()] if date_m else search_chunk
            all_nums = [Decimal(n.replace(",", "")) for n in NUM_RE.findall(before_date)]

            # Tanto en BUY (ej. -115.80) como en SELL (ej. 0.97), la magnitud del neto
            # es el valor más cercano a gross; las comisiones sueltas son mucho más pequeñas.
            abs_nums = [abs(x) for x in all_nums]
            if side == "BUY":
                cands = [x for x in abs_nums if x >= gross] or abs_nums
            else:
                cands = [x for x in abs_nums if x <= gross] or abs_nums

            if cands:
                net_val = min(cands, key=lambda x: abs(x - gross))
            else:
                net_val = gross

            if comm_m and abs(Decimal(comm_m.group(1).replace(",", ""))) <= gross * Decimal("0.25"):
                comm_val = abs(Decimal(comm_m.group(1).replace(",", "")))
            else:
                comm_val = abs(net_val - gross)

            # Busca metadata en las líneas siguientes (hora, settle, capacity, exchange)
            meta_chunk = " ".join(clean_lines[i : min(i + 8, len(clean_lines))])
            tm = TIME_RE.search(meta_chunk)
            trade_time_et = f"{tm.group(1).upper()} (ET)" if tm else None

            dates_in_meta = [_to_iso_date(m.group(0)) for m in DATE_RE.finditer(meta_chunk)]
            dates_in_meta = [d for d in dates_in_meta if d]
            if not trade_date and dates_in_meta:
                trade_date = dates_in_meta[0]
            settle_date = dates_in_meta[1] if len(dates_in_meta) >= 2 else (dates_in_meta[0] if dates_in_meta else None)

            cap_m = re.search(r"\b(principal|agency|riskless[_\s]?principal)\b", meta_chunk, re.I)
            capacity = cap_m.group(1).lower() if cap_m else None

            venue = None
            for cand in [
                "The NASDAQ Stock Market LLC",
                "New York Stock Exchange",
                "NYSE Arca",
                "Cboe BZX Exchange",
                "IEX",
            ]:
                if cand.lower() in meta_chunk.lower():
                    venue = cand
                    break

            gross_minor = _to_minor(abs(gross))
            comm_minor = _to_minor(abs(comm_val))
            other_fees_minor = 0
            # Si net_val difiere de gross ± comm por centavos adicionales, regístralo en other_fees_minor
            expected_net = gross_minor + comm_minor if side == "BUY" else gross_minor - comm_minor
            actual_net_abs = _to_minor(abs(net_val))
            diff = abs(actual_net_abs - expected_net)
            if diff > 0:
                other_fees_minor = diff
            net_cash_impact = -(gross_minor + comm_minor + other_fees_minor) if side == "BUY" else (gross_minor - comm_minor - other_fees_minor)

            trades.append(
                DailyTrade(
                    source_file=pdf_path.name,
                    order_id=cur_order_id,
                    ticker=cur_ticker,
                    movement_type=side,
                    quantity_nanos=_to_nanos(qty),
                    price_decimal=f"{price:.6f}",
                    gross_minor=gross_minor,
                    commission_minor=comm_minor,
                    other_fees_minor=other_fees_minor,
                    net_cash_impact_minor=net_cash_impact,
                    trade_date=trade_date,
                    trade_time_et=trade_time_et,
                    settle_date=settle_date,
                    capacity=capacity,
                    venue=venue,
                    currency=currency,
                )
            )
            i = look
            continue
        i += 1

    # Asigna dedup_key único cuando una misma orden tiene varios lotes (agency + principal)
    counts: dict[str, int] = {}
    for t in trades:
        counts[t.order_id] = counts.get(t.order_id, 0) + 1
    seen_idx: dict[str, int] = {}
    for t in trades:
        if counts[t.order_id] > 1:
            idx = seen_idx.get(t.order_id, 0) + 1
            seen_idx[t.order_id] = idx
            cap = t.capacity or f"lot{idx}"
            # Si hubiera dos lotes con la misma capacity, añade índice
            t.dedup_key = f"{t.order_id}|{cap}" if sum(
                1 for x in trades if x.order_id == t.order_id and x.capacity == t.capacity
            ) == 1 else f"{t.order_id}|{cap}|{idx}"
        else:
            t.dedup_key = t.order_id
    return trades


def backup_db(db_path: Path) -> Path:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = db_path.parent / f"trading_backup_{ts}.db"
    shutil.copy2(db_path, backup_path)
    return backup_path


def import_trades(
    trades: list[DailyTrade],
    db_path: Path = DEFAULT_DB,
    account_id: int = DEFAULT_ACCOUNT_ID,
    commit: bool = False,
) -> tuple[list[DailyTrade], list[DailyTrade], list[str], Path | None]:
    """Valida e importa (si commit=True) operaciones en movements.

    Devuelve (to_insert, skipped_duplicates, missing_tickers, backup_path).
    """
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")

    tickers = sorted({t.ticker for t in trades})
    missing_tickers: list[str] = []
    if tickers:
        placeholders = ",".join("?" * len(tickers))
        existing_tickers = {
            r[0]
            for r in conn.execute(
                f"SELECT ticker FROM instruments WHERE ticker IN ({placeholders})", tickers
            ).fetchall()
        }
        missing_tickers = sorted(set(tickers) - existing_tickers)

    keys = [t.dedup_key for t in trades]
    existing_keys: set[str] = set()
    existing_oids: set[str] = set()
    if keys:
        ph_k = ",".join("?" * len(keys))
        existing_keys = {
            r[0]
            for r in conn.execute(
                f"SELECT dedup_key FROM movements WHERE dedup_key IN ({ph_k})", keys
            ).fetchall()
        }
        oids = sorted({t.order_id for t in trades})
        ph_o = ",".join("?" * len(oids))
        existing_oids = {
            r[0]
            for r in conn.execute(
                f"SELECT broker_order_id FROM movements WHERE broker_order_id IN ({ph_o})", oids
            ).fetchall()
        }

    existing_sigs: set[tuple[str, str, str, int, int]] = set()
    dates = sorted({t.trade_date for t in trades if t.trade_date})
    if dates:
        ph_d = ",".join("?" * len(dates))
        existing_sigs = {
            (r[0], r[1], r[2], r[3], r[4])
            for r in conn.execute(
                f"""
                SELECT trade_date, movement_type, ticker, quantity_nanos, gross_amount_minor
                FROM movements
                WHERE account_id = ? AND trade_date IN ({ph_d})
                """,
                [account_id, *dates],
            ).fetchall()
        }

    to_insert: list[DailyTrade] = []
    skipped: list[DailyTrade] = []
    for t in trades:
        sig = (t.trade_date, t.movement_type, t.ticker, t.quantity_nanos, t.gross_minor)
        if t.dedup_key in existing_keys or t.order_id in existing_oids or sig in existing_sigs:
            skipped.append(t)
        else:
            to_insert.append(t)

    backup_path: Path | None = None
    if commit and to_insert and not missing_tickers:
        conn.close()
        backup_path = backup_db(db_path)
        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA foreign_keys = ON")
        with conn:
            for t in to_insert:
                notes = f"Alpaca/Plata | {t.source_file} | order_id={t.order_id}"
                conn.execute(
                    """
                    INSERT INTO movements (
                        account_id, daily_source_file, statement_id, source_row_id,
                        reconciliation_status, trade_date, trade_time_et, settle_date,
                        movement_type, ticker, quantity_nanos, execution_price_decimal,
                        statement_price_decimal, gross_amount_minor, commission_minor,
                        other_fees_minor, net_cash_impact_minor, currency,
                        broker_order_id, execution_capacity, executing_venue,
                        external_ref_id, notes, dedup_key, status
                    ) VALUES (
                        ?, ?, NULL, NULL,
                        'daily_only', ?, ?, ?,
                        ?, ?, ?, ?,
                        NULL, ?, ?,
                        ?, ?, ?,
                        ?, ?, ?,
                        NULL, ?, ?, 'active'
                    )
                    """,
                    (
                        account_id,
                        t.source_file,
                        t.trade_date,
                        t.trade_time_et,
                        t.settle_date,
                        t.movement_type,
                        t.ticker,
                        t.quantity_nanos,
                        t.price_decimal,
                        t.gross_minor,
                        t.commission_minor,
                        t.other_fees_minor,
                        t.net_cash_impact_minor,
                        t.currency,
                        t.order_id,
                        t.capacity,
                        t.venue,
                        notes,
                        t.dedup_key,
                    ),
                )
        fk_issues = conn.execute("PRAGMA foreign_key_check").fetchall()
        if fk_issues:
            conn.close()
            raise RuntimeError(f"Errores de integridad referencial tras insertar: {fk_issues}")

    conn.close()
    return to_insert, skipped, missing_tickers, backup_path


def _collect_pdfs(target: Path) -> list[Path]:
    if target.is_file():
        return [target]
    if target.is_dir():
        return sorted(target.glob("Operaciones del *.pdf"))
    raise FileNotFoundError(f"No existe la ruta: {target}")


def _print_summary(trades: list[DailyTrade], skipped: list[DailyTrade], missing: list[str]) -> None:
    print(f"Ejecuciones detectadas para insertar: {len(trades)} | Duplicadas omitidas: {len(skipped)}")
    for t in trades:
        qty = t.quantity_nanos / 1_000_000_000
        print(
            f"  {t.trade_date} | {t.movement_type:<4} {t.ticker:<6} | qty={qty:.9f} | "
            f"px={t.price_decimal} | gross={t.gross_minor/100:.2f} | "
            f"comm={t.commission_minor/100:.2f} | other={t.other_fees_minor/100:.2f} | "
            f"net={t.net_cash_impact_minor/100:.2f} | cap={t.capacity or '-'} | {t.dedup_key}"
        )
    if trades:
        tot_gross = sum(t.gross_minor for t in trades) / 100
        tot_comm = sum(t.commission_minor for t in trades) / 100
        tot_other = sum(t.other_fees_minor for t in trades) / 100
        tot_net = sum(t.net_cash_impact_minor for t in trades) / 100
        print(
            f"Totales -> bruto: ${tot_gross:,.2f} | comisiones: ${tot_comm:,.2f} | "
            f"otros: ${tot_other:,.2f} | impacto neto caja: ${tot_net:,.2f}"
        )
    if missing:
        print(f"ATENCION - Tickers no registrados en instruments: {missing}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Importa PDFs diarios de Alpaca/Plata a SQLite.")
    parser.add_argument("path", type=Path, help="Ruta a un PDF diario o carpeta con PDFs diarios.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="Ruta a trading.db")
    parser.add_argument("--account-id", type=int, default=DEFAULT_ACCOUNT_ID)
    parser.add_argument("--commit", action="store_true", help="Inserta en la BD (crea respaldo previo).")
    parser.add_argument("--dump-text", action="store_true", help="Muestra el texto extraído por página y sale.")
    args = parser.parse_args()

    pdfs = _collect_pdfs(args.path)
    if not pdfs:
        print("No se encontraron PDFs diarios en la ruta indicada.")
        return 0

    if args.dump_text:
        for pdf in pdfs:
            print(f"=== {pdf.name} ===")
            for idx, lines in enumerate(extract_page_lines(pdf), 1):
                print(f"--- Página {idx} ---")
                for ln in lines:
                    print(" ", ln)
        return 0

    all_trades: list[DailyTrade] = []
    for pdf in pdfs:
        parsed = parse_daily_pdf(pdf)
        print(f"[{pdf.name}] {len(parsed)} ejecución(es) encontrada(s).")
        all_trades.extend(parsed)

    to_insert, skipped, missing, backup_path = import_trades(
        all_trades, db_path=args.db, account_id=args.account_id, commit=args.commit
    )
    _print_summary(to_insert, skipped, missing)

    if args.commit:
        if missing:
            print("ABORTADO: agrega los tickers faltantes en instruments antes de importar.")
            return 1
        if backup_path:
            print(f"Respaldo creado: {backup_path}")
            print(f"Listo: {len(to_insert)} operación(es) insertada(s) en {args.db}.")
            print("Tip: ejecuta sync_positions_sheet y sync_ticker_summary_sheet para actualizar Google Sheets.")
        else:
            print("Sin operaciones nuevas que insertar.")
    else:
        print("\n[DRY-RUN] Nada fue modificado. Agrega --commit para respaldar e insertar.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
