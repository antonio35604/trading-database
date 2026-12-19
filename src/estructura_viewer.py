from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.screener_estructura import (
    DEFAULT_DB_PATH,
    HH,
    HL,
    LH,
    LL,
    PATRONES,
    PIVOT_NAMES,
    compute_indicators,
    compute_pattern_id,
    extract_zigzag_pivots,
)

PIVOT_COLORS = {
    HH: "#008604",
    HL: "#008fa2",
    LH: "#b76e00",
    LL: "#a80000",
}

st.set_page_config(
    page_title="Visualizador Estructura V1.5",
    page_icon="📊",
    layout="wide",
)

st.title("📊 Visualizador de Estructura V1.5 (Velas Diarias)")
st.caption(
    "Inspecciona los pivotes ZigZag (HH, HL, LH, LL), el IdPatron (0–31) y las 5 confluencias "
    "sobre market_daily ajustando parámetros en tiempo real."
)


@st.cache_data(ttl=300)
def load_tickers(db_path: Path) -> pd.DataFrame:
    conn = sqlite3.connect(db_path)
    try:
        return pd.read_sql_query(
            """
            SELECT
                UPPER(TRIM(ticker)) AS ticker,
                name,
                sector,
                hq_location,
                asset_type
            FROM instruments
            WHERE is_active = 1
            ORDER BY ticker
            """,
            conn,
        )
    finally:
        conn.close()


@st.cache_data(ttl=300)
def load_ticker_ohlcv(db_path: Path, ticker: str) -> pd.DataFrame:
    conn = sqlite3.connect(db_path)
    try:
        return pd.read_sql_query(
            """
            SELECT trade_date, open, high, low, close, volume
            FROM market_daily
            WHERE UPPER(TRIM(ticker)) = ?
              AND close > 0
            ORDER BY trade_date
            """,
            conn,
            params=(ticker.upper().strip(),),
        )
    finally:
        conn.close()


@st.cache_data(ttl=300)
def load_ticker_target(db_path: Path, ticker: str) -> dict[str, object]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            """
            SELECT target_low, target_mean, target_high, analysts, recommendation, recommendation_mean
            FROM analyst_price_targets
            WHERE UPPER(TRIM(ticker)) = ?
            """,
            (ticker.upper().strip(),),
        ).fetchone()
        return dict(row) if row else {}
    finally:
        conn.close()


tickers_df = load_tickers(DEFAULT_DB_PATH)
if tickers_df.empty:
    st.error("No se encontraron tickers activos en trading.db.")
    st.stop()

ticker_list = tickers_df["ticker"].tolist()
default_idx = ticker_list.index("WSM") if "WSM" in ticker_list else 0

with st.sidebar:
    st.header("Parámetros")
    selected_ticker = st.selectbox("Ticker", options=ticker_list, index=default_idx)

    st.subheader("Ventana y ZigZag")
    visible_bars = st.slider("Velas visibles en gráfica", min_value=40, max_value=365, value=140, step=10)
    calc_bars = st.slider("Ventana de cálculo (velas)", min_value=120, max_value=500, value=365, step=5)
    depth = st.slider(
        "Fuerza del pivote (depth)",
        min_value=2,
        max_value=16,
        value=4,
        help="Ventana simétrica de confirmación: half = max(depth // 2, 2) días por lado.",
    )
    use_dynamic_dev = st.checkbox("Desviación dinámica por ATR% diario", value=True)
    if use_dynamic_dev:
        atr_mult_zz = st.slider("Multiplicador ATR% para ZigZag", 0.2, 3.0, 1.0, 0.1)
        dev_min = st.slider("Desviación mínima (%)", 0.5, 5.0, 1.0, 0.1)
        dev_max = st.slider("Desviación máxima (%)", 4.0, 20.0, 12.0, 0.5)
        dev_fallback = 4.2
    else:
        atr_mult_zz = 1.0
        dev_min = 1.0
        dev_max = 12.0
        dev_fallback = st.slider("Desviación fija ZigZag (%)", 0.5, 15.0, 4.2, 0.1)

    st.subheader("Motor de decisión (umbrales)")
    atr_min_pct = st.slider("ATR mínimo (%)", 0.5, 10.0, 3.0, 0.1)
    vol_mult = st.slider("Multiplicador volumen vs SMA20", 0.5, 3.0, 1.2, 0.05)
    adx_min = st.slider("ADX mínimo", 10, 50, 30, 1)
    ema_sep_min = st.slider("Separación mínima EMA24/50 (%)", 0.0, 8.0, 1.5, 0.1)

    st.subheader("Capas visuales")
    show_emas = st.checkbox("Mostrar EMA 24 y EMA 50", value=True)
    show_bb = st.checkbox("Mostrar Bandas Bollinger (24, 1.8)", value=False)
    show_sr = st.checkbox("Mostrar niveles S/R últimos 4 pivotes", value=True)
    show_targets = st.checkbox("Mostrar precio objetivo analistas", value=True)

