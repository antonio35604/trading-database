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

from src.market_pipeline import connect, initialize_db


st.set_page_config(
    page_title="Gestor de tickers",
    page_icon="📈",
    layout="wide",
)

st.title("📈 Gestor de tickers")
st.caption(
    "Administra los instrumentos que participan en el pipeline diario. "
    "Desactivar un ticker conserva su historial en SQLite."
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_connection() -> sqlite3.Connection:
    conn = connect()
    conn.row_factory = sqlite3.Row
    initialize_db(conn)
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


def list_instruments(active_only: bool = False) -> pd.DataFrame:
    conn = get_connection()

    try:
        where_clause = "WHERE is_active = 1" if active_only else ""

        rows = conn.execute(
            f"""
            SELECT
                ticker,
                name,
                exchange,
                sector,
                industry,
                asset_type,
                currency,
                is_active,
                created_at,
                updated_at
            FROM instruments
            {where_clause}
            ORDER BY is_active DESC, ticker ASC
            """
        ).fetchall()

        return pd.DataFrame(
            [dict(row) for row in rows],
            columns=[
                "ticker",
                "name",
                "exchange",
                "sector",
                "industry",
                "asset_type",
                "currency",
                "is_active",
                "created_at",
                "updated_at",
            ],
        )
    finally:
        conn.close()


def add_or_reactivate_ticker(ticker: str) -> tuple[bool, str]:
    ticker = normalize_ticker(ticker)
    validation_error = validate_ticker_format(ticker)

    if validation_error:
        return False, validation_error

    conn = get_connection()

    try:
        existing = conn.execute(
            """
            SELECT ticker, is_active
            FROM instruments
            WHERE ticker = ?
            """,
            (ticker,),
        ).fetchone()

        timestamp = utc_now()

        if existing:
            if existing["is_active"]:
                return False, f"{ticker} ya está activo."

            conn.execute(
                """
                UPDATE instruments
                SET is_active = 1,
                    updated_at = ?
                WHERE ticker = ?
                """,
                (timestamp, ticker),
            )
            conn.commit()
            return True, f"{ticker} fue reactivado."

        conn.execute(
            """
            INSERT INTO instruments (
                ticker,
                name,
                exchange,
                sector,
                industry,
                asset_type,
                currency,
                is_active,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (
                ticker,
                ticker,
                None,
                None,
                None,
                "stock",
                "USD",
                timestamp,
                timestamp,
            ),
        )
        conn.commit()

        return True, f"{ticker} fue agregado como activo."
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

    if df.empty:
        return []

    return df["ticker"].tolist()


# Estado visual de la aplicación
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

active_count = (
    int(instruments_df["is_active"].sum())
    if not instruments_df.empty
    else 0
)
inactive_count = len(instruments_df) - active_count

metric_1, metric_2, metric_3 = st.columns(3)
metric_1.metric("Instrumentos totales", len(instruments_df))
metric_2.metric("Activos", active_count)
metric_3.metric("Inactivos", inactive_count)

st.divider()

left_column, right_column = st.columns([1, 2])

with left_column:
    st.subheader("Agregar o reactivar")

    with st.form("add_ticker_form", clear_on_submit=True):
        ticker_input = st.text_input(
            "Ticker",
            placeholder="Ejemplo: NVDA",
            help="Se normaliza a mayúsculas.",
        )

        submitted = st.form_submit_button(
            "Agregar / Reactivar",
            type="primary",
        )

        if submitted:
            success, message = add_or_reactivate_ticker(ticker_input)
            st.session_state.notice = message
            st.session_state.notice_type = "success" if success else "warning"
            st.rerun()

    st.caption(
        "El alta crea el ticker como activo. Si ya existe pero está inactivo, "
        "la acción lo reactiva sin borrar su historial."
    )

with right_column:
    st.subheader("Activar o desactivar")

    active_options = active_tickers()
    all_tickers = (
        instruments_df["ticker"].tolist()
        if not instruments_df.empty
        else []
    )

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
            use_container_width=True,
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
            instruments_df.loc[
                instruments_df["is_active"] == 0,
                "ticker",
            ].tolist()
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
            use_container_width=True,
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

show_only_active = st.toggle(
    "Mostrar solo tickers activos",
    value=True,
)