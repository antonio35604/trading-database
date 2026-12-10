from __future__ import annotations

import argparse

from src.analyst_targets import TARGET_REFRESH_DAYS, run as run_targets_update
from src.market_pipeline import run as run_market_pipeline
from src.sync_market_sheets import run_sync as sync_market_tabs
from src.sync_positions_sheet import export_to_google_sheets as export_positions_sheet
from src.sync_targets_sheet import export_to_google_sheets as export_targets_sheet


def run_daily_update(
    force_targets: bool = False,
    target_days: int = TARGET_REFRESH_DAYS,
) -> dict:
    print("1/4 Ejecutando pipeline de precios y metadatos...")
    run_market_pipeline()

    print(f"2/4 Verificando precios objetivo de analistas (cada {target_days} días)...")
    run_targets_update(force=force_targets, max_age_days=target_days)

    print("3/4 Sincronizando Market_Current en Google Sheets...")
    sync_result = sync_market_tabs()

    print("4/4 Exportando Analyst Targets y Posiciones a Google Sheets...")
    export_targets_sheet()
    export_positions_sheet()

    if sync_result.get("updated"):
        rows = sync_result.get("rows", 0)
        date_str = sync_result.get("date", "")
        print(
            f"Actualización diaria completada: {rows} instrumentos en Market_Current ({date_str})."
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
    args = parser.parse_args()
    run_daily_update(force_targets=args.force_targets, target_days=args.target_days)
