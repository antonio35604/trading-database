from __future__ import annotations

import argparse
import sqlite3
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = ROOT_DIR / "data" / "trading.db"
DEFAULT_OUT_DIR = ROOT_DIR / "data" / "screeners"

# Constantes alineadas con scripts/estrategia_anterior_trading.pine (V1.5)
HH = 3
HL = 2
LH = 1
LL = 0
PIVOT_NAMES = {HH: "HH", HL: "HL", LH: "LH", LL: "LL"}

# (permite_compra, permite_acumulacion, confianza, estado) para IdPatron 0..31
PATRONES: list[tuple[bool, bool, int, str]] = [
    (False, True, 5, "MuyBajista"),   # 0
    (False, True, 5, "MuyBajista"),   # 1
    (False, False, 4, "Bajista"),     # 2
    (False, False, 4, "Bajista"),     # 3
    (False, False, 3, "Bajista"),     # 4
    (False, False, 3, "Bajista"),     # 5
    (False, False, 2, "Neutral"),     # 6
    (False, False, 3, "Neutral"),     # 7
    (False, False, 4, "Bajista"),     # 8
    (False, False, 3, "Bajista"),     # 9
    (False, False, 3, "Neutral"),     # 10
    (False, False, 3, "Lateral"),     # 11
    (False, False, 3, "Neutral"),     # 12
    (False, False, 3, "Neutral"),     # 13
    (False, False, 4, "Alcista"),     # 14
    (False, False, 4, "Alcista"),     # 15
    (False, False, 4, "Bajista"),     # 16
    (False, False, 3, "Neutral"),     # 17
    (False, False, 2, "Neutral"),     # 18
    (False, False, 3, "Neutral"),     # 19
    (False, False, 2, "Lateral"),     # 20
    (False, False, 2, "Lateral"),     # 21
    (False, False, 4, "Alcista"),     # 22
    (False, False, 4, "Alcista"),     # 23
    (False, False, 3, "Neutral"),     # 24
    (True, False, 4, "Alcista"),      # 25
    (True, False, 4, "Alcista"),      # 26
    (True, False, 4, "Alcista"),      # 27
    (True, False, 4, "Alcista"),      # 28
    (True, False, 4, "Alcista"),      # 29
    (True, False, 5, "MuyAlcista"),   # 30
    (True, False, 5, "MuyAlcista"),   # 31
]

OUTPUT_COLS = [
    "ticker",
    "setup",
    "trade_date",
    "sector",
    "hq_location",
    "in_portfolio",
    "id_patron",
    "estado_patron",
    "confianza",
    "ultimos_4_pivotes",
    "score_confluencias",
    "atr_ok",
    "vol_ok",
    "bb_ok",
    "adx_ok",
    "ema_ok",
    "close",
    "atr_pct",
    "adx",
    "dev_zz_pct",
    "target_low",
    "target_mean",
    "upside_pct",
    "analysts",
    "recommendation_mean",
]


@dataclass
class Pivot:
    is_high: bool
    price: float
    idx: int
    tipo: int = -1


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


