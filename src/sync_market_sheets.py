from __future__ import annotations

import csv
import os
import sqlite3
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from dotenv import load_dotenv
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

from src.market_pipeline import connect, initialize_db

try:
    load_dotenv(ROOT_DIR / ".env")
except PermissionError:
    pass
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
CREDENTIALS_PATH = ROOT_DIR / "credentials.json"

DASHBOARD_HEADERS = [
    "Ticker",
    "Nombre",
    "Industria",
    "Precio objetivo ($)",
    "Recomendación",
    "Cierre ($)",
    "Var. ($)",
    "Var. (%)",
    "Cap. Mercado",
    "Volumen",
    "Fecha",
]


def get_sheets_service():
    if not CREDENTIALS_PATH.exists():
        raise FileNotFoundError(
            "credentials.json no existe. Colócalo en la raíz del proyecto y no lo subas a GitHub."
        )
    credentials = Credentials.from_service_account_file(
        str(CREDENTIALS_PATH),
        scopes=SCOPES,
    )
    return build("sheets", "v4", credentials=credentials)


def format_market_cap(val: float | None) -> str:
    if val is None or val == 0:
        return "-"
    if val >= 1e12:
        return f"${val / 1e12:.2f}T"
    if val >= 1e9:
        return f"${val / 1e9:.2f}B"
    if val >= 1e6:
        return f"${val / 1e6:.2f}M"
    return f"${val:,.0f}"


def format_recommendation(rec: str | None) -> str:
    if not rec:
        return "-"
    cleaned = rec.strip().replace("_", " ").replace("-", " ")
    return cleaned.title() if cleaned else "-"


def get_latest_daily_row(conn: sqlite3.Connection | None = None) -> dict | None:
    should_close = False
    if conn is None:
        conn = connect()
        conn.row_factory = sqlite3.Row
        should_close = True

    try:
        initialize_db(conn)

        row = conn.execute(
            """
            SELECT
                trade_date,
                ticker AS symbol,
                open,
                high,
                low,
                close,
                volume
            FROM market_daily
            ORDER BY trade_date DESC, ticker ASC
            LIMIT 1
            """
        ).fetchone()

        return dict(row) if row else None
    finally:
        if should_close:
            conn.close()


def get_all_dashboard_rows(conn: sqlite3.Connection | None = None) -> list[dict]:
    should_close = False
    if conn is None:
        conn = connect()
        conn.row_factory = sqlite3.Row
        should_close = True

    try:
        initialize_db(conn)

        query = """
            SELECT
                m.ticker,
                COALESCE(i.name, m.ticker) AS name,
                COALESCE(i.industry, 'N/A') AS industry,
                m.trade_date,
                m.close,
                m.daily_change,
                m.daily_change_pct,
                m.market_cap,
                m.volume,
                a.target_mean,
                a.recommendation
            FROM market_daily AS m
            LEFT JOIN instruments AS i
              ON i.ticker = m.ticker
            LEFT JOIN analyst_price_targets AS a
              ON a.ticker = m.ticker
            JOIN (
                SELECT ticker, MAX(trade_date) AS max_trade_date
                FROM market_daily
                GROUP BY ticker
            ) AS latest
              ON latest.ticker = m.ticker
             AND latest.max_trade_date = m.trade_date
            WHERE COALESCE(i.is_active, 1) = 1
            ORDER BY
                CASE
                    WHEN m.market_cap IS NULL OR m.market_cap <= 0
                    THEN 1
                    ELSE 0
                END ASC,
                m.market_cap DESC,
                m.ticker ASC;
        """
        rows = conn.execute(query).fetchall()
        return [dict(r) for r in rows]
    finally:
        if should_close:
            conn.close()


def build_dashboard_row(row: dict) -> list:
    """Función de compatibilidad previa para fila individual de 7 columnas."""
    return [
        row["trade_date"],
        row.get("symbol") or row.get("ticker"),
        row["open"],
        row["high"],
        row["low"],
        row["close"],
        row["volume"],
    ]


