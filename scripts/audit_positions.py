import sqlite3

SQL_RESUMEN_MES = """
SELECT
    strftime('%Y-%m', trade_date) AS mes,
    movement_type,
    COUNT(*) AS total_movs,
    ROUND(SUM(gross_amount_minor) / 100.0, 2) AS suma_bruta_usd,
    ROUND(SUM(commission_minor) / 100.0, 2) AS suma_comisiones_usd
FROM movements
WHERE status = 'active'
  AND trade_date >= '2026-10-01'
GROUP BY strftime('%Y-%m', trade_date), movement_type
ORDER BY mes, movement_type;
"""

SQL_EFECTIVO = """
SELECT
    movement_type,
    COUNT(*) AS n,
    ROUND(SUM(gross_amount_minor) / 100.0, 2) AS total_usd
FROM movements
WHERE status = 'active'
  AND trade_date >= '2026-10-01'
  AND movement_type IN ('CASH_IN', 'CASH_OUT', 'DIVIDEND', 'INTEREST')
GROUP BY movement_type
ORDER BY movement_type;
"""

SQL_POSICIONES = """
SELECT
    ticker,
    SUM(CASE WHEN movement_type = 'BUY' THEN quantity_nanos ELSE 0 END) / 1000000000.0 AS bought_qty,
    SUM(CASE WHEN movement_type = 'SELL' THEN quantity_nanos ELSE 0 END) / 1000000000.0 AS sold_qty,
    SUM(
        CASE
            WHEN movement_type = 'BUY' THEN quantity_nanos
            WHEN movement_type = 'SELL' THEN -quantity_nanos
            ELSE 0
        END
    ) / 1000000000.0 AS net_qty,
    COUNT(*) AS n_trades
FROM movements
WHERE status = 'active'
  AND trade_date >= '2026-10-01'
  AND movement_type IN ('BUY', 'SELL')
GROUP BY ticker
ORDER BY ticker;
"""


def main() -> None:
    conn = sqlite3.connect("data/trading.db")
    try:
        print("=== RESUMEN POR MES Y TIPO (OCT-NOV 2026) ===")
        for r in conn.execute(SQL_RESUMEN_MES):
            print(r)

        print("\n=== FLUJO DE EFECTIVO, DIVIDENDOS E INTERESES ===")
        for r in conn.execute(SQL_EFECTIVO):
            print(r)

        print("\n=== POSICIONES NETAS POR TICKER (BUY - SELL) ===")
        negativas = []
        for ticker, b_qty, s_qty, net_qty, n_trades in conn.execute(SQL_POSICIONES):
            flag = "  <-- REVISAR (neto < 0)" if net_qty < -1e-9 else ""
            if net_qty < -1e-9:
                negativas.append((ticker, b_qty, s_qty, net_qty))
            print(
                f"{ticker:<6} | Buy: {b_qty:>14.9f} | Sell: {s_qty:>14.9f} | "
                f"Net: {net_qty:>14.9f} | Trades: {n_trades:>2}{flag}"
            )

        if negativas:
            print("\n⚠️ Tickers con cantidad neta negativa en oct-nov (posible saldo previo a oct o venta extra):")
            for item in negativas:
                print(" ", item)
    finally:
        conn.close()


if __name__ == "__main__":
    main()