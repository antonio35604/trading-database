import json
import sqlite3
from decimal import Decimal

DB_PATH = "data/trading.db"
DRY_RUN = False  # Cambia a False para aplicar cambios en data/trading.db
ACCOUNT_ID = 1

# Operaciones extraídas de los reportes diarios de marzo de 2026
DAILY_TRADES = [
    {
        "trade_date": "2026-03-04",
        "trade_time_et": "11:30:03 AM (ET)",
        "settle_date": "2026-03-05",
        "broker_order_id": "35352b13-2fb8-4156-b57c-c2ac4cc5dba8",
        "movement_type": "BUY",
        "ticker": "CRM",
        "cusip": "79466L302",
        "exchange_name": "The NASDAQ Stock Market LLC",
        "asset_type": "Equity",
        "qty_dec": Decimal("0.508984482"),
        "unit_price_decimal": "195.782000",
        "gross_minor": 9965,
        "comm_minor": 34,
        "source_doc": "Operaciones del 4 de marzo de 2026.pdf",
    },
    {
        "trade_date": "2026-03-19",
        "trade_time_et": "03:02:21 PM (ET)",
        "settle_date": "2026-03-20",
        "broker_order_id": "2761dbe1-48b8-497e-82d7-8d5060abdb8d",
        "movement_type": "BUY",
        "ticker": "CRM",
        "cusip": "79466L302",
        "exchange_name": "The NASDAQ Stock Market LLC",
        "asset_type": "Equity",
        "qty_dec": Decimal("1.285487667"),
        "unit_price_decimal": "195.420000",
        "gross_minor": 25121,
        "comm_minor": 87,
        "source_doc": "Operaciones del 19 de marzo de 2026.pdf",
    },
    {
        "trade_date": "2026-03-24",
        "trade_time_et": "12:46:07 PM (ET)",
        "settle_date": "2026-03-25",
        "broker_order_id": "7f663e0c-e178-4295-92e5-f272ee9b9bbc",
        "movement_type": "BUY",
        "ticker": "CRM",
        "cusip": "79466L302",
        "exchange_name": "The NASDAQ Stock Market LLC",
        "asset_type": "Equity",
        "qty_dec": Decimal("1"),
        "unit_price_decimal": "184.614400",
        "gross_minor": 18461,
        "comm_minor": 64,
        "source_doc": "Operaciones del 24 de marzo de 2026.pdf",
    },
    {
        "trade_date": "2026-03-24",
        "trade_time_et": "12:46:07 PM (ET)",
        "settle_date": "2026-03-25",
        "broker_order_id": "7f663e0c-e178-4295-92e5-f272ee9b9bbc",
        "movement_type": "BUY",
        "ticker": "CRM",
        "cusip": "79466L302",
        "exchange_name": "The NASDAQ Stock Market LLC",
        "asset_type": "Equity",
        "qty_dec": Decimal("1.111451761"),
        "unit_price_decimal": "184.614400",
        "gross_minor": 20519,
        "comm_minor": 71,
        "source_doc": "Operaciones del 24 de marzo de 2026.pdf",
    },
    {
        "trade_date": "2026-03-30",
        "trade_time_et": "09:32:13 AM (ET)",
        "settle_date": "2026-03-31",
        "broker_order_id": "5ccdc2e9-017c-4d6f-b78b-80a9a771c137",
        "movement_type": "BUY",
        "ticker": "NVDA",
        "cusip": "67066G104",
        "exchange_name": "The NASDAQ Stock Market LLC",
        "asset_type": "Equity",
        "qty_dec": Decimal("0.027171344"),
        "unit_price_decimal": "169.296000",
        "gross_minor": 460,
        "comm_minor": 0,
        "source_doc": "Operaciones del 30 de marzo de 2026.pdf",
    },
    {
        "trade_date": "2026-03-31",
        "trade_time_et": "03:22:05 PM (ET)",
        "settle_date": "2026-04-01",
        "broker_order_id": "44a97b04-d949-49b1-a10d-ea4cde927f52",
        "movement_type": "SELL",
        "ticker": "NVDA",
        "cusip": "67066G104",
        "exchange_name": "The NASDAQ Stock Market LLC",
        "asset_type": "Equity",
        "qty_dec": Decimal("0.027171344"),
        "unit_price_decimal": "174.182000",
        "gross_minor": 473,
        "comm_minor": 1,
        "source_doc": "Operaciones del 31 de marzo de 2026.pdf",
    },
    {
        "trade_date": "2026-03-31",
        "trade_time_et": "03:22:37 PM (ET)",
        "settle_date": "2026-04-01",
        "broker_order_id": "e20c8abb-b5dd-43d5-8004-285a68894b7d",
        "movement_type": "BUY",
        "ticker": "CRM",
        "cusip": "79466L302",
        "exchange_name": "New York Stock Exchange",
        "asset_type": "Equity",
        "qty_dec": Decimal("0.025253065"),
        "unit_price_decimal": "186.908000",
        "gross_minor": 472,
        "comm_minor": 1,
        "source_doc": "Operaciones del 31 de marzo de 2026.pdf",
    },
]

