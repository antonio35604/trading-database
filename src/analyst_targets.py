from __future__ import annotations

import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

import yfinance as yf
from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parents[1]
DB_PATH = BASE_DIR / "data" / "trading.db"

load_dotenv(BASE_DIR / ".env")

YAHOO_DELAY_SECONDS = float(
    os.getenv("YAHOO_DELAY_SECONDS", "1.0")
)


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


def fetch_price_target(ticker: str) -> dict:
    info = yf.Ticker(ticker).info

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
    if close_price is None or target_mean is None:
        return None

    if close_price == 0:
        return None

    return (target_mean - close_price) / close_price * 100


def run() -> None:
    conn = connect()

    try:
        initialize_target_table(conn)

        tickers = get_active_tickers(conn)

        if not tickers:
            print("No hay tickers activos en SQLite.")
            return

        print(f"Actualizando objetivos de analistas para {len(tickers)} tickers...")

        for ticker in tickers:
            try:
                target = fetch_price_target(ticker)

                if target["target_mean"] is None:
                    print(f"{ticker}: sin precio objetivo disponible")
                    continue

                save_price_target(conn, target)
                conn.commit()

                print(
                    f"{ticker}: OK — objetivo medio="
                    f"{target['target_mean']}, analistas={target['analysts']}"
                )

            except Exception as exc:
                conn.rollback()
                print(f"{ticker}: ERROR — {exc}")

            finally:
                time.sleep(YAHOO_DELAY_SECONDS)

        print("Actualización de objetivos de analistas completada.")

    finally:
        conn.close()


if __name__ == "__main__":
    run()