from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

import gspread
from dotenv import load_dotenv

SRC_DIR = Path(__file__).resolve().parent
ROOT_DIR = SRC_DIR.parent


def load_env() -> None:
    try:
        load_dotenv(ROOT_DIR / ".env")
        if not os.getenv("GOOGLE_SPREADSHEET_ID"):
            load_dotenv(SRC_DIR / ".env")
    except PermissionError:
        pass


load_env()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_spreadsheet_id(spreadsheet_id: str | None = None) -> str:
    sid = (spreadsheet_id or os.getenv("GOOGLE_SPREADSHEET_ID") or "").strip()
    if not sid:
        raise RuntimeError("Falta GOOGLE_SPREADSHEET_ID en .env")
    return sid


def resolve_credentials_path() -> Path:
    for candidate in (ROOT_DIR / "credentials.json", SRC_DIR / "credentials.json"):
        if candidate.exists():
            return candidate
    raise FileNotFoundError(
        f"credentials.json no existe en {ROOT_DIR}. "
        "Colócalo en la raíz del proyecto y no lo subas a GitHub."
    )


def open_spreadsheet(spreadsheet_id: str | None = None) -> gspread.Spreadsheet:
    sid = get_spreadsheet_id(spreadsheet_id)
    credentials_path = resolve_credentials_path()
    gc = gspread.service_account(filename=str(credentials_path))
    return gc.open_by_key(sid)


def write_table(
    title: str,
    headers: list[str],
    rows: list[list],
    *,
    extra_rows: int = 10,
    extra_cols: int = 2,
    min_rows: int = 1,
    min_cols: int = 1,
    value_input_option: str = "USER_ENTERED",
    spreadsheet_id: str | None = None,
) -> gspread.Worksheet:
    spreadsheet = open_spreadsheet(spreadsheet_id)

    try:
        worksheet = spreadsheet.worksheet(title)
    except gspread.WorksheetNotFound:
        worksheet = spreadsheet.add_worksheet(
            title=title,
            rows=max(len(rows) + extra_rows, min_rows),
            cols=max(len(headers) + extra_cols, min_cols),
        )

    worksheet.clear()
    worksheet.update(
        range_name="A1",
        values=[headers] + rows,
        value_input_option=value_input_option,
    )
    return worksheet
