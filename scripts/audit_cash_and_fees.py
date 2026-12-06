import re
import sqlite3
from decimal import Decimal

DB_PATH = "data/trading.db"
MONEY_PAT = re.compile(r"(-?USD\s+[0-9,]+(?:\.[0-9]+)?)")


def parse_usd_minor(s: str) -> int:
    neg = "-" in s
    num = Decimal(s.replace("-", "").replace("USD", "").replace(",", "").strip())
    minor = int((num * Decimal("100")).quantize(Decimal("1")))
    return -minor if neg else minor


def get_columns(conn: sqlite3.Connection, table: str) -> list[str]:
    return [r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]


def print_monthly_movements_summary(conn: sqlite3.Connection) -> None:
    rows = conn.execute(
        """
        SELECT
            strftime('%Y-%m', trade_date) AS ym,
            movement_type,
            COUNT(*) AS cnt,
            COALESCE(SUM(gross_amount_minor), 0) AS gross_minor,
            COALESCE(SUM(commission_minor), 0) AS comm_minor
        FROM movements
        WHERE status = 'active'
          AND strftime('%Y-%m', trade_date) IN ('2026-10', '2026-11', '2026-12')
        GROUP BY strftime('%Y-%m', trade_date), movement_type
        ORDER BY ym, movement_type
        """
    ).fetchall()

    by_ym: dict[str, dict[str, int]] = {}
    for r in rows:
        ym = r["ym"]
        d = by_ym.setdefault(
            ym,
            {
                "CASH_IN": 0,
                "CASH_OUT": 0,
                "BUY": 0,
                "SELL": 0,
                "DIVIDEND": 0,
                "INTEREST": 0,
                "COMM": 0,
                "TX_COUNT": 0,
            },
        )
        mtype = r["movement_type"]
        if mtype in d:
            d[mtype] += int(r["gross_minor"])
        d["COMM"] += int(r["comm_minor"])
        d["TX_COUNT"] += int(r["cnt"])

    print("=== RESUMEN DE FLUJOS Y COMISIONES DESDE MOVEMENTS ===")
    for ym in sorted(by_ym.keys()):
        d = by_ym[ym]
        net_cash_flow = (
            d["CASH_IN"]
            - d["CASH_OUT"]
            - d["BUY"]
            + d["SELL"]
            + d["DIVIDEND"]
            + d["INTEREST"]
            - d["COMM"]
        )
        comm_iva_16 = int((Decimal(d["COMM"]) * Decimal("1.16")).quantize(Decimal("1")))
        print(
            f"[{ym}] Movs: {d['TX_COUNT']:>3} | "
            f"Depósitos: ${d['CASH_IN']/100:8.2f} | "
            f"Retiros: ${d['CASH_OUT']/100:8.2f} | "
            f"Compras: ${d['BUY']/100:9.2f} | "
            f"Ventas: ${d['SELL']/100:9.2f} | "
            f"Div/Int: ${(d['DIVIDEND']+d['INTEREST'])/100:5.2f} | "
            f"Comm DB: ${d['COMM']/100:6.2f} (~c/IVA 16%: ${comm_iva_16/100:6.2f}) | "
            f"Flujo neto c/comm: ${net_cash_flow/100:+9.2f}"
        )


def print_statement_summary_lines(conn: sqlite3.Connection, file_name: str) -> None:
    rows = conn.execute(
        """
        SELECT sr.source_row_id, sr.page_number, sr.row_number, sr.raw_text
        FROM statement_rows sr
        JOIN statements s ON s.statement_id = sr.statement_id
        WHERE s.file_name = ?
          AND sr.page_number = 1
        ORDER BY sr.row_number
        """,
        (file_name,),
    ).fetchall()

    keywords = (
        "saldo inicial",
        "saldo final",
        "depósitos",
        "depositos",
        "retiros",
        "comisiones",
        "iva",
        "isr",
        "rendimiento",
    )
    print(f"\n=== RESUMEN REPORTADO EN PÁGINA 1 DE {file_name} ===")
    for r in rows:
        txt = " ".join((r["raw_text"] or "").strip().split())
        low = txt.lower()
        if any(k in low for k in keywords):
            print(f"  [p.{r['page_number']} r.{r['row_number']} id={r['source_row_id']}] {txt}")


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        print("Columnas en statements:", get_columns(conn, "statements"))
        stmts = conn.execute("SELECT * FROM statements ORDER BY statement_id").fetchall()
        for s in stmts:
            print(" ", dict(s))
        print()

        print_monthly_movements_summary(conn)
        print_statement_summary_lines(conn, "oct-2026.pdf")
        print_statement_summary_lines(conn, "nov-2026.pdf")
    finally:
        conn.close()


if __name__ == "__main__":
    main()