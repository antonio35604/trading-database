# Trading Database

Base histórica local para seguimiento de instrumentos financieros. Tiingo proporciona precios diarios; Python los procesa y guarda en SQLite. yfinance se utiliza para validación y metadatos. Google Sheets será el dashboard.

## Requisitos

- Python y Git.
- Una cuenta y un token de Tiingo.

## Configuración en Windows

Desde PowerShell, en la raíz del repositorio:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edita `.env` y sustituye `replace_with_your_tiingo_token` por tu token real. No publiques `.env`.

## Actualización diaria

```powershell
.\.venv\Scripts\python.exe scripts\update_daily.py
```

El programa guarda la información histórica en `data\trading.db` y genera `data\market_current.csv` y `data\market_history.csv`.

## Estructura

- `src/pipeline.py`: obtención, procesamiento y almacenamiento.
- `scripts/update_daily.py`: punto de entrada.
- `data/`: base de datos y exportaciones locales; no se publican en GitHub.

## Estado

La sincronización automática con Google Sheets y la descarga de fundamentales desde Alpha Vantage son etapas pendientes.