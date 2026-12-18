from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import gspread
from dotenv import load_dotenv

from src.market_pipeline import DB_PATH


SRC_DIR = Path(__file__).resolve().parent
ROOT_DIR = SRC_DIR.parent

try:
    load_dotenv(ROOT_DIR / ".env")
    if not os.getenv("GOOGLE_SPREADSHEET_ID"):
        load_dotenv(SRC_DIR / ".env")
except PermissionError:
    pass

SPREADSHEET_ID = os.getenv("GOOGLE_SPREADSHEET_ID")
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


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _resolve_credentials_path() -> Path | None:
    for candidate in (ROOT_DIR / "credentials.json", SRC_DIR / "credentials.json"):
        if candidate.exists():
            return candidate
    return None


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
    if not SPREADSHEET_ID:
        raise RuntimeError("Falta GOOGLE_SPREADSHEET_ID en .env")

    rows = fetch_targets()

    if not rows:
        print("No hay objetivos de analistas para exportar.")
        return

    credentials_path = _resolve_credentials_path()

    if credentials_path is None:
        raise FileNotFoundError(
            f"credentials.json no existe en {ROOT_DIR}. "
            "Colócalo en la raíz del proyecto y no lo subas a GitHub."
        )

    gc = gspread.service_account(filename=str(credentials_path))
    spreadsheet = gc.open_by_key(SPREADSHEET_ID)

    try:
        worksheet = spreadsheet.worksheet(TARGET_WORKSHEET)
    except gspread.WorksheetNotFound:
        worksheet = spreadsheet.add_worksheet(
            title=TARGET_WORKSHEET,
            rows=len(rows) + 10,
            cols=len(HEADERS) + 2,
        )

    worksheet.clear()
    worksheet.update(
        range_name="A1",
        values=[HEADERS] + rows,
        value_input_option="USER_ENTERED",
    )

    print(
        f"Exportación completada: {len(rows)} objetivos en "
        f"la pestaña '{TARGET_WORKSHEET}'."
    )


if __name__ == "__main__":
    export_to_google_sheets()