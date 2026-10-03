from src.pipeline import run
from src.sheets_sync import run_sync


def run_daily_update():
    print("1/2 Ejecutando actualización de mercado...")
    run()

    print("2/2 Sincronizando dashboard de Google Sheets...")
    sync_result = run_sync()

    if sync_result.get("updated"):
        print(
            "Actualización completada: "
            f"{sync_result['symbol']} — {sync_result['date']}"
        )
    else:
        print(
            "Actualización completada sin sincronización: "
            f"{sync_result.get('reason', 'Sin datos')}"
        )

    return sync_result


if __name__ == "__main__":
    run_daily_update()