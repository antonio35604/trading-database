from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import gspread
from dotenv import load_dotenv

from src.pipeline import DB_PATH


BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")

SPREADSHEET_ID = os.getenv("GOOGLE_SPREADSHEET_ID")
TARGET_WORKSHEET = "Posiciones"

NANOS_PER_UNIT = 1_000_000_000.0
MINOR_PER_UNIT = 100.0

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


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _fetch_latest_market_data(cursor: sqlite3.Cursor) -> dict[str, dict]:
    """Obtiene nombre, sector y último precio de cierre desde instruments y market_daily."""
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
            entry = market_info.setdefault(
                ticker, {"name": "", "sector": "", "close": None}
            )
            entry["close"] = float(close) if close is not None else None

    return market_info


def _calculate_positions_from_movements(cursor: sqlite3.Cursor) -> list[dict]:
    """
    Calcula posiciones abiertas y costo promedio ponderado a partir de `movements`.
    Convierte `quantity_nanos` (/ 1e9) y `gross_amount_minor` / `net_cash_impact_minor` (/ 100).
    """
    cursor.execute(
        """
        SELECT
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
          AND (status IS NULL OR LOWER(TRIM(status)) NOT IN ('cancelled', 'canceled', 'void', 'rejected', 'deleted'))
        ORDER BY trade_date ASC, COALESCE(trade_time_et, '') ASC, movement_id ASC;
        """
    )

    agg: dict[str, dict[str, float]] = {}

    for (
        ticker,
        movement_type,
        quantity_nanos,
        exec_price,
        stmt_price,
        gross_minor,
        net_minor,
        _status,
    ) in cursor.fetchall():
        if not ticker or quantity_nanos is None:
            continue

        raw_qty = float(quantity_nanos) / NANOS_PER_UNIT
        if abs(raw_qty) < 1e-12:
            continue

        mtype = str(movement_type or "").lower().strip()

        # Determina signo de la operación
        if any(k in mtype for k in ("sell", "venta", "out", "retiro", "transfer_out")):
            qty = -abs(raw_qty)
        elif any(k in mtype for k in ("buy", "compra", "in", "deposito", "transfer_in", "split", "dividend_reinvest", "drip")):
            qty = abs(raw_qty)
        else:
            # Si movement_type no especifica dirección, respeta el signo almacenado en quantity_nanos
            qty = raw_qty

        price = None
        if exec_price is not None and float(exec_price) > 0:
            price = float(exec_price)
        elif stmt_price is not None and float(stmt_price) > 0:
            price = float(stmt_price)

        gross_usd = abs(float(gross_minor)) / MINOR_PER_UNIT if gross_minor is not None else None
        net_usd = abs(float(net_minor)) / MINOR_PER_UNIT if net_minor is not None else None

        # Para el costo base de compras se prioriza gross_amount (o net_cash_impact / qty*price)
        trade_cost = gross_usd if (gross_usd is not None and gross_usd > 0) else (
            net_usd if (net_usd is not None and net_usd > 0) else (
                abs(qty) * price if price is not None else 0.0
            )
        )

        # En splits positivos no se agrega costo adicional, solo aumentan las acciones
        if "split" in mtype and qty > 0:
            trade_cost = 0.0

        item = agg.setdefault(ticker, {"shares": 0.0, "cost": 0.0})

        if qty > 0:
            item["shares"] += qty
            item["cost"] += trade_cost
        else:
            sell_qty = abs(qty)
            if item["shares"] > 1e-12:
                avg_before = item["cost"] / item["shares"]
                item["shares"] = max(0.0, item["shares"] - sell_qty)
                item["cost"] = item["shares"] * avg_before
            else:
                item["shares"] -= sell_qty

    positions = []
    for ticker, data in agg.items():
        shares = data["shares"]
        if abs(shares) < 1e-7:
            continue
        cost_basis = data["cost"]
        avg_price = (cost_basis / shares) if shares > 0 else 0.0
        positions.append(
            {
                "ticker": ticker,
                "shares": shares,
                "avg_price": avg_price,
                "cost_basis": cost_basis,
            }
        )

    return positions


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
    enriched = []

    for pos in positions:
        ticker = pos["ticker"]
        shares = pos["shares"]
        avg_price = pos["avg_price"]
        cost_basis = pos["cost_basis"]

        info = market_info.get(ticker, {})
        last_price = info.get("close")

        if last_price is not None and last_price > 0:
            current_value = shares * last_price
            pnl_usd = current_value - cost_basis
            pnl_pct = ((pnl_usd / cost_basis) * 100) if cost_basis > 0 else 0.0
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
    total_portfolio = sum(x["current_value"] for x in enriched if x["current_value"] > 0)

    rows: list[list[str]] = []
    for idx, item in enumerate(enriched, start=1):
        weight_pct = (item["current_value"] / total_portfolio * 100) if total_portfolio > 0 else 0.0
        rows.append(
            [
                str(idx),
                item["ticker"],
                item["name"],
                item["sector"],
                f"{item['shares']:.9f}".rstrip("0").rstrip("."),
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

    credentials_path = BASE_DIR / "credentials.json"

    if not credentials_path.exists():
        raise FileNotFoundError(
            "credentials.json no existe. Colócalo en la raíz del proyecto "
            "y no lo subas a GitHub."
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