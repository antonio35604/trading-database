import json
import sqlite3

SQL = """
SELECT
    m.movement_id,
    s.file_name,
    m.trade_date,
    m.movement_type,
    m.ticker,
    ROUND(m.quantity_nanos / 1000000000.0, 9) AS qty,
    m.unit_price_decimal AS unit_price,
    ROUND(m.gross_amount_minor / 100.0, 2) AS gross_amount,
    ROUND(m.commission_minor / 100.0, 2) AS commission,
    m.currency,
    sr.raw_text
FROM movements m
LEFT JOIN statement_rows sr
    ON sr.source_row_id = m.source_row_id
LEFT JOIN statements s
    ON s.statement_id = sr.statement_id
WHERE m.trade_date >= '2026-10-01'
  AND m.trade_date <= '2026-12-01'
ORDER BY m.trade_date, m.movement_id
"""


def main() -> None:
    conn = sqlite3.connect("data/trading.db")
    conn.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in conn.execute(SQL)]
    finally:
        conn.close()

    with open("movs_oct_nov.json", "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)

    print(f"Exportadas {len(rows)} filas a movs_oct_nov.json")


if __name__ == "__main__":
    main()