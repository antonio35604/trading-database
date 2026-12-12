from __future__ import annotations

import csv
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.market_pipeline import connect, initialize_db


def resolve_sp500_csv() -> Path:
    candidates = [
        ROOT_DIR / "sp500_completo.csv",
        ROOT_DIR / "data" / "sp500_completo.csv",
    ]
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError(
        f"No se encontró sp500_completo.csv en {[str(p) for p in candidates]}"
    )


EXTRA_COLUMNS: dict[str, str] = {
    "ticker_yf": "TEXT",
    "is_sp500": "INTEGER NOT NULL DEFAULT 0",
    "universe": "TEXT NOT NULL DEFAULT 'CUSTOM'",
    "hq_location": "TEXT",
    "date_added": "TEXT",
    "cik": "TEXT",
    "founded": "TEXT",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ensure_instruments_schema(conn: sqlite3.Connection) -> None:
    initialize_db(conn)
    existing_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(instruments)").fetchall()
    }
    for col_name, col_def in EXTRA_COLUMNS.items():
        if col_name not in existing_cols:
            conn.execute(f"ALTER TABLE instruments ADD COLUMN {col_name} {col_def}")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_instruments_is_sp500 ON instruments(is_sp500)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_instruments_active ON instruments(is_active)"
    )
    conn.commit()


def import_sp500_csv(csv_path: Path | None = None) -> tuple[int, int]:
    target_csv = csv_path or resolve_sp500_csv()
    conn = connect()
    conn.row_factory = sqlite3.Row
    now = utc_now()
    inserted = 0
    updated = 0

    try:
        ensure_instruments_schema(conn)

        with target_csv.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                symbol = (row.get("Symbol") or "").strip().upper()
                if not symbol:
                    continue

                security = (row.get("Security") or "").strip() or symbol
                sector = (row.get("GICS Sector") or "").strip() or None
                industry = (row.get("GICS Sub-Industry") or "").strip() or None
                hq = (row.get("Headquarters Location") or "").strip() or None
                date_added = (row.get("Date added") or "").strip() or None
                cik = (row.get("CIK") or "").strip() or None
                founded = (row.get("Founded") or "").strip() or None
                ticker_yf = (row.get("Ticker_YF") or "").strip().upper() or symbol.replace(".", "-")

                existing = conn.execute(
                    "SELECT ticker, universe FROM instruments WHERE ticker = ?",
                    (symbol,),
                ).fetchone()

                if existing is None:
                    conn.execute(
                        """
                        INSERT INTO instruments (
                            ticker, name, exchange, sector, industry, asset_type,
                            currency, is_active, created_at, updated_at,
                            ticker_yf, is_sp500, universe, hq_location,
                            date_added, cik, founded
                        )
                        VALUES (?, ?, NULL, ?, ?, 'stock', 'USD', 1, ?, ?, ?, 1, 'SP500', ?, ?, ?, ?)
                        """,
                        (
                            symbol,
                            security,
                            sector,
                            industry,
                            now,
                            now,
                            ticker_yf,
                            hq,
                            date_added,
                            cik,
                            founded,
                        ),
                    )
                    inserted += 1
                else:
                    current_universe = (existing["universe"] or "CUSTOM").strip().upper()
                    new_universe = (
                        "SP500"
                        if current_universe in ("", "CUSTOM", "SP500")
                        else current_universe
                    )
                    conn.execute(
                        """
                        UPDATE instruments
                        SET name = COALESCE(NULLIF(?, ''), name),
                            sector = COALESCE(?, sector),
                            industry = COALESCE(?, industry),
                            ticker_yf = COALESCE(?, ticker_yf),
                            is_sp500 = 1,
                            universe = ?,
                            hq_location = COALESCE(?, hq_location),
                            date_added = COALESCE(?, date_added),
                            cik = COALESCE(?, cik),
                            founded = COALESCE(?, founded),
                            updated_at = ?
                        WHERE ticker = ?
                        """,
                        (
                            security,
                            sector,
                            industry,
                            ticker_yf,
                            new_universe,
                            hq,
                            date_added,
                            cik,
                            founded,
                            now,
                            symbol,
                        ),
                    )
                    updated += 1

        conn.commit()
        return inserted, updated
    finally:
        conn.close()


def main() -> None:
    inserted, updated = import_sp500_csv()
    conn = connect()
    total = conn.execute("SELECT COUNT(*) FROM instruments").fetchone()[0]
    sp500_cnt = conn.execute("SELECT COUNT(*) FROM instruments WHERE is_sp500 = 1").fetchone()[0]
    custom_cnt = conn.execute(
        "SELECT COUNT(*) FROM instruments WHERE COALESCE(is_sp500, 0) = 0"
    ).fetchone()[0]
    active_cnt = conn.execute("SELECT COUNT(*) FROM instruments WHERE is_active = 1").fetchone()[0]
    conn.close()
    print(f"Importación completada -> Nuevos: {inserted}, Actualizados: {updated}")
    print(
        f"Total en instruments: {total} | S&P 500: {sp500_cnt} | "
        f"Fuera del S&P 500: {custom_cnt} | Activos: {active_cnt}"
    )


if __name__ == "__main__":
    main()
