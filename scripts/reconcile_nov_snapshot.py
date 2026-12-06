import re
import sqlite3
from decimal import Decimal, InvalidOperation

DB_PATH = "data/trading.db"
FILE_NAME = "nov-2026.pdf"
SNAPSHOT_DATE = "2026-11-30"
DRY_RUN = False  # Cambia a False para insertar en holding_snapshots
TOLERANCE_NANOS = 1

# Coincide con: "<TICKER> <qty> <blocked_qty> [USD] <val1> [USD] <val2> ... USD <mkt_val> <pnl>"
ROW_HOLDING_RE = re.compile(
    r"\b(?P<ticker>[A-Z]{1,6}(?:\.[A-Z]{1,4})?)\s+"
    r"(?P<qty>[0-9]+(?:\.[0-9]+)?)\s+"
    r"(?P<locked>[0-9]+(?:\.[0-9]+)?)\s+"
    r"(?P<rest>.+)$"
)

MONEY_RE = re.compile(r"(?P<sign>-)?USD\s+(?P<amt>[0-9,]+(?:\.[0-9]+)?)")


def to_nanos(dec: Decimal) -> int:
    return int((dec * Decimal("1000000000")).quantize(Decimal("1")))


def to_minor(dec: Decimal) -> int:
    return int((dec * Decimal("100")).quantize(Decimal("1")))


def parse_money_list(rest: str) -> list[Decimal]:
    vals: list[Decimal] = []
    for m in MONEY_RE.finditer(rest):
        sign = Decimal("-1") if m.group("sign") else Decimal("1")
        amt = Decimal(m.group("amt").replace(",", ""))
        vals.append(sign * amt)
    return vals


def get_db_net_positions(conn: sqlite3.Connection, account_id: int, as_of_date: str) -> dict[str, int]:
    rows = conn.execute(
        """
        SELECT
            ticker,
            COALESCE(SUM(
                CASE
                    WHEN movement_type = 'BUY' THEN quantity_nanos
                    WHEN movement_type = 'SELL' THEN -quantity_nanos
                    ELSE 0
                END
            ), 0) AS net_nanos
        FROM movements
        WHERE status = 'active'
          AND account_id = ?
          AND trade_date <= ?
          AND movement_type IN ('BUY', 'SELL')
          AND ticker IS NOT NULL
        GROUP BY ticker
        """,
        (account_id, as_of_date),
    ).fetchall()
    return {r["ticker"].upper(): int(r["net_nanos"]) for r in rows}


def extract_pdf_holdings(conn: sqlite3.Connection) -> dict[str, dict]:
    rows = conn.execute(
        """
        SELECT sr.source_row_id, sr.page_number, sr.row_number, sr.raw_text
        FROM statement_rows sr
        JOIN statements s ON s.statement_id = sr.statement_id
        WHERE s.file_name = ?
          AND sr.page_number BETWEEN 2 AND 4
        ORDER BY sr.page_number, sr.row_number
        """,
        (FILE_NAME,),
    ).fetchall()

    holdings: dict[str, dict] = {}
    for r in rows:
        txt = " ".join((r["raw_text"] or "").strip().split())
        m = ROW_HOLDING_RE.search(txt)
        if not m:
            continue
        ticker = m.group("ticker").upper()
        if ticker in {"USD", "MXN", "TOTAL", "PÁGINA", "PAGINA"}:
            continue
        try:
            qty_dec = Decimal(m.group("qty"))
            money_vals = parse_money_list(m.group("rest"))
            # En el desglose: [costo_unit, precio_cierre, ..., valor_mercado, pnl_no_realizado]
            avg_cost = money_vals[0] if len(money_vals) >= 1 else None
            mkt_price = money_vals[1] if len(money_vals) >= 2 else None
            mkt_val = money_vals[-2] if len(money_vals) >= 2 else None
            unreal_pl = money_vals[-1] if len(money_vals) >= 1 else None

            holdings[ticker] = {
                "ticker": ticker,
                "qty_nanos": to_nanos(qty_dec),
                "avg_cost_str": f"{avg_cost:.2f}" if avg_cost is not None else None,
                "mkt_price_str": f"{mkt_price:.2f}" if mkt_price is not None else None,
                "cost_basis_minor": to_minor(avg_cost * qty_dec) if (avg_cost is not None and qty_dec > 0) else 0,
                "market_value_minor": to_minor(mkt_val) if mkt_val is not None else 0,
                "unrealized_pl_minor": to_minor(unreal_pl) if unreal_pl is not None else 0,
                "source_row_id": r["source_row_id"],
            }
        except (InvalidOperation, IndexError):
            continue
    return holdings


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        stmt = conn.execute(
            "SELECT statement_id, account_id FROM statements WHERE file_name = ?",
            (FILE_NAME,),
        ).fetchone()
        if not stmt:
            raise RuntimeError(f"No se encontró {FILE_NAME} en statements.")

        statement_id = int(stmt["statement_id"])
        account_id = int(stmt["account_id"])

        db_pos = get_db_net_positions(conn, account_id, SNAPSHOT_DATE)
        pdf_pos = extract_pdf_holdings(conn)

        all_tickers = sorted(set(db_pos.keys()) | set(pdf_pos.keys()))
        matched = []
        mismatches = []

        for t in all_tickers:
            db_n = db_pos.get(t, 0)
            if t not in pdf_pos:
                if abs(db_n) > TOLERANCE_NANOS:
                    mismatches.append((t, db_n, None, "No extraído en pág. 2-4"))
                continue
            pdf_n = pdf_pos[t]["qty_nanos"]
            diff_n = db_n - pdf_n
            if abs(diff_n) <= TOLERANCE_NANOS:
                matched.append((t, pdf_pos[t]))
            else:
                mismatches.append((t, db_n, pdf_n, f"Diff: {diff_n / 1e9:+.9f}"))

        print(f"Total detectados en PDF (pág. 2-4): {len(pdf_pos)}")
        print(f"Coincidencias exactas con movements: {len(matched)}")
        print(f"Diferencias / pendientes: {len(mismatches)}")
        for t, db_n, pdf_n, msg in mismatches:
            pdf_str = f"{pdf_n / 1e9:.9f}" if pdf_n is not None else "N/A"
            print(f"  [DIFF] {t:<8} | DB: {db_n / 1e9:>14.9f} | PDF: {pdf_str:>14} | {msg}")

        if DRY_RUN:
            print("\nDRY_RUN=True: no se modificó holding_snapshots. Cambia DRY_RUN=False para aplicar.")
            return

        with conn:
            for t, h in matched:
                exists = conn.execute(
                    "SELECT 1 FROM holding_snapshots WHERE statement_id = ? AND ticker = ?",
                    (statement_id, t),
                ).fetchone()
                if exists:
                    continue
                conn.execute(
                    """
                    INSERT INTO holding_snapshots (
                        statement_id, ticker, quantity_nanos,
                        average_cost_decimal, cost_basis_minor,
                        market_price_decimal, market_value_minor,
                        unrealized_pl_minor
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        statement_id,
                        t,
                        h["qty_nanos"],
                        h["avg_cost_str"],
                        h["cost_basis_minor"],
                        h["mkt_price_str"],
                        h["market_value_minor"],
                        h["unrealized_pl_minor"],
                    ),
                )

        print(f"\nInsertados {len(matched)} snapshots en holding_snapshots para statement_id={statement_id}.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()