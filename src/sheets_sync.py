import os
from pathlib import Path

from dotenv import load_dotenv
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

from src.pipeline import connect, initialize_db

load_dotenv()

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
CREDENTIALS_PATH = Path("credentials.json")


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


def get_latest_daily_row():
    conn = connect()
    conn.row_factory = __import__("sqlite3").Row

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
        conn.close()

def build_dashboard_row(row):
    return [
        row["trade_date"],
        row["symbol"],
        row["open"],
        row["high"],
        row["low"],
        row["close"],
        row["volume"],
    ]


def sync_latest_daily_row(
    service,
    spreadsheet_id,
    tab_name="Dashboard",
    latest_row=None,
):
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


def run_sync():
    spreadsheet_id = os.getenv("GOOGLE_SPREADSHEET_ID")
    tab_name = os.getenv("GOOGLE_SHEETS_TAB", "Dashboard")

    if not spreadsheet_id:
        raise ValueError("GOOGLE_SPREADSHEET_ID no está configurado en .env")

    return sync_latest_daily_row(
        service=get_sheets_service(),
        spreadsheet_id=spreadsheet_id,
        tab_name=tab_name,
    )


if __name__ == "__main__":
    print(run_sync())