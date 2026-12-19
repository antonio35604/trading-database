from __future__ import annotations

import os
import time
from datetime import timedelta, timezone

import pandas as pd
import yfinance as yf


YAHOO_DELAY_SECONDS = float(os.getenv("YAHOO_DELAY_SECONDS", "1.0"))
YAHOO_BATCH_SIZE = int(os.getenv("YAHOO_BATCH_SIZE", "80"))
YAHOO_SINGLE_DELAY_SECONDS = float(os.getenv("YAHOO_SINGLE_DELAY_SECONDS", "0.25"))


def _period_for_days(days: int) -> str:
    if days <= 5:
        return "5d"
    if days <= 30:
        return "1mo"
    if days <= 90:
        return "3mo"
    return "6mo"


def _normalize_batch_df(data: pd.DataFrame, batch: list[str]) -> pd.DataFrame:
    if data is None or data.empty:
        return pd.DataFrame()
    if isinstance(data.columns, pd.MultiIndex):
        return data
    if len(batch) == 1:
        data = data.copy()
        data.columns = pd.MultiIndex.from_product([[batch[0]], data.columns])
        return data
    return data


def _to_ny_dates(index: pd.Index) -> pd.Index:
    dt_idx = pd.to_datetime(index)
    if dt_idx.tz is None:
        return dt_idx.strftime("%Y-%m-%d")
    try:
        return dt_idx.tz_convert("America/New_York").strftime("%Y-%m-%d")
    except Exception:
        return dt_idx.tz_convert(timezone(timedelta(hours=-5))).strftime("%Y-%m-%d")


def fetch_yahoo_daily(
    tickers: list[str],
    days: int = 10,
    batch_size: int | None = None,
) -> pd.DataFrame:
    if not tickers:
        raise ValueError("La lista de tickers está vacía")

    size = max(1, int(batch_size or YAHOO_BATCH_SIZE))
    period = _period_for_days(days)

    frames: list[pd.DataFrame] = []
    total_batches = (len(tickers) + size - 1) // size

    for idx in range(total_batches):
        batch = tickers[idx * size : (idx + 1) * size]
        if total_batches > 1:
            print(f"  Yahoo lote {idx + 1}/{total_batches} ({len(batch)} tickers)...")
        try:
            chunk = yf.download(
                tickers=" ".join(batch),
                period=period,
                interval="1d",
                group_by="ticker",
                auto_adjust=False,
                threads=False,
                progress=False,
                timeout=30,
            )
            chunk = _normalize_batch_df(chunk, batch)
            if not chunk.empty:
                frames.append(chunk)
        except Exception as exc:
            print(f"  Aviso: lote Yahoo {idx + 1}/{total_batches} falló: {exc}")

        if YAHOO_DELAY_SECONDS > 0:
            time.sleep(YAHOO_DELAY_SECONDS)

    if not frames:
        raise ValueError("Yahoo Finance no devolvió datos")

    if len(frames) == 1:
        return frames[0]

    combined = pd.concat(frames, axis=1)
    combined = combined.loc[:, ~combined.columns.duplicated()]
    return combined


def fetch_yahoo_intraday_closes(
    tickers: list[str],
    target_date: str,
    batch_size: int | None = None,
) -> dict[str, dict]:
    """Obtiene barras OHLCV de la sesión regular (prepost=False) desde 1h para target_date."""
    if not tickers:
        return {}

    size = max(1, int(batch_size or YAHOO_BATCH_SIZE))
    total_batches = (len(tickers) + size - 1) // size
    result: dict[str, dict] = {}

    for idx in range(total_batches):
        batch = tickers[idx * size : (idx + 1) * size]
        print(f"  Yahoo 1h respaldo lote {idx + 1}/{total_batches} ({len(batch)} tickers)...")
        try:
            chunk = yf.download(
                tickers=" ".join(batch),
                period="5d",
                interval="1h",
                group_by="ticker",
                auto_adjust=False,
                prepost=False,
                threads=False,
                progress=False,
                timeout=30,
            )
            chunk = _normalize_batch_df(chunk, batch)
            if chunk.empty or not isinstance(chunk.columns, pd.MultiIndex):
                continue

            level0 = set(chunk.columns.get_level_values(0))
            for tk in batch:
                if tk not in level0:
                    continue
                sub = chunk[tk].dropna(how="all")
                if sub.empty or "Close" not in sub.columns:
                    continue
                dates = _to_ny_dates(sub.index)
                day_df = sub.loc[dates == target_date]
                if day_df.empty:
                    continue
                valid_close = day_df["Close"].dropna()
                if valid_close.empty:
                    continue

                open_series = day_df["Open"].dropna() if "Open" in day_df.columns else pd.Series(dtype=float)
                high_series = day_df["High"].dropna() if "High" in day_df.columns else pd.Series(dtype=float)
                low_series = day_df["Low"].dropna() if "Low" in day_df.columns else pd.Series(dtype=float)
                vol_series = day_df["Volume"].dropna() if "Volume" in day_df.columns else pd.Series(dtype=float)

                close_val = float(valid_close.iloc[-1])
                result[tk] = {
                    "date": target_date,
                    "open": float(open_series.iloc[0]) if not open_series.empty else None,
                    "high": float(high_series.max()) if not high_series.empty else None,
                    "low": float(low_series.min()) if not low_series.empty else None,
                    "close": close_val,
                    "adjClose": close_val,
                    "volume": int(vol_series.sum()) if not vol_series.empty else None,
                }
        except Exception as exc:
            print(f"  Aviso: lote Yahoo 1h {idx + 1}/{total_batches} falló: {exc}")

        if YAHOO_DELAY_SECONDS > 0:
            time.sleep(YAHOO_DELAY_SECONDS)

    return result


def extract_unclosed_daily_row(
    data: pd.DataFrame | None,
    ticker: str,
    target_date: str,
) -> dict | None:
    if data is None or data.empty or not isinstance(data.columns, pd.MultiIndex):
        return None
    if ticker not in data.columns.get_level_values(0):
        return None
    sub = data[ticker].dropna(how="all")
    if sub.empty:
        return None
    dates = pd.to_datetime(sub.index).strftime("%Y-%m-%d")
    matched = sub.loc[dates == target_date]
    if matched.empty:
        return None
    row = matched.iloc[-1]
    return {
        "date": target_date,
        "open": _to_float(row.get("Open")),
        "high": _to_float(row.get("High")),
        "low": _to_float(row.get("Low")),
        "volume": _to_int(row.get("Volume")),
    }


def fetch_yahoo_single(
    ticker: str,
    days: int = 5,
) -> list[dict]:
    if not ticker:
        return []

    period = _period_for_days(days)

    try:
        hist = yf.Ticker(ticker).history(
            period=period,
            interval="1d",
            auto_adjust=False,
            timeout=20,
        )
    except Exception as exc:
        print(f"  Aviso reintento Yahoo {ticker}: {exc}")
        return []
    finally:
        if YAHOO_SINGLE_DELAY_SECONDS > 0:
            time.sleep(YAHOO_SINGLE_DELAY_SECONDS)

    if hist is None or hist.empty:
        return []

    rows: list[dict] = []
    for trade_date, row in hist.dropna(how="all").iterrows():
        close = row.get("Close")
        if pd.isna(close):
            continue
        rows.append(
            {
                "date": trade_date.strftime("%Y-%m-%d"),
                "open": _to_float(row.get("Open")),
                "high": _to_float(row.get("High")),
                "low": _to_float(row.get("Low")),
                "close": _to_float(close),
                "adjClose": _to_float(row.get("Adj Close", close)),
                "volume": _to_int(row.get("Volume")),
            }
        )
    return rows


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
