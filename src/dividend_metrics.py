from __future__ import annotations

import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import yfinance as yf
from dotenv import load_dotenv
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

from src.market_pipeline import connect, initialize_db

try:
    load_dotenv(ROOT_DIR / ".env")
except PermissionError:
    pass
DIVIDEND_REFRESH_DAYS = 7
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
CREDENTIALS_PATH = ROOT_DIR / "credentials.json"

HEADERS = [
    "Ticker",
    "Nombre",
    "Sector",
    "Yield (%)",
    "Div. Anual ($)",
    "Ex-Dividend Date",
    "Frecuencia",
    "Payout (%)",
    "Div. > 2%?",
    "Actualizado",
]


def ensure_dividend_table(conn: sqlite3.Connection) -> None:
    initialize_db(conn)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS dividend_metrics (
            ticker TEXT PRIMARY KEY,
            dividend_yield REAL,
            annual_dividend REAL,
            ex_dividend_date TEXT,
            dividend_frequency TEXT,
            payout_ratio REAL,
            currency TEXT DEFAULT 'USD',
            source TEXT DEFAULT 'yfinance',
            last_updated TEXT NOT NULL
        )
        """
    )
    conn.commit()


def _normalize_yield_pct(raw_yield: float | None, annual_div: float | None, price: float | None) -> float | None:
    if annual_div is not None and price is not None and price > 0:
        return round((annual_div / price) * 100.0, 2)
    if raw_yield is None:
        return None
    val = float(raw_yield)
    # yfinance suele entregar yield en decimal (ej. 0.045 = 4.5%), pero a veces ya viene en %
    if 0 < val <= 0.35:
        return round(val * 100.0, 2)
    return round(val, 2)


def _format_ex_date(ts_val) -> str:
    if ts_val is None:
        return ""
    try:
        if isinstance(ts_val, (int, float)):
            return datetime.fromtimestamp(float(ts_val), tz=timezone.utc).strftime("%Y-%m-%d")
        if hasattr(ts_val, "strftime"):
            return ts_val.strftime("%Y-%m-%d")
        s = str(ts_val).strip()
        return s[:10] if len(s) >= 10 else s
    except Exception:
        return ""


def _infer_frequency(div_rate: float | None, last_div: float | None) -> str:
    if not div_rate or div_rate <= 0:
        return "N/A"
    if last_div and last_div > 0:
        ratio = div_rate / last_div
        if ratio >= 10:
            return "Mensual"
        if 3.2 <= ratio <= 4.8:
            return "Trimestral"
        if 1.6 <= ratio <= 2.4:
            return "Semestral"
        if 0.8 <= ratio <= 1.25:
            return "Anual"
    return "Variable/Trimestral"


def fetch_dividend_metric(ticker: str, yf_symbol: str | None = None) -> dict:
    tk = yf.Ticker((yf_symbol or ticker).strip())
    info = tk.info or {}

    price = info.get("currentPrice") or info.get("regularMarketPrice") or info.get("previousClose")
    annual_div = info.get("dividendRate") or info.get("trailingAnnualDividendRate")
    last_div = info.get("lastDividendValue")
    raw_yield = info.get("dividendYield") or info.get("trailingAnnualDividendYield")
    payout_raw = info.get("payoutRatio")

    yield_pct = _normalize_yield_pct(
        raw_yield=raw_yield,
        annual_div=float(annual_div) if annual_div is not None else None,
        price=float(price) if price is not None else None,
    )
    annual_div_val = round(float(annual_div), 4) if annual_div is not None else 0.0
    ex_date = _format_ex_date(info.get("exDividendDate"))
    freq = _infer_frequency(
        float(annual_div) if annual_div is not None else None,
        float(last_div) if last_div is not None else None,
    )
    payout_pct = round(float(payout_raw) * 100.0, 2) if payout_raw is not None and 0 <= float(payout_raw) <= 5 else None

    return {
        "ticker": ticker,
        "dividend_yield": yield_pct,
        "annual_dividend": annual_div_val,
        "ex_dividend_date": ex_date,
        "dividend_frequency": freq,
        "payout_ratio": payout_pct,
        "currency": info.get("currency") or "USD",
        "source": "yfinance",
        "last_updated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
    }


def run_dividend_update(force: bool = False, max_age_days: int = DIVIDEND_REFRESH_DAYS) -> dict:
    conn = connect()
    conn.row_factory = sqlite3.Row
    try:
        ensure_dividend_table(conn)
        tickers = [
            r["ticker"]
            for r in conn.execute(
                "SELECT ticker FROM instruments WHERE COALESCE(is_active, 1) = 1 ORDER BY ticker"
            ).fetchall()
        ]
        existing = {
            r["ticker"]: dict(r)
            for r in conn.execute("SELECT * FROM dividend_metrics").fetchall()
        }

        cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)
        updated_count = 0
        skipped_count = 0

        cols = {r[1] for r in conn.execute("PRAGMA table_info(instruments)").fetchall()}
        yf_map = {t: t.replace('.', '-') for t in tickers}
        if 'ticker_yf' in cols and tickers:
            ph = ','.join('?' for _ in tickers)
            for t, yf_t in conn.execute(f"SELECT ticker, COALESCE(NULLIF(TRIM(ticker_yf), ''), ticker) FROM instruments WHERE ticker IN ({ph})", tickers).fetchall():
                if yf_t: yf_map[str(t)] = str(yf_t).strip()
        for ticker in tickers:
            prev = existing.get(ticker)
            is_fresh = False
            if not force and prev and prev.get("last_updated"):
                try:
                    dt = datetime.strptime(prev["last_updated"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
                    is_fresh = dt >= cutoff
                except ValueError:
                    is_fresh = False

            if is_fresh:
                skipped_count += 1
                continue

            try:
                data = fetch_dividend_metric(ticker, yf_map.get(ticker))
                conn.execute(
                    """
                    INSERT INTO dividend_metrics (
                        ticker, dividend_yield, annual_dividend, ex_dividend_date,
                        dividend_frequency, payout_ratio, currency, source, last_updated
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(ticker) DO UPDATE SET
                        dividend_yield = excluded.dividend_yield,
                        annual_dividend = excluded.annual_dividend,
                        ex_dividend_date = excluded.ex_dividend_date,
                        dividend_frequency = excluded.dividend_frequency,
                        payout_ratio = excluded.payout_ratio,
                        currency = excluded.currency,
                        source = excluded.source,
                        last_updated = excluded.last_updated
                    """,
                    (
                        data["ticker"],
                        data["dividend_yield"],
                        data["annual_dividend"],
                        data["ex_dividend_date"],
                        data["dividend_frequency"],
                        data["payout_ratio"],
                        data["currency"],
                        data["source"],
                        data["last_updated"],
                    ),
                )
                updated_count += 1
            except Exception as exc:
                print(f"{ticker}: error al consultar dividendos ({exc})")

        conn.commit()
        return {"updated": updated_count, "skipped": skipped_count, "total": len(tickers)}
    finally:
        conn.close()


def export_dividends_to_sheets(tab_name: str = "Dividendos") -> dict:
    spreadsheet_id = os.getenv("GOOGLE_SPREADSHEET_ID")
    if not spreadsheet_id:
        raise ValueError("GOOGLE_SPREADSHEET_ID no está configurado en .env")
    if not CREDENTIALS_PATH.exists():
        raise FileNotFoundError("credentials.json no existe en la raíz del proyecto.")

    conn = connect()
    conn.row_factory = sqlite3.Row
    try:
        ensure_dividend_table(conn)
        rows = conn.execute(
            """
            SELECT
                i.ticker,
                COALESCE(i.name, i.ticker) AS name,
                COALESCE(i.sector, 'N/A') AS sector,
                d.dividend_yield,
                d.annual_dividend,
                d.ex_dividend_date,
                d.dividend_frequency,
                d.payout_ratio,
                d.last_updated
            FROM instruments AS i
            LEFT JOIN dividend_metrics AS d ON d.ticker = i.ticker
            WHERE COALESCE(i.is_active, 1) = 1
            ORDER BY
                CASE WHEN d.dividend_yield IS NULL THEN 1 ELSE 0 END ASC,
                d.dividend_yield DESC,
                i.ticker ASC
            """
        ).fetchall()
    finally:
        conn.close()

    values = [HEADERS]
    for r in rows:
        yld = r["dividend_yield"]
        over_2 = "TRUE" if (yld is not None and float(yld) >= 2.0) else "FALSE"
        values.append(
            [
                r["ticker"],
                r["name"],
                r["sector"],
                yld if yld is not None else "",
                r["annual_dividend"] if r["annual_dividend"] is not None else "",
                r["ex_dividend_date"] or "",
                r["dividend_frequency"] or "",
                r["payout_ratio"] if r["payout_ratio"] is not None else "",
                over_2,
                r["last_updated"] or "",
            ]
        )

    creds = Credentials.from_service_account_file(str(CREDENTIALS_PATH), scopes=SCOPES)
    service = build("sheets", "v4", credentials=creds)

    # Crea la pestaña si aún no existe
    meta = service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
    existing_titles = {s["properties"]["title"] for s in meta.get("sheets", [])}
    if tab_name not in existing_titles:
        service.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={"requests": [{"addSheet": {"properties": {"title": tab_name}}}]},
        ).execute()

    service.spreadsheets().values().clear(
        spreadsheetId=spreadsheet_id,
        range=f"{tab_name}!A:Z",
    ).execute()
    service.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range=f"{tab_name}!A1",
        valueInputOption="USER_ENTERED",
        body={"values": values},
    ).execute()

    return {"updated": True, "rows": len(rows), "tab": tab_name}


if __name__ == "__main__":
    res_upd = run_dividend_update(force=True)
    res_exp = export_dividends_to_sheets()
    print("Update:", res_upd, "| Sheets:", res_exp)
