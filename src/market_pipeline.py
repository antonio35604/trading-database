from __future__ import annotations

import argparse
import os
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from src.yahoo_client import (
    extract_ticker_rows,
    extract_unclosed_daily_row,
    fetch_yahoo_daily,
    fetch_yahoo_intraday_closes,
    fetch_yahoo_single,
)


BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "trading.db"
DATA_DIR.mkdir(exist_ok=True)

try:
    load_dotenv(BASE_DIR / ".env")
except PermissionError:
    pass
TOKEN = os.getenv("TIINGO_API_TOKEN", "").strip()
TICKERS = [x.strip().upper() for x in os.getenv("TICKERS", "").split(",") if x.strip()]
VALIDATE = os.getenv("VALIDATE_WITH_YFINANCE", "true").lower() == "true"
REFRESH_METADATA_DAYS = int(os.getenv("REFRESH_METADATA_DAYS", "7"))

TIINGO_DELAY_SECONDS = float(os.getenv("TIINGO_DELAY_SECONDS", "1.5"))
TIINGO_RETRIES = int(os.getenv("TIINGO_RETRIES", "3"))


def create_tiingo_session() -> requests.Session:
    retry_config = Retry(
        total=TIINGO_RETRIES,
        connect=TIINGO_RETRIES,
        read=TIINGO_RETRIES,
        status=TIINGO_RETRIES,
        backoff_factor=2,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
        respect_retry_after_header=True,
        raise_on_status=False,
    )

    adapter = HTTPAdapter(max_retries=retry_config)

    session = requests.Session()
    session.mount("https://", adapter)
    session.mount("http://", adapter)

    return session


