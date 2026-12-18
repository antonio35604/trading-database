from __future__ import annotations

import sqlite3

from src.market_pipeline import DB_PATH
from src.sheets_client import write_table

TARGET_WORKSHEET = "Analyst Targets"


QUERY = """
SELECT
    i.ticker,
    i.name,
    m.close,
    t.target_mean,
    ROUND(
        (t.target_mean - m.close) / m.close * 100,
        2
    ) AS upside_pct,
    t.target_high,
    t.target_low,
    t.target_median,
    t.analysts,
    t.recommendation,
    t.recommendation_mean,
    t.updated_at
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


HEADERS = [
    "Ticker",
    "Name",
    "Close",
    "Target Mean",
    "Upside %",
    "Target High",
    "Target Low",
    "Target Median",
    "Analysts",
    "Recommendation",
    "Recommendation Mean",
    "Updated At",
]


def fetch_targets() -> list[list]:
    conn = sqlite3.connect(DB_PATH)
    try:
        cursor = conn.cursor()
        cursor.execute(QUERY)
        rows = cursor.fetchall()
    finally:
        conn.close()

    formatted: list[list] = []
    for row in rows:
        out_row = []
        for value in row:
            if value is None:
                out_row.append("")
            elif isinstance(value, (int, float)):
                out_row.append(value)
            else:
                out_row.append(str(value))
        formatted.append(out_row)
    return formatted


def export_to_google_sheets() -> None:
    rows = fetch_targets()

    if not rows:
        print("No hay objetivos de analistas para exportar.")
        return

    write_table(
        TARGET_WORKSHEET,
        HEADERS,
        rows,
        extra_rows=10,
        extra_cols=2,
    )

    print(
        f"Exportación completada: {len(rows)} objetivos en "
        f"la pestaña '{TARGET_WORKSHEET}'."
    )


if __name__ == "__main__":
    export_to_google_sheets()