from __future__ import annotations

import os
import re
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
TARGET_WORKSHEET = "Posiciones"

NANOS_PER_UNIT = Decimal("1000000000")
MINOR_PER_UNIT = Decimal("100")
MIN_POSITION_SHARES = Decimal("0.0000001")
ZERO = Decimal("0")

HEADERS = [
    "Pos.",
    "Ticker",
    "Nombre",
    "Sector",
    "Acciones",
    "Precio Promedio",
    "Costo Base",
    "Precio Ultimo",
    "Valor Actual",
    "% Pos",
    "PyM $",
    "PyM %",
    "Actualizado",
]

_TIME_RE = re.compile(
    r"^\s*(\d{1,2}):(\d{2})(?::(\d{2}(?:\.\d+)?))?\s*(a\.?\s*m\.?|p\.?\s*m\.?|am|pm)?",
    re.IGNORECASE,
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _resolve_credentials_path() -> Path | None:
    for candidate in (ROOT_DIR / "credentials.json", SRC_DIR / "credentials.json"):
        if candidate.exists():
            return candidate
    return None


def _to_decimal(val: object, default: Decimal | None = None) -> Decimal | None:
    if val is None:
        return default
    s = str(val).replace(",", "").strip()
    if not s:
        return default
    try:
        return Decimal(s)
    except InvalidOperation:
        return default


def _parse_trade_time_seconds(raw_time: str | None) -> tuple[int, int, str]:
    raw_clean = (raw_time or "").strip()
    if not raw_clean:
        return (1, 86_400, "")

    m = _TIME_RE.match(raw_clean)
    if not m:
        return (1, 86_400, raw_clean)

    hour = int(m.group(1))
    minute = int(m.group(2))
    sec = int(Decimal(m.group(3))) if m.group(3) else 0
    meridiem = (m.group(4) or "").lower().replace(".", "").replace(" ", "")

    if meridiem in ("am", "pm"):
        if hour < 1 or hour > 12:
            return (1, 86_400, raw_clean)
        if meridiem == "am":
            hour = 0 if hour == 12 else hour
        else:
            hour = 12 if hour == 12 else hour + 12

    if not (0 <= hour <= 23 and 0 <= minute <= 59 and 0 <= sec <= 59):
        return (1, 86_400, raw_clean)

    total_seconds = hour * 3600 + minute * 60 + sec
    return (0, total_seconds, raw_clean)


def _fetch_latest_market_data(cursor: sqlite3.Cursor) -> dict[str, dict]:
    market_info: dict[str, dict] = {}

    cursor.execute("SELECT UPPER(TRIM(ticker)), name, sector FROM instruments;")
    for ticker, name, sector in cursor.fetchall():
        if ticker:
            market_info[ticker] = {
                "name": name or "",
                "sector": sector or "",
                "close": None,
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
            close_dec = _to_decimal(close)
            entry = market_info.setdefault(
                ticker, {"name": "", "sector": "", "close": None}
            )
            entry["close"] = close_dec if (close_dec is not None and close_dec > ZERO) else None

    return market_info


def _calculate_positions_from_movements(cursor: sqlite3.Cursor) -> list[dict]:
    cursor.execute(
        """
        SELECT
            movement_id,
            trade_date,
            trade_time_et,
            UPPER(TRIM(ticker)) AS ticker,
            movement_type,
            quantity_nanos,
            execution_price_decimal,
            statement_price_decimal,
            gross_amount_minor,
            net_cash_impact_minor,
            status
        FROM movements
        WHERE ticker IS NOT NULL
          AND TRIM(ticker) != ''
          AND (status IS NULL OR LOWER(TRIM(status)) NOT IN ('cancelled', 'canceled', 'void', 'rejected', 'deleted'));
        """
    )

    ordered_rows = sorted(
        cursor.fetchall(),
        key=lambda r: (
            str(r[1] or ""),
            _parse_trade_time_seconds(r[2]),
            int(r[0] or 0),
        ),
    )

    agg: dict[str, dict[str, Decimal]] = {}

    for (
        _mov_id,
        _trade_date,
        _trade_time_et,
        ticker,
        movement_type,
        quantity_nanos,
        exec_price,
        stmt_price,
        gross_minor,
        net_minor,
        _status,
    ) in ordered_rows:
        if not ticker or quantity_nanos is None:
            continue

        qty_nanos_dec = _to_decimal(quantity_nanos, ZERO)
        if qty_nanos_dec is None or qty_nanos_dec == ZERO:
            continue

        raw_qty = qty_nanos_dec / NANOS_PER_UNIT
        if abs(raw_qty) < Decimal("0.000000000001"):
            continue

        mtype = str(movement_type or "").lower().strip()

        if any(k in mtype for k in ("sell", "venta", "out", "retiro", "transfer_out")):
            qty = -abs(raw_qty)
        elif any(
            k in mtype
            for k in (
                "buy",
                "compra",
                "in",
                "deposito",
                "transfer_in",
                "split",
                "dividend_reinvest",
                "drip",
            )
        ):
            qty = abs(raw_qty)
        else:
            qty = raw_qty

        exec_dec = _to_decimal(exec_price)
        stmt_dec = _to_decimal(stmt_price)
        price = (
            exec_dec
            if (exec_dec is not None and exec_dec > ZERO)
            else (stmt_dec if (stmt_dec is not None and stmt_dec > ZERO) else None)
        )

        gross_dec = _to_decimal(gross_minor)
        net_dec = _to_decimal(net_minor)
        gross_usd = abs(gross_dec) / MINOR_PER_UNIT if gross_dec is not None else None
        net_usd = abs(net_dec) / MINOR_PER_UNIT if net_dec is not None else None

        if gross_usd is not None and gross_usd > ZERO:
            trade_cost = gross_usd
        elif net_usd is not None and net_usd > ZERO:
            trade_cost = net_usd
        elif price is not None:
            trade_cost = abs(qty) * price
        else:
            trade_cost = ZERO

        if ("split" in mtype or "corp_action" in mtype) and qty > ZERO:
            trade_cost = ZERO

        item = agg.setdefault(ticker, {"shares": ZERO, "cost": ZERO})

        if qty > ZERO:
            item["shares"] += qty
            item["cost"] += trade_cost
        else:
            sell_qty = abs(qty)
            if item["shares"] > ZERO:
                avg_before = item["cost"] / item["shares"]
                item["shares"] = max(ZERO, item["shares"] - sell_qty)
                item["cost"] = item["shares"] * avg_before
            else:
                item["shares"] -= sell_qty

    positions: list[dict] = []
    for ticker, data in agg.items():
        shares = data["shares"]
        if abs(shares) < MIN_POSITION_SHARES:
            continue
        cost_basis = data["cost"]
        avg_price = (cost_basis / shares) if shares > ZERO else ZERO
        positions.append(
            {
                "ticker": ticker,
                "shares": shares,
                "avg_price": avg_price,
                "cost_basis": cost_basis,
            }
        )

    return positions


def _format_shares(val: Decimal) -> str:
    s = f"{val:.9f}".rstrip("0").rstrip(".")
    return s if s else "0"


def fetch_positions() -> list[list[str]]:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    try:
        positions = _calculate_positions_from_movements(cursor)
        market_info = _fetch_latest_market_data(cursor)
    finally:
        conn.close()

    if not positions:
        return []

    timestamp = utc_now()
    enriched: list[dict] = []

    for pos in positions:
        ticker = pos["ticker"]
        shares: Decimal = pos["shares"]
        avg_price: Decimal = pos["avg_price"]
        cost_basis: Decimal = pos["cost_basis"]

        info = market_info.get(ticker, {})
        last_price: Decimal | None = info.get("close")

        if last_price is not None and last_price > ZERO:
            current_value = shares * last_price
            pnl_usd: Decimal | None = current_value - cost_basis
            pnl_pct: Decimal | None = (
                ((pnl_usd / cost_basis) * Decimal("100")) if cost_basis > ZERO else ZERO
            )
        else:
            current_value = cost_basis
            pnl_usd = None
            pnl_pct = None

        enriched.append(
            {
                "ticker": ticker,
                "name": info.get("name", ""),
                "sector": info.get("sector", ""),
                "shares": shares,
                "avg_price": avg_price,
                "cost_basis": cost_basis,
                "last_price": last_price,
                "current_value": current_value,
                "pnl_usd": pnl_usd,
                "pnl_pct": pnl_pct,
            }
        )

    enriched.sort(key=lambda x: x["current_value"], reverse=True)
    total_portfolio = sum(
        (x["current_value"] for x in enriched if x["current_value"] > ZERO),
        ZERO,
    )

    rows: list[list[str]] = []
    for idx, item in enumerate(enriched, start=1):
        weight_pct = (
            (item["current_value"] / total_portfolio * Decimal("100"))
            if total_portfolio > ZERO
            else ZERO
        )
        rows.append(
            [
                str(idx),
                item["ticker"],
                item["name"],
                item["sector"],
                _format_shares(item["shares"]),
                f"{item['avg_price']:.2f}",
                f"{item['cost_basis']:.2f}",
                f"{item['last_price']:.2f}" if item["last_price"] is not None else "",
                f"{item['current_value']:.2f}",
                f"{weight_pct:.2f}%",
                f"{item['pnl_usd']:.2f}" if item["pnl_usd"] is not None else "",
                f"{item['pnl_pct']:.2f}%" if item["pnl_pct"] is not None else "",
                timestamp,
            ]
        )

    return rows


def export_to_google_sheets() -> None:
    if not SPREADSHEET_ID:
        raise RuntimeError("Falta GOOGLE_SPREADSHEET_ID en .env")

    rows = fetch_positions()

    if not rows:
        print("No hay posiciones abiertas para exportar.")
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
        f"Exportación completada: {len(rows)} posiciones en "
        f"la pestaña '{TARGET_WORKSHEET}'."
    )


if __name__ == "__main__":
    export_to_google_sheets()