# Operaciones y depósitos reportados en marzo 2026.pdf
MONTHLY_STATEMENT_ITEMS = [
    {
        "kind": "TRADE",
        "trade_date": "2026-03-04",
        "movement_type": "BUY",
        "ticker": "CRM",
        "qty_dec": Decimal("0.508984482"),
        "statement_price_decimal": "195.78",
        "gross_minor": 9965,
        "comm_minor": 34,
    },
    {
        "kind": "TRADE",
        "trade_date": "2026-03-19",
        "movement_type": "BUY",
        "ticker": "CRM",
        "qty_dec": Decimal("1.285487667"),
        "statement_price_decimal": "195.42",
        "gross_minor": 25121,
        "comm_minor": 87,
    },
    {
        "kind": "TRADE",
        "trade_date": "2026-03-24",
        "movement_type": "BUY",
        "ticker": "CRM",
        "qty_dec": Decimal("1"),
        "statement_price_decimal": "184.61",
        "gross_minor": 18461,
        "comm_minor": 64,
    },
    {
        "kind": "TRADE",
        "trade_date": "2026-03-24",
        "movement_type": "BUY",
        "ticker": "CRM",
        "qty_dec": Decimal("1.111451761"),
        "statement_price_decimal": "184.61",
        "gross_minor": 20519,
        "comm_minor": 71,
    },
    {
        "kind": "TRADE",
        "trade_date": "2026-03-30",
        "movement_type": "BUY",
        "ticker": "NVDA",
        "qty_dec": Decimal("0.027171344"),
        "statement_price_decimal": "169.30",
        "gross_minor": 460,
        "comm_minor": 0,
    },
    {
        "kind": "TRADE",
        "trade_date": "2026-03-31",
        "movement_type": "BUY",
        "ticker": "CRM",
        "qty_dec": Decimal("0.025253065"),
        "statement_price_decimal": "186.91",
        "gross_minor": 472,
        "comm_minor": 1,
    },
    {
        "kind": "TRADE",
        "trade_date": "2026-03-31",
        "movement_type": "SELL",
        "ticker": "NVDA",
        "qty_dec": Decimal("0.027171344"),
        "statement_price_decimal": "174.18",
        "gross_minor": 473,
        "comm_minor": 1,
    },
    {
        "kind": "CASH",
        "trade_date": "2026-03-19",
        "movement_type": "CASH_IN",
        "ticker": None,
        "qty_dec": Decimal("0"),
        "statement_price_decimal": None,
        "gross_minor": 25208,
        "comm_minor": 0,
        "ref_note": "Journal Entry(Cash) 1948424f-a2f1-4c88-8e9a-383893949453",
    },
    {
        "kind": "CASH",
        "trade_date": "2026-03-24",
        "movement_type": "CASH_IN",
        "ticker": None,
        "qty_dec": Decimal("0"),
        "statement_price_decimal": None,
        "gross_minor": 39116,
        "comm_minor": 0,
        "ref_note": "Journal Entry (Cash) ef072e00-9fc7-4b8b-8c3f-b358d44a7c39",
    },
    {
        "kind": "CASH",
        "trade_date": "2026-03-30",
        "movement_type": "CASH_IN",
        "ticker": None,
        "qty_dec": Decimal("0"),
        "statement_price_decimal": None,
        "gross_minor": 460,
        "comm_minor": 0,
        "ref_note": "Journal Entry(Cash) d00cd2c1-615b-5e35-a6c5-9b4a9a22ecf8",
    },
]


