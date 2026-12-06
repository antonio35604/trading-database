import sqlite3

SQL_NET_ALL_TIME = """
SELECT
    ticker,
    SUM(CASE WHEN movement_type = 'BUY' THEN quantity_nanos ELSE 0 END) / 1000000000.0 AS buy_all,
    SUM(CASE WHEN movement_type = 'SELL' THEN quantity_nanos ELSE 0 END) / 1000000000.0 AS sell_all,
    SUM(
        CASE
            WHEN movement_type = 'BUY' THEN quantity_nanos
            WHEN movement_type = 'SELL' THEN -quantity_nanos
            ELSE 0
        END
    ) / 1000000000.0 AS net_all
FROM movements
WHERE status = 'active'
  AND movement_type IN ('BUY', 'SELL')
GROUP BY ticker
HAVING net_all < -1e-9
ORDER BY ticker;
"""

SQL_OCT_BY_DATE = """
SELECT
    trade_date,
    COUNT(*) AS n_movs,
    SUM(CASE WHEN movement_type = 'BUY' THEN 1 ELSE 0 END) AS buys,
    SUM(CASE WHEN movement_type = 'SELL' THEN 1 ELSE 0 END) AS sells,
    SUM(CASE WHEN movement_type IN ('CASH_IN', 'CASH_OUT', 'DIVIDEND', 'INTEREST') THEN 1 ELSE 0 END) AS cash_other
FROM movements
WHERE status = 'active'
  AND trade_date LIKE '2026-10-%'
GROUP BY trade_date
ORDER BY trade_date;
"""


def main() -> None:
    conn = sqlite3.connect("data/trading.db")
    try:
        print("=== TICKERS CON NETO NEGATIVO EN TODO EL HISTORIAL ===")
        neg_all = conn.execute(SQL_NET_ALL_TIME).fetchall()
        if not neg_all:
            print("Ninguno: todo lo vendido tiene respaldo de compras previas en la DB.")
        else:
            for r in neg_all:
                print(f"{r[0]:<6} | BuyAll: {r[1]:>14.9f} | SellAll: {r[2]:>14.9f} | NetAll: {r[3]:>14.9f}")

        print("\n=== DISTRIBUCIÓN DIARIA EN OCTUBRE 2026 ===")
        for r in conn.execute(SQL_OCT_BY_DATE):
            print(f"{r[0]} | Movs: {r[1]:>2} (B:{r[2]:>2}, S:{r[3]:>2}, Cash/Div:{r[4]:>2})")
    finally:
        conn.close()


if __name__ == "__main__":
    main()