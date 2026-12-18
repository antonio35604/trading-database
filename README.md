# Trading Database

Base histórica local para seguimiento de instrumentos financieros. El proyecto descarga precios diarios principalmente desde Yahoo Finance (`yfinance`), usa Tiingo como respaldo controlado, almacena la información en SQLite (`data/trading.db`) y sincroniza un dashboard y hojas auxiliares en Google Sheets.

## Arquitectura de datos

- **Fuente principal:** Yahoo Finance mediante `yfinance` (con soporte de mapeo `ticker_yf` para símbolos con formato especial como clases de acciones o equivalentes en Yahoo).
- **Fuente de respaldo:** Tiingo, usada cuando Yahoo no devuelve datos para un ticker.
- **Base local:** SQLite, en `data/trading.db`, con tablas para instrumentos (`instruments`, incluyendo `is_sp500`, `universe` y `ticker_yf`), series diarias (`market_daily` con `market_cap`), objetivos de analistas (`analyst_price_targets`) y métricas de dividendos.
- **Exportación y dashboard:** Genera `data/market_current.csv` (con columnas `sp500` `Sí`/`No` y `universe` `SP500`/`CUSTOM`) y sincroniza la pestaña `Market_Current`, además de exportar objetivos de analistas, posiciones y dividendos a Google Sheets. La exportación de `data/market_history.csv` es opt-in (`export_history=True` en `export_current`).

## Requisitos

- Python 3.11 o superior.
- Git.
- Una cuenta y token de Tiingo para el respaldo.
- Credenciales de Google Sheets para la sincronización del dashboard y hojas complementarias.

## Configuración en Windows

Desde PowerShell, en la raíz del repositorio:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edita `.env` y sustituye `replace_with_your_tiingo_token` por tu token real. No publiques `.env`, `credentials.json` ni `token.json`.

Variables principales:

```env
TIINGO_API_TOKEN=replace_with_your_tiingo_token
TIINGO_DELAY_SECONDS=1.5
TIINGO_RETRIES=3
VALIDATE_WITH_YFINANCE=true
```

## Actualización diaria

```powershell
python -m src.daily_update
```

El flujo de actualización diaria ejecuta 5 etapas:

1. Ejecuta el pipeline de precios, `market_cap` y metadatos en SQLite, exportando `data/market_current.csv` (sin reescribir `data/market_history.csv` por defecto).
2. Verifica y actualiza precios objetivo de analistas (programado cada 15 días).
3. Verifica y actualiza métricas de dividendos (programado cada 7 días).
4. Sincroniza `Market_Current` en Google Sheets.
5. Exporta Analyst Targets, Posiciones, Dividendos, Resumen_Tickers y Screener_Entradas a Google Sheets.

También puedes usar el script de Windows:

```powershell
.\scripts\run_daily_update.ps1
```

Para exportar el histórico completo bajo demanda desde código:

```python
export_current(conn, export_history=True)
```

## Objetivos de analistas y dividendos

Para actualizar los objetivos de analistas de forma independiente:

```powershell
python -m src.analyst_targets
```

Los resultados se guardan en `analyst_price_targets` en SQLite y se sincronizan con Google Sheets junto con las métricas de dividendos y posiciones.

## Gestión de tickers y universo S&P 500

Para administrar instrumentos activos e inactivos:

```powershell
streamlit run src/ticker_manager.py
```

Desactivar un ticker establece `is_active = 0`; conserva su histórico en SQLite y evita que participe en las siguientes actualizaciones diarias. Para poblar o actualizar constituyentes del S&P 500 se cuenta con `src/seed_sp500_instruments.py` y el script auxiliar `scripts/componentes_sp500.py`.

## Estructura

- `src/market_pipeline.py`: obtención, procesamiento, `market_cap`, almacenamiento en SQLite y exportación (`market_current.csv` y `market_history.csv` opt-in).
- `src/yahoo_client.py`: descarga y consulta de precios y metadatos desde Yahoo Finance.
- `src/seed_sp500_instruments.py`: carga y actualización de instrumentos del S&P 500.
- `src/analyst_targets.py` y `src/cli_targets.py`: actualización y CLI de objetivos de analistas.
- `src/dividend_metrics.py`: cálculo y actualización de métricas de dividendos.
- `src/sync_market_sheets.py`, `src/sync_targets_sheet.py`, `src/sync_positions_sheet.py`, `src/sync_ticker_summary_sheet.py` y `src/sync_screener_sheet.py`: sincronización con Google Sheets.
- `src/ticker_balance.py` y `src/visor_balance.py`: consulta y visualización de balances/posiciones por ticker.
- `src/ticker_manager.py` y `src/ticker_manager_app.py`: interfaz Streamlit para administrar tickers.
- `src/daily_update.py`: orquesta las 5 etapas de actualización diaria y sincronización.
- `scripts/componentes_sp500.py`: extracción y exportación de componentes del S&P 500.
- `scripts/screener_entradas.py`: genera candidatos (`A_PULLBACK`, `B_REBOTE_NUEVO`, `C_CARTERA_REVISAR`) desde `market_current.csv` e `instruments`.
- `scripts/backfill_history.py`: descarga histórica por lotes en `market_daily`.
- `scripts/run_daily_update.ps1`: lanzador en PowerShell para la ejecución diaria con logs y rotación de 30 días.
- `tests/`: pruebas unitarias activas (`test_database.py`, `test_daily_update.py`, `test_sheets_sync.py`) y pruebas heredadas aisladas en `tests/legacy/`.
- `data/`: base SQLite y exportaciones CSV locales; no se publica en GitHub.

## Pruebas

Ejecuta las pruebas activas del proyecto con el intérprete del entorno virtual:

```powershell
.\.venv\Scripts\python.exe -m unittest tests/test_database.py tests/test_daily_update.py tests/test_sheets_sync.py -v
```

Las pruebas usan mocks para servicios externos y no requieren conexión a Internet ni consumen cuota de API. Las pruebas antiguas de portafolio e ingresos se encuentran en `tests/legacy/`.

## Estado y curso actual

- [x] Pipeline de precios, `market_cap` y metadatos con Yahoo Finance (`yfinance`) y respaldo en Tiingo.
- [x] Identificación de S&P 500 (`sp500` / `universe`) en `data/market_current.csv` y sincronización con `Market_Current` en Google Sheets.
- [x] Exportación opt-in de `data/market_history.csv` (`export_history=False` por defecto en `export_current`).
- [x] Flujo diario en 5 etapas incluyendo objetivos de analistas, métricas de dividendos, posiciones y Google Sheets.
- [x] Limpieza de pruebas heredadas (`tests/legacy/`) y suite activa de mercado verificada (20 pruebas en verde).
- [ ] Ampliar cobertura de pruebas unitarias a `seed_sp500_instruments.py`, `ticker_balance.py` y `visor_balance.py`.
- [ ] Descarga de fundamentales desde Alpha Vantage.
- [ ] Integración continua con GitHub Actions.