ohlcv = load_ticker_ohlcv(DEFAULT_DB_PATH, selected_ticker)
if len(ohlcv) < 60:
    st.warning(f"{selected_ticker} tiene solo {len(ohlcv)} velas diarias (mínimo 60).")
    st.stop()

g = ohlcv.tail(calc_bars).copy().reset_index(drop=True)
g = compute_indicators(g)
g["trade_dt"] = pd.to_datetime(g["trade_date"])

# Recomputar BB con ddof=0 para mostrar en gráfica si se solicita
bb_mid = g["close"].rolling(24, min_periods=24).mean()
bb_std = g["close"].rolling(24, min_periods=24).std(ddof=0)
g["bb_lower"] = bb_mid - 1.8 * bb_std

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

# Confluencias
atr_ok = bool(pd.notna(atr_pct_val) and atr_pct_val >= atr_min_pct)
vol_ok = bool(pd.notna(vol_sma_val) and vol_val > vol_sma_val * vol_mult)
bb_ok = bool(pd.notna(bb_up_val) and close_val < bb_up_val)
adx_ok = bool(pd.notna(adx_val) and adx_val > adx_min)
sep_emas = (
    abs(ema24_val - ema50_val) / ema50_val * 100.0
    if pd.notna(ema24_val) and pd.notna(ema50_val) and ema50_val != 0
    else np.nan
)
ema_ok = bool(pd.notna(sep_emas) and sep_emas > ema_sep_min)
score_conf = int(atr_ok) + int(vol_ok) + int(bb_ok) + int(adx_ok) + int(ema_ok)

tgt = load_ticker_target(DEFAULT_DB_PATH, selected_ticker)
info_row = tickers_df[tickers_df["ticker"] == selected_ticker].iloc[0]

st.markdown(
    f"**{selected_ticker}** — {info_row.get('name') or ''} · "
    f"Sector: `{info_row.get('sector') or 'N/A'}` · "
    f"Última vela: `{last['trade_date']}` · Cierre: **${close_val:,.2f}**"
)

# Métricas superiores
m1, m2, m3, m4, m5 = st.columns(5)
if pat_res is not None:
    id_patron, piv_label = pat_res
    permite_compra, permite_acum, confianza, estado_patron = PATRONES[id_patron]
    accion = "COMPRA" if permite_compra else ("ACUMULACIÓN" if permite_acum else "NEUTRAL")
    m1.metric("Patrón", f"{id_patron}/31 · {estado_patron}", f"{accion} (conf. {confianza}/5)")
    m2.metric("Últimos 4 pivotes", piv_label, f"half = {max(depth // 2, 2)} días/lado")
else:
    m1.metric("Patrón", "Insuficiente", "Menos de 4 pivotes")
    m2.metric("Últimos 4 pivotes", "—", f"half = {max(depth // 2, 2)} días/lado")