def wilder_rma(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    close = df["close"].astype(float)
    vol = df["volume"].astype(float)

    prev_close = close.shift(1)
    tr = pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    atr14 = wilder_rma(tr, 14)
    df["atr_pct"] = np.where(close > 0, (atr14 / close) * 100.0, np.nan)

    # Volumen vs SMA(20)
    df["vol_sma20"] = vol.rolling(20, min_periods=20).mean()

    # Bollinger Bands (24, 1.8) con ddof=0 para igualar ta.bb de Pine Script
    bb_mid = close.rolling(24, min_periods=24).mean()
    bb_std = close.rolling(24, min_periods=24).std(ddof=0)
    df["bb_upper"] = bb_mid + 1.8 * bb_std

    # EMAs 24 y 50
    df["ema24"] = close.ewm(span=24, adjust=False, min_periods=24).mean()
    df["ema50"] = close.ewm(span=50, adjust=False, min_periods=50).mean()

    # ADX(14) estilo Wilder / ta.dmi(14, 14)
    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = pd.Series(
        np.where((up_move > down_move) & (up_move > 0), up_move, 0.0),
        index=df.index,
    )
    minus_dm = pd.Series(
        np.where((down_move > up_move) & (down_move > 0), down_move, 0.0),
        index=df.index,
    )
    plus_di = 100.0 * wilder_rma(plus_dm, 14) / atr14.replace(0, np.nan)
    minus_di = 100.0 * wilder_rma(minus_dm, 14) / atr14.replace(0, np.nan)
    dx = 100.0 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    df["adx"] = wilder_rma(dx, 14)
    return df


def extract_zigzag_pivots(
    highs: np.ndarray,
    lows: np.ndarray,
    depth: int = 4,
    deviation_pct: float = 4.2,
) -> list[Pivot]:
    """Aproximación de TradingView/ZigZag/9 sobre velas diarias."""
    n = len(highs)
    half = max(depth // 2, 2)
    if n < half * 2 + 1:
        return []

    raw_pivots: list[Pivot] = []
    for i in range(half, n - half):
        window_h = highs[i - half : i + half + 1]
        window_l = lows[i - half : i + half + 1]
        is_ph = highs[i] == np.max(window_h)
        is_pl = lows[i] == np.min(window_l)

        if is_ph and not is_pl:
            cand = Pivot(is_high=True, price=float(highs[i]), idx=i)
        elif is_pl and not is_ph:
            cand = Pivot(is_high=False, price=float(lows[i]), idx=i)
        else:
            continue

        if not raw_pivots:
            raw_pivots.append(cand)
            continue

        last = raw_pivots[-1]
        if cand.is_high == last.is_high:
            # Mantener el extremo más pronunciado del mismo lado
            if (cand.is_high and cand.price >= last.price) or (
                not cand.is_high and cand.price <= last.price
            ):
                raw_pivots[-1] = cand
        else:
            if last.price > 0:
                chg_pct = abs(cand.price - last.price) / last.price * 100.0
                if chg_pct >= deviation_pct:
                    raw_pivots.append(cand)

    # Clasificar HH / HL / LH / LL idéntico a procesarPivot en V1.5
    last_high: Pivot | None = None
    last_low: Pivot | None = None
    for p in raw_pivots:
        if p.is_high:
            if last_high is None:
                p.tipo = HH
            else:
                p.tipo = HH if p.price > last_high.price else LH
            last_high = p
        else:
            if last_low is None:
                p.tipo = HL
            else:
                p.tipo = HL if p.price > last_low.price else LL
            last_low = p

    return raw_pivots


def compute_pattern_id(pivots: list[Pivot]) -> tuple[int, str] | None:
    if len(pivots) < 4:
        return None
    # ev0 es el más reciente, ev3 el más antiguo de los últimos 4
    ev3, ev2, ev1, ev0 = pivots[-4], pivots[-3], pivots[-2], pivots[-1]
    score = 0
    if ev0.tipo in (HH, HL):
        score += 8
    if ev1.tipo in (HH, HL):
        score += 4
    if ev2.tipo in (HH, HL):
        score += 2
    if ev3.tipo in (HH, HL):
        score += 1
    score *= 2
    if ev0.is_high:
        score += 1
    label = f"{PIVOT_NAMES[ev3.tipo]} > {PIVOT_NAMES[ev2.tipo]} > {PIVOT_NAMES[ev1.tipo]} > {PIVOT_NAMES[ev0.tipo]}"
    return score, label


def build_estructura_df(
    db_path: Path = DEFAULT_DB_PATH,
    lookback_days: int = 365,
    min_score: int = 3,
    depth: int = 4,
    use_dynamic_dev: bool = True,
    dev_fallback: float = 4.2,
    atr_mult_zz: float = 1.0,
    dev_min: float = 1.0,
    dev_max: float = 12.0,
    include_all_patterns: bool = False,
) -> pd.DataFrame:
    conn = sqlite3.connect(db_path)
    try:
        instruments = pd.read_sql_query(
            """
            SELECT
                UPPER(TRIM(ticker)) AS ticker,
                sector,
                hq_location,
                asset_type,
                is_active
            FROM instruments
            WHERE is_active = 1
            """,
            conn,
        )
        targets = pd.read_sql_query(
            """
            SELECT
                UPPER(TRIM(ticker)) AS ticker,
                target_low,
                target_mean,
                analysts,
                recommendation_mean
            FROM analyst_price_targets
            """,
            conn,
        )
        open_tickers = load_open_tickers(conn)

        max_date_row = conn.execute("SELECT MAX(trade_date) FROM market_daily").fetchone()
        if not max_date_row or not max_date_row[0]:
            return pd.DataFrame()
        max_date = pd.Timestamp(max_date_row[0])
        start_date = (max_date - pd.Timedelta(days=int(lookback_days * 1.5))).strftime("%Y-%m-%d")

        ohlcv = pd.read_sql_query(
            """
            SELECT
                UPPER(TRIM(ticker)) AS ticker,
                trade_date,
                high,
                low,
                close,
                volume
            FROM market_daily
            WHERE trade_date >= ?
              AND close > 0
            ORDER BY ticker, trade_date
            """,
            conn,
            params=(start_date,),
        )
    finally:
        conn.close()

    if ohlcv.empty:
        return pd.DataFrame()

    inst_map = instruments.set_index("ticker").to_dict("index")
    tgt_map = targets.set_index("ticker").to_dict("index")

    records: list[dict[str, object]] = []
    for ticker, grp in ohlcv.groupby("ticker", sort=True):
        inst = inst_map.get(ticker)
        if not inst:
            continue
        if str(inst.get("asset_type") or "stock").lower() == "etf":
            continue
        if len(grp) < 60:
            continue

        g = grp.tail(lookback_days).copy().reset_index(drop=True)
        g = compute_indicators(g)
        last = g.iloc[-1]

        close_val = float(last["close"])
        atr_pct_val = float(last["atr_pct"]) if pd.notna(last["atr_pct"]) else np.nan
        adx_val = float(last["adx"]) if pd.notna(last["adx"]) else np.nan
        vol_val = float(last["volume"]) if pd.notna(last["volume"]) else 0.0
        vol_sma_val = float(last["vol_sma20"]) if pd.notna(last["vol_sma20"]) else np.nan
        bb_up_val = float(last["bb_upper"]) if pd.notna(last["bb_upper"]) else np.nan
        ema24_val = float(last["ema24"]) if pd.notna(last["ema24"]) else np.nan
        ema50_val = float(last["ema50"]) if pd.notna(last["ema50"]) else np.nan

        if use_dynamic_dev and pd.notna(atr_pct_val) and atr_pct_val > 0:
            dev_eff = max(dev_min, min(dev_max, atr_pct_val * atr_mult_zz))
        else:
            dev_eff = dev_fallback

        pivots = extract_zigzag_pivots(
            g["high"].to_numpy(dtype=float),
            g["low"].to_numpy(dtype=float),
            depth=depth,
            deviation_pct=dev_eff,
        )
        pat_res = compute_pattern_id(pivots)
        if pat_res is None:
            continue
        id_patron, piv_label = pat_res
        permite_compra, permite_acum, confianza, estado_patron = PATRONES[id_patron]

        if permite_compra:
            setup = "ESTRUCTURA_COMPRA"
        elif permite_acum:
            setup = "ESTRUCTURA_ACUM"
        elif include_all_patterns:
            setup = "ESTRUCTURA_OTRO"
        else:
            continue

        # 5 filtros booleanos del Motor de Decisión V1.5 (peso = 1 c/u)
        atr_ok = bool(pd.notna(atr_pct_val) and atr_pct_val >= 3.0)
        vol_ok = bool(pd.notna(vol_sma_val) and vol_val > vol_sma_val * 1.2)
        bb_ok = bool(pd.notna(bb_up_val) and close_val < bb_up_val)
        adx_ok = bool(pd.notna(adx_val) and adx_val > 30.0)
        sep_emas = (
            abs(ema24_val - ema50_val) / ema50_val * 100.0
            if pd.notna(ema24_val) and pd.notna(ema50_val) and ema50_val != 0
            else np.nan
        )
        ema_ok = bool(pd.notna(sep_emas) and sep_emas > 1.5)
        score_conf = int(atr_ok) + int(vol_ok) + int(bb_ok) + int(adx_ok) + int(ema_ok)

        if score_conf < min_score:
            continue

        tgt = tgt_map.get(ticker, {})
        t_low = tgt.get("target_low")
        t_mean = tgt.get("target_mean")
        analysts = tgt.get("analysts")
        rec_mean = tgt.get("recommendation_mean")
        upside = (
            ((float(t_mean) / close_val) - 1.0) * 100.0
            if t_mean is not None and pd.notna(t_mean) and close_val > 0
            else np.nan
        )

        records.append(
            {
                "ticker": ticker,
                "setup": setup,
                "trade_date": str(last["trade_date"]),
                "sector": inst.get("sector"),
                "hq_location": inst.get("hq_location"),
                "in_portfolio": ticker in open_tickers,
                "id_patron": id_patron,
                "estado_patron": estado_patron,
                "confianza": confianza,
                "ultimos_4_pivotes": piv_label,
                "score_confluencias": score_conf,
                "atr_ok": atr_ok,
                "vol_ok": vol_ok,
                "bb_ok": bb_ok,
                "adx_ok": adx_ok,
                "ema_ok": ema_ok,
                "close": round(close_val, 4),
                "atr_pct": round(atr_pct_val, 2) if pd.notna(atr_pct_val) else np.nan,
                "adx": round(adx_val, 2) if pd.notna(adx_val) else np.nan,
                "dev_zz_pct": round(dev_eff, 2),
                "target_low": round(float(t_low), 2) if t_low is not None and pd.notna(t_low) else np.nan,
                "target_mean": round(float(t_mean), 2) if t_mean is not None and pd.notna(t_mean) else np.nan,
                "upside_pct": round(upside, 2) if pd.notna(upside) else np.nan,
                "analysts": int(analysts) if analysts is not None and pd.notna(analysts) else np.nan,
                "recommendation_mean": round(float(rec_mean), 3) if rec_mean is not None and pd.notna(rec_mean) else np.nan,
            }
        )

    if not records:
        return pd.DataFrame(columns=OUTPUT_COLS)

    out = pd.DataFrame(records)
    setup_order = {"ESTRUCTURA_COMPRA": 0, "ESTRUCTURA_ACUM": 1, "ESTRUCTURA_OTRO": 2}
    out["_ord"] = out["setup"].map(setup_order).fillna(9)
    out = out.sort_values(
        by=["_ord", "score_confluencias", "confianza", "upside_pct"],
        ascending=[True, False, False, False],
        na_position="last",
    ).drop(columns=["_ord"])
    return out[OUTPUT_COLS].reset_index(drop=True)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Screener crudo basado en Estrategia Estructura V1.5 (market_daily)."
    )
    parser.add_argument(
        "--min-score",
        type=int,
        default=3,
        help="Puntaje mínimo de confluencias (0–5, default: 3 como en V1.5).",
    )
    parser.add_argument(
        "--depth",
        type=int,
        default=4,
        help="Fuerza del pivote ZigZag en velas diarias (default: 4, ~eq. a 12 en 2h).",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=15,
        help="Máximo de filas a imprimir por bloque (default: 15).",
    )
    parser.add_argument(
        "--no-export",
        action="store_true",
        help="No guardar archivo CSV.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = build_estructura_df(
        db_path=DEFAULT_DB_PATH,
        min_score=args.min_score,
        depth=args.depth,
    )

    if result.empty:
        print("No se encontraron candidatos con Estructura V1.5 y los filtros indicados.")
        return

    trade_dates = result["trade_date"].dropna().value_counts().head(3).to_dict()
    print(f"Fechas en resultado: {trade_dates} (min_score={args.min_score}, sin filtro de analistas)")

    display_cols = [
        "ticker",
        "id_patron",
        "estado_patron",
        "ultimos_4_pivotes",
        "score_confluencias",
        "close",
        "atr_pct",
        "adx",
        "target_mean",
        "upside_pct",
        "analysts",
        "in_portfolio",
    ]
    for setup_key, title in [
        ("ESTRUCTURA_COMPRA", "ESTRUCTURA COMPRA (IdPatron 25-31)"),
        ("ESTRUCTURA_ACUM", "ESTRUCTURA ACUMULACION (IdPatron 0-1)"),
    ]:
        sub = result[result["setup"] == setup_key]
        print(f"\n=== {title} ({len(sub)}) ===")
        if not sub.empty:
            print(sub[display_cols].head(args.top).to_string(index=False))

    if not args.no_export:
        latest_date = str(result["trade_date"].dropna().max() or "latest")
        DEFAULT_OUT_DIR.mkdir(parents=True, exist_ok=True)
        out_path = DEFAULT_OUT_DIR / f"estructura_v15_{latest_date}.csv"
        result.to_csv(out_path, index=False, encoding="utf-8-sig")
        print(f"\nExportado a CSV: {out_path} ({len(result)} filas totales)")


if __name__ == "__main__":
    main()
