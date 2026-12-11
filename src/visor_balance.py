from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from src.ticker_balance import DB_PATH, compute_ticker_balances

st.set_page_config(page_title="Visor de Balance por Ticker", layout="wide")
st.title("Balance por Ticker — Compras, Ventas y P&L")

rows = compute_ticker_balances(DB_PATH)
if not rows:
    st.warning("No hay datos de movimientos en data/trading.db.")
    st.stop()

df = pd.DataFrame(rows)
df["ticker"] = df["ticker"].astype(str).str.strip().str.upper()
all_tickers = sorted(df["ticker"].dropna().unique().tolist())

with st.sidebar:
    st.header("Filtros")
    estado_sel = st.multiselect(
        "Estado de posición",
        options=["ABIERTA", "CERRADA"],
        default=["ABIERTA", "CERRADA"],
    )
    solo_pnl = st.selectbox(
        "Filtro de resultado",
        options=["Todos", "P&L Total > 0", "P&L Total < 0", "Con P&L Realizado != 0"],
    )
    tickers_pick = st.multiselect(
        "Seleccionar múltiples tickers",
        options=all_tickers,
        default=[],
        placeholder="Elige uno o varios...",
    )
    busqueda = st.text_input(
        "Escribir múltiples tickers (ej. NVDA, CRM, SPCX)",
        value="",
    )
    orden_col = st.selectbox(
        "Ordenar gráfico por",
        options=["pnl_total", "pnl_realizado", "pnl_no_realizado", "valor_mercado", "costo_actual"],
        index=0,
    )

filtered = df[df["estado"].isin(estado_sel)].copy() if estado_sel else df.copy()

if solo_pnl == "P&L Total > 0":
    filtered = filtered[filtered["pnl_total"] > 0]
elif solo_pnl == "P&L Total < 0":
    filtered = filtered[filtered["pnl_total"] < 0]
elif solo_pnl == "Con P&L Realizado != 0":
    filtered = filtered[filtered["pnl_realizado"] != 0]

tokens_text = [t.strip().upper() for t in re.split(r"[,;\s]+", busqueda or "") if t.strip()]
selected_set = {t.strip().upper() for t in tickers_pick} | set(tokens_text)

if selected_set:
    filtered = filtered[filtered["ticker"].isin(selected_set)]

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Tickers filtrados", f"{len(filtered)}")
c2.metric("Costo Actual", f"${filtered['costo_actual'].sum():,.2f}")
c3.metric("Valor Mercado", f"${filtered['valor_mercado'].sum():,.2f}")
c4.metric("P&L Realizado", f"${filtered['pnl_realizado'].sum():+,.2f}")
c5.metric("P&L Total", f"${filtered['pnl_total'].sum():+,.2f}")

if not filtered.empty:
    top_chart = filtered.sort_values(orden_col, ascending=False).head(30)
    fig = px.bar(
        top_chart,
        x="ticker",
        y=["pnl_realizado", "pnl_no_realizado"],
        title=f"Top tickers ordenados por {orden_col} (USD)",
        barmode="relative",
        labels={"value": "USD", "ticker": "Ticker", "variable": "Componente"},
    )
    st.plotly_chart(fig, width="stretch")

st.subheader("Detalle por Ticker")
st.dataframe(filtered, width="stretch", hide_index=True)

if not filtered.empty:
    ticker_pick = st.selectbox("Inspeccionar movimientos de un ticker", filtered["ticker"].tolist())
    conn = sqlite3.connect(Path(DB_PATH))
    moves_df = pd.read_sql_query(
        """
        SELECT movement_id, trade_date, trade_time_et, movement_type,
               quantity_nanos / 1e9 AS qty,
               execution_price_decimal AS exec_price,
               gross_amount_minor / 100.0 AS gross_usd,
               (commission_minor + other_fees_minor) / 100.0 AS fees_usd,
               status, notes
        FROM movements
        WHERE UPPER(TRIM(ticker)) = ?
        ORDER BY trade_date ASC, movement_id ASC
        """,
        conn,
        params=(ticker_pick,),
    )
    conn.close()
    st.caption(f"Historial en movements para {ticker_pick}")
    st.dataframe(moves_df, width="stretch", hide_index=True)
