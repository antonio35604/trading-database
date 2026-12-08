import sqlite3
from pathlib import Path
import pandas as pd

DB_PATH = Path(r"C:\trading_database\trading.db")
BROKER = "ALPACA_PLATA"
ACCOUNT_NO = "176940082"
PERIODO = "2026-09"


def inicializar_tablas(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS operaciones_alpaca (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            periodo TEXT NOT NULL,
            cuenta TEXT NOT NULL,
            order_id TEXT NOT NULL,
            tramo INTEGER NOT NULL DEFAULT 1,
            fecha_operacion TEXT NOT NULL,
            fecha_liquidacion TEXT,
            symbol TEXT NOT NULL,
            side TEXT NOT NULL,
            quantity REAL NOT NULL,
            price REAL NOT NULL,
            gross_amount REAL,
            commission REAL NOT NULL DEFAULT 0.0,
            net_amount REAL,
            currency TEXT NOT NULL DEFAULT 'USD',
            UNIQUE(cuenta, order_id, tramo, fecha_operacion, side, quantity)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS ingresos_alpaca (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            periodo TEXT NOT NULL,
            cuenta TEXT NOT NULL,
            fecha TEXT NOT NULL,
            entry_type TEXT NOT NULL,
            symbol TEXT,
            descripcion TEXT NOT NULL,
            net_amount REAL NOT NULL,
            currency TEXT NOT NULL DEFAULT 'USD',
            UNIQUE(cuenta, fecha, entry_type, symbol, descripcion, net_amount)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS flujos_efectivo_alpaca (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            periodo TEXT NOT NULL,
            cuenta TEXT NOT NULL,
            fecha TEXT NOT NULL,
            entry_type TEXT NOT NULL,
            referencia TEXT NOT NULL,
            net_amount REAL NOT NULL,
            currency TEXT NOT NULL DEFAULT 'USD',
            UNIQUE(cuenta, fecha, entry_type, referencia, net_amount)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS posiciones_cierre_alpaca (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            periodo TEXT NOT NULL,
            cuenta TEXT NOT NULL,
            fecha_corte TEXT NOT NULL,
            symbol TEXT NOT NULL,
            descripcion TEXT NOT NULL,
            quantity REAL NOT NULL,
            market_price REAL NOT NULL,
            market_value REAL NOT NULL,
            cost_price REAL,
            unrealized_pnl REAL,
            td_cost_basis REAL,
            UNIQUE(periodo, cuenta, symbol)
        )
    """)

    conn.commit()


# ---------------------------------------------------------------------------
# 1. INGRESOS (DIVIDENDOS, RETENCIÓN NRA Y CASH SWEEP INTEREST) — SEPT 2026
# ---------------------------------------------------------------------------
INGRESOS_SEPT_2026 = [
    (PERIODO, ACCOUNT_NO, "2026-09-08", "DIVIDEND", "WMT", "Cash DIV @ 0.2475, Pos QTY: 3.068381913, Rec Date: 2026-08-21", 0.76, "USD"),
    (PERIODO, ACCOUNT_NO, "2026-09-08", "DIV_TAX_NRA", "WMT", "DIV tax withholding on $0.76 at 10% for tax country MEX; w8w9: w8", -0.07, "USD"),
    (PERIODO, ACCOUNT_NO, "2026-09-10", "DIVIDEND", "MSFT", "Cash DIV @ 0.91, Pos QTY: 0.040945998, Rec Date: 2026-08-20", 0.04, "USD"),
    (PERIODO, ACCOUNT_NO, "2026-09-14", "DIV_TAX_NRA", "GOOG", "DIV tax withholding on $0.44 at 10% for tax country MEX; w8w9: w8", -0.04, "USD"),
    (PERIODO, ACCOUNT_NO, "2026-09-14", "DIVIDEND", "GOOG", "Cash DIV @ 0.22, Pos QTY: 1.988517614, Rec Date: 2026-09-04", 0.44, "USD"),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "INTEREST", None, "September 2026 Sweep (Webster Bank FDIC Sweep)", 0.21, "USD"),
]


# ---------------------------------------------------------------------------
# 2. DEPÓSITOS / RETIROS / AJUSTES DE EFECTIVO — SEPT 2026
# ---------------------------------------------------------------------------
FLUJOS_EFECTIVO_SEPT_2026 = [
    (PERIODO, ACCOUNT_NO, "2026-09-01", "JOURNAL_ENTRY_CASH", "4cae33af-86b2-5a34-872d-6c151bc89cfc", 12.21, "USD"),
    (PERIODO, ACCOUNT_NO, "2026-09-18", "JOURNAL_ENTRY_CASH", "a2d99d8e-bc83-4581-946f-4bdd4442d6b6", -890.00, "USD"),
    (PERIODO, ACCOUNT_NO, "2026-09-21", "JOURNAL_ENTRY_CASH", "710bbf96-f761-43fa-9579-936551217220", -2234.00, "USD"),
]


# ---------------------------------------------------------------------------
# 3. OPERACIONES EJECUTADAS (BLOQUE 17 AL 30 DE SEPTIEMBRE 2026)
#    Tupla: (periodo, cuenta, order_id, tramo, fecha_op, fecha_liq, symbol,
#            side, quantity, price, gross_amount, commission, net_amount, currency)
# ---------------------------------------------------------------------------
OPERACIONES_17_A_30_SEPT_2026 = [
    # 17 de septiembre de 2026 (Settle: 2026-09-18)
    (PERIODO, ACCOUNT_NO, "182f1486-69d3-451d-be5d-d3431cf6800a", 1, "2026-09-17", "2026-09-18", "CSCO", "sell", 1.0, 111.132000, 111.13, -0.38, 110.75, "USD"),
    (PERIODO, ACCOUNT_NO, "182f1486-69d3-451d-be5d-d3431cf6800a", 2, "2026-09-17", "2026-09-18", "CSCO", "sell", 0.8, 111.132000, 88.91, -0.31, 88.60, "USD"),
    (PERIODO, ACCOUNT_NO, "267d67ca-31d3-4a48-92a3-a2f31cedb6a7", 1, "2026-09-17", "2026-09-18", "MTZ", "buy", 0.004790793, 208.733700, -1.00, -0.01, -1.01, "USD"),
    (PERIODO, ACCOUNT_NO, "3033c566-6467-4f16-8bcc-8b103fd67f4c", 1, "2026-09-17", "2026-09-18", "ASML", "sell", 0.0628, 1629.066000, 102.31, -0.35, 101.96, "USD"),
    (PERIODO, ACCOUNT_NO, "36e2048d-fe69-4e7b-bf26-bdb5c02c9cde", 1, "2026-09-17", "2026-09-18", "DKNG", "buy", 0.044385855, 22.529700, -1.00, -0.01, -1.01, "USD"),
    (PERIODO, ACCOUNT_NO, "38ee9f67-ab19-44ef-82ed-70f3087b2961", 1, "2026-09-17", "2026-09-18", "TMUS", "buy", 0.00599889, 166.697500, -1.00, -0.01, -1.01, "USD"),
    (PERIODO, ACCOUNT_NO, "3d7aba31-e498-46ba-bbab-f26cbec08830", 1, "2026-09-17", "2026-09-18", "EYPT", "sell", 2.0, 3.865000, 7.73, -0.02, 7.71, "USD"),
    (PERIODO, ACCOUNT_NO, "3d7aba31-e498-46ba-bbab-f26cbec08830", 2, "2026-09-17", "2026-09-18", "EYPT", "sell", 0.6, 3.865000, 2.32, -0.01, 2.31, "USD"),
    (PERIODO, ACCOUNT_NO, "5ed50887-ce9a-4862-9a02-89fd44986a53", 1, "2026-09-17", "2026-09-18", "NFLX", "buy", 0.265399824, 75.358000, -20.00, -0.07, -20.07, "USD"),
    (PERIODO, ACCOUNT_NO, "711d56ba-f9cf-4a8c-b35d-9fafb0d89b79", 1, "2026-09-17", "2026-09-18", "AVGO", "sell", 0.288, 349.208000, 100.57, -0.35, 100.22, "USD"),
    (PERIODO, ACCOUNT_NO, "82229505-35e9-4e46-80ed-10e0943f8846", 1, "2026-09-17", "2026-09-18", "ORCL", "sell", 1.0, 149.032500, 149.03, -0.52, 148.51, "USD"),
    (PERIODO, ACCOUNT_NO, "82229505-35e9-4e46-80ed-10e0943f8846", 2, "2026-09-17", "2026-09-18", "ORCL", "sell", 0.05, 149.032500, 7.45, -0.02, 7.43, "USD"),
    (PERIODO, ACCOUNT_NO, "8ac6b68c-3e9f-45b8-870f-4a6e098a26c7", 1, "2026-09-17", "2026-09-18", "EYPT", "sell", 11.0, 3.895100, 42.85, -0.14, 42.71, "USD"),
    (PERIODO, ACCOUNT_NO, "8ac6b68c-3e9f-45b8-870f-4a6e098a26c7", 2, "2026-09-17", "2026-09-18", "EYPT", "sell", 0.8, 3.895100, 3.12, -0.01, 3.11, "USD"),
    (PERIODO, ACCOUNT_NO, "994cd20e-2b8a-46b2-9034-0cd3786f2e07", 1, "2026-09-17", "2026-09-18", "TSLA", "sell", 0.138, 372.446000, 51.40, -0.17, 51.23, "USD"),
    (PERIODO, ACCOUNT_NO, "adc22a54-b41d-4b73-ae87-4a01e8613dd7", 1, "2026-09-17", "2026-09-18", "EYPT", "buy", 1.0, 3.785000, -3.79, -0.01, -3.80, "USD"),
    (PERIODO, ACCOUNT_NO, "adc22a54-b41d-4b73-ae87-4a01e8613dd7", 2, "2026-09-17", "2026-09-18", "EYPT", "buy", 1.640686922, 3.785000, -6.21, -0.02, -6.23, "USD"),
    (PERIODO, ACCOUNT_NO, "b28ca9c8-a670-4b01-93d1-9a1c1d1999d4", 1, "2026-09-17", "2026-09-18", "SNDK", "sell", 0.032, 1593.268000, 50.98, -0.17, 50.81, "USD"),
    (PERIODO, ACCOUNT_NO, "b8cebd8d-f0cf-4b3f-b6c9-3ef270eec2f1", 1, "2026-09-17", "2026-09-18", "TTAN", "buy", 0.018382792, 54.398700, -1.00, -0.01, -1.01, "USD"),
    (PERIODO, ACCOUNT_NO, "e9dbebbc-1c9f-42b7-998c-f46b3070abf7", 1, "2026-09-17", "2026-09-18", "CSCO", "sell", 0.01, 111.176000, 1.11, -0.01, 1.10, "USD"),
    (PERIODO, ACCOUNT_NO, "fc7b8116-c529-4543-b172-715f99a9f4d7", 1, "2026-09-17", "2026-09-18", "TSM", "sell", 0.119, 426.122000, 50.71, -0.17, 50.54, "USD"),

    # 18 de septiembre de 2026 (Settle: 2026-09-21)
    (PERIODO, ACCOUNT_NO, "275827f0-fcc4-420a-94ab-eb69baa92f1c", 1, "2026-09-18", "2026-09-21", "LLY", "sell", 0.580711979, 1145.146000, 665.00, -2.32, 662.68, "USD"),
    (PERIODO, ACCOUNT_NO, "2c9b66df-7cfd-48ac-b04d-af73ef64b09d", 1, "2026-09-18", "2026-09-21", "DKNG", "buy", 0.224941515, 22.228000, -5.00, -0.01, -5.01, "USD"),
    (PERIODO, ACCOUNT_NO, "3deb7846-fae2-4497-8f24-9af14790aaff", 1, "2026-09-18", "2026-09-21", "CSCO", "buy", 0.184318206, 108.508000, -20.00, -0.07, -20.07, "USD"),
    (PERIODO, ACCOUNT_NO, "40fd1214-1e70-4dbc-99e1-7e7681fa6a2e", 1, "2026-09-18", "2026-09-21", "PYPL", "buy", 0.946826238, 52.808000, -50.00, -0.17, -50.17, "USD"),
    (PERIODO, ACCOUNT_NO, "63ca61d2-4cf9-47d5-b4f6-00107dd9e694", 1, "2026-09-18", "2026-09-21", "SAP", "buy", 0.238149672, 209.952000, -50.00, -0.17, -50.17, "USD"),
    (PERIODO, ACCOUNT_NO, "79922ea4-4fa9-40df-81d6-986a62d0d906", 1, "2026-09-18", "2026-09-21", "APP", "buy", 0.160561064, 311.408000, -50.00, -0.17, -50.17, "USD"),
    (PERIODO, ACCOUNT_NO, "7b0a9dc4-fdf5-471a-b3d4-d81d3c20c80f", 1, "2026-09-18", "2026-09-21", "MA", "buy", 0.176563647, 566.368000, -100.00, -0.35, -100.35, "USD"),
    (PERIODO, ACCOUNT_NO, "7b6e8d30-71df-4abe-b609-34040100fd77", 1, "2026-09-18", "2026-09-21", "ARWR", "buy", 0.07434502, 67.254000, -5.00, -0.01, -5.01, "USD"),
    (PERIODO, ACCOUNT_NO, "92fed6ae-c886-43cc-b62f-7f1511cd749b", 1, "2026-09-18", "2026-09-21", "OPEN", "buy", 37.0, 2.576700, -95.34, -0.33, -95.67, "USD"),
    (PERIODO, ACCOUNT_NO, "92fed6ae-c886-43cc-b62f-7f1511cd749b", 2, "2026-09-18", "2026-09-21", "OPEN", "buy", 1.808514766, 2.576700, -4.66, -0.01, -4.67, "USD"),
    (PERIODO, ACCOUNT_NO, "9aa38e26-669e-4bf2-88e6-1c4fd94743cf", 1, "2026-09-18", "2026-09-21", "BABA", "sell", 3.0, 113.699800, 341.10, -1.19, 339.91, "USD"),
    (PERIODO, ACCOUNT_NO, "9aa38e26-669e-4bf2-88e6-1c4fd94743cf", 2, "2026-09-18", "2026-09-21", "BABA", "sell", 1.459105468, 113.699800, 165.90, -0.58, 165.32, "USD"),
    (PERIODO, ACCOUNT_NO, "b864eb6f-2f8c-4b9e-a401-345cb0f79346", 1, "2026-09-18", "2026-09-21", "KLAR", "buy", 2.0, 13.836700, -27.67, -0.09, -27.76, "USD"),
    (PERIODO, ACCOUNT_NO, "b864eb6f-2f8c-4b9e-a401-345cb0f79346", 2, "2026-09-18", "2026-09-21", "KLAR", "buy", 1.613824105, 13.836700, -22.33, -0.07, -22.40, "USD"),
    (PERIODO, ACCOUNT_NO, "bfef2122-a8f2-4dd6-9d72-11f0b17d66b7", 1, "2026-09-18", "2026-09-21", "WDC", "sell", 0.118, 429.814000, 50.72, -0.17, 50.55, "USD"),
    (PERIODO, ACCOUNT_NO, "bff8c23e-6f8c-4466-9060-fd2be7cf4d9d", 1, "2026-09-18", "2026-09-21", "NFLX", "buy", 1.392602495, 71.808000, -100.00, -0.35, -100.35, "USD"),
    (PERIODO, ACCOUNT_NO, "c4724e14-f2d6-4b47-8de7-06a2ef54fbaa", 1, "2026-09-18", "2026-09-21", "BABA", "sell", 13.0, 113.570300, 1476.41, -5.16, 1471.25, "USD"),
    (PERIODO, ACCOUNT_NO, "c4724e14-f2d6-4b47-8de7-06a2ef54fbaa", 2, "2026-09-18", "2026-09-21", "BABA", "sell", 1.08822465, 113.570300, 123.59, -0.43, 123.16, "USD"),
    (PERIODO, ACCOUNT_NO, "dfeb7c8d-0ef2-4e37-89bb-541df4d7da19", 1, "2026-09-18", "2026-09-21", "KLAC", "sell", 0.59, 170.964000, 100.87, -0.35, 100.52, "USD"),
    (PERIODO, ACCOUNT_NO, "e91cb214-bd88-46a5-863b-ed61f8927b5e", 1, "2026-09-18", "2026-09-21", "MBLY", "buy", 17.0, 7.956700, -135.26, -0.47, -135.73, "USD"),
    (PERIODO, ACCOUNT_NO, "e91cb214-bd88-46a5-863b-ed61f8927b5e", 2, "2026-09-18", "2026-09-21", "MBLY", "buy", 1.852526801, 7.956700, -14.74, -0.05, -14.79, "USD"),

    # 21 de septiembre de 2026 (Settle: 2026-09-22)
    (PERIODO, ACCOUNT_NO, "10640cd1-292b-4725-b4b6-3bd2a0c3d79f", 1, "2026-09-21", "2026-09-22", "DKNG", "buy", 0.228665508, 21.866000, -5.00, -0.01, -5.01, "USD"),
    (PERIODO, ACCOUNT_NO, "26cb577a-0a26-4680-b755-787ea1454cb2", 1, "2026-09-21", "2026-09-22", "OPEN", "sell", 69.0, 2.720000, 187.68, -0.65, 187.03, "USD"),
    (PERIODO, ACCOUNT_NO, "272184f6-cce3-45cf-91b0-76e88d80ea14", 1, "2026-09-21", "2026-09-22", "NFLX", "sell", 1.0, 73.683300, 73.68, -0.25, 73.43, "USD"),
    (PERIODO, ACCOUNT_NO, "272184f6-cce3-45cf-91b0-76e88d80ea14", 2, "2026-09-21", "2026-09-22", "NFLX", "sell", 0.78, 73.683300, 57.47, -0.20, 57.27, "USD"),
    (PERIODO, ACCOUNT_NO, "4a1a5c77-419a-48cb-a993-fae284c6122b", 1, "2026-09-21", "2026-09-22", "V", "buy", 0.027215031, 367.444000, -10.00, -0.03, -10.03, "USD"),
    (PERIODO, ACCOUNT_NO, "4e9f6fb8-ccc8-493c-b80a-8ef0bf0d4aec", 1, "2026-09-21", "2026-09-22", "APP", "sell", 0.16, 322.984000, 51.68, -0.18, 51.50, "USD"),
    (PERIODO, ACCOUNT_NO, "56737d11-b222-489b-9f62-b834fe0637c7", 1, "2026-09-21", "2026-09-22", "TMUS", "buy", 0.060722353, 164.684000, -10.00, -0.03, -10.03, "USD"),
    (PERIODO, ACCOUNT_NO, "71546b9d-d36c-4269-8bba-adcd00fabfc7", 1, "2026-09-21", "2026-09-22", "KLAR", "buy", 1.0, 13.706700, -13.71, -0.04, -13.75, "USD"),
    (PERIODO, ACCOUNT_NO, "71546b9d-d36c-4269-8bba-adcd00fabfc7", 2, "2026-09-21", "2026-09-22", "KLAR", "buy", 1.918040082, 13.706700, -26.29, -0.09, -26.38, "USD"),
    (PERIODO, ACCOUNT_NO, "76f2fce4-0f2c-4b26-a46e-11a597cac3ec", 1, "2026-09-21", "2026-09-22", "ARWR", "buy", 0.073920756, 67.640000, -5.00, -0.01, -5.01, "USD"),
    (PERIODO, ACCOUNT_NO, "7ac8801d-0305-486c-ac62-572d7e21111b", 1, "2026-09-21", "2026-09-22", "AMZN", "sell", 0.59, 259.394000, 153.04, -0.53, 152.51, "USD"),
    (PERIODO, ACCOUNT_NO, "829787c1-56e0-4139-998e-aab4f80ee1df", 1, "2026-09-21", "2026-09-22", "BABA", "sell", 4.0, 115.916500, 463.67, -1.62, 462.05, "USD"),
    (PERIODO, ACCOUNT_NO, "829787c1-56e0-4139-998e-aab4f80ee1df", 2, "2026-09-21", "2026-09-22", "BABA", "sell", 0.35, 115.916500, 40.57, -0.14, 40.43, "USD"),
    (PERIODO, ACCOUNT_NO, "85467338-5708-489e-b85e-2c9439b32751", 1, "2026-09-21", "2026-09-22", "LLY", "sell", 0.433, 1163.250000, 503.69, -1.76, 501.93, "USD"),

    # 22 de septiembre de 2026 (Settle: 2026-09-23)
    (PERIODO, ACCOUNT_NO, "14839949-434f-4737-afac-c0530bf55549", 1, "2026-09-22", "2026-09-23", "CSCO", "buy", 0.951782688, 105.066000, -100.00, -0.35, -100.35, "USD"),
    (PERIODO, ACCOUNT_NO, "1a4c5c13-97df-4d4f-951d-7306a0b2015f", 1, "2026-09-22", "2026-09-23", "AMP", "buy", 0.098866593, 505.732000, -50.00, -0.17, -50.17, "USD"),
    (PERIODO, ACCOUNT_NO, "1d5c152e-8823-4bb2-a2dc-be902d636312", 1, "2026-09-22", "2026-09-23", "COST", "buy", 0.167112299, 897.600000, -150.00, -0.52, -150.52, "USD"),
    (PERIODO, ACCOUNT_NO, "53d1e55b-f459-47db-ad0b-9eb218778496", 1, "2026-09-22", "2026-09-23", "ARWR", "sell", 0.19, 71.658000, 13.62, -0.04, 13.58, "USD"),
    (PERIODO, ACCOUNT_NO, "5a94e3cb-1273-4759-a6a8-21dc127b36c6", 1, "2026-09-22", "2026-09-23", "GEN", "buy", 2.0, 26.989900, -53.98, -0.18, -54.16, "USD"),
    (PERIODO, ACCOUNT_NO, "5a94e3cb-1273-4759-a6a8-21dc127b36c6", 2, "2026-09-22", "2026-09-23", "GEN", "buy", 1.705082271, 26.989900, -46.02, -0.16, -46.18, "USD"),
    (PERIODO, ACCOUNT_NO, "74214cd1-50eb-4de1-ae63-06fddead7454", 1, "2026-09-22", "2026-09-23", "LPLA", "buy", 0.162491712, 307.708000, -50.00, -0.17, -50.17, "USD"),
    (PERIODO, ACCOUNT_NO, "76e0d1d2-6243-44f1-b6b9-2765491ab89d", 1, "2026-09-22", "2026-09-23", "MA", "buy", 0.541270036, 554.252000, -300.00, -1.05, -301.05, "USD"),
    (PERIODO, ACCOUNT_NO, "8a93d7f3-ee75-4718-b7df-df6481fa572f", 1, "2026-09-22", "2026-09-23", "V", "buy", 0.137450998, 363.766000, -50.00, -0.17, -50.17, "USD"),
    (PERIODO, ACCOUNT_NO, "93f8e9f1-41d2-40b9-825f-d118c8a963cc", 1, "2026-09-22", "2026-09-23", "LPLA", "buy", 0.161962204, 308.714000, -50.00, -0.17, -50.17, "USD"),
    (PERIODO, ACCOUNT_NO, "a18be326-c680-4fae-b3e7-5632913e2ea0", 1, "2026-09-22", "2026-09-23", "SCHW", "buy", 1.001161347, 99.884000, -100.00, -0.35, -100.35, "USD"),
    (PERIODO, ACCOUNT_NO, "aa3cf1a8-4d7e-4cad-8346-675351be90a6", 1, "2026-09-22", "2026-09-23", "SAP", "buy", 0.238440408, 209.696000, -50.00, -0.17, -50.17, "USD"),
    (PERIODO, ACCOUNT_NO, "b1876ec9-45e5-43df-87fc-773db3e84ad8", 1, "2026-09-22", "2026-09-23", "TMUS", "buy", 0.185169182, 162.014000, -30.00, -0.10, -30.10, "USD"),
    (PERIODO, ACCOUNT_NO, "d5680a71-c920-492f-b4a0-954dd70aa11b", 1, "2026-09-22", "2026-09-23", "TMUS", "buy", 0.122252377, 163.596000, -20.00, -0.07, -20.07, "USD"),
    (PERIODO, ACCOUNT_NO, "dc9bdce6-4b76-4ea4-821c-2bf78db24036", 1, "2026-09-22", "2026-09-23", "NOW", "buy", 0.366005416, 136.610000, -50.00, -0.17, -50.17, "USD"),
    (PERIODO, ACCOUNT_NO, "e924fab3-e6fd-4aec-9a1f-b4ad107f0cfb", 1, "2026-09-22", "2026-09-23", "MBLY", "buy", 24.0, 7.836700, -188.08, -0.65, -188.73, "USD"),
    (PERIODO, ACCOUNT_NO, "e924fab3-e6fd-4aec-9a1f-b4ad107f0cfb", 2, "2026-09-22", "2026-09-23", "MBLY", "buy", 1.5210484, 7.836700, -11.92, -0.04, -11.96, "USD"),
    (PERIODO, ACCOUNT_NO, "fc1ce408-b63c-4607-aa90-1c75b8fcb150", 1, "2026-09-22", "2026-09-23", "MSFT", "buy", 0.100632373, 496.858000, -50.00, -0.17, -50.17, "USD"),

    # 23 de septiembre de 2026 (Settle: 2026-09-24)
    (PERIODO, ACCOUNT_NO, "4768ebb0-cae3-4ee3-bd2a-32e9265b5c58", 1, "2026-09-23", "2026-09-24", "ASND", "buy", 0.042875763, 233.232000, -10.00, -0.03, -10.03, "USD"),
    (PERIODO, ACCOUNT_NO, "4860b15f-ab1c-4760-99d1-07bbdd97d406", 1, "2026-09-23", "2026-09-24", "BABA", "buy", 0.901079493, 110.978000, -100.00, -0.35, -100.35, "USD"),
    (PERIODO, ACCOUNT_NO, "4ab35396-35eb-4282-9373-b675658dcf78", 1, "2026-09-23", "2026-09-24", "LPLA", "sell", 0.324, 314.530000, 101.91, -0.35, 101.56, "USD"),
    (PERIODO, ACCOUNT_NO, "5e1f156c-7c88-4ca0-882d-04c583d849b7", 1, "2026-09-23", "2026-09-24", "DKNG", "buy", 0.472188119, 21.178000, -10.00, -0.03, -10.03, "USD"),
    (PERIODO, ACCOUNT_NO, "75c70c73-b11d-4e7f-aa2d-7b9cb43bf301", 1, "2026-09-23", "2026-09-24", "WING", "buy", 0.100512614, 99.490000, -10.00, -0.03, -10.03, "USD"),
    (PERIODO, ACCOUNT_NO, "9461a667-b498-4b81-9c32-c23abd656e26", 1, "2026-09-23", "2026-09-24", "SCHW", "sell", 1.0, 101.040000, 101.04, -0.35, 100.69, "USD"),
    (PERIODO, ACCOUNT_NO, "a6836d02-3778-4907-ac58-ea4e18b27689", 1, "2026-09-23", "2026-09-24", "DKNG", "buy", 0.471965263, 21.188000, -10.00, -0.03, -10.03, "USD"),
    (PERIODO, ACCOUNT_NO, "dbe09afd-50ac-4ed9-b638-3e6b633656fa", 1, "2026-09-23", "2026-09-24", "PYPL", "buy", 0.384423173, 52.026000, -20.00, -0.07, -20.07, "USD"),
    (PERIODO, ACCOUNT_NO, "e6f0338a-00a6-43bb-810b-7a7688bb3dc9", 1, "2026-09-23", "2026-09-24", "OPEN", "buy", 18.0, 2.608100, -46.95, -0.16, -47.11, "USD"),
    (PERIODO, ACCOUNT_NO, "e6f0338a-00a6-43bb-810b-7a7688bb3dc9", 2, "2026-09-23", "2026-09-24", "OPEN", "buy", 1.169433687, 2.608100, -3.05, -0.01, -3.06, "USD"),
    (PERIODO, ACCOUNT_NO, "eac1d7c3-760f-4f38-848a-3ad8e3d5bf7b", 1, "2026-09-23", "2026-09-24", "KLAR", "buy", 6.0, 13.018100, -78.11, -0.27, -78.38, "USD"),
    (PERIODO, ACCOUNT_NO, "eac1d7c3-760f-4f38-848a-3ad8e3d5bf7b", 2, "2026-09-23", "2026-09-24", "KLAR", "buy", 1.681504981, 13.018100, -21.89, -0.07, -21.96, "USD"),

    # 24 de septiembre de 2026 (Settle: 2026-09-25)
    (PERIODO, ACCOUNT_NO, "13076eba-d7ca-426b-8cf0-75f6cbc6355a", 1, "2026-09-24", "2026-09-25", "DKNG", "buy", 1.435544071, 20.898000, -30.00, -0.10, -30.10, "USD"),
    (PERIODO, ACCOUNT_NO, "16e4f592-f03b-4a27-8ca6-05e85ee078cf", 1, "2026-09-24", "2026-09-25", "KLAR", "buy", 6.0, 12.847600, -77.09, -0.26, -77.35, "USD"),
    (PERIODO, ACCOUNT_NO, "16e4f592-f03b-4a27-8ca6-05e85ee078cf", 2, "2026-09-24", "2026-09-25", "KLAR", "buy", 1.783212428, 12.847600, -22.91, -0.08, -22.99, "USD"),
    (PERIODO, ACCOUNT_NO, "1aaf9b5c-3410-4226-9cac-00a8e495068c", 1, "2026-09-24", "2026-09-25", "WING", "buy", 0.10197838, 98.060000, -10.00, -0.03, -10.03, "USD"),
    (PERIODO, ACCOUNT_NO, "33a3fa08-b34c-4ca7-a88a-1e3306cc8868", 1, "2026-09-24", "2026-09-25", "NFLX", "buy", 0.700397825, 71.388000, -50.00, -0.17, -50.17, "USD"),
    (PERIODO, ACCOUNT_NO, "3ae7cfcb-08f8-4191-b6a0-ff1f2e030a23", 1, "2026-09-24", "2026-09-25", "SCHW", "buy", 0.202511138, 98.760000, -20.00, -0.07, -20.07, "USD"),
    (PERIODO, ACCOUNT_NO, "3efe2033-53c0-4143-bc7e-a34aa506d539", 1, "2026-09-24", "2026-09-25", "ASND", "buy", 0.088952935, 224.838000, -20.00, -0.07, -20.07, "USD"),
    (PERIODO, ACCOUNT_NO, "43702d62-2a9b-4235-bdbd-d0d2f12ac023", 1, "2026-09-24", "2026-09-25", "GEN", "buy", 1.540950766, 25.958000, -40.00, -0.14, -40.14, "USD"),
    (PERIODO, ACCOUNT_NO, "44f45d68-2a58-4cb2-8cf8-d9bfb6c793fc", 1, "2026-09-24", "2026-09-25", "EYPT", "buy", 12.0, 3.593500, -43.12, -0.15, -43.27, "USD"),
    (PERIODO, ACCOUNT_NO, "44f45d68-2a58-4cb2-8cf8-d9bfb6c793fc", 2, "2026-09-24", "2026-09-25", "EYPT", "buy", 1.914567969, 3.593500, -6.88, -0.02, -6.90, "USD"),
    (PERIODO, ACCOUNT_NO, "4bb70a51-9802-4913-b001-cc47cc3ccedc", 1, "2026-09-24", "2026-09-25", "MA", "sell", 0.85, 566.732000, 481.72, -1.68, 480.04, "USD"),
    (PERIODO, ACCOUNT_NO, "78a28ccf-d776-45fd-adb8-e5e44af40155", 1, "2026-09-24", "2026-09-25", "ARWR", "buy", 0.300978179, 66.450000, -20.00, -0.07, -20.07, "USD"),
    (PERIODO, ACCOUNT_NO, "808e0c30-a2cc-459e-8aa8-01322f186c04", 1, "2026-09-24", "2026-09-25", "EYPT", "sell", 13.0, 3.681500, 47.86, -0.16, 47.70, "USD"),
    (PERIODO, ACCOUNT_NO, "808e0c30-a2cc-459e-8aa8-01322f186c04", 2, "2026-09-24", "2026-09-25", "EYPT", "sell", 0.8, 3.681500, 2.95, -0.01, 2.94, "USD"),
    (PERIODO, ACCOUNT_NO, "88dc9af6-a505-48b3-bd33-2be116621335", 1, "2026-09-24", "2026-09-25", "GEN", "buy", 3.0, 23.816700, -71.45, -0.25, -71.70, "USD"),
    (PERIODO, ACCOUNT_NO, "88dc9af6-a505-48b3-bd33-2be116621335", 2, "2026-09-24", "2026-09-25", "GEN", "buy", 1.1987387, 23.816700, -28.55, -0.09, -28.64, "USD"),
    (PERIODO, ACCOUNT_NO, "8c98f0af-da2f-4be9-ab12-c0e578797a9b", 1, "2026-09-24", "2026-09-25", "AMZN", "sell", 0.205, 250.140000, 51.28, -0.17, 51.11, "USD"),
    (PERIODO, ACCOUNT_NO, "93c9b03a-626f-4c45-a0ef-5d0d2a888317", 1, "2026-09-24", "2026-09-25", "LPLA", "buy", 0.066532714, 300.604000, -20.00, -0.07, -20.07, "USD"),
    (PERIODO, ACCOUNT_NO, "97db3672-1e20-4067-9de2-d637aa1e677a", 1, "2026-09-24", "2026-09-25", "ORCL", "buy", 0.369461768, 135.332000, -50.00, -0.17, -50.17, "USD"),
    (PERIODO, ACCOUNT_NO, "9e5fb5f4-be77-45a4-9d77-c8d7044e20f0", 1, "2026-09-24", "2026-09-25", "ORCL", "sell", 0.37, 140.038000, 51.81, -0.18, 51.63, "USD"),
    (PERIODO, ACCOUNT_NO, "a56e2887-246d-406a-866a-28de7d6a2a0b", 1, "2026-09-24", "2026-09-25", "AMP", "buy", 0.103651002, 482.388000, -50.00, -0.17, -50.17, "USD"),
    (PERIODO, ACCOUNT_NO, "abdb266e-9ec6-460f-95ba-9c21b16f2f71", 1, "2026-09-24", "2026-09-25", "AMZN", "buy", 0.203480327, 245.724000, -50.00, -0.17, -50.17, "USD"),
    (PERIODO, ACCOUNT_NO, "be6f8e65-4aa9-4915-ba51-51e32caa128d", 1, "2026-09-24", "2026-09-25", "GEN", "buy", 0.771069473, 25.938000, -20.00, -0.07, -20.07, "USD"),

    # 25 de septiembre de 2026 (Settle: 2026-09-28)
    (PERIODO, ACCOUNT_NO, "2faa3338-412f-4e90-ac7a-1bedc71664f6", 1, "2026-09-25", "2026-09-28", "DKNG", "buy", 1.036895674, 20.436000, -21.19, -0.07, -21.26, "USD"),
    (PERIODO, ACCOUNT_NO, "3232aa78-cbce-400f-8022-e5001668d13f", 1, "2026-09-25", "2026-09-28", "WING", "buy", 0.205406293, 97.368000, -20.00, -0.07, -20.07, "USD"),
    (PERIODO, ACCOUNT_NO, "362f35cb-cee2-4017-b804-91f5e39d141b", 1, "2026-09-25", "2026-09-28", "MSFT", "sell", 0.182, 516.834000, 94.06, -0.32, 93.74, "USD"),
    (PERIODO, ACCOUNT_NO, "469e0e75-838d-4004-9069-d027c6d2b5a2", 1, "2026-09-25", "2026-09-28", "SPCX", "buy", 0.068252863, 146.514000, -10.00, -0.03, -10.03, "USD"),
    (PERIODO, ACCOUNT_NO, "490243c4-0f3d-4eb1-bdbb-ce799d85ca73", 1, "2026-09-25", "2026-09-28", "GEN", "buy", 4.0, 22.215000, -88.86, -0.31, -89.17, "USD"),
    (PERIODO, ACCOUNT_NO, "490243c4-0f3d-4eb1-bdbb-ce799d85ca73", 2, "2026-09-25", "2026-09-28", "GEN", "buy", 1.509790681, 22.215000, -33.54, -0.11, -33.65, "USD"),
    (PERIODO, ACCOUNT_NO, "498350ba-7bb8-41ec-9cc3-c4188acfd800", 1, "2026-09-25", "2026-09-28", "GEN", "buy", 5.0, 22.258500, -111.29, -0.38, -111.67, "USD"),
    (PERIODO, ACCOUNT_NO, "498350ba-7bb8-41ec-9cc3-c4188acfd800", 2, "2026-09-25", "2026-09-28", "GEN", "buy", 1.567940337, 22.258500, -34.90, -0.12, -35.02, "USD"),
    (PERIODO, ACCOUNT_NO, "9d5f6571-cee5-4266-a53d-6834813eba47", 1, "2026-09-25", "2026-09-28", "PYPL", "sell", 1.0, 54.825000, 54.83, -0.19, 54.64, "USD"),
    (PERIODO, ACCOUNT_NO, "9d5f6571-cee5-4266-a53d-6834813eba47", 2, "2026-09-25", "2026-09-28", "PYPL", "sell", 0.52, 54.825000, 28.51, -0.09, 28.42, "USD"),
    (PERIODO, ACCOUNT_NO, "c2b658ab-2c83-4ce2-8e63-585cfa612b79", 1, "2026-09-25", "2026-09-28", "SPCX", "buy", 0.05395926, 148.260000, -8.00, -0.02, -8.02, "USD"),
    (PERIODO, ACCOUNT_NO, "dfb1fd4d-a96b-48f3-863f-5c40b3500ad9", 1, "2026-09-25", "2026-09-28", "MA", "sell", 0.006, 568.504000, 3.41, -0.01, 3.40, "USD"),
    (PERIODO, ACCOUNT_NO, "eb35cf17-a980-47ba-ac75-148dfa3e98ad", 1, "2026-09-25", "2026-09-28", "LPLA", "sell", 0.066, 312.726000, 20.64, -0.07, 20.57, "USD"),
    (PERIODO, ACCOUNT_NO, "fb28e80a-7080-4a5c-9436-33a342c5bba4", 1, "2026-09-25", "2026-09-28", "CSCO", "sell", 1.0, 107.910000, 107.91, -0.37, 107.54, "USD"),
    (PERIODO, ACCOUNT_NO, "fb28e80a-7080-4a5c-9436-33a342c5bba4", 2, "2026-09-25", "2026-09-28", "CSCO", "sell", 0.142, 107.910000, 15.32, -0.05, 15.27, "USD"),
    (PERIODO, ACCOUNT_NO, "fbef6623-e70d-428c-ae04-a48dd7c13d13", 1, "2026-09-25", "2026-09-28", "DKNG", "sell", 3.0, 21.956200, 65.87, -0.23, 65.64, "USD"),
    (PERIODO, ACCOUNT_NO, "fbef6623-e70d-428c-ae04-a48dd7c13d13", 2, "2026-09-25", "2026-09-28", "DKNG", "sell", 0.91, 21.956200, 19.98, -0.06, 19.92, "USD"),

    # 28 de septiembre de 2026 (Settle: 2026-09-29)
    (PERIODO, ACCOUNT_NO, "13bc6c68-1534-41ea-a463-24668fb5ce4f", 1, "2026-09-28", "2026-09-29", "TMUS", "sell", 0.37, 165.860000, 61.37, -0.21, 61.16, "USD"),
    (PERIODO, ACCOUNT_NO, "1f34d360-b1ed-419c-95e2-13e193d24b8c", 1, "2026-09-28", "2026-09-29", "WING", "sell", 0.41, 100.196000, 41.08, -0.14, 40.94, "USD"),
    (PERIODO, ACCOUNT_NO, "2acf3757-4b20-42f6-87ec-8bdd36784768", 1, "2026-09-28", "2026-09-29", "NOW", "buy", 0.311650218, 130.916000, -40.80, -0.14, -40.94, "USD"),
    (PERIODO, ACCOUNT_NO, "4cb60629-c32b-423e-aeab-dc92fe606fc7", 1, "2026-09-28", "2026-09-29", "APP", "buy", 0.032267848, 309.906000, -10.00, -0.03, -10.03, "USD"),
    (PERIODO, ACCOUNT_NO, "50270ae0-ec95-4c2e-ba75-69addd457780", 1, "2026-09-28", "2026-09-29", "GEN", "buy", 22.0, 20.986700, -461.71, -1.61, -463.32, "USD"),
    (PERIODO, ACCOUNT_NO, "50270ae0-ec95-4c2e-ba75-69addd457780", 2, "2026-09-28", "2026-09-29", "GEN", "buy", 1.598155021, 20.986700, -33.54, -0.11, -33.65, "USD"),
    (PERIODO, ACCOUNT_NO, "59e2212a-82b2-4af9-8d8c-5e3bfe93b81a", 1, "2026-09-28", "2026-09-29", "NOW", "buy", 0.460860415, 131.146000, -60.44, -0.21, -60.65, "USD"),
    (PERIODO, ACCOUNT_NO, "a1bc5325-7105-4637-b623-df083d26c18d", 1, "2026-09-28", "2026-09-29", "COST", "sell", 0.536, 930.430000, 498.71, -1.74, 496.97, "USD"),
    (PERIODO, ACCOUNT_NO, "a7f6798c-1518-447d-b978-0c1dce9eef71", 1, "2026-09-28", "2026-09-29", "MBLY", "buy", 11.0, 7.819900, -86.02, -0.30, -86.32, "USD"),
    (PERIODO, ACCOUNT_NO, "a7f6798c-1518-447d-b978-0c1dce9eef71", 2, "2026-09-28", "2026-09-29", "MBLY", "buy", 1.787746646, 7.819900, -13.98, -0.04, -14.02, "USD"),
    (PERIODO, ACCOUNT_NO, "b62855d6-96bc-4c0a-a29b-9a3472dc0c7b", 1, "2026-09-28", "2026-09-29", "BABA", "buy", 0.630934486, 109.108000, -68.84, -0.24, -69.08, "USD"),
    (PERIODO, ACCOUNT_NO, "bbf106b8-1c0b-44aa-a31e-3ccb6254c0ac", 1, "2026-09-28", "2026-09-29", "V", "sell", 0.165, 368.786000, 60.85, -0.21, 60.64, "USD"),
    (PERIODO, ACCOUNT_NO, "bf6749cb-1392-4f86-b8f7-1ea392db7706", 1, "2026-09-28", "2026-09-29", "TSLA", "buy", 0.027745562, 360.418000, -10.00, -0.03, -10.03, "USD"),
    (PERIODO, ACCOUNT_NO, "c6d3f118-c86f-46ec-8beb-4fb4be6a10b8", 1, "2026-09-28", "2026-09-29", "OPEN", "buy", 23.0, 2.458000, -56.53, -0.19, -56.72, "USD"),
    (PERIODO, ACCOUNT_NO, "c6d3f118-c86f-46ec-8beb-4fb4be6a10b8", 2, "2026-09-28", "2026-09-29", "OPEN", "buy", 1.798209926, 2.458000, -4.42, -0.01, -4.43, "USD"),
    (PERIODO, ACCOUNT_NO, "dee9c3cb-ba23-4fcd-9e83-d95f37613b2f", 1, "2026-09-28", "2026-09-29", "COST", "sell", 0.182989313, 929.016000, 170.00, -0.59, 169.41, "USD"),
    (PERIODO, ACCOUNT_NO, "e0435df6-e2b6-4f9a-9d2f-8199d2b87cd9", 1, "2026-09-28", "2026-09-29", "EYPT", "buy", 4.0, 3.326700, -13.31, -0.04, -13.35, "USD"),
    (PERIODO, ACCOUNT_NO, "e0435df6-e2b6-4f9a-9d2f-8199d2b87cd9", 2, "2026-09-28", "2026-09-29", "EYPT", "buy", 1.6112063, 3.326700, -5.36, -0.01, -5.37, "USD"),
    (PERIODO, ACCOUNT_NO, "ecb131b8-361e-4711-86a1-cfedbba6a368", 1, "2026-09-28", "2026-09-29", "ORCL", "buy", 0.377409761, 132.482000, -50.00, -0.17, -50.17, "USD"),

    # 29 de septiembre de 2026 (Settle: 2026-09-30)
    (PERIODO, ACCOUNT_NO, "8f01f777-962c-43dd-8c1f-20ac772eb3a1", 1, "2026-09-29", "2026-09-30", "ORCL", "sell", 0.378, 137.618000, 52.02, -0.18, 51.84, "USD"),
    (PERIODO, ACCOUNT_NO, "93af0bd7-5793-43ab-83fd-4ab8313d2a2d", 1, "2026-09-29", "2026-09-30", "TSLA", "buy", 0.141895496, 352.372000, -50.00, -0.17, -50.17, "USD"),
    (PERIODO, ACCOUNT_NO, "da9b0cf5-9f17-4ae5-9b97-44ab01581f7f", 1, "2026-09-29", "2026-09-30", "DKNG", "buy", 0.0850782, 19.629000, -1.67, -0.01, -1.68, "USD"),

    # 30 de septiembre de 2026 (Settle: 2026-10-01)
    (PERIODO, ACCOUNT_NO, "4b7a5444-078d-4cea-b7a8-65e7fcde9e9a", 1, "2026-09-30", "2026-10-01", "SPCX", "sell", 0.12, 151.604000, 18.19, -0.06, 18.13, "USD"),
]


# ---------------------------------------------------------------------------
# 4. POSICIONES DE CIERRE AL 30 DE SEPTIEMBRE DE 2026 (51 ACCIONES)
#    Tupla: (periodo, cuenta, fecha_corte, symbol, descripcion, quantity,
#            market_price, market_value, cost_price, unrealized_pnl, td_cost_basis)
# ---------------------------------------------------------------------------
POSICIONES_CIERRE_SEPT_2026 = [
    (PERIODO, ACCOUNT_NO, "2026-09-30", "AAPL", "APPLE INC COM", 0.000111875, 333.02, 0.04, 320.67, 0.00, 0.04),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "AMD", "ADVANCED MICRO DEVICES INC COM", 0.000133054, 611.76, 0.08, 497.26, 0.02, 0.07),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "AMP", "AMERIPRISE FINL INC COM", 0.202517595, 492.35, 99.71, 493.78, -0.29, 100.00),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "AMZN", "AMAZON COM INC COM", 0.000255954, 249.15, 0.06, 245.72, 0.06, 0.00),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "APP", "APPLOVIN CORP COM CL A", 0.033611156, 290.43, 9.76, 309.97, -0.66, 10.42),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "ARM", "ARM HOLDINGS PLC SPONSORED ADS", 0.001043977, 289.66, 0.30, 239.65, 0.05, 0.25),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "ARWR", "ARROWHEAD PHARMACEUTICALS INC COM", 0.302504841, 65.45, 19.80, 66.46, -0.30, 20.10),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "ASML", "ASML HLDG NV N Y REGISTRY SHS", 0.000157349, 1811.67, 0.29, 1599.37, 0.25, 0.03),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "ASND", "ASCENDIS PHARMA A/S ORD SHS", 0.136080326, 227.83, 31.00, 227.81, 31.00, 0.00),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "AVGO", "BROADCOM INC COM", 0.001045137, 351.19, 0.37, 346.57, 0.00, 0.36),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "BABA", "ALIBABA GROUP HLDG LTD SPONSORED ADS", 1.540120704, 107.54, 165.62, 110.22, -4.13, 169.75),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "COST", "COSTCO WHOLESALE CORPORATION COM", 0.001226973, 910.34, 1.12, 897.60, 0.02, 1.10),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "CRM", "SALESFORCE INC COM", 0.000886443, 229.57, 0.20, 205.47, 0.02, 0.18),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "CSCO", "CISCO SYS INC COM", 0.000617229, 107.63, 0.07, 105.07, 0.06, 0.00),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "DKNG", "DRAFTKINGS INC NEW COM CL A", 0.089664205, 19.00, 1.70, 19.67, -0.06, 1.76),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "EYPT", "EYEPOINT INC COM NEW", 5.808043291, 3.27, 18.99, 3.34, -0.38, 19.37),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "GEN", "GEN DIGITAL INC COM", 45.891727249, 22.02, 1010.54, 22.31, -13.30, 1023.84),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "GOOG", "ALPHABET INC CAP STK CL C", 0.001410353, 340.74, 0.48, 332.32, 0.01, 0.47),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "INTC", "INTEL CORP COM", 0.00098361, 120.23, 0.12, 87.63, 0.03, 0.09),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "KLAC", "KLA CORP COM NEW", 0.003643061, 194.93, 0.71, 170.01, 0.09, 0.62),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "KLAR", "KLARNA GROUP PLC SHS", 22.767337652, 12.39, 282.09, 13.22, -18.90, 300.99),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "LLY", "ELI LILLY & CO COM", 0.000341126, 1157.08, 0.39, 1128.79, 0.01, 0.39),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "LPLA", "LPL FINL HLDGS INC COM", 0.00098663, 305.80, 0.30, 300.60, 0.01, 0.30),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "MA", "MASTERCARD INCORPORATED CL A", 0.000044007, 551.47, 0.02, 554.25, 0.00, 0.02),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "MBLY", "MOBILEYE GLOBAL INC COMMON CLASS A", 73.971426355, 7.39, 546.65, 7.98, -43.35, 590.00),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "META", "META PLATFORMS INC CL A", 0.000116285, 725.18, 0.08, 552.61, 0.02, 0.06),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "MSFT", "MICROSOFT CORP COM", 0.000384883, 512.90, 0.20, 496.86, 0.19, 0.01),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "MSTR", "STRATEGY INC CL A NEW", 0.001599617, 153.09, 0.24, 122.20, 0.05, 0.20),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "MTZ", "MASTEC INC COM", 0.004790793, 213.62, 1.02, 208.73, 0.02, 1.00),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "MU", "MICRON TECHNOLOGY INC COM", 0.000115439, 1065.11, 0.12, 914.09, 0.02, 0.11),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "NBIS", "NEBIUS GROUP N.V. SHS CLASS A", 0.002633521, 235.88, 0.62, 199.61, 0.10, 0.53),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "NFLX", "NETFLIX INC. COM", 0.707652663, 69.58, 49.24, 71.39, -1.28, 50.52),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "NOW", "SERVICENOW INC COM", 1.140891972, 134.01, 152.89, 132.84, 1.33, 151.56),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "NVDA", "NVIDIA CORPORATION COM", 0.002512877, 228.38, 0.57, 212.42, 0.04, 0.53),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "OPEN", "OPENDOOR TECHNOLOGIES INC COM", 44.232532654, 2.37, 104.83, 2.52, -6.80, 111.63),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "ORCL", "ORACLE CORP COM", 0.001538552, 137.30, 0.21, 132.48, 0.01, 0.20),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "PLTR", "PALANTIR TECHNOLOGIES INC CL A", 0.001553176, 187.05, 0.29, 168.61, 0.03, 0.26),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "PYPL", "PAYPAL HLDGS INC COM", 0.002977787, 52.53, 0.16, 52.03, 0.00, 0.15),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "SAP", "SAP SE SPON ADR", 0.477670372, 208.48, 99.58, 209.82, -0.64, 100.23),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "SCHW", "CHARLES SCHWAB CORP (THE) COM", 0.203672485, 97.74, 19.91, 98.77, -0.21, 20.12),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "SNDK", "SANDISK CORP COM", 0.000127433, 1739.89, 0.22, 1572.17, 0.02, 0.20),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "SPCX", "SPACE EXPLORATION TECHN CORP CLASS A COM STK", 0.003277357, 150.86, 0.49, 147.28, 0.01, 0.48),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "STX", "SEAGATE TECHNOLOGY HLDNGS PLC ORD SHS", 0.000383257, 922.34, 0.35, 776.90, 0.06, 0.30),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "TMUS", "T-MOBILE US INC COM", 0.004142802, 163.08, 0.68, 162.64, 0.00, 0.67),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "TSLA", "TESLA INC COM", 0.17086242, 354.81, 60.62, 353.74, 0.18, 60.44),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "TSM", "TAIWAN SEMICONDUCTOR MANUFACT SPONSORED ADS", 0.000419102, 456.19, 0.19, 421.90, 0.01, 0.18),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "TTAN", "SERVICETITAN INC SHS CL A", 0.018382792, 65.79, 1.21, 54.40, 0.21, 1.00),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "V", "VISA INC COM CL A", 0.000122343, 359.33, 0.04, 363.77, 0.00, 0.04),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "WDC", "WESTERN DIGITAL CORP COM", 0.000500839, 454.46, 0.23, 424.52, 0.01, 0.21),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "WING", "WINGSTOP INC COM", 0.007851695, 105.37, 0.83, 97.37, 0.06, 0.76),
    (PERIODO, ACCOUNT_NO, "2026-09-30", "WMT", "WALMART INC COM", 0.006664616, 103.92, 0.69, 102.72, 0.01, 0.68),
]


def cargar_datos(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()

    cur.executemany("""
        INSERT OR IGNORE INTO ingresos_alpaca
        (periodo, cuenta, fecha, entry_type, symbol, descripcion, net_amount, currency)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, INGRESOS_SEPT_2026)

    cur.executemany("""
        INSERT OR IGNORE INTO flujos_efectivo_alpaca
        (periodo, cuenta, fecha, entry_type, referencia, net_amount, currency)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, FLUJOS_EFECTIVO_SEPT_2026)

    cur.executemany("""
        INSERT OR IGNORE INTO operaciones_alpaca
        (periodo, cuenta, order_id, tramo, fecha_operacion, fecha_liquidacion,
         symbol, side, quantity, price, gross_amount, commission, net_amount, currency)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, OPERACIONES_17_A_30_SEPT_2026)

    cur.executemany("""
        INSERT OR IGNORE INTO posiciones_cierre_alpaca
        (periodo, cuenta, fecha_corte, symbol, descripcion, quantity,
         market_price, market_value, cost_price, unrealized_pnl, td_cost_basis)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, POSICIONES_CIERRE_SEPT_2026)

    conn.commit()


def mostrar_resumen(conn: sqlite3.Connection) -> None:
    df_pos = pd.read_sql_query(
        "SELECT symbol, quantity, market_price, market_value, unrealized_pnl FROM posiciones_cierre_alpaca WHERE periodo = ? AND cuenta = ? ORDER BY market_value DESC",
        conn,
        params=(PERIODO, ACCOUNT_NO),
    )
    df_ops = pd.read_sql_query(
        "SELECT fecha_operacion, side, COUNT(*) AS n_tramos, ROUND(SUM(gross_amount), 2) AS gross_sum, ROUND(SUM(commission), 2) AS comm_sum FROM operaciones_alpaca WHERE periodo = ? AND cuenta = ? GROUP BY fecha_operacion, side ORDER BY fecha_operacion, side",
        conn,
        params=(PERIODO, ACCOUNT_NO),
    )
    df_ing = pd.read_sql_query(
        "SELECT entry_type, ROUND(SUM(net_amount), 2) AS total_net FROM ingresos_alpaca WHERE periodo = ? AND cuenta = ? GROUP BY entry_type",
        conn,
        params=(PERIODO, ACCOUNT_NO),
    )

    print("=== CIERRE SEPTIEMBRE 2026 (POSICIONES EN TABLA) ===")
    print(f"Posiciones cargadas: {len(df_pos)} | Suma market_value: ${df_pos['market_value'].sum():,.2f}")
    print("\nTop 10 posiciones por valor de mercado:")
    print(df_pos.head(10).to_string(index=False))

    print("\n=== OPERACIONES (17-30 SEPT) RESUMEN POR FECHA Y LADO ===")
    print(df_ops.to_string(index=False))

    print("\n=== INGRESOS SEPTIEMBRE 2026 ===")
    print(df_ing.to_string(index=False))


def main() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        inicializar_tablas(conn)
        cargar_datos(conn)
        mostrar_resumen(conn)


if __name__ == "__main__":
    main()