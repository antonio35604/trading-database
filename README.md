# Trading Database

Base histórica local para seguimiento de instrumentos financieros. El proyecto descarga precios diarios principalmente desde Yahoo Finance (`yfinance`), usa Tiingo como respaldo controlado, almacena la información en SQLite y sincroniza un dashboard en Google Sheets.

## Arquitectura de datos

- **Fuente principal:** Yahoo Finance mediante descargas por lotes con `yfinance`.
- **Fuente de respaldo:** Tiingo, usada solamente cuando Yahoo no devuelve datos para un ticker.
- **Base local:** SQLite, en `data/trading.db`.
- **Dashboard:** Google Sheets, actualizado desde los datos más recientes en SQLite.
- **Objetivos de analistas:** promedio, máximo, mínimo, mediana, número de analistas y recomendación, obtenidos con `yfinance`.

## Requisitos

- Python 3.11 o superior.
- Git.
- Una cuenta y token de Tiingo, necesario para el respaldo.
- Credenciales de Google Sheets para la sincronización del dashboard.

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

El proceso:

1. Obtiene los tickers activos desde SQLite.
2. Descarga precios diarios por lotes desde Yahoo Finance.
3. Usa Tiingo como respaldo para tickers sin datos en Yahoo.
4. Guarda precios, cambios diarios y metadatos en SQLite.
5. Exporta `data/market_current.csv` y `data/market_history.csv`.
6. Sincroniza el dashboard de Google Sheets.

También puedes usar el script de Windows:

```powershell
.\run_daily_update.ps1
```

## Objetivos de analistas

Para actualizar los objetivos de analistas:

```powershell
python -m src.analyst_targets
```

Los resultados se guardan en la tabla `analyst_price_targets` de SQLite y pueden exportarse a Google Sheets. Esta actualización puede ejecutarse semanalmente; no es necesario hacerlo cada día.

## Gestión de tickers

Para administrar instrumentos activos e inactivos:

```powershell
streamlit run src/ticker_manager.py
```

Desactivar un ticker establece `is_active = 0`; conserva su histórico en SQLite y evita que participe en las siguientes actualizaciones diarias.

## Estructura

- `src/pipeline.py`: obtención, procesamiento, almacenamiento y exportación de datos.
- `src/yahoo_prices.py`: descarga por lotes y extracción de precios desde Yahoo Finance.
- `src/analyst_targets.py`: actualización de objetivos y recomendaciones de analistas.
- `src/sheets_sync.py`: sincronización con Google Sheets.
- `src/ticker_manager.py`: interfaz Streamlit para administrar tickers.
- `src/daily_update.py`: orquesta la actualización diaria y la sincronización.
- `scripts/update_daily.py`: punto de entrada alternativo.
- `tests/`: pruebas unitarias de base de datos, actualización diaria y sincronización.
- `data/`: base SQLite y exportaciones CSV locales; no se publica en GitHub.

## Pruebas

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
```

Las pruebas usan mocks para Tiingo y no requieren conexión a Internet ni consumen cuota de API.

## Estado

- [x] Pipeline de precios con Yahoo Finance como fuente principal.
- [x] Respaldo con Tiingo y control de límites.
- [x] Almacenamiento histórico en SQLite.
- [x] Sincronización con Google Sheets.
- [x] Gestión de tickers activos e inactivos.
- [x] Objetivos de analistas desde Yahoo Finance.
- [ ] Descarga de fundamentales desde Alpha Vantage.
- [ ] Integración continua con GitHub Actions.