def to_nanos(dec: Decimal) -> int:
    return int((dec * Decimal("1000000000")).quantize(Decimal("1")))


def make_dedup_key(
    account_id: int,
    trade_date: str,
    movement_type: str,
    ticker: str | None,
    qty_nanos: int,
    gross_minor: int,
    comm_minor: int,
) -> str:
    t = (ticker or "CASH").upper()
    return f"{account_id}|{trade_date}|{movement_type}|{t}|{qty_nanos}|{gross_minor}|{comm_minor}"


def ensure_schema_compatibility(conn: sqlite3.Connection) -> None:
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(movements)").fetchall()}
    for col, col_type in [
        ("broker_order_id", "TEXT"),
        ("trade_time_et", "TEXT"),
        ("settle_date", "TEXT"),
        ("statement_price_decimal", "TEXT"),
        ("source_doc_type", "TEXT"),
        ("dedup_key", "TEXT"),
    ]:
        if col not in cols:
            conn.execute(f"ALTER TABLE movements ADD COLUMN {col} {col_type}")

    inst_cols = {r["name"] for r in conn.execute("PRAGMA table_info(instruments)").fetchall()}
    for col, col_type in [("cusip", "TEXT"), ("exchange_name", "TEXT"), ("asset_type", "TEXT")]:
        if col not in inst_cols:
            conn.execute(f"ALTER TABLE instruments ADD COLUMN {col} {col_type}")

    # Permitir múltiples ejecuciones parciales/fills bajo un mismo broker_order_id
    conn.execute("DROP INDEX IF EXISTS ux_movements_broker_order_id")
    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_movements_broker_order_id
        ON movements(account_id, broker_order_id)
        WHERE broker_order_id IS NOT NULL AND status = 'active'
        """
    )
    conn.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS ux_movements_dedup_key
        ON movements(account_id, dedup_key)
        WHERE dedup_key IS NOT NULL AND status = 'active'
        """
    )


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        if not DRY_RUN:
            with conn:
                ensure_schema_compatibility(conn)

        print("=== PASO 1: CARGA DE OPERACIONES DIARIAS (MARZO 2026) ===")
        for tr in DAILY_TRADES:
            qty_nanos = to_nanos(tr["qty_dec"])
            dkey = make_dedup_key(
                ACCOUNT_ID,
                tr["trade_date"],
                tr["movement_type"],
                tr["ticker"],
                qty_nanos,
                tr["gross_minor"],
                tr["comm_minor"],
            )
            print(
                f"  {tr['trade_date']} | {tr['movement_type']:<4} {tr['ticker']:<4} "
                f"qty={tr['qty_dec']} ({qty_nanos} nanos) px={tr['unit_price_decimal']} "
                f"gross={tr['gross_minor']} comm={tr['comm_minor']} order={tr['broker_order_id']}"
            )
            if not DRY_RUN:
                with conn:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO instruments (ticker, currency, cusip, exchange_name, asset_type)
                        VALUES (?, 'USD', ?, ?, ?)
                        """,
                        (tr["ticker"], tr["cusip"], tr["exchange_name"], tr["asset_type"]),
                    )
                    existing = conn.execute(
                        """
                        SELECT movement_id FROM movements
                        WHERE status = 'active' AND account_id = ? AND dedup_key = ?
                        """,
                        (ACCOUNT_ID, dkey),
                    ).fetchone()
                    if not existing:
                        cur = conn.execute(
                            """
                            INSERT INTO movements (
                                account_id, trade_date, movement_type, ticker,
                                quantity_nanos, unit_price_decimal, gross_amount_minor,
                                commission_minor, currency, classification_status, status,
                                broker_order_id, trade_time_et, settle_date,
                                source_doc_type, dedup_key
                            )
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'USD', 'confirmed', 'active', ?, ?, ?, 'daily_confirmation', ?)
                            """,
                            (
                                ACCOUNT_ID,
                                tr["trade_date"],
                                tr["movement_type"],
                                tr["ticker"],
                                qty_nanos,
                                tr["unit_price_decimal"],
                                tr["gross_minor"],
                                tr["comm_minor"],
                                tr["broker_order_id"],
                                tr["trade_time_et"],
                                tr["settle_date"],
                                dkey,
                            ),
                        )
                        conn.execute(
                            """
                            INSERT INTO movement_audit (
                                movement_id, action, previous_values_json, new_values_json, reason
                            )
                            VALUES (?, 'RESTORE', '{}', ?, ?)
                            """,
                            (
                                cur.lastrowid,
                                json.dumps({"source_doc": tr["source_doc"], "dedup_key": dkey}),
                                f"Importación desde reporte diario: {tr['source_doc']}",
                            ),
                        )

        print("\n=== PASO 2: CONCILIACIÓN CON ESTADO MENSUAL (marzo 2026.pdf) ===")
        for item in MONTHLY_STATEMENT_ITEMS:
            raw_qty_nanos = to_nanos(item["qty_dec"])
            db_qty_nanos = None if item["kind"] == "CASH" or raw_qty_nanos == 0 else raw_qty_nanos
            dkey = make_dedup_key(
                ACCOUNT_ID,
                item["trade_date"],
                item["movement_type"],
                item["ticker"],
                raw_qty_nanos,
                item["gross_minor"],
                item["comm_minor"],
            )
            print(
                f"  {item['trade_date']} | {item['movement_type']:<7} {item['ticker'] or 'CASH':<4} "
                f"qty_db={str(db_qty_nanos):<11} gross={item['gross_minor']} comm={item['comm_minor']} key={dkey}"
            )
            if not DRY_RUN:
                with conn:
                    found = conn.execute(
                        """
                        SELECT movement_id, statement_price_decimal
                        FROM movements
                        WHERE status = 'active' AND account_id = ? AND dedup_key = ?
                        """,
                        (ACCOUNT_ID, dkey),
                    ).fetchone()
                    if found and item["statement_price_decimal"]:
                        conn.execute(
                            """
                            UPDATE movements
                            SET statement_price_decimal = ?
                            WHERE movement_id = ?
                            """,
                            (item["statement_price_decimal"], found["movement_id"]),
                        )
                        conn.execute(
                            """
                            INSERT INTO movement_audit (
                                movement_id, action, previous_values_json, new_values_json, reason
                            )
                            VALUES (?, 'UPDATE', ?, ?, ?)
                            """,
                            (
                                found["movement_id"],
                                json.dumps({"statement_price_decimal": found["statement_price_decimal"]}),
                                json.dumps({"statement_price_decimal": item["statement_price_decimal"]}),
                                "Conciliado contra marzo 2026.pdf sin duplicar operación diaria",
                            ),
                        )
                    elif not found:
                        cur = conn.execute(
                            """
                            INSERT INTO movements (
                                account_id, trade_date, movement_type, ticker,
                                quantity_nanos, unit_price_decimal, statement_price_decimal,
                                gross_amount_minor, commission_minor, currency,
                                classification_status, status, source_doc_type, dedup_key
                            )
                            VALUES (?, ?, ?, ?, ?, NULL, ?, ?, ?, 'USD', 'confirmed', 'active', 'monthly_statement', ?)
                            """,
                            (
                                ACCOUNT_ID,
                                item["trade_date"],
                                item["movement_type"],
                                item["ticker"],
                                db_qty_nanos,
                                item["statement_price_decimal"],
                                item["gross_minor"],
                                item["comm_minor"],
                                dkey,
                            ),
                        )
                        conn.execute(
                            """
                            INSERT INTO movement_audit (
                                movement_id, action, previous_values_json, new_values_json, reason
                            )
                            VALUES (?, 'RESTORE', '{}', ?, ?)
                            """,
                            (
                                cur.lastrowid,
                                json.dumps({"source_doc": "marzo 2026.pdf", "dedup_key": dkey}),
                                f"Importación desde estado mensual marzo 2026.pdf ({item.get('ref_note', '')})",
                            ),
                        )

        if DRY_RUN:
            print("\nDRY_RUN=True: no se modificó data/trading.db. Cambia DRY_RUN=False para aplicar.")
        else:
            print("\n¡Carga y conciliación de marzo 2026 completadas con éxito!")
    finally:
        conn.close()


if __name__ == "__main__":
    main()