m3.metric("Confluencias", f"{score_conf}/5", f"ATR {atr_pct_val:.2f}% · ADX {adx_val:.1f}" if pd.notna(atr_pct_val) and pd.notna(adx_val) else "—")
m4.metric("Desviación ZZ", f"{dev_eff:.2f}%", "Dinámica (ATR)" if use_dynamic_dev else "Fija")
if tgt and tgt.get("target_mean"):
    t_mean = float(tgt["target_mean"])
    upside = (t_mean / close_val - 1.0) * 100.0
    m5.metric("Objetivo Medio", f"${t_mean:,.2f}", f"{upside:+.1f}% ({int(tgt.get('analysts') or 0)} analistas)")
else:
    m5.metric("Objetivo Medio", "N/A", "Sin cobertura")

# Badges de los 5 filtros
st.write(
    f"{'✅' if atr_ok else '❌'} ATR ≥ {atr_min_pct:.1f}% ({atr_pct_val:.2f}%)  |  "
    f"{'✅' if vol_ok else '❌'} Vol > {vol_mult:.2f}×SMA20  |  "
    f"{'✅' if bb_ok else '❌'} Bajo BB Sup  |  "
    f"{'✅' if adx_ok else '❌'} ADX > {adx_min} ({adx_val:.1f})  |  "
    f"{'✅' if ema_ok else '❌'} Sep. EMA24/50 > {ema_sep_min:.1f}% ({sep_emas:.2f}%)"
)

# Ventana visible para la gráfica
vis_start_idx = max(0, len(g) - visible_bars)
gv = g.iloc[vis_start_idx:].copy()

fig = make_subplots(
    rows=2,
    cols=1,
    shared_xaxes=True,
    vertical_spacing=0.04,
    row_heights=[0.78, 0.22],
)

fig.add_trace(
    go.Candlestick(
        x=gv["trade_date"],
        open=gv["open"],
        high=gv["high"],
        low=gv["low"],
        close=gv["close"],
        name=selected_ticker,
        increasing_line_color="#26a69a",
        decreasing_line_color="#ef5350",
    ),
    row=1,
    col=1,
)

if show_emas:
    fig.add_trace(
        go.Scatter(x=gv["trade_date"], y=gv["ema24"], mode="lines", name="EMA 24", line=dict(color="#1f77b4", width=1.4)),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(x=gv["trade_date"], y=gv["ema50"], mode="lines", name="EMA 50", line=dict(color="#ff7f0e", width=1.6)),
        row=1,
        col=1,
    )

if show_bb:
    fig.add_trace(
        go.Scatter(x=gv["trade_date"], y=gv["bb_upper"], mode="lines", name="BB Sup", line=dict(color="rgba(120,120,120,0.6)", width=1, dash="dot")),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(x=gv["trade_date"], y=gv["bb_lower"], mode="lines", name="BB Inf", line=dict(color="rgba(120,120,120,0.6)", width=1, dash="dot")),
        row=1,
        col=1,
    )

# Pivotes ZigZag dentro de la ventana visible (incluyendo 1 pivote previo si existe para no cortar la línea)
vis_pivs = [p for p in pivots if p.idx >= vis_start_idx]
if vis_pivs:
    prev_pivs = [p for p in pivots if p.idx < vis_start_idx]
    line_pivs = ([prev_pivs[-1]] if prev_pivs else []) + vis_pivs
    # Para la línea usamos la fecha de inicio visible si el pivote previo está fuera de rango
    lx = [g["trade_date"].iloc[max(p.idx, vis_start_idx)] for p in line_pivs]
    ly = [p.price for p in line_pivs]
    fig.add_trace(
        go.Scatter(
            x=lx,
            y=ly,
            mode="lines",
            name="ZigZag",
            line=dict(color="#2962ff", width=2),
        ),
        row=1,
        col=1,
    )

    for p in vis_pivs:
        dt_str = str(g["trade_date"].iloc[p.idx])
        label_txt = PIVOT_NAMES[p.tipo]
        clr = PIVOT_COLORS[p.tipo]
        fig.add_trace(
            go.Scatter(
                x=[dt_str],
                y=[p.price],
                mode="markers+text",
                marker=dict(size=9, color=clr, line=dict(color="white", width=1)),
                text=[f"{label_txt}<br>{p.price:.2f}"],
                textposition="top center" if p.is_high else "bottom center",
                textfont=dict(size=10, color=clr),
                showlegend=False,
                hovertemplate=f"{label_txt} ({dt_str}): ${p.price:.2f}<extra></extra>",
            ),
            row=1,
            col=1,
        )

