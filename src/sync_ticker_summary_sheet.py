from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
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
TARGET_WORKSHEET = "Resumen_Tickers"

NANOS_PER_UNIT = Decimal("1000000000")
MINOR_PER_UNIT = Decimal("100")
ZERO = Decimal("0")

HEADERS = [
    "Ticker",
    "Nombre",
    "Sector",
    "Acciones Compradas",
    "Acciones Vendidas",
    "Acciones Actuales",
    "Total Compras ($)",
    "Total Ventas ($)",
    "Dividendos ($)",
    "Comisiones ($)",
    "Impuestos ($)",
    "Flujo Neto Efectivo ($)",
    "Valor Actual ($)",
    "Balance General ($)",
    "Actualizado",
]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _resolve_credentials_path() -> Path | None:
    for candidate in (ROOT_DIR / "credentials.json", SRC_DIR / "credentials.json"):
        if candidate.exists():
            return candidate
    return None


def _to_decimal(val: object, default: Decimal = ZERO) -> Decimal:
    if val is None:
        return default
    s = str(val).replace(",", "").strip()
    if not s:
        return default
    try:
        return Decimal(s)
    except InvalidOperation:
        return default


def _format_shares(val: Decimal) -> str:
    if abs(val) < Decimal("0.000000001"):
        return "0"
    s = f"{val:.9f}".rstrip("0").rstrip(".")
    return s if s else "0"


def fetch_ticker_summaries() -> list[list[str]]:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    try:
        market_info: dict[str, dict] = {}
        cursor.execute("SELECT UPPER(TRIM(ticker)), name, sector FROM instruments;")
        for ticker, name, sector in cursor.fetchall():
            if ticker:
                market_info[ticker] = {
                    "name": name or "",
                    "sector": sector or "",
                    "close": ZERO,
                }

        cursor.execute(
            """
            SELECT UPPER(TRIM(m.ticker)), m.close
            FROM market_daily AS m
            JOIN (
                SELECT ticker, MAX(trade_date) AS trade_date
                FROM market_daily
                GROUP BY ticker
            ) AS latest
              ON latest.ticker = m.ticker
             AND latest.trade_date = m.trade_date;
            """
        )
        for ticker, close in cursor.fetchall():
            if ticker:
                c_dec = _to_decimal(close, ZERO)
                entry = market_info.setdefault(
                    ticker, {"name": "", "sector": "", "close": ZERO}
                )
                if c_dec > ZERO:
                    entry["close"] = c_dec

        cursor.execute(
            """
            SELECT
                UPPER(TRIM(ticker)) AS ticker,
                UPPER(TRIM(movement_type)) AS movement_type,
                quantity_nanos,
                gross_amount_minor,
                commission_minor,
                other_fees_minor,
                net_cash_impact_minor
            FROM movements
            WHERE ticker IS NOT NULL
              AND TRIM(ticker) != ''
              AND (status IS NULL OR LOWER(TRIM(status)) = 'active')
            ORDER BY trade_date ASC, movement_id ASC;
            """
        )

        stats: dict[str, dict[str, Decimal]] = {}

        for (
            ticker,
            mtype,
            qty_nanos,
            gross_minor,
            comm_minor,
            other_fees_minor,
            net_minor,
        ) in cursor.fetchall():
            if not ticker:
                continue

            item = stats.setdefault(
                ticker,
                {
                    "bought_qty": ZERO,
                    "sold_qty": ZERO,
                    "current_qty": ZERO,
                    "buy_usd": ZERO,
                    "sell_usd": ZERO,
                    "div_usd": ZERO,
                    "comm_usd": ZERO,
                    "tax_usd": ZERO,
                },
            )

            qty = abs(_to_decimal(qty_nanos, ZERO)) / NANOS_PER_UNIT
            gross = abs(_to_decimal(gross_minor, ZERO)) / MINOR_PER_UNIT
            comm = abs(_to_decimal(comm_minor, ZERO)) / MINOR_PER_UNIT
            other_fees = abs(_to_decimal(other_fees_minor, ZERO)) / MINOR_PER_UNIT
            net_abs = abs(_to_decimal(net_minor, ZERO)) / MINOR_PER_UNIT

            item["comm_usd"] += comm + other_fees

            if mtype == "BUY":
                item["bought_qty"] += qty
                item["current_qty"] += qty
                item["buy_usd"] += gross if gross > ZERO else net_abs
            elif mtype == "SELL":
                item["sold_qty"] += qty
                item["current_qty"] -= qty
                item["sell_usd"] += gross if gross > ZERO else net_abs
            elif mtype in ("SPLIT_IN", "CORP_ACTION_IN"):
                item["current_qty"] += qty
            elif mtype in ("SPLIT_OUT", "CORP_ACTION_OUT"):
                item["current_qty"] -= qty
            elif mtype == "DIVIDEND":
                item["div_usd"] += gross if gross > ZERO else net_abs
            elif mtype == "WITHHOLDING":
                item["tax_usd"] += gross if gross > ZERO else net_abs
            elif mtype == "FEE":
                item["comm_usd"] += gross if gross > ZERO else net_abs

    finally:
        conn.close()

    if not stats:
        return []

    timestamp = utc_now()
    rows: list[list[str]] = []

    for ticker in sorted(stats.keys()):
        s = stats[ticker]
        info = market_info.get(ticker, {"name": "", "sector": "", "close": ZERO})

        current_qty = s["current_qty"] if abs(s["current_qty"]) >= Decimal("0.0000001") else ZERO
        current_val = current_qty * info["close"] if current_qty > ZERO else ZERO

        net_cash_flow = (
            s["sell_usd"]
            + s["div_usd"]
            - s["buy_usd"]
            - s["comm_usd"]
            - s["tax_usd"]
        )
        overall_balance = net_cash_flow + current_val

        rows.append(
            [
                ticker,
                info["name"],
                info["sector"],
                _format_shares(s["bought_qty"]),
                _format_shares(s["sold_qty"]),
                _format_shares(current_qty),
                f"{s['buy_usd']:.2f}",
                f"{s['sell_usd']:.2f}",
                f"{s['div_usd']:.2f}",
                f"{s['comm_usd']:.2f}",
                f"{s['tax_usd']:.2f}",
                f"{net_cash_flow:.2f}",
                f"{current_val:.2f}",
                f"{overall_balance:.2f}",
                timestamp,
            ]
        )

    return rows


def export_to_google_sheets() -> None:
    if not SPREADSHEET_ID:
        raise RuntimeError("Falta GOOGLE_SPREADSHEET_ID en .env")

    rows = fetch_ticker_summaries()
    if not rows:
        print("No hay movimientos registrados para exportar en Resumen_Tickers.")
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
            rows=len(rows) + 20,
            cols=len(HEADERS) + 2,
        )

    worksheet.clear()
    worksheet.update(
        range_name="A1",
        values=[HEADERS] + rows,
        value_input_option="USER_ENTERED",
    )

    print(
        f"Exportación completada: {len(rows)} tickers históricos en "
        f"la pestaña '{TARGET_WORKSHEET}'."
    )


if __name__ == "__main__":
    export_to_google_sheets()