def build_full_dashboard_row(row: dict) -> list:
    """Genera una fila del dashboard ordenada por capitalización de mercado."""
    close = round(row["close"], 2) if row.get("close") is not None else "-"
    change = round(row["daily_change"], 2) if row.get("daily_change") is not None else "-"
    change_pct = f"{row['daily_change_pct']:+.2f}%" if row.get("daily_change_pct") is not None else "-"
    volume = f"{int(row['volume']):,}" if row.get("volume") is not None else "-"
    mcap = format_market_cap(row.get("market_cap"))

    target = row.get("target_mean")
    target_p = round(float(target), 2) if target is not None else "-"
    recommendation = format_recommendation(row.get("recommendation"))

    return [
        row["ticker"],
        row.get("name") or row["ticker"],
        row.get("industry") or "N/A",
        target_p,
        recommendation,
        close,
        change,
        change_pct,
        mcap,
        volume,
        row["trade_date"],
    ]


def sync_dashboard_table(
    service,
    spreadsheet_id: str,
    tab_name: str = "Dashboard",
    rows: list[dict] | None = None,
) -> dict:
    """Conservada por compatibilidad con tests unitarios; ya no se invoca en run_sync."""
    if rows is None:
        rows = get_all_dashboard_rows()

    if not rows:
        return {"updated": False, "reason": "No hay datos en SQLite"}

    values = [DASHBOARD_HEADERS]
    for row in rows:
        values.append(build_full_dashboard_row(row))

    service.spreadsheets().values().clear(
        spreadsheetId=spreadsheet_id,
        range=f"{tab_name}!A:K",
    ).execute()

    service.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range=f"{tab_name}!A1",
        valueInputOption="USER_ENTERED",
        body={"values": values},
    ).execute()

    symbols = [r["ticker"] for r in rows]
    latest_date = max((r["trade_date"] for r in rows), default="")

    return {
        "updated": True,
        "count": len(rows),
        "symbols": symbols,
        "symbol": symbols[0] if symbols else "",
        "date": latest_date,
    }


def sync_market_current_tab(
    service,
    spreadsheet_id: str,
    tab_name: str = "Market_Current",
) -> dict:
    csv_path = ROOT_DIR / "data" / "market_current.csv"
    if not csv_path.exists():
        return {"updated": False, "reason": "market_current.csv no existe"}

    with open(csv_path, encoding="utf-8", newline="") as f:
        reader = list(csv.reader(f))

    if len(reader) <= 1:
        return {"updated": False, "reason": "market_current.csv está vacío"}

    col_count = len(reader[0])
    last_col = ""
    n = col_count
    while n > 0:
        n, rem = divmod(n - 1, 26)
        last_col = chr(65 + rem) + last_col

    service.spreadsheets().values().clear(
        spreadsheetId=spreadsheet_id,
        range=f"{tab_name}!A:{last_col}",
    ).execute()

    service.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range=f"{tab_name}!A1",
        valueInputOption="USER_ENTERED",
        body={"values": reader},
    ).execute()

    headers = reader[0]
    date_idx = headers.index("trade_date") if "trade_date" in headers else -1
    latest_date = (
        max((r[date_idx] for r in reader[1:] if len(r) > date_idx and r[date_idx]), default="")
        if date_idx >= 0
        else ""
    )

    return {
        "updated": True,
        "rows": len(reader) - 1,
        "date": latest_date,
    }


def sync_latest_daily_row(
    service,
    spreadsheet_id: str,
    tab_name: str = "Dashboard",
    latest_row: dict | None = None,
) -> dict:
    """Función de compatibilidad con tests unitarios existentes."""
    if latest_row is None:
        latest_row = get_latest_daily_row()

    if latest_row is None:
        return {"updated": False, "reason": "No hay datos en SQLite"}

    service.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range=f"{tab_name}!A1",
        valueInputOption="USER_ENTERED",
        body={"values": [build_dashboard_row(latest_row)]},
    ).execute()

    return {
        "updated": True,
        "symbol": latest_row["symbol"],
        "date": latest_row["trade_date"],
    }


def run_sync() -> dict:
    """Sincroniza únicamente Market_Current en Google Sheets (no toca Dashboard)."""
    spreadsheet_id = os.getenv("GOOGLE_SPREADSHEET_ID")

    if not spreadsheet_id:
        raise ValueError("GOOGLE_SPREADSHEET_ID no está configurado en .env")

    service = get_sheets_service()
    res = sync_market_current_tab(
        service=service,
        spreadsheet_id=spreadsheet_id,
        tab_name="Market_Current",
    )
    if res.get("updated"):
        res["market_current_synced"] = True
    return res


if __name__ == "__main__":
    print(run_sync())