# Niveles S/R de los últimos 4 pivotes confirmados
if show_sr and len(pivots) >= 1:
    for p in pivots[-4:]:
        clr = PIVOT_COLORS[p.tipo]
        p_date = str(g["trade_date"].iloc[max(p.idx, vis_start_idx)])
        last_date = str(g["trade_date"].iloc[-1])
        fig.add_shape(
            type="line",
            x0=p_date,
            x1=last_date,
            y0=p.price,
            y1=p.price,
            line=dict(color=clr, width=1.2, dash="dash"),
            row=1,
            col=1,
        )
        fig.add_annotation(
            x=last_date,
            y=p.price,
            text=f"{PIVOT_NAMES[p.tipo]} ${p.price:.2f}",
            showarrow=False,
            xanchor="left",
            font=dict(size=10, color=clr),
            row=1,
            col=1,
        )

# Precio objetivo de analistas
if show_targets and tgt:
    if tgt.get("target_mean"):
        tm = float(tgt["target_mean"])
        fig.add_hline(
            y=tm,
            line_dash="dot",
            line_color="#2e7d32",
            line_width=1.2,
            annotation_text=f"Obj. Medio ${tm:.2f}",
            annotation_position="top left",
            row=1,
            col=1,
        )
    if tgt.get("target_low"):
        tl = float(tgt["target_low"])
        fig.add_hline(
            y=tl,
            line_dash="dot",
            line_color="#c62828",
            line_width=1.0,
            annotation_text=f"Obj. Bajo ${tl:.2f}",
            annotation_position="bottom left",
            row=1,
            col=1,
        )

# Volumen + SMA20
vol_colors = np.where(gv["close"] >= gv["open"], "rgba(38,166,154,0.6)", "rgba(239,83,80,0.6)")
fig.add_trace(
    go.Bar(x=gv["trade_date"], y=gv["volume"], name="Volumen", marker_color=vol_colors),
    row=2,
    col=1,
)
fig.add_trace(
    go.Scatter(x=gv["trade_date"], y=gv["vol_sma20"], mode="lines", name="Vol SMA20", line=dict(color="#1565c0", width=1.2)),
    row=2,
    col=1,
)

fig.update_layout(
    height=700,
    xaxis_rangeslider_visible=False,
    xaxis2_rangeslider_visible=False,
    hovermode="x unified",
    margin=dict(l=40, r=90, t=30, b=30),
    legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0),
)
fig.update_xaxes(type="category", nticks=12)
st.plotly_chart(fig, use_container_width=True)

# Tabla de últimos 10 pivotes confirmados
st.subheader("Últimos 10 pivotes confirmados")
if pivots:
    rows = []
    recent = pivots[-10:]
    prev_price = None
    for p in recent:
        chg_pct = ((p.price / prev_price) - 1.0) * 100.0 if prev_price else np.nan
        rows.append(
            {
                "Fecha": str(g["trade_date"].iloc[p.idx]),
                "Lado": "HIGH" if p.is_high else "LOW",
                "Etiqueta": PIVOT_NAMES[p.tipo],
                "Precio": round(p.price, 2),
                "Var vs pivote ant. (%)": round(chg_pct, 2) if pd.notna(chg_pct) else None,
            }
        )
        prev_price = p.price
    st.dataframe(pd.DataFrame(rows).iloc[::-1].reset_index(drop=True), use_container_width=True)
else:
    st.info("No se detectaron pivotes con los parámetros actuales.")
