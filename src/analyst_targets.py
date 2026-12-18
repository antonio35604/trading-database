from __future__ import annotations

import argparse
import os
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yfinance as yf
from dotenv import load_dotenv

from src.market_pipeline import DB_PATH


BASE_DIR = Path(__file__).resolve().parents[1]

try:
    load_dotenv(BASE_DIR / ".env")
except PermissionError:
    pass

YAHOO_DELAY_SECONDS = float(os.getenv("YAHOO_DELAY_SECONDS", "1.0"))
TARGET_REFRESH_DAYS = int(os.getenv("TARGET_REFRESH_DAYS", "15"))


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def initialize_target_table(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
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


def get_active_tickers(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        """
        SELECT ticker
        FROM instruments
        WHERE is_active = 1
        ORDER BY ticker
        """
    ).fetchall()

    return [row[0] for row in rows]


def needs_target_refresh(
    conn: sqlite3.Connection,
    ticker: str,
    max_age_days: int = TARGET_REFRESH_DAYS,
    force: bool = False,
) -> bool:
    if force:
        return True

    row = conn.execute(
        """
        SELECT target_mean, updated_at
        FROM analyst_price_targets
        WHERE ticker = ?
        """,
        (ticker,),
    ).fetchone()

    if row is None or row[0] is None or not row[1]:
        return True

    try:
        updated_dt = datetime.fromisoformat(str(row[1]).replace("Z", "+00:00"))
        if updated_dt.tzinfo is None:
            updated_dt = updated_dt.replace(tzinfo=timezone.utc)
        age = datetime.now(timezone.utc) - updated_dt
        return age >= timedelta(days=max_age_days)
    except ValueError:
        return True


def fetch_price_target(ticker: str, yf_symbol: str | None = None) -> dict:
    sym = (yf_symbol or ticker).replace('.', '-').strip()
    info = yf.Ticker(sym).info or {}

    return {
        "ticker": ticker,
        "target_mean": info.get("targetMeanPrice"),
        "target_high": info.get("targetHighPrice"),
        "target_low": info.get("targetLowPrice"),
        "target_median": info.get("targetMedianPrice"),
        "analysts": info.get("numberOfAnalystOpinions"),
        "recommendation": info.get("recommendationKey"),
        "recommendation_mean": info.get("recommendationMean"),
    }


def save_price_target(
    conn: sqlite3.Connection,
    target: dict,
) -> None:
    conn.execute(
        """
        INSERT INTO analyst_price_targets (
            ticker,
            target_mean,
            target_high,
            target_low,
            target_median,
            analysts,
            recommendation,
            recommendation_mean,
            source,
            updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(ticker) DO UPDATE SET
            target_mean=excluded.target_mean,
            target_high=excluded.target_high,
            target_low=excluded.target_low,
            target_median=excluded.target_median,
            analysts=excluded.analysts,
            recommendation=excluded.recommendation,
            recommendation_mean=excluded.recommendation_mean,
            source=excluded.source,
            updated_at=excluded.updated_at
        """,
        (
            target["ticker"],
            target["target_mean"],
            target["target_high"],
            target["target_low"],
            target["target_median"],
            target["analysts"],
            target["recommendation"],
            target["recommendation_mean"],
            "yfinance",
            utc_now(),
        ),
    )


def calculate_upside(
    close_price: float | None,
    target_mean: float | None,
) -> float | None:
    if close_price is None or target_mean is None or close_price == 0:
        return None

    return (target_mean - close_price) / close_price * 100


def run(
    force: bool = False,
    max_age_days: int = TARGET_REFRESH_DAYS,
) -> None:
    conn = connect()

    try:
        initialize_target_table(conn)

        tickers = get_active_tickers(conn)
        cols = {r[1] for r in conn.execute("PRAGMA table_info(instruments)").fetchall()}
        yf_map = {t: t.replace(".", "-") for t in tickers}
        if "ticker_yf" in cols and tickers:
            ph = ",".join("?" for _ in tickers)
            for t, yf_t in conn.execute(
                f"SELECT ticker, COALESCE(NULLIF(TRIM(ticker_yf), ''), ticker) FROM instruments WHERE ticker IN ({ph})",
                tickers,
            ).fetchall():
                if yf_t:
                    yf_map[str(t)] = str(yf_t).strip()


        if not tickers:
            print("No hay tickers activos en SQLite.")
            return

        print(
            f"Evaluando objetivos de analistas para {len(tickers)} tickers "
            f"(cadencia: cada {max_age_days} días, force={force})..."
        )

        updated_count = 0
        skipped_count = 0

        for ticker in tickers:
            if not needs_target_refresh(conn, ticker, max_age_days=max_age_days, force=force):
                skipped_count += 1
                continue

            try:
                target = fetch_price_target(ticker, yf_map.get(ticker))

                if target["target_mean"] is None:
                    print(f"{ticker}: sin precio objetivo disponible")
                    continue

                save_price_target(conn, target)
                conn.commit()
                updated_count += 1

                print(
                    f"{ticker}: OK — objetivo medio="
                    f"{target['target_mean']}, analistas={target['analysts']}"
                )

            except Exception as exc:
                conn.rollback()
                print(f"{ticker}: ERROR — {exc}")

            finally:
                time.sleep(YAHOO_DELAY_SECONDS)

        print(
            f"Objetivos de analistas listos: {updated_count} actualizados, "
            f"{skipped_count} al día."
        )

    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Actualiza objetivos de analistas")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Actualiza todos los tickers activos sin esperar la ventana de días.",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=TARGET_REFRESH_DAYS,
        help="Días mínimos entre actualizaciones de precios objetivo (ej. 15 o 20).",
    )
    args = parser.parse_args()
    run(force=args.force, max_age_days=args.days)
