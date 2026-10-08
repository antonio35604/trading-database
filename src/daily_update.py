from src.pipeline import run
from src.sheets_sync import run_sync


def run_daily_update():
    print("1/2 Ejecutando actualización de mercado...")
    run()

    print("2/2 Sincronizando dashboard de Google Sheets...")
    sync_result = run_sync()

    if sync_result.get("updated"):
        count = sync_result.get("count", 1)
        date_str = sync_result.get("date", "")
        symbols = sync_result.get("symbols")
        sym_info = f" [{', '.join(symbols)}]" if symbols else f" ({sync_result.get('symbol', '')})"
        print(
            f"Actualización completada: {count} instrumentos sincronizados — {date_str}{sym_info}"
        )
    else:
        print(
            "Actualización completada sin sincronización: "
            f"{sync_result.get('reason', 'Sin datos')}"
        )

    return sync_result


if __name__ == "__main__":
    run_daily_update()