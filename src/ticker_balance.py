from __future__ import annotations

import csv
import re
import sqlite3
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

DB_PATH = Path("data/trading.db")
OUT_CSV = Path("data/ticker_balance.csv")
NANOS = Decimal("1000000000")
MINOR = Decimal("100")
ZERO = Decimal("0")


@dataclass
class Lot:
    qty: Decimal
    unit_cost: Decimal


def _dec(val, default: Decimal = ZERO) -> Decimal:
    if val is None:
        return default
    return Decimal(str(val))


def _parse_time_sort_key(raw_time: str | None) -> str:
    if not raw_time:
        return "99:99:99"
    cleaned = re.sub(r"\s*\([^)]*\)\s*$", "", str(raw_time)).strip()
    cleaned = (
        cleaned.replace("a.m.", "AM")
        .replace("p.m.", "PM")
        .replace("A.M.", "AM")
        .replace("P.M.", "PM")
    )
    for fmt in ("%I:%M:%S %p", "%I:%M %p", "%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(cleaned, fmt).strftime("%H:%M:%S")
        except ValueError:
            continue
    return "99:99:99"


def _resolve_ticker(raw_ticker: str | None, notes: str | None) -> str:
    tk = (raw_ticker or "").strip().upper()
    if tk:
        return tk
    if notes:
        m = re.search(r"\b([A-Z]{1,5}(?:\.[A-Z]{1,3})?)\s+(?:Cash\s+)?DIV\b", notes.upper())
        if m and m.group(1) != "CASH":
            return m.group(1)
    return ""


def get_latest_prices(conn: sqlite3.Connection) -> dict[str, Decimal]:
    tables = {
        r[0]
        for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    }
    prices: dict[str, Decimal] = {}

    for candidate in ("market_daily", "daily_bars", "prices", "market_prices"):
        if candidate not in tables:
            continue
        cols = {
            r[1] for r in conn.execute(f"PRAGMA table_info({candidate})").fetchall()
        }
        price_col = next(
            (c for c in ("close", "adj_close", "close_price", "price") if c in cols),
            None,
        )
        date_col = next(
            (c for c in ("trade_date", "date", "bar_date", "updated_at") if c in cols),
            None,
        )
        if price_col and date_col and "ticker" in cols:
            rows = conn.execute(
                f"""
                SELECT UPPER(TRIM(t.ticker)) AS tk, t.{price_col}
                FROM {candidate} t
                JOIN (
                    SELECT UPPER(TRIM(ticker)) AS tk, MAX({date_col}) AS max_d
                    FROM {candidate}
                    WHERE {price_col} IS NOT NULL
                      AND ticker IS NOT NULL
                      AND TRIM(ticker) != ''
                    GROUP BY UPPER(TRIM(ticker))
                ) latest
                  ON latest.tk = UPPER(TRIM(t.ticker)) AND latest.max_d = t.{date_col}
                """
            ).fetchall()
            for tk, px in rows:
                if tk and px is not None:
                    prices[str(tk)] = _dec(px)
            if prices:
                return prices

    return prices


def compute_ticker_balances(db_path: Path = DB_PATH) -> list[dict]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    try:
        latest_prices = get_latest_prices(conn)

        rows = conn.execute(
            """
            SELECT
                m.movement_id,
                m.ticker,
                UPPER(TRIM(m.movement_type)) AS movement_type,
                m.trade_date,
                m.trade_time_et,
                m.quantity_nanos,
                m.execution_price_decimal,
                m.gross_amount_minor,
                m.commission_minor,
                m.other_fees_minor,
                m.net_cash_impact_minor,
                m.notes,
                c.amount_minor AS cash_amount_minor
            FROM movements m
            LEFT JOIN cash_entries c ON c.movement_id = m.movement_id
            WHERE COALESCE(m.status, 'active') = 'active'
            ORDER BY m.trade_date ASC, m.movement_id ASC
            """
        ).fetchall()
    finally:
        conn.close()

    by_ticker: dict[str, list[sqlite3.Row]] = {}
    for r in rows:
        tk = _resolve_ticker(r["ticker"], r["notes"])
        if not tk:
            continue
        by_ticker.setdefault(tk, []).append(r)

    results: list[dict] = []

    for ticker, moves in sorted(by_ticker.items(), key=lambda item: str(item[0])):
        ordered_moves = sorted(
            moves,
            key=lambda m: (
                str(m["trade_date"] or ""),
                ("00:00:00" if (m["movement_type"] or "").strip().upper() in ("SPLIT_IN", "CORP_ACTION_IN") and not m["trade_time_et"] else _parse_time_sort_key(m["trade_time_et"])),
                int(m["movement_id"] or 0),
            ),
        )

        lots: deque[Lot] = deque()
        shares_bought = ZERO
        shares_corp_in = ZERO
        shares_sold = ZERO
        total_fees_usd = ZERO
        dividends_net_usd = ZERO
        realized_pnl = ZERO

        for m in ordered_moves:
            mtype = (m["movement_type"] or "").strip().upper()
            qty = abs(_dec(m["quantity_nanos"])) / NANOS
            gross = abs(_dec(m["gross_amount_minor"])) / MINOR
            fees = (abs(_dec(m["commission_minor"])) + abs(_dec(m["other_fees_minor"]))) / MINOR
            total_fees_usd += fees

            if mtype == "DIVIDEND":
                cash_val = (
                    _dec(m["cash_amount_minor"]) / MINOR
                    if m["cash_amount_minor"] is not None
                    else (
                        _dec(m["net_cash_impact_minor"]) / MINOR
                        if m["net_cash_impact_minor"] is not None
                        else gross
                    )
                )
                dividends_net_usd += cash_val
                continue

            if mtype == "WITHHOLDING":
                cash_val = (
                    _dec(m["cash_amount_minor"]) / MINOR
                    if m["cash_amount_minor"] is not None
                    else (
                        _dec(m["net_cash_impact_minor"]) / MINOR
                        if m["net_cash_impact_minor"] is not None
                        else -abs(gross)
                    )
                )
                dividends_net_usd += cash_val if cash_val <= ZERO else -cash_val
                continue

            if mtype not in ("BUY", "SELL", "SPLIT_IN", "CORP_ACTION_IN") or qty == ZERO:
                continue

            if mtype == "BUY":
                cost_with_fees = gross + fees
                unit_cost = cost_with_fees / qty
                lots.append(Lot(qty=qty, unit_cost=unit_cost))
                shares_bought += qty

            elif mtype == "SPLIT_IN":
                prev_qty = sum((l.qty for l in lots), ZERO)
                new_qty = prev_qty + qty
                if prev_qty > ZERO and new_qty > ZERO:
                    factor = prev_qty / new_qty
                    for l in lots:
                        l.qty = l.qty / factor
                        l.unit_cost = l.unit_cost * factor
                else:
                    lots.append(Lot(qty=qty, unit_cost=ZERO))
                shares_corp_in += qty

            elif mtype == "CORP_ACTION_IN":
                cost_val = gross + fees
                unit_cost = (cost_val / qty) if cost_val > ZERO else ZERO
                lots.append(Lot(qty=qty, unit_cost=unit_cost))
                shares_corp_in += qty

            elif mtype == "SELL":
                proceeds_net = gross - fees
                shares_sold += qty

                rem_to_sell = qty
                cost_of_sold = ZERO
                while rem_to_sell > Decimal("1e-12") and lots:
                    head = lots[0]
                    if head.qty <= rem_to_sell + Decimal("1e-12"):
                        cost_of_sold += head.qty * head.unit_cost
                        rem_to_sell -= head.qty
                        lots.popleft()
                    else:
                        cost_of_sold += rem_to_sell * head.unit_cost
                        head.qty -= rem_to_sell
                        rem_to_sell = ZERO

                realized_pnl += proceeds_net - cost_of_sold

        shares_open = sum((l.qty for l in lots), ZERO)
        if abs(shares_open) < Decimal("1e-8"):
            shares_open = ZERO
            cost_basis_open = ZERO
            avg_cost_open = ZERO
        else:
            cost_basis_open = sum((l.qty * l.unit_cost for l in lots), ZERO)
            avg_cost_open = cost_basis_open / shares_open

        last_price = latest_prices.get(ticker)
        if shares_open > ZERO and last_price is not None:
            market_value = shares_open * last_price
            unrealized_pnl = market_value - cost_basis_open
        else:
            market_value = ZERO
            unrealized_pnl = ZERO

        total_pnl = realized_pnl + unrealized_pnl
        estado = "ABIERTA" if shares_open > ZERO else "CERRADA"

        results.append(
            {
                "ticker": ticker,
                "estado": estado,
                "compradas": float(shares_bought.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)),
                "corp_in": float(shares_corp_in.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)),
                "vendidas": float(shares_sold.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)),
                "actuales": float(shares_open.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)),
                "precio_prom": float(avg_cost_open.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                "costo_actual": float(cost_basis_open.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                "precio_mercado": float(last_price.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)) if last_price else None,
                "valor_mercado": float(market_value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                "pnl_realizado": float(realized_pnl.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                "pnl_no_realizado": float(unrealized_pnl.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                "pnl_total": float(total_pnl.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                "dividendos_netos": float(dividends_net_usd.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                "comisiones": float(total_fees_usd.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            }
        )

    return results


def main() -> None:
    data = compute_ticker_balances()
    if not data:
        print("No se encontraron movimientos con ticker válido.")
        return

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(data[0].keys()))
        writer.writeheader()
        writer.writerows(data)

    print(
        f"{'TICKER':<7} | {'ESTADO':<7} | {'COMPRADAS':>11} | {'VENDIDAS':>11} | "
        f"{'ACTUALES':>11} | {'COSTO_ACT':>9} | {'VAL_MKT':>9} | {'PNL_REAL':>9} | {'PNL_NO_REAL':>11} | {'PNL_TOTAL':>10}"
    )
    print("-" * 118)
    for r in sorted(data, key=lambda x: x["pnl_total"], reverse=True):
        print(
            f"{r['ticker']:<7} | {r['estado']:<7} | {r['compradas']:>11.4f} | {r['vendidas']:>11.4f} | "
            f"{r['actuales']:>11.4f} | {r['costo_actual']:>9.2f} | {r['valor_mercado']:>9.2f} | "
            f"{r['pnl_realizado']:>+9.2f} | {r['pnl_no_realizado']:>+11.2f} | {r['pnl_total']:>+10.2f}"
        )

    tot_real = sum(r["pnl_realizado"] for r in data)
    tot_unreal = sum(r["pnl_no_realizado"] for r in data)
    tot_all = sum(r["pnl_total"] for r in data)
    tot_cost = sum(r["costo_actual"] for r in data)
    tot_mkt = sum(r["valor_mercado"] for r in data)
    print("-" * 118)
    print(
        f"TOTALES ({len(data)} tickers) -> Costo Actual: ${tot_cost:,.2f} | Valor Mercado: ${tot_mkt:,.2f} | "
        f"P&L Realizado: ${tot_real:+,.2f} | P&L No Realizado: ${tot_unreal:+,.2f} | P&L Total: ${tot_all:+,.2f}"
    )
    print(f"\nCSV exportado en: {OUT_CSV.resolve()}")


if __name__ == "__main__":
    main()
