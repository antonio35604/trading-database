import sqlite3

DB_PATH = "data/trading.db"
DRY_RUN = False  # Cambia a False para recrear movements y movement_audit desde cero

DDL_STATEMENTS = [
    "PRAGMA foreign_keys = OFF;",
    "DROP VIEW IF EXISTS v_current_positions;",
    "DROP VIEW IF EXISTS v_monthly_cash_flow;",
    "DROP TABLE IF EXISTS movement_audit;",
    "DROP TABLE IF EXISTS movements;",
    """
    CREATE TABLE movements (
        movement_id             INTEGER PRIMARY KEY AUTOINCREMENT,
        account_id              INTEGER NOT NULL REFERENCES accounts(account_id),

        -- Origen y estado de conciliación
        daily_source_file       TEXT,
        statement_id            INTEGER REFERENCES statements(statement_id),
        source_row_id           INTEGER REFERENCES statement_rows(source_row_id),
        reconciliation_status   TEXT NOT NULL DEFAULT 'daily_only'
                                CHECK (reconciliation_status IN (
                                    'daily_only', 'statement_only', 'reconciled', 'corporate_action'
                                )),

        -- Fechas y tipo de movimiento
        trade_date              TEXT NOT NULL,
        trade_time_et           TEXT,
        settle_date             TEXT,
        movement_type           TEXT NOT NULL CHECK (movement_type IN (
                                    'BUY', 'SELL',
                                    'CASH_IN', 'CASH_OUT', 'INTERNAL_TRANSFER',
                                    'DIVIDEND', 'INTEREST', 'WITHHOLDING', 'FEE',
                                    'SPLIT_IN', 'SPLIT_OUT', 'CORP_ACTION_IN', 'CORP_ACTION_OUT'
                                )),

        -- Instrumento y cantidad (1 unidad = 1,000,000,000 nanos)
        ticker                  TEXT REFERENCES instruments(ticker),
        quantity_nanos          INTEGER CHECK (quantity_nanos IS NULL OR quantity_nanos > 0),

        -- Precios en texto para conservar precisión decimal exacta
        execution_price_decimal TEXT,
        statement_price_decimal TEXT,

        -- Importes en unidades menores (centavos USD)
        gross_amount_minor      INTEGER NOT NULL DEFAULT 0 CHECK (gross_amount_minor >= 0),
        commission_minor        INTEGER NOT NULL DEFAULT 0 CHECK (commission_minor >= 0),
        other_fees_minor        INTEGER NOT NULL DEFAULT 0 CHECK (other_fees_minor >= 0),
        net_cash_impact_minor   INTEGER NOT NULL DEFAULT 0,
        currency                TEXT NOT NULL DEFAULT 'USD',

        -- Metadatos del broker
        broker_order_id         TEXT,
        execution_capacity      TEXT,
        executing_venue         TEXT,
        external_ref_id         TEXT,
        notes                   TEXT,

        -- Deduplicación y ciclo de vida
        dedup_key               TEXT NOT NULL,
        status                  TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'void')),
        created_at              TEXT NOT NULL DEFAULT (datetime('now')),
        updated_at              TEXT NOT NULL DEFAULT (datetime('now')),

        -- Regla de consistencia: títulos requieren ticker y quantity_nanos > 0; efectivo exige quantity_nanos IS NULL
        CHECK (
            (movement_type IN ('BUY', 'SELL', 'SPLIT_IN', 'SPLIT_OUT', 'CORP_ACTION_IN', 'CORP_ACTION_OUT')
             AND ticker IS NOT NULL AND quantity_nanos IS NOT NULL AND quantity_nanos > 0)
            OR
            (movement_type IN ('CASH_IN', 'CASH_OUT', 'INTERNAL_TRANSFER', 'DIVIDEND', 'INTEREST', 'WITHHOLDING', 'FEE')
             AND quantity_nanos IS NULL)
        )
    );
    """,
    """
    CREATE TABLE movement_audit (
        audit_id                INTEGER PRIMARY KEY AUTOINCREMENT,
        movement_id             INTEGER NOT NULL REFERENCES movements(movement_id),
        action                  TEXT NOT NULL CHECK (action IN ('UPDATE', 'VOID', 'RESTORE')),
        previous_values_json    TEXT NOT NULL,
        new_values_json         TEXT NOT NULL,
        reason                  TEXT NOT NULL,
        changed_at              TEXT NOT NULL DEFAULT (datetime('now'))
    );
    """,
    """
    CREATE UNIQUE INDEX ux_movements_active_dedup
    ON movements(account_id, dedup_key)
    WHERE status = 'active';
    """,
    """
    CREATE INDEX idx_movements_acct_ticker_date
    ON movements(account_id, ticker, trade_date)
    WHERE status = 'active' AND ticker IS NOT NULL;
    """,
    """
    CREATE INDEX idx_movements_acct_date_type
    ON movements(account_id, trade_date, movement_type)
    WHERE status = 'active';
    """,
    """
    CREATE INDEX idx_movements_broker_order
    ON movements(account_id, broker_order_id)
    WHERE status = 'active' AND broker_order_id IS NOT NULL;
    """,
    """
    CREATE INDEX idx_movements_audit_mov_id
    ON movement_audit(movement_id, audit_id DESC);
    """,
    """
    CREATE VIEW v_current_positions AS
    SELECT
        account_id,
        ticker,
        SUM(
            CASE
                WHEN movement_type IN ('BUY', 'SPLIT_IN', 'CORP_ACTION_IN') THEN COALESCE(quantity_nanos, 0)
                WHEN movement_type IN ('SELL', 'SPLIT_OUT', 'CORP_ACTION_OUT') THEN -COALESCE(quantity_nanos, 0)
                ELSE 0
            END
        ) AS net_quantity_nanos,
        ROUND(
            SUM(
                CASE
                    WHEN movement_type IN ('BUY', 'SPLIT_IN', 'CORP_ACTION_IN') THEN COALESCE(quantity_nanos, 0)
                    WHEN movement_type IN ('SELL', 'SPLIT_OUT', 'CORP_ACTION_OUT') THEN -COALESCE(quantity_nanos, 0)
                    ELSE 0
                END
            ) / 1000000000.0,
            9
        ) AS net_quantity,
        COUNT(*) AS movement_count
    FROM movements
    WHERE status = 'active' AND ticker IS NOT NULL
    GROUP BY account_id, ticker;
    """,
    """
    CREATE VIEW v_monthly_cash_flow AS
    SELECT
        account_id,
        strftime('%Y-%m', trade_date) AS ym,
        SUM(CASE WHEN movement_type = 'CASH_IN' THEN gross_amount_minor ELSE 0 END) AS cash_in_minor,
        SUM(CASE WHEN movement_type = 'CASH_OUT' THEN gross_amount_minor ELSE 0 END) AS cash_out_minor,
        SUM(CASE WHEN movement_type = 'BUY' THEN gross_amount_minor ELSE 0 END) AS buy_gross_minor,
        SUM(CASE WHEN movement_type = 'SELL' THEN gross_amount_minor ELSE 0 END) AS sell_gross_minor,
        SUM(CASE WHEN movement_type = 'DIVIDEND' THEN gross_amount_minor ELSE 0 END) AS dividend_minor,
        SUM(CASE WHEN movement_type = 'INTEREST' THEN gross_amount_minor ELSE 0 END) AS interest_minor,
        SUM(CASE WHEN movement_type = 'WITHHOLDING' THEN gross_amount_minor ELSE 0 END) AS withholding_minor,
        SUM(commission_minor + other_fees_minor) AS total_fees_minor,
        SUM(net_cash_impact_minor) AS net_cash_impact_minor
    FROM movements
    WHERE status = 'active'
    GROUP BY account_id, strftime('%Y-%m', trade_date);
    """,
    "PRAGMA foreign_keys = ON;",
]


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")

        if DRY_RUN:
            print("DRY_RUN=True: se mostrarán las sentencias que recrearían movements y movement_audit.")
            for i, stmt in enumerate(DDL_STATEMENTS, 1):
                preview = " ".join(stmt.strip().split())
                print(f"  [{i:02d}] {preview[:110]}{'...' if len(preview) > 110 else ''}")
            print("\nCambia DRY_RUN = False para aplicar en data/trading.db.")
            return

        with conn:
            for stmt in DDL_STATEMENTS:
                conn.executescript(stmt)

        # Compactar espacio libre en la base de datos
        conn.execute("VACUUM;")
        print("Tablas movements, movement_audit, índices y vistas recreadas y compactadas con éxito.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()