TIINGO_SESSION = create_tiingo_session()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def initialize_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS instruments (
            ticker TEXT PRIMARY KEY,
            name TEXT,
            exchange TEXT,
            sector TEXT,
            industry TEXT,
            asset_type TEXT NOT NULL DEFAULT 'stock',
            currency TEXT DEFAULT 'USD',
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS market_daily (
            ticker TEXT NOT NULL,
            trade_date TEXT NOT NULL,
            open REAL,
            high REAL,
            low REAL,
            close REAL,
            adj_close REAL,
            volume INTEGER,
            daily_change REAL,
            daily_change_pct REAL,
            market_cap REAL,
            source TEXT NOT NULL,
            downloaded_at TEXT NOT NULL,
            PRIMARY KEY (ticker, trade_date),
            FOREIGN KEY (ticker) REFERENCES instruments(ticker)
        );

        CREATE TABLE IF NOT EXISTS data_quality_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_type TEXT NOT NULL,
            ticker TEXT,
            source TEXT,
            run_time TEXT NOT NULL,
            status TEXT NOT NULL,
            message TEXT
        );

        CREATE TABLE IF NOT EXISTS analyst_price_targets (
            ticker TEXT PRIMARY KEY,
            target_mean REAL,
            target_high REAL,
            target_low REAL,
            target_median REAL,
            analysts INTEGER,
            recommendation TEXT,
            recommendation_mean REAL,
            source TEXT NOT NULL DEFAULT 'yfinance',
            updated_at TEXT NOT NULL
        );
        """
    )
    conn.commit()


def upsert_instrument(conn: sqlite3.Connection, ticker: str) -> None:
    now = utc_now()
    conn.execute(
        """
        INSERT INTO instruments (ticker, created_at, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(ticker) DO UPDATE SET updated_at = excluded.updated_at
        """,
        (ticker, now, now),
    )


def fetch_yfinance_metadata(yf_ticker: str) -> dict:
    import yfinance as yf

    info = yf.Ticker(yf_ticker).info or {}
    return {
        "name": info.get("longName") or info.get("shortName"),
        "exchange": info.get("exchange"),
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "currency": info.get("currency") or "USD",
        "market_cap": info.get("marketCap"),
    }


def save_metadata(conn: sqlite3.Connection, ticker: str, metadata: dict) -> None:
    now = utc_now()
    conn.execute(
        """
        UPDATE instruments
        SET name = COALESCE(?, name),
            exchange = COALESCE(?, exchange),
            sector = COALESCE(?, sector),
            industry = COALESCE(?, industry),
            currency = COALESCE(?, currency, 'USD'),
            updated_at = ?
        WHERE ticker = ?
        """,
        (
            metadata.get("name"),
            metadata.get("exchange"),
            metadata.get("sector"),
            metadata.get("industry"),
            metadata.get("currency"),
            now,
            ticker,
        ),
    )


def should_refresh_metadata(conn: sqlite3.Connection, ticker: str) -> bool:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(instruments)").fetchall()}
    has_sp500 = "is_sp500" in cols
    select_sql = (
        "SELECT name, sector, industry, updated_at, is_sp500 FROM instruments WHERE ticker = ?"
        if has_sp500
        else "SELECT name, sector, industry, updated_at, 0 FROM instruments WHERE ticker = ?"
    )
    row = conn.execute(select_sql, (ticker,)).fetchone()
    if not row:
        return True
    name, sector, industry, updated_at, is_sp500 = row
    if not name or not sector or not industry:
        return True
    if is_sp500:
        return False
    if not updated_at:
        return True
    try:
        dt = datetime.fromisoformat(str(updated_at).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - dt) >= timedelta(days=REFRESH_METADATA_DAYS)
    except ValueError:
        return True


def fetch_fast_market_cap(yf_ticker: str) -> float | None:
    import yfinance as yf

    try:
        fast_info = yf.Ticker(yf_ticker).fast_info
        cap = None
        if fast_info is not None:
            cap = fast_info.get("market_cap") if hasattr(fast_info, "get") else getattr(fast_info, "market_cap", None)
        if cap is not None and float(cap) > 0:
            return float(cap)
    except Exception:
        pass
    return None


def update_market_cap(
    conn: sqlite3.Connection, ticker: str, trade_date: str, market_cap
) -> None:
    if market_cap is None:
        return
    conn.execute(
        """
        UPDATE market_daily
        SET market_cap = ?
        WHERE ticker = ? AND trade_date = ?
        """,
        (market_cap, ticker, trade_date),
    )


def _yahoo_has_unclosed_latest_date(
    yahoo_data: pd.DataFrame | None,
    yf_symbol: str,
    yf_rows: list[dict],
) -> bool:
    if yahoo_data is None or yahoo_data.empty:
        return True
    try:
        if yf_symbol not in yahoo_data.columns.get_level_values(0):
            return True
        ticker_df = yahoo_data[yf_symbol].dropna(how="all")
        if ticker_df.empty:
            return True
        latest_yf_date = ticker_df.index[-1].strftime("%Y-%m-%d")
        if not yf_rows:
            return True
        last_valid_date = str(yf_rows[-1]["date"])[:10]
        return latest_yf_date > last_valid_date
    except Exception:
        return not yf_rows


class TiingoRateLimitError(RuntimeError):
    pass


def _get_open_position_tickers(conn: sqlite3.Connection) -> set[str]:
    try:
        rows = conn.execute(
            """
            SELECT ticker,
                   SUM(CASE
                       WHEN movement_type IN ('BUY', 'SPLIT_IN', 'CORP_ACTION_IN') THEN COALESCE(quantity_nanos, 0)
                       WHEN movement_type IN ('SELL', 'SPLIT_OUT', 'CORP_ACTION_OUT') THEN -COALESCE(quantity_nanos, 0)
                       ELSE 0
                   END) AS net_nanos
            FROM movements
            WHERE status = 'active' AND ticker IS NOT NULL
            GROUP BY ticker
            HAVING net_nanos > 0
            """
        ).fetchall()
        return {str(r[0]).upper().strip() for r in rows}
    except Exception:
        return set()


def tiingo_prices(ticker: str) -> list[dict]:
    if not TOKEN:
        raise RuntimeError("Falta TIINGO_API_TOKEN en .env")

    tiingo_symbol = ticker.replace(".", "-")
    url = f"https://api.tiingo.com/tiingo/daily/{tiingo_symbol}/prices"
    start_date = (datetime.now(timezone.utc) - timedelta(days=10)).strftime("%Y-%m-%d")

    try:
        response = TIINGO_SESSION.get(
            url,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Token {TOKEN}",
            },
            params={
                "resampleFreq": "daily",
                "startDate": start_date,
            },
            timeout=30,
        )
        response.raise_for_status()
    except requests.HTTPError as exc:
        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After")
            message = (
                f"Tiingo mantiene el límite para {ticker}. "
                f"Retry-After={retry_after or 'no indicado'}"
            )
            raise TiingoRateLimitError(message) from exc
        raise

    rows = response.json()
    if not rows:
        raise ValueError("Tiingo no devolvió datos")

    time.sleep(TIINGO_DELAY_SECONDS)
    return rows[-2:]


def previous_close(conn: sqlite3.Connection, ticker: str, trade_date: str):
    row = conn.execute(
        """
        SELECT close FROM market_daily
        WHERE ticker = ? AND trade_date < ?
        ORDER BY trade_date DESC LIMIT 1
        """,
        (ticker, trade_date),
    ).fetchone()
    return row[0] if row else None


def save_price(
    conn: sqlite3.Connection, ticker: str, row: dict, source: str = "tiingo"
) -> None:
    trade_date = str(row["date"])[:10]
    close = row.get("close")
    previous = previous_close(conn, ticker, trade_date)

    if close is not None and previous is not None:
        change = float(close) - float(previous)
        change_pct = (change / float(previous) * 100.0) if float(previous) != 0 else None
    else:
        change = None
        change_pct = None

    conn.execute(
        """
        INSERT INTO market_daily (
            ticker, trade_date, open, high, low, close, adj_close, volume,
            daily_change, daily_change_pct, market_cap, source, downloaded_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(ticker, trade_date) DO UPDATE SET
            open = excluded.open,
            high = excluded.high,
            low = excluded.low,
            close = excluded.close,
            adj_close = excluded.adj_close,
            volume = excluded.volume,
            daily_change = excluded.daily_change,
            daily_change_pct = excluded.daily_change_pct,
            market_cap = COALESCE(excluded.market_cap, market_daily.market_cap),
            source = excluded.source,
            downloaded_at = excluded.downloaded_at
        """,
        (
            ticker,
            trade_date,
            row.get("open"),
            row.get("high"),
            row.get("low"),
            close,
            row.get("adjClose"),
            row.get("volume"),
            change,
            change_pct,
            None,
            source,
            utc_now(),
        ),
    )


def validate_with_yfinance(
    yf_ticker: str,
    price_row: dict,
    source: str = "tiingo",
) -> str:
    if source != "tiingo":
        return "fuente principal yfinance; validación cruzada no aplicable"

    if not VALIDATE:
        return "validación desactivada"

    try:
        import yfinance as yf

        data = yf.download(
            yf_ticker,
            period="5d",
            interval="1d",
            auto_adjust=False,
            progress=False,
        )

        if data.empty:
            return "sin datos yfinance"

        closes = data["Close"].dropna()
        if closes.empty:
            return "sin datos yfinance"

        target_date = str(price_row.get("date", ""))[:10]
        if target_date:
            close_dates = pd.to_datetime(closes.index).strftime("%Y-%m-%d")
            matched = closes.loc[close_dates == target_date]
            if matched.empty:
                return f"sin cierre yfinance para {target_date}"
            ref_close = float(matched.iloc[-1].squeeze())
        else:
            ref_close = float(closes.iloc[-1].squeeze())

        source_close = float(price_row["close"])
        if source_close == 0:
            return "error validación: cierre fuente igual a 0"
        difference_pct = abs(ref_close - source_close) / source_close * 100

        if target_date:
            return f"ok ({target_date}); diferencia cierre={difference_pct:.4f}%"
        return f"ok; diferencia cierre={difference_pct:.4f}%"

    except Exception as exc:
        return f"error validación: {exc}"


def _attach_52w_and_performance(
    conn: sqlite3.Connection, current_df: pd.DataFrame
) -> pd.DataFrame:
    if current_df.empty:
        return current_df

    min_needed_date = (
        datetime.strptime(str(current_df["trade_date"].max())[:10], "%Y-%m-%d")
        - timedelta(days=1850)
    ).strftime("%Y-%m-%d")

    hist_df = pd.read_sql_query(
        """
        SELECT
            ticker,
            trade_date,
            COALESCE(high, close) AS high_val,
            COALESCE(low, close) AS low_val,
            close AS close_val,
            COALESCE(adj_close, close) AS adj_val
        FROM market_daily
        WHERE trade_date >= ?
          AND close IS NOT NULL
        ORDER BY ticker, trade_date
        """,
        conn,
        params=(min_needed_date,),
    )

    if hist_df.empty:
        return current_df

    hist_df["dt"] = pd.to_datetime(hist_df["trade_date"])

    lookbacks = {
        "perf_1w": timedelta(days=7),
        "perf_1m": timedelta(days=31),
        "perf_3m": timedelta(days=92),
        "perf_1y": timedelta(days=365),
        "perf_5y": timedelta(days=1826),
    }

    by_ticker = {tk: grp.reset_index(drop=True) for tk, grp in hist_df.groupby("ticker", sort=False)}

    new_cols: dict[str, list] = {
        "high_52w": [],
        "low_52w": [],
        "pct_from_52w_high": [],
        "pct_from_52w_low": [],
        "perf_1w": [],
        "perf_1m": [],
        "perf_3m": [],
        "perf_1y": [],
        "perf_5y": [],
    }

    for _, row in current_df.iterrows():
        tk = str(row["ticker"])
        ref_dt = pd.to_datetime(str(row["trade_date"])[:10])
        close_now = row.get("close")
        grp = by_ticker.get(tk)

        if grp is None or grp.empty:
            for k in new_cols:
                new_cols[k].append(None)
            continue

        sub = grp[grp["dt"] <= ref_dt]
        if sub.empty:
            for k in new_cols:
                new_cols[k].append(None)
            continue

        w52 = sub[sub["dt"] >= (ref_dt - timedelta(days=365))]
        h52 = float(w52["high_val"].max()) if not w52.empty and w52["high_val"].notna().any() else None
        l52 = float(w52["low_val"].min()) if not w52.empty and w52["low_val"].notna().any() else None

        new_cols["high_52w"].append(round(h52, 4) if h52 is not None else None)
        new_cols["low_52w"].append(round(l52, 4) if l52 is not None else None)

        if close_now is not None and pd.notna(close_now):
            c_now = float(close_now)
            new_cols["pct_from_52w_high"].append(
                round(((c_now - h52) / h52) * 100.0, 2) if (h52 and h52 > 0) else None
            )
            new_cols["pct_from_52w_low"].append(
                round(((c_now - l52) / l52) * 100.0, 2) if (l52 and l52 > 0) else None
            )
        else:
            new_cols["pct_from_52w_high"].append(None)
            new_cols["pct_from_52w_low"].append(None)

        adj_now_series = sub["adj_val"].dropna()
        adj_now = float(adj_now_series.iloc[-1]) if not adj_now_series.empty else None

        for col_name, delta in lookbacks.items():
            target_dt = ref_dt - delta
            past_sub = sub[sub["dt"] <= target_dt]
            past_adj_series = past_sub["adj_val"].dropna() if not past_sub.empty else pd.Series(dtype=float)
            if adj_now is not None and not past_adj_series.empty:
                adj_past = float(past_adj_series.iloc[-1])
                if adj_past > 0:
                    new_cols[col_name].append(round(((adj_now / adj_past) - 1.0) * 100.0, 2))
                else:
                    new_cols[col_name].append(None)
            else:
                new_cols[col_name].append(None)

    for col_name, values in new_cols.items():
        current_df[col_name] = values

    return current_df


def export_current(conn: sqlite3.Connection, export_history: bool = False) -> None:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(instruments)").fetchall()}
    has_sp500 = "is_sp500" in cols
    has_universe = "universe" in cols
    has_yf = "ticker_yf" in cols

    sp500_expr = (
        "CASE WHEN COALESCE(i.is_sp500, 0) = 1 THEN 'Sí' ELSE 'No' END AS sp500,"
        if has_sp500
        else "'No' AS sp500,"
    )
    universe_expr = (
        "COALESCE(i.universe, CASE WHEN COALESCE(i.is_sp500, 0) = 1 THEN 'SP500' ELSE 'CUSTOM' END) AS universe,"
        if has_universe
        else "'CUSTOM' AS universe,"
    )
    yf_expr = (
        "COALESCE(NULLIF(TRIM(i.ticker_yf), ''), REPLACE(i.ticker, '.', '-')) AS yf_symbol,"
        if has_yf
        else "REPLACE(i.ticker, '.', '-') AS yf_symbol,"
    )

    current_query = f"""
        SELECT
            m.ticker,
            {sp500_expr}
            {universe_expr}
            {yf_expr}
            i.name,
            i.exchange,
            i.sector,
            i.industry,
            i.currency,
            m.trade_date,
            m.open,
            m.high,
            m.low,
            m.close,
            m.adj_close,
            m.volume,
            m.daily_change,
            m.daily_change_pct,
            COALESCE(
                NULLIF(m.market_cap, 0),
                (
                    SELECT prev.market_cap
                    FROM market_daily AS prev
                    WHERE prev.ticker = m.ticker
                      AND prev.market_cap IS NOT NULL
                      AND prev.market_cap > 0
                    ORDER BY prev.trade_date DESC
                    LIMIT 1
                )
            ) AS market_cap,
            m.source,
            m.downloaded_at
        FROM market_daily AS m
        JOIN instruments AS i
          ON i.ticker = m.ticker
        JOIN (
            SELECT ticker, MAX(trade_date) AS trade_date
            FROM market_daily
            GROUP BY ticker
        ) AS latest
          ON latest.ticker = m.ticker
         AND latest.trade_date = m.trade_date
        WHERE COALESCE(i.is_active, 1) = 1
        ORDER BY m.ticker;
    """

    current_df = pd.read_sql_query(current_query, conn)

    if not current_df.empty:
        missing_mask = current_df["market_cap"].isna() | (current_df["market_cap"] <= 0)
        for idx in current_df.index[missing_mask]:
            tk = str(current_df.at[idx, "ticker"])
            yf_tk = str(current_df.at[idx, "yf_symbol"] or tk.replace(".", "-"))
            t_date = str(current_df.at[idx, "trade_date"])
            cap = fetch_fast_market_cap(yf_tk)
            if cap is not None and cap > 0:
                current_df.at[idx, "market_cap"] = cap
                update_market_cap(conn, tk, t_date, cap)
        conn.commit()

    if "yf_symbol" in current_df.columns:
        current_df = current_df.drop(columns=["yf_symbol"])

    current_df = _attach_52w_and_performance(conn, current_df)
    current_df.to_csv(DATA_DIR / "market_current.csv", index=False)

    if export_history:
        history_query = """
            SELECT
                m.ticker,
                i.name,
                i.exchange,
                i.sector,
                i.industry,
                i.currency,
                m.trade_date,
                m.open,
                m.high,
                m.low,
                m.close,
                m.adj_close,
                m.volume,
                m.daily_change,
                m.daily_change_pct,
                m.market_cap,
                m.source,
                m.downloaded_at
            FROM market_daily AS m
            JOIN instruments AS i
              ON i.ticker = m.ticker
            ORDER BY m.ticker, m.trade_date;
        """

        history_df = pd.read_sql_query(history_query, conn)
        history_df.to_csv(DATA_DIR / "market_history.csv", index=False)


def get_active_ticker_pairs(conn: sqlite3.Connection) -> list[tuple[str, str]]:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(instruments)").fetchall()}
    if "ticker_yf" in cols:
        rows = conn.execute(
            """
            SELECT ticker, COALESCE(NULLIF(TRIM(ticker_yf), ''), ticker) AS yf_symbol
            FROM instruments
            WHERE is_active = 1
            ORDER BY ticker
            """
        ).fetchall()
        return [(str(r[0]), str(r[1])) for r in rows]

    rows = conn.execute(
        """
        SELECT ticker
        FROM instruments
        WHERE is_active = 1
        ORDER BY ticker
        """
    ).fetchall()
    return [(str(r[0]), str(r[0])) for r in rows]


def get_active_tickers(conn: sqlite3.Connection) -> list[str]:
    return [tk for tk, _ in get_active_ticker_pairs(conn)]


def _latest_expected_trade_date() -> str:
    try:
        from zoneinfo import ZoneInfo

        now_et = datetime.now(ZoneInfo("America/New_York"))
    except Exception:
        now_et = datetime.now(timezone(timedelta(hours=-5)))

    d = now_et.date()
    # Antes de las 4:15 PM ET en día hábil, el cierre esperado es el día hábil anterior.
    if d.weekday() < 5 and (now_et.hour, now_et.minute) < (16, 15):
        d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d.strftime("%Y-%m-%d")


def _get_custom_tickers(conn: sqlite3.Connection) -> set[str]:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(instruments)").fetchall()}
    if "is_sp500" not in cols:
        return set()
    try:
        rows = conn.execute(
            "SELECT ticker FROM instruments WHERE is_active = 1 AND COALESCE(is_sp500, 0) = 0"
        ).fetchall()
        return {str(r[0]).upper().strip() for r in rows}
    except Exception:
        return set()


def _get_latest_dates_map(conn: sqlite3.Connection) -> dict[str, str]:
    rows = conn.execute(
        "SELECT ticker, MAX(trade_date) FROM market_daily GROUP BY ticker"
    ).fetchall()
    return {str(r[0]).upper().strip(): str(r[1])[:10] for r in rows if r[1]}


def _prioritize_pairs(
    pairs: list[tuple[str, str]],
    open_tickers: set[str],
    custom_tickers: set[str],
) -> list[tuple[str, str]]:
    def _key(item: tuple[str, str]) -> tuple[int, str]:
        tk = item[0].upper()
        if tk in open_tickers:
            return (0, tk)
        if tk in custom_tickers:
            return (1, tk)
        return (2, tk)

    return sorted(pairs, key=_key)


def run(only_missing: bool = False, target_date: str | None = None) -> None:
    conn = connect()

    try:
        initialize_db(conn)

        pairs = get_active_ticker_pairs(conn)
        if not pairs:
            print("No hay tickers activos en SQLite.")
            return

        expected_date = (target_date or _latest_expected_trade_date()).strip()[:10]
        open_tickers = _get_open_position_tickers(conn)
        custom_tickers = _get_custom_tickers(conn)

        if only_missing:
            latest_map = _get_latest_dates_map(conn)
            pairs = [
                (tk, yf_tk)
                for tk, yf_tk in pairs
                if latest_map.get(tk.upper(), "") < expected_date
            ]
            if not pairs:
                print(f"No hay tickers pendientes para {expected_date}; todos están al día.")
                return
            print(
                f"Modo --only-missing: {len(pairs)} ticker(s) pendientes para {expected_date}."
            )

        # Priorizar posiciones abiertas -> watchlist custom -> S&P 500
        pairs = _prioritize_pairs(pairs, open_tickers, custom_tickers)
        tickers = [tk for tk, _ in pairs]
        yf_map = {tk: yf_tk for tk, yf_tk in pairs}

        print(
            f"Procesando {len(tickers)} tickers activos "
            f"(fecha esperada: {expected_date} | posiciones abiertas: {len(open_tickers)})..."
        )

        yahoo_symbols = sorted({yf_tk for _, yf_tk in pairs})
        try:
            print("Descargando datos por lotes desde Yahoo Finance...")
            yahoo_data = fetch_yahoo_daily(yahoo_symbols)
        except Exception as exc:
            print(f"Yahoo Finance falló: {exc}")
            yahoo_data = None

        # Respaldo en lote desde barras 1h regulares (prepost=False) cuando 1d aún trae Close=NaN
        missing_1d_symbols: list[str] = []
        for tk, yf_sym in pairs:
            pre_rows = extract_ticker_rows(yahoo_data, yf_sym) if yahoo_data is not None else []
            pre_date = str(pre_rows[-1]["date"])[:10] if pre_rows else ""
            if not pre_rows or pre_date < expected_date or _yahoo_has_unclosed_latest_date(yahoo_data, yf_sym, pre_rows):
                missing_1d_symbols.append(yf_sym)

        intraday_closes: dict[str, dict] = {}
        if missing_1d_symbols:
            print(
                f"Yahoo 1d aún sin cierre para {len(missing_1d_symbols)} ticker(s) en {expected_date}; "
                "obteniendo cierre regular en lote desde velas 1h..."
            )
            intraday_closes = fetch_yahoo_intraday_closes(
                sorted(set(missing_1d_symbols)),
                target_date=expected_date,
            )
            print(
                f"  Respaldo Yahoo 1h obtuvo cierre regular para {len(intraday_closes)} ticker(s)."
            )

        tiingo_blocked = False
        fallback_scope = os.getenv("TIINGO_FALLBACK_SCOPE", "all").strip().lower()

        single_retries = 0
        single_hits = 0
        single_consecutive_misses = 0
        single_retry_disabled = False
        tiingo_hits = 0
        y1d_hits = 0
        y1h_hits = 0

        for ticker in tickers:
            yf_symbol = yf_map.get(ticker, ticker)
            try:
                upsert_instrument(conn, ticker)

                metadata = {}
                if should_refresh_metadata(conn, ticker):
                    metadata = fetch_yfinance_metadata(yf_symbol)
                    save_metadata(conn, ticker, metadata)

                yf_rows = []
                if yahoo_data is not None:
                    yf_rows = extract_ticker_rows(yahoo_data, yf_symbol)

                last_yf_date = str(yf_rows[-1]["date"])[:10] if yf_rows else ""
                yahoo_usable = (
                    bool(yf_rows)
                    and last_yf_date >= expected_date
                    and not _yahoo_has_unclosed_latest_date(yahoo_data, yf_symbol, yf_rows)
                )

                # Reintento individual en Yahoo 1d solo si tampoco hay respaldo 1h
                if not yahoo_usable and yf_symbol not in intraday_closes and not single_retry_disabled:
                    single_retries += 1
                    retry_rows = fetch_yahoo_single(yf_symbol)
                    retry_date = str(retry_rows[-1]["date"])[:10] if retry_rows else ""
                    if retry_rows and retry_date >= expected_date:
                        yf_rows = retry_rows
                        yahoo_usable = True
                        single_hits += 1
                        single_consecutive_misses = 0
                    else:
                        single_consecutive_misses += 1
                        if retry_rows and not yf_rows:
                            yf_rows = retry_rows
                        if single_hits == 0 and single_consecutive_misses >= 5:
                            single_retry_disabled = True
                            print(
                                "  Aviso: Yahoo 1d no devolvió cierre esperado en 5 reintentos "
                                "individuales seguidos; se omiten reintentos restantes."
                            )

                allow_tiingo = (
                    fallback_scope != "positions"
                    or ticker.upper() in open_tickers
                )

                used_1h = False
                if yahoo_usable:
                    rows = yf_rows
                    source = "yfinance"
                    y1d_hits += 1
                elif not tiingo_blocked and allow_tiingo:
                    print(f"{ticker}: usando respaldo Tiingo...")
                    try:
                        rows = tiingo_prices(ticker)
                        source = "tiingo"
                        tiingo_hits += 1
                    except TiingoRateLimitError:
                        tiingo_blocked = True
                        if yf_symbol in intraday_closes:
                            used_1h = True
                        elif yf_rows:
                            rows = yf_rows
                            source = "yfinance"
                        else:
                            raise
                elif yf_symbol in intraday_closes:
                    used_1h = True
                else:
                    rows = yf_rows
                    source = "yfinance"

                if used_1h:
                    h_row = intraday_closes[yf_symbol]
                    d_row = extract_unclosed_daily_row(yahoo_data, yf_symbol, expected_date) or {}
                    merged_row = {
                        "date": expected_date,
                        "open": d_row.get("open") if d_row.get("open") is not None else h_row.get("open"),
                        "high": d_row.get("high") if d_row.get("high") is not None else h_row.get("high"),
                        "low": d_row.get("low") if d_row.get("low") is not None else h_row.get("low"),
                        "close": h_row["close"],
                        "adjClose": h_row["close"],
                        "volume": d_row.get("volume") if d_row.get("volume") is not None else h_row.get("volume"),
                    }
                    rows = [merged_row]
                    source = "yfinance_1h"
                    y1h_hits += 1

                if not rows:
                    raise ValueError("No se obtuvieron precios")

                for row in rows:
                    save_price(conn, ticker, row, source=source)

                latest_row = rows[-1]

                if metadata.get("market_cap") is not None:
                    update_market_cap(
                        conn,
                        ticker,
                        str(latest_row["date"])[:10],
                        metadata.get("market_cap"),
                    )

                validation_status = (
                    f"respaldo cierre 1h ({expected_date})"
                    if source == "yfinance_1h"
                    else validate_with_yfinance(
                        yf_symbol,
                        latest_row,
                        source=source,
                    )
                )

                conn.execute(
                    """
                    INSERT INTO data_quality_log (
                        run_type, ticker, source, run_time,
                        status, message
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "daily_update",
                        ticker,
                        source,
                        utc_now(),
                        validation_status,
                        "Actualización completada",
                    ),
                )
                conn.commit()

                print(f"{ticker}: OK ({validation_status})")

            except Exception as exc:
                conn.rollback()

                conn.execute(
                    """
                    INSERT INTO data_quality_log (
                        run_type, ticker, source, run_time,
                        status, message
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "daily_update",
                        ticker,
                        "yfinance+tiingo",
                        utc_now(),
                        "error",
                        str(exc),
                    ),
                )
                conn.commit()

                print(f"{ticker}: ERROR — {exc}")

        print(
            f"Resumen fuentes: 1d Yahoo={y1d_hits} | Tiingo={tiingo_hits} | "
            f"1h Yahoo={y1h_hits} | reintentos 1d={single_retries} (recuperados={single_hits})"
        )
        export_current(conn)
        print("Exportación CSV completada.")

    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pipeline diario de precios y metadatos")
    parser.add_argument(
        "--only-missing",
        action="store_true",
        help="Solo consulta tickers cuyo último trade_date sea menor a la fecha esperada.",
    )
    parser.add_argument(
        "--target-date",
        type=str,
        default=None,
        help="Fecha objetivo YYYY-MM-DD (por defecto, último cierre esperado en horario ET).",
    )
    args = parser.parse_args()
    run(only_missing=args.only_missing, target_date=args.target_date)
