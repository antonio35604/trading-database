from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

import pandas as pd
import yfinance as yf


YAHOO_DELAY_SECONDS = 1.0


def fetch_yahoo_daily(
    tickers: list[str],
    days: int = 10,
) -> pd.DataFrame:
    if not tickers:
        raise ValueError("La lista de tickers está vacía")

    end = datetime.now(timezone.utc) + timedelta(days=1)
    start = end - timedelta(days=days)

    data = yf.download(
        tickers=" ".join(tickers),
        start=start.strftime("%Y-%m-%d"),
        end=end.strftime("%Y-%m-%d"),
        interval="1d",
        group_by="ticker",
        auto_adjust=False,
        threads=False,
        progress=False,
        timeout=30,
    )

    time.sleep(YAHOO_DELAY_SECONDS)

    if data.empty:
        raise ValueError("Yahoo Finance no devolvió datos")

    return data


def extract_ticker_rows(
    data: pd.DataFrame,
    ticker: str,
) -> list[dict]:
    if ticker not in data.columns.get_level_values(0):
        return []

    ticker_data = data[ticker].dropna(how="all")

    rows: list[dict] = []

    for trade_date, row in ticker_data.iterrows():
        close = row.get("Close")

        if pd.isna(close):
            continue

        rows.append(
            {
                "date": trade_date.strftime("%Y-%m-%d"),
                "open": _to_float(row.get("Open")),
                "high": _to_float(row.get("High")),
                "low": _to_float(row.get("Low")),
                "close": _to_float(row.get("Close")),
                "adjClose": _to_float(row.get("Adj Close")),
                "volume": _to_int(row.get("Volume")),
            }
        )

    return rows


def _to_float(value) -> float | None:
    if value is None or pd.isna(value):
        return None

    return float(value)


def _to_int(value) -> int | None:
    if value is None or pd.isna(value):
        return None

    return int(value)