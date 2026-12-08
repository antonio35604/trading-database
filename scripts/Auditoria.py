import json
import sqlite3
from decimal import Decimal

DB_PATH = "data/trading.db"
DRY_RUN = False  # Cambia a False para aplicar cambios en data/trading.db
ACCOUNT_ID = 1

# Datos extraídos de los reportes diarios de febrero de 2026
DAILY_TRADES = [
    {
        "trade_date": "2026-02-13",
        "trade_time_et": "10:11:53 AM (ET)",
        "settle_date": "2026-02-17",
        "broker_order_id": "19ff7a18-c5d5-4679-a477-cc663a067170",
        "movement_type": "BUY",
        "ticker": "CRM",
        "cusip": "79466L302",
        "exchange_name": "The NASDAQ Stock Market LLC",
        "asset_type": "Equity",
        "qty_dec": Decimal("0.026053607"),
        "unit_price_decimal": "191.912000",
        "gross_minor": 500,
        "comm_minor": 1,
        "source_doc": "Operaciones del 13 de febrero de 2026.pdf",
    },
    {
        "trade_date": "2026-02-26",
        "trade_time_et": "11:15:49 AM (ET)",
        "settle_date": "2026-02-27",
        "broker_order_id": "b672a17f-d427-4510-89c4-88501fc9a7a1",
        "movement_type": "BUY",
        "ticker": "CRM",
        "cusip": "79466L302",
        "exchange_name": "The NASDAQ Stock Market LLC",
        "asset_type": "Equity",
        "qty_dec": Decimal("1.260766949"),
        "unit_price_decimal": "198.292000",
        "gross_minor": 25000,
        "comm_minor": 87,
        "source_doc": "Operaciones del 26 de febrero de 2026.pdf",
    },
]

# Operaciones y entradas de efectivo reportadas en febrero 2026.pdf
MONTHLY_STATEMENT_ITEMS = [
    {
        "kind": "TRADE",
        "trade_date": "2026-02-13",
        "movement_type": "BUY",
        "ticker": "CRM",
        "qty_dec": Decimal("0.026053607"),
        "statement_price_decimal": "191.91",
        "gross_minor": 500,
        "comm_minor": 1,
    },
    {
        "kind": "TRADE",
        "trade_date": "2026-02-26",
        "movement_type": "BUY",
        "ticker": "CRM",
        "qty_dec": Decimal("1.260766949"),
        "statement_price_decimal": "198.29",
        "gross_minor": 25000,
        "comm_minor": 87,
    },
    {
        "kind": "CASH",
        "trade_date": "2026-02-13",
        "movement_type": "CASH_IN",
        "ticker": None,
        "qty_dec": Decimal("0"),
        "statement_price_decimal": None,
        "gross_minor": 501,
        "comm_minor": 0,
        "ref_note": "Journal Entry(Cash) 58585aa8-2972-4b79-879a-c9f0f6620cf9",
    },
    {
        "kind": "CASH",
        "trade_date": "2026-02-26",
        "movement_type": "CASH_IN",
        "ticker": None,
        "qty_dec": Decimal("0"),
        "statement_price_decimal": None,
        "gross_minor": 25087,
        "comm_minor": 0,
        "ref_note": "Journal Entry (Cash) b6767be0-d4b7-4d40-b36d-f6262b48cdb2",
    },
    {
        "kind": "CASH",
        "trade_date": "2026-02-27",
        "movement_type": "CASH_IN",
        "ticker": None,
        "qty_dec": Decimal("0"),
        "statement_price_decimal": None,
        "gross_minor": 10000,
        "comm_minor": 0,
        "ref_note": "Journal Entry(Cash) 0977bc42-98ab-4de8-8cc7-065f19455a37",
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


def ensure_columns(conn: sqlite3.Connection) -> None:
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(movements)").fetchall()}
    additions = [
        ("broker_order_id", "TEXT"),
        ("trade_time_et", "TEXT"),
        ("settle_date", "TEXT"),
        ("statement_price_decimal", "TEXT"),
        ("source_doc_type", "TEXT"),
        ("dedup_key", "TEXT"),
    ]
    for col, col_type in additions:
        if col not in cols:
            conn.execute(f"ALTER TABLE movements ADD COLUMN {col} {col_type}")

    inst_cols = {r["name"] for r in conn.execute("PRAGMA table_info(instruments)").fetchall()}
    for col, col_type in [("cusip", "TEXT"), ("exchange_name", "TEXT"), ("asset_type", "TEXT")]:
        if col not in inst_cols:
            conn.execute(f"ALTER TABLE instruments ADD COLUMN {col} {col_type}")

    conn.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS ux_movements_broker_order_id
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
                ensure_columns(conn)

        print("=== PASO 1: CARGA DE OPERACIONES DIARIAS (13 y 26 FEB 2026) ===")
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
                f"  {tr['trade_date']} | {tr['movement_type']} {tr['ticker']} "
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
                        WHERE status = 'active' AND account_id = ?
                          AND (broker_order_id = ? OR dedup_key = ?)
                        """,
                        (ACCOUNT_ID, tr["broker_order_id"], dkey),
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

        print("\n=== PASO 2: CONCILIACIÓN CON ESTADO MENSUAL (febrero 2026.pdf) ===")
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
                f"  {item['trade_date']} | {item['movement_type']} {item['ticker'] or 'CASH'} "
                f"qty_db={db_qty_nanos} gross={item['gross_minor']} comm={item['comm_minor']} key={dkey}"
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
                                "Conciliado contra febrero 2026.pdf sin duplicar operación diaria",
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
                                json.dumps({"source_doc": "febrero 2026.pdf", "dedup_key": dkey}),
                                f"Importación desde estado mensual febrero 2026.pdf ({item.get('ref_note', '')})",
                            ),
                        )

        if DRY_RUN:
            print("\nDRY_RUN=True: no se modificó data/trading.db. Cambia DRY_RUN=False para aplicar.")
        else:
            print("\n¡Carga y conciliación de febrero 2026 completadas con éxito!")
    finally:
        conn.close()


if __name__ == "__main__":
    main()