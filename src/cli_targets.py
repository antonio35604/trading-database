import sqlite3
from src.market_pipeline import DB_PATH


QUERY = """
SELECT
    i.ticker,
    m.close,
    t.target_mean,
    ROUND(
        (t.target_mean - m.close) / m.close * 100,
        2
    ) AS upside_pct,
    t.target_high,
    t.target_low,
    t.analysts,
    t.recommendation
FROM instruments AS i
JOIN market_daily AS m
  ON m.ticker = i.ticker
JOIN (
    SELECT ticker, MAX(trade_date) AS trade_date
    FROM market_daily
    GROUP BY ticker
) AS latest
  ON latest.ticker = m.ticker
 AND latest.trade_date = m.trade_date
JOIN analyst_price_targets AS t
  ON t.ticker = i.ticker
WHERE i.is_active = 1
ORDER BY upside_pct DESC;
"""


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute(QUERY)
    rows = cursor.fetchall()
    conn.close()

    print("ticker | cierre | objetivo | upside % | alto | bajo | analistas | recomendación")
    print("-" * 110)

    for row in rows:
        print(" | ".join(str(value) for value in row))


if __name__ == "__main__":
    main()