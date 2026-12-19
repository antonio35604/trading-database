from __future__ import annotations

import argparse

from src.analyst_targets import TARGET_REFRESH_DAYS, run as run_targets_update
from src.dividend_metrics import (
    DIVIDEND_REFRESH_DAYS,
    export_dividends_to_sheets,
    run_dividend_update,
)
from src.market_pipeline import run as run_market_pipeline
from src.sync_market_sheets import run_sync as sync_market_tabs
from src.sync_positions_sheet import export_to_google_sheets as export_positions_sheet
from src.sync_targets_sheet import export_to_google_sheets as export_targets_sheet
from src.sync_ticker_summary_sheet import export_to_google_sheets as export_ticker_summary_sheet
from src.sync_screener_sheet import export_to_google_sheets as export_screener_sheet


def run_daily_update(
    force_targets: bool = False,
    target_days: int = TARGET_REFRESH_DAYS,
    force_dividends: bool = False,
    dividend_days: int = DIVIDEND_REFRESH_DAYS,
    only_missing: bool = False,
    target_date: str | None = None,
) -> dict:
    mode_label = " (solo faltantes)" if only_missing else ""
    print(f"1/5 Ejecutando pipeline de precios y metadatos{mode_label}...")
    run_market_pipeline(only_missing=only_missing, target_date=target_date)

    print(f"2/5 Verificando precios objetivo de analistas (cada {target_days} días)...")
    run_targets_update(force=force_targets, max_age_days=target_days)

    print(f"3/5 Verificando métricas de dividendos (cada {dividend_days} días)...")
    div_result = run_dividend_update(force=force_dividends, max_age_days=dividend_days)

    print("4/5 Sincronizando Market_Current en Google Sheets...")
    sync_result = sync_market_tabs()

    print("5/5 Exportando Analyst Targets, Posiciones, Dividendos, Resumen_Tickers y Screener_Entradas a Google Sheets...")
    export_targets_sheet()
    export_positions_sheet()
    export_dividends_to_sheets()
    export_ticker_summary_sheet()
    export_screener_sheet()

    if sync_result.get("updated"):
        rows = sync_result.get("rows", 0)
        date_str = sync_result.get("date", "")
        print(
            f"Actualización diaria completada: {rows} instrumentos en Market_Current ({date_str}) "
            f"| Dividendos: {div_result.get('updated', 0)} actualizados, {div_result.get('skipped', 0)} al día."
        )
    else:
        print(
            "Actualización diaria finalizada sin actualización en Market_Current: "
            f"{sync_result.get('reason', 'Sin datos')}"
        )

    return sync_result


run = run_daily_update


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Actualización diaria de trading_database")
    parser.add_argument(
        "--force-targets",
        action="store_true",
        help="Fuerza la actualización de precios objetivo aunque no haya vencido el plazo.",
    )
    parser.add_argument(
        "--target-days",
        type=int,
        default=TARGET_REFRESH_DAYS,
        help="Días mínimos entre actualizaciones de precios objetivo (ej. 15 o 20).",
    )
    parser.add_argument(
        "--force-dividends",
        action="store_true",
        help="Fuerza la actualización de métricas de dividendos aunque no haya vencido el plazo.",
    )
    parser.add_argument(
        "--dividend-days",
        type=int,
        default=DIVIDEND_REFRESH_DAYS,
        help="Días mínimos entre actualizaciones de métricas de dividendos (ej. 7).",
    )
    parser.add_argument(
        "--only-missing",
        action="store_true",
        help="Solo consulta precios para tickers que aún no tengan el cierre esperado.",
    )
    parser.add_argument(
        "--target-date",
        type=str,
        default=None,
        help="Fecha objetivo YYYY-MM-DD para --only-missing.",
    )
    args = parser.parse_args()
    run_daily_update(
        force_targets=args.force_targets,
        target_days=args.target_days,
        force_dividends=args.force_dividends,
        dividend_days=args.dividend_days,
        only_missing=args.only_missing,
        target_date=args.target_date,
    )
