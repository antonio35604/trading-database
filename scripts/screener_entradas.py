from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.screener_estructura import build_estructura_df

DEFAULT_CSV_PATH = ROOT_DIR / "data" / "market_current.csv"
DEFAULT_DB_PATH = ROOT_DIR / "data" / "trading.db"
DEFAULT_OUT_DIR = ROOT_DIR / "data" / "screeners"

SECTOR_NORMALIZATION = {
    "Technology": "Information Technology",
    "Healthcare": "Health Care",
    "Consumer Defensive": "Consumer Staples",
    "Consumer Cyclical": "Consumer Discretionary",
    "Financial Services": "Financials",
    "Basic Materials": "Materials",
}

NUMERIC_COLS = [
    "close",
    "market_cap",
    "volume",
    "pct_from_52w_high",
    "pct_from_52w_low",
    "perf_1w",
    "perf_1m",
    "perf_3m",
    "perf_1y",
    "perf_5y",
]

OUTPUT_COLS = [
    "ticker",
    "setup",
    "trade_date",
    "sector",
    "hq_location",
    "in_portfolio",
    "close",
    "target_low",
    "target_mean",
    "upside_pct",
    "analysts",
    "recommendation_mean",
    "estructura_setup",
    "id_patron",
    "score_confluencias",
    "market_cap",
    "pct_from_52w_high",
    "pct_from_52w_low",
    "perf_1w",
    "perf_1m",
    "perf_3m",
    "perf_1y",
    "perf_5y",
]


