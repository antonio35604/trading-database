from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

import gspread
import pandas as pd
from dotenv import load_dotenv

from scripts.screener_entradas import (
    DEFAULT_CSV_PATH,
    DEFAULT_DB_PATH,
    build_screener_df,
)

SRC_DIR = Path(__file__).resolve().parent
ROOT_DIR = SRC_DIR.parent

try:
    load_dotenv(ROOT_DIR / ".env")
    if not os.getenv("GOOGLE_SPREADSHEET_ID"):
        load_dotenv(SRC_DIR / ".env")
except PermissionError:
    pass

SPREADSHEET_ID = os.getenv("GOOGLE_SPREADSHEET_ID")
TARGET_WORKSHEET = "Screener_Entradas"
SCREENER_DIR = ROOT_DIR / "data" / "screeners"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _resolve_credentials_path() -> Path | None:
    for candidate in (ROOT_DIR / "credentials.json", SRC_DIR / "credentials.json"):
        if candidate.exists():
            return candidate
    return None


def _format_cell(val: object) -> str | int | float:
    if pd.isna(val):
        return ""
    if isinstance(val, bool):
        return "TRUE" if val else "FALSE"
    if isinstance(val, float):
        return round(val, 4)
    return str(val)


def export_to_google_sheets(csv_path: Path | None = None) -> None:
    if not SPREADSHEET_ID:
        raise RuntimeError("Falta GOOGLE_SPREADSHEET_ID en .env")

    if csv_path is not None and csv_path.exists():
        target_csv = csv_path
        df = pd.read_csv(target_csv)
    else:
        df = build_screener_df(
            csv_path=DEFAULT_CSV_PATH,
            db_path=DEFAULT_DB_PATH,
        )
        if df.empty:
            print("El screener no genero candidatos; se omite exportacion.")
            return
        latest_date = str(df["trade_date"].dropna().max() or "latest")
        SCREENER_DIR.mkdir(parents=True, exist_ok=True)
        target_csv = SCREENER_DIR / f"screener_{latest_date}.csv"
        df.to_csv(target_csv, index=False, encoding="utf-8-sig")

    if df.empty:
        print(f"El archivo {target_csv.name} esta vacio; se omite exportacion.")
        return

    if "ticker" in df.columns:
        ordered = ["ticker"] + [c for c in df.columns if c != "ticker"]
        df = df[ordered]
    df["Actualizado"] = utc_now()
    headers = list(df.columns)
    rows = [
        [_format_cell(v) for v in row]
        for row in df.itertuples(index=False, name=None)
    ]

    credentials_path = _resolve_credentials_path()
    if credentials_path is None:
        raise FileNotFoundError(
            f"credentials.json no existe en {ROOT_DIR}. "
            "Colocalo en la raiz del proyecto y no lo subas a GitHub."
        )

    gc = gspread.service_account(filename=str(credentials_path))
    spreadsheet = gc.open_by_key(SPREADSHEET_ID)

    try:
        worksheet = spreadsheet.worksheet(TARGET_WORKSHEET)
    except gspread.WorksheetNotFound:
        worksheet = spreadsheet.add_worksheet(
            title=TARGET_WORKSHEET,
            rows=max(len(rows) + 20, 100),
            cols=max(len(headers) + 2, 20),
        )

    worksheet.clear()
    worksheet.update(
        range_name="A1",
        values=[headers] + rows,
        value_input_option="USER_ENTERED",
    )

    print(
        f"Exportacion completada: {len(rows)} candidatos desde "
        f"'{target_csv.name}' en la pestana '{TARGET_WORKSHEET}'."
    )


if __name__ == "__main__":
    export_to_google_sheets()
