from __future__ import annotations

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

from src.pipeline import connect, initialize_db

load_dotenv(ROOT_DIR / ".env")
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
CREDENTIALS_PATH = ROOT_DIR / "credentials.json"

DASHBOARD_HEADERS = [
    "Ticker",
    "Nombre",
    "Sector",
    "Industria",
    "Fecha",
    "Cierre ($)",
    "Var. ($)",
    "Var. (%)",
    "Volumen",
    "Apertura ($)",
    "Máximo ($)",
    "Mínimo ($)",
    "Cap. Mercado",
    "Precio objetivo ($)",
    "Potencial (%)",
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
                COALESCE(i.sector, 'N/A') AS sector,
                COALESCE(i.industry, 'N/A') AS industry,
                m.trade_date,
                m.open,
                m.high,
                m.low,
                m.close,
                m.volume,
                m.daily_change,
                m.daily_change_pct,
                m.market_cap,
                a.target_mean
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
            ORDER BY m.ticker ASC;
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
    """Genera la fila del dashboard con industria, objetivo y potencial."""
    close = round(row["close"], 2) if row.get("close") is not None else "-"
    change = round(row["daily_change"], 2) if row.get("daily_change") is not None else "-"
    change_pct = f"{row['daily_change_pct']:+.2f}%" if row.get("daily_change_pct") is not None else "-"
    volume = f"{int(row['volume']):,}" if row.get("volume") is not None else "-"
    open_p = round(row["open"], 2) if row.get("open") is not None else "-"
    high_p = round(row["high"], 2) if row.get("high") is not None else "-"
    low_p = round(row["low"], 2) if row.get("low") is not None else "-"
    mcap = format_market_cap(row.get("market_cap"))

    target = row.get("target_mean")
    target_p = round(float(target), 2) if target is not None else "-"

    if target is not None and row.get("close") not in (None, 0):
        upside = (float(target) - float(row["close"])) / float(row["close"]) * 100
        upside_p = f"{upside:+.2f}%"
    else:
        upside_p = "-"

    return [
        row["ticker"],
        row.get("name") or row["ticker"],
        row.get("sector") or "N/A",
        row.get("industry") or "N/A",
        row["trade_date"],
        close,
        change,
        change_pct,
        volume,
        open_p,
        high_p,
        low_p,
        mcap,
        target_p,
        upside_p,
    ]


def sync_dashboard_table(
    service,
    spreadsheet_id: str,
    tab_name: str = "Dashboard",
    rows: list[dict] | None = None,
) -> dict:
    if rows is None:
        rows = get_all_dashboard_rows()

    if not rows:
        return {"updated": False, "reason": "No hay datos en SQLite"}

    values = [DASHBOARD_HEADERS]
    for row in rows:
        values.append(build_full_dashboard_row(row))

    service.spreadsheets().values().clear(
        spreadsheetId=spreadsheet_id,
        range=f"{tab_name}!A:O",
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
    csv_path = Path(__file__).resolve().parents[1] / "data" / "market_current.csv"
    if not csv_path.exists():
        return {"updated": False, "reason": "market_current.csv no existe"}

    import csv

    with open(csv_path, encoding="utf-8", newline="") as f:
        reader = list(csv.reader(f))

    if not reader:
        return {"updated": False, "reason": "market_current.csv está vacío"}

    service.spreadsheets().values().clear(
        spreadsheetId=spreadsheet_id,
        range=f"{tab_name}!A:Z",
    ).execute()

    service.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range=f"{tab_name}!A1",
        valueInputOption="USER_ENTERED",
        body={"values": reader},
    ).execute()

    return {"updated": True, "rows": len(reader) - 1}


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


def run_sync(sync_current_tab: bool = True) -> dict:
    spreadsheet_id = os.getenv("GOOGLE_SPREADSHEET_ID")
    dashboard_tab = os.getenv("GOOGLE_SHEETS_TAB", "Dashboard")

    if not spreadsheet_id:
        raise ValueError("GOOGLE_SPREADSHEET_ID no está configurado en .env")

    service = get_sheets_service()
    res = sync_dashboard_table(
        service=service,
        spreadsheet_id=spreadsheet_id,
        tab_name=dashboard_tab,
    )

    if sync_current_tab and res.get("updated"):
        try:
            sync_market_current_tab(
                service=service,
                spreadsheet_id=spreadsheet_id,
                tab_name="Market_Current",
            )
            res["market_current_synced"] = True
        except Exception as exc:
            res["market_current_error"] = str(exc)

    return res


if __name__ == "__main__":
    print(run_sync())