def load_open_tickers(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute(
        """
        SELECT UPPER(TRIM(ticker))
        FROM movements
        WHERE ticker IS NOT NULL
          AND status = 'active'
        GROUP BY UPPER(TRIM(ticker))
        HAVING SUM(
            CASE
                WHEN UPPER(movement_type) IN ('BUY', 'SPLIT_IN', 'CORP_ACTION_IN')
                    THEN COALESCE(quantity_nanos, 0)
                WHEN UPPER(movement_type) IN ('SELL', 'SPLIT_OUT', 'CORP_ACTION_OUT')
                    THEN -COALESCE(quantity_nanos, 0)
                ELSE 0
            END
        ) > 0
        """
    ).fetchall()
    return {r[0].strip().upper() for r in rows if r[0]}


def build_screener_df(
    csv_path: Path,
    db_path: Path,
    hq_filter: str | None = None,
    exclude_sector: list[str] | None = None,
    min_market_cap: float = 2e9,
    max_perf_1w_pullback: float = 12.0,
) -> pd.DataFrame:
    df = pd.read_csv(csv_path)

    for col in NUMERIC_COLS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    conn = sqlite3.connect(db_path)
    try:
        hq_df = pd.read_sql_query(
            """
            SELECT
                UPPER(TRIM(ticker)) AS ticker,
                asset_type,
                hq_location
            FROM instruments
            """,
            conn,
        )
        targets_df = pd.read_sql_query(
            """
            SELECT
                UPPER(TRIM(ticker)) AS ticker,
                target_low,
                target_mean,
                analysts,
                recommendation,
                recommendation_mean
            FROM analyst_price_targets
            """,
            conn,
        )
        open_tickers = load_open_tickers(conn)
    finally:
        conn.close()

    df["ticker"] = df["ticker"].astype(str).str.strip().str.upper()
    if "sector" in df.columns:
        df["sector"] = (
            df["sector"]
            .fillna("")
            .astype(str)
            .str.strip()
            .replace(SECTOR_NORMALIZATION)
        )

    df = df.merge(hq_df, on="ticker", how="left")
    df = df.merge(targets_df, on="ticker", how="left")
    for col in ("target_low", "target_mean", "analysts", "recommendation_mean"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["upside_pct"] = ((df["target_mean"] / df["close"]) - 1.0) * 100.0
    df["in_portfolio"] = df["ticker"].isin(open_tickers)

    if hq_filter:
        df = df[
            df["hq_location"]
            .fillna("")
            .str.contains(hq_filter, case=False, regex=False)
        ].copy()

    if exclude_sector:
        excluded_norm = {
            SECTOR_NORMALIZATION.get(s.strip(), s.strip()).lower()
            for s in exclude_sector
            if s.strip()
        }
        df = df[
            ~df["sector"].fillna("").str.strip().str.lower().isin(excluded_norm)
        ].copy()

    base = (
        (df["close"] > 0)
        & (df["market_cap"].fillna(0) >= min_market_cap)
        & (df["asset_type"].fillna("stock").str.lower() != "etf")
        & (df["target_mean"].notna())
        & (df["target_mean"] >= df["close"])
        & (df["target_low"].notna())
        & (df["target_low"] >= df["close"])
        & (df["analysts"].fillna(0) >= 15)
        & (df["recommendation"].fillna("").str.strip().str.lower().isin(["buy", "strong_buy"]))
    )

    pullback_mask = (
        base
        & (~df["in_portfolio"])
        & (df["upside_pct"] > 10.0)
        & (df["pct_from_52w_high"].between(-25.0, -3.0, inclusive="both"))
        & (df["pct_from_52w_low"].fillna(-1) >= 15.0)
        & (df["perf_1y"].fillna(-999) > 5.0)
        & (df["perf_5y"].fillna(-999) > 20.0)
        & (df["perf_1w"].between(-8.0, max_perf_1w_pullback, inclusive="both"))
    )

    rebound_mask = (
        base
        & (~df["in_portfolio"])
        & (df["upside_pct"] > 20.0)
        & (df["pct_from_52w_high"] < -25.0)
        & (df["pct_from_52w_low"].fillna(-1) >= 5.0)
        & (df["perf_1y"].notna())
        & (df["perf_1w"].fillna(-999) > 2.0)
        & (df["perf_3m"].fillna(0) > -35.0)
    )

    parts: list[pd.DataFrame] = []

    pullbacks = (
        df.loc[pullback_mask]
        .sort_values(by=["perf_1m", "perf_1w"], ascending=[False, False])
        .copy()
    )
    pullbacks["setup"] = "A_PULLBACK"
    parts.append(pullbacks)

    rebounds = (
        df.loc[rebound_mask]
        .sort_values(by=["perf_1w", "pct_from_52w_high"], ascending=[False, False])
        .copy()
    )
    rebounds["setup"] = "B_REBOTE_NUEVO"
    parts.append(rebounds)

    result = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    if result.empty:
        return result

    # Enriquecimiento informativo con Estructura V1.5 (sin alterar filtros)
    est_df = build_estructura_df(
        db_path=db_path,
        min_score=0,
        depth=4,
        include_all_patterns=True,
    )
    if not est_df.empty:
        est_cols = est_df[["ticker", "setup", "id_patron", "score_confluencias"]].rename(
            columns={"setup": "estructura_setup"}
        )
        result = result.merge(est_cols, on="ticker", how="left")
    else:
        result["estructura_setup"] = pd.NA
        result["id_patron"] = pd.NA
        result["score_confluencias"] = pd.NA

    existing_cols = [c for c in OUTPUT_COLS if c in result.columns]
    return result[existing_cols]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Screener de entradas largas sobre market_current.csv + instruments.hq_location"
    )
    parser.add_argument(
        "--hq",
        type=str,
        default=None,
        help="Filtro opcional por sede/país (ej. 'United States', 'California', 'Netherlands').",
    )
    parser.add_argument(
        "--exclude-sector",
        action="append",
        default=[],
        help="Sector a excluir (repetible, ej. --exclude-sector 'Information Technology').",
    )
    parser.add_argument(
        "--min-cap",
        type=float,
        default=2e9,
        help="Capitalización mínima en USD (por defecto: 2000000000).",
    )
    parser.add_argument(
        "--max-perf-1w",
        type=float,
        default=12.0,
        help="Tope máximo de perf_1w para Setup A (por defecto: 12.0).",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=20,
        help="Número máximo de filas a imprimir por bloque en consola (por defecto: 20).",
    )
    parser.add_argument(
        "--out",
        type=str,
        default=None,
        help="Ruta de salida CSV. Por defecto guarda en data/screeners/screener_<fecha>.csv",
    )
    parser.add_argument(
        "--no-export",
        action="store_true",
        help="No exportar archivo CSV.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    result = build_screener_df(
        csv_path=DEFAULT_CSV_PATH,
        db_path=DEFAULT_DB_PATH,
        hq_filter=args.hq,
        exclude_sector=args.exclude_sector,
        min_market_cap=args.min_cap,
        max_perf_1w_pullback=args.max_perf_1w,
    )

    if result.empty:
        print("No se encontraron candidatos con los filtros indicados.")
        return

    trade_dates = result["trade_date"].dropna().value_counts().head(3).to_dict()
    print(f"Fechas en resultado: {trade_dates}")
    if args.hq:
        print(f"Filtro hq_location: '{args.hq}'")
    if args.exclude_sector:
        print(f"Sectores excluidos: {args.exclude_sector}")

    display_cols = [
        c
        for c in [
            "ticker",
            "sector",
            "hq_location",
            "close",
            "target_low",
            "target_mean",
            "upside_pct",
            "analysts",
            "recommendation_mean",
            "estructura_setup",
            "id_patron",
            "score_confluencias",
            "pct_from_52w_high",
            "pct_from_52w_low",
            "perf_1w",
            "perf_1m",
            "perf_3m",
            "perf_1y",
        ]
        if c in result.columns
    ]

    for setup_key, title in [
        ("A_PULLBACK", "SETUP A: PULLBACK EN TENDENCIA"),
        ("B_REBOTE_NUEVO", "SETUP B: REBOTE TACTICO NUEVO (con 1Y)"),
    ]:
        subset = result[result["setup"] == setup_key]
        print(f"\n=== {title} ({len(subset)}) ===")
        if not subset.empty:
            print(subset[display_cols].head(args.top).to_string(index=False))

    if not args.no_export:
        if args.out:
            out_path = Path(args.out)
        else:
            latest_date = str(result["trade_date"].dropna().max() or "latest")
            DEFAULT_OUT_DIR.mkdir(parents=True, exist_ok=True)
            out_path = DEFAULT_OUT_DIR / f"screener_{latest_date}.csv"

        out_path.parent.mkdir(parents=True, exist_ok=True)
        result.to_csv(out_path, index=False, encoding="utf-8-sig")
        print(f"\nExportado a CSV: {out_path} ({len(result)} filas totales)")


if __name__ == "__main__":
    main()
