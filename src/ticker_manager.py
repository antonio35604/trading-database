from __future__ import annotations

import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.market_pipeline import connect
from src.seed_sp500_instruments import ensure_instruments_schema

st.set_page_config(
    page_title="Gestor de tickers",
    page_icon="📈",
    layout="wide",
)

st.title("📈 Gestor de tickers")
st.caption(
    "Administra el universo completo (S&P 500 + tickers adicionales) para el pipeline diario. "
    "Desactivar un ticker conserva su historial en SQLite."
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_connection() -> sqlite3.Connection:
    conn = connect()
    conn.row_factory = sqlite3.Row
    ensure_instruments_schema(conn)
    return conn


def normalize_ticker(value: str) -> str:
    return value.strip().upper()


def validate_ticker_format(ticker: str) -> str | None:
    if not ticker:
        return "Escribe un ticker."

    allowed = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-")
    if any(char not in allowed for char in ticker):
        return (
            "Ticker inválido. Usa letras, números, punto o guion; "
            "por ejemplo: AAPL, BRK.B o RDS-A."
        )

    if len(ticker) > 15:
        return "Ticker demasiado largo."

    return None


def list_instruments(
    active_only: bool = False,
    origin_filter: str = "Todos",
) -> pd.DataFrame:
    conn = get_connection()

    try:
        clauses: list[str] = []
        params: list[object] = []

        if active_only:
            clauses.append("is_active = 1")
        if origin_filter == "Solo S&P 500":
            clauses.append("is_sp500 = 1")
        elif origin_filter == "Fuera del S&P 500":
            clauses.append("COALESCE(is_sp500, 0) = 0")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        rows = conn.execute(
            f"""
            SELECT
                ticker,
                ticker_yf,
                name,
                exchange,
                sector,
                industry,
                hq_location,
                asset_type,
                currency,
                is_sp500,
                universe,
                is_active,
                created_at,
                updated_at
            FROM instruments
            {where_sql}
            ORDER BY is_active DESC, ticker ASC
            """,
            params,
        ).fetchall()

        cols = [
            "ticker",
            "ticker_yf",
            "name",
            "exchange",
            "sector",
            "industry",
            "hq_location",
            "asset_type",
            "currency",
            "is_sp500",
            "universe",
            "is_active",
            "created_at",
            "updated_at",
        ]
        return pd.DataFrame([dict(row) for row in rows], columns=cols)
    finally:
        conn.close()


def add_or_reactivate_ticker(
    ticker: str,
    name: str = "",
    sector: str = "",
    asset_type: str = "stock",
    ticker_yf: str = "",
    hq_location: str = "",
) -> tuple[bool, str]:
    ticker = normalize_ticker(ticker)
    validation_error = validate_ticker_format(ticker)

    if validation_error:
        return False, validation_error

    clean_name = name.strip() or ticker
    clean_sector = sector.strip() or None
    clean_hq = hq_location.strip() or None
    clean_asset = (asset_type or "stock").strip().lower() or "stock"
    clean_yf = normalize_ticker(ticker_yf) if ticker_yf.strip() else ticker.replace(".", "-")

    conn = get_connection()

    try:
        existing = conn.execute(
            "SELECT ticker, is_active FROM instruments WHERE ticker = ?",
            (ticker,),
        ).fetchone()

        timestamp = utc_now()

        if existing:
            conn.execute(
                """
                UPDATE instruments
                SET is_active = 1,
                    name = CASE WHEN ? != ? THEN ? ELSE name END,
                    sector = COALESCE(?, sector),
                    hq_location = COALESCE(?, hq_location),
                    asset_type = COALESCE(?, asset_type),
                    ticker_yf = COALESCE(?, ticker_yf),
                    updated_at = ?
                WHERE ticker = ?
                """,
                (
                    clean_name,
                    ticker,
                    clean_name,
                    clean_sector,
                    clean_hq,
                    clean_asset,
                    clean_yf,
                    timestamp,
                    ticker,
                ),
            )
            conn.commit()
            msg = (
                f"{ticker} ya estaba activo y se actualizaron sus datos."
                if existing["is_active"]
                else f"{ticker} fue reactivado."
            )
            return True, msg

        conn.execute(
            """
            INSERT INTO instruments (
                ticker,
                name,
                exchange,
                sector,
                industry,
                hq_location,
                asset_type,
                currency,
                is_active,
                created_at,
                updated_at,
                ticker_yf,
                is_sp500,
                universe
            )
            VALUES (?, ?, NULL, ?, NULL, ?, ?, 'USD', 1, ?, ?, ?, 0, 'CUSTOM')
            """,
            (
                ticker,
                clean_name,
                clean_sector,
                clean_hq,
                clean_asset,
                timestamp,
                timestamp,
                clean_yf,
            ),
        )
        conn.commit()

        return True, f"{ticker} fue agregado como activo (fuera del S&P 500)."
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        return False, f"No se pudo guardar {ticker}: {exc}"
    finally:
        conn.close()


def set_ticker_active(ticker: str, is_active: bool) -> tuple[bool, str]:
    ticker = normalize_ticker(ticker)
    conn = get_connection()

    try:
        existing = conn.execute(
            "SELECT ticker, is_active FROM instruments WHERE ticker = ?",
            (ticker,),
        ).fetchone()

        if not existing:
            return False, f"{ticker} no existe en la tabla instruments."

        if bool(existing["is_active"]) == is_active:
            state = "activo" if is_active else "inactivo"
            return False, f"{ticker} ya estaba {state}."

        conn.execute(
            """
            UPDATE instruments
            SET is_active = ?,
                updated_at = ?
            WHERE ticker = ?
            """,
            (1 if is_active else 0, utc_now(), ticker),
        )
        conn.commit()

        action = "activado" if is_active else "desactivado"
        return True, f"{ticker} fue {action}. El histórico se conserva."
    finally:
        conn.close()


def active_tickers() -> list[str]:
    df = list_instruments(active_only=True)
    return [] if df.empty else df["ticker"].tolist()


if "notice" not in st.session_state:
    st.session_state.notice = None
if "notice_type" not in st.session_state:
    st.session_state.notice_type = "info"


def show_notice() -> None:
    if not st.session_state.notice:
        return
    notice_type = st.session_state.notice_type
    message = st.session_state.notice
    if notice_type == "success":
        st.success(message)
    elif notice_type == "error":
        st.error(message)
    elif notice_type == "warning":
        st.warning(message)
    else:
        st.info(message)
    st.session_state.notice = None


show_notice()

instruments_df = list_instruments()

total_count = len(instruments_df)
active_count = int(instruments_df["is_active"].sum()) if not instruments_df.empty else 0
sp500_count = int(instruments_df["is_sp500"].sum()) if not instruments_df.empty else 0
custom_count = total_count - sp500_count

m1, m2, m3, m4 = st.columns(4)
m1.metric("Instrumentos totales", total_count)
m2.metric("Activos", active_count)
m3.metric("S&P 500", sp500_count)
m4.metric("Otros / Custom", custom_count)

st.divider()

left_column, right_column = st.columns([1, 2])

with left_column:
    st.subheader("Agregar o reactivar")

    with st.form("add_ticker_form", clear_on_submit=True):
        ticker_input = st.text_input(
            "Ticker",
            placeholder="Ejemplo: FCEL o ETHA",
            help="Se normaliza a mayúsculas.",
        )
        name_input = st.text_input(
            "Nombre (opcional)",
            placeholder="Ejemplo: FuelCell Energy",
        )
        sector_input = st.text_input(
            "Sector (opcional)",
            placeholder="Ejemplo: Industrials",
        )
        hq_input = st.text_input(
            "Sede / Pa?s - hq_location (opcional)",
            placeholder="Ejemplo: Santa Clara, California o United States",
        )
        asset_type_input = st.selectbox(
            "Tipo de activo",
            options=["stock", "etf", "warrant", "crypto", "other"],
            index=0,
        )
        yf_input = st.text_input(
            "Ticker Yahoo Finance (opcional)",
            placeholder="Por defecto reemplaza '.' por '-'",
        )

        submitted = st.form_submit_button(
            "Agregar / Reactivar",
            type="primary",
        )

        if submitted:
            success, message = add_or_reactivate_ticker(
                ticker_input,
                name=name_input,
                sector=sector_input,
                hq_location=hq_input,
                asset_type=asset_type_input,
                ticker_yf=yf_input,
            )
            st.session_state.notice = message
            st.session_state.notice_type = "success" if success else "warning"
            st.rerun()

    st.caption(
        "El alta crea el ticker como activo sin limitarlo al S&P 500. "
        "Si ya existe pero está inactivo, lo reactiva sin borrar su historial."
    )

with right_column:
    st.subheader("Activar o desactivar")

    active_options = active_tickers()
    action_col_1, action_col_2 = st.columns(2)

    with action_col_1:
        ticker_to_disable = st.selectbox(
            "Ticker activo",
            options=active_options,
            placeholder="Selecciona un ticker",
            index=None,
        )

        if st.button(
            "Desactivar ticker",
            disabled=ticker_to_disable is None,
            width="stretch",
        ):
            success, message = set_ticker_active(
                ticker_to_disable,
                is_active=False,
            )
            st.session_state.notice = message
            st.session_state.notice_type = "success" if success else "warning"
            st.rerun()

    with action_col_2:
        inactive_options = (
            instruments_df.loc[instruments_df["is_active"] == 0, "ticker"].tolist()
            if not instruments_df.empty
            else []
        )

        ticker_to_enable = st.selectbox(
            "Ticker inactivo",
            options=inactive_options,
            placeholder="Selecciona un ticker",
            index=None,
        )

        if st.button(
            "Reactivar ticker",
            disabled=ticker_to_enable is None,
            width="stretch",
        ):
            success, message = set_ticker_active(
                ticker_to_enable,
                is_active=True,
            )
            st.session_state.notice = message
            st.session_state.notice_type = "success" if success else "warning"
            st.rerun()

st.divider()

st.subheader("Instrumentos registrados")

f_col_1, f_col_2, f_col_3 = st.columns(3)
with f_col_1:
    show_only_active = st.toggle("Mostrar solo tickers activos", value=True)
with f_col_2:
    origin_filter = st.selectbox(
        "Origen",
        options=["Todos", "Solo S&P 500", "Fuera del S&P 500"],
        index=0,
    )
with f_col_3:
    search_q = st.text_input("Filtrar por ticker, nombre, sector o sede", value="").strip().upper()

view_df = list_instruments(active_only=show_only_active, origin_filter=origin_filter)
if search_q and not view_df.empty:
    mask = (
        view_df["ticker"].fillna("").str.upper().str.contains(search_q, regex=False)
        | view_df["name"].fillna("").str.upper().str.contains(search_q, regex=False)
        | view_df["sector"].fillna("").str.upper().str.contains(search_q, regex=False)
        | view_df["hq_location"].fillna("").str.upper().str.contains(search_q, regex=False)
    )
    view_df = view_df[mask]

st.dataframe(view_df, width="stretch", hide_index=True)
