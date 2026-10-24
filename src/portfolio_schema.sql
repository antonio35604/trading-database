PRAGMA foreign_keys = ON;
BEGIN;
CREATE TABLE IF NOT EXISTS portfolio_schema_version (
 version INTEGER PRIMARY KEY, installed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS accounts (
 account_id INTEGER PRIMARY KEY,
 alias TEXT NOT NULL UNIQUE CHECK(length(trim(alias)) > 0),
 broker_name TEXT, custodian_name TEXT,
 base_currency TEXT NOT NULL DEFAULT 'USD' CHECK(length(base_currency)=3),
 is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1))
);
CREATE TABLE IF NOT EXISTS statements (
 statement_id INTEGER PRIMARY KEY,
 account_id INTEGER NOT NULL REFERENCES accounts(account_id),
 period_start TEXT NOT NULL, period_end TEXT NOT NULL,
 file_name TEXT NOT NULL, file_sha256 TEXT NOT NULL UNIQUE,
 opening_cash_minor INTEGER, closing_cash_minor INTEGER,
 reported_long_value_minor INTEGER, reported_total_value_minor INTEGER,
 reported_realized_pl_minor INTEGER, reported_costs_fees_minor INTEGER,
 currency TEXT NOT NULL DEFAULT 'USD',
 import_status TEXT NOT NULL DEFAULT 'pending',
 reconciliation_status TEXT NOT NULL DEFAULT 'pending',
 CHECK(period_end >= period_start)
);
CREATE TABLE IF NOT EXISTS statement_rows (
 source_row_id INTEGER PRIMARY KEY,
 statement_id INTEGER NOT NULL REFERENCES statements(statement_id),
 page_number INTEGER NOT NULL CHECK(page_number>0),
 section TEXT NOT NULL, row_number INTEGER NOT NULL CHECK(row_number>0),
 raw_text TEXT NOT NULL, raw_entry_type TEXT, raw_symbol TEXT,
 raw_quantity TEXT, raw_price TEXT, raw_amount TEXT, raw_commission TEXT,
 external_reference TEXT,
 review_status TEXT NOT NULL DEFAULT 'pending',
 UNIQUE(statement_id,page_number,section,row_number)
);
CREATE TABLE IF NOT EXISTS movements (
 movement_id INTEGER PRIMARY KEY,
 account_id INTEGER NOT NULL REFERENCES accounts(account_id),
 source_row_id INTEGER UNIQUE REFERENCES statement_rows(source_row_id),
 movement_type TEXT NOT NULL CHECK(movement_type IN
 ('BUY','SELL','DIVIDEND','WITHHOLDING','INTEREST','CASH_IN','CASH_OUT',
 'INTERNAL_TRANSFER','FEE','OPENING_BALANCE','ADJUSTMENT')),
 ticker TEXT REFERENCES instruments(ticker) ON DELETE RESTRICT,
 trade_date TEXT NOT NULL, settlement_date TEXT, executed_at TEXT,
 source_sequence INTEGER,
 quantity_nanos INTEGER CHECK(quantity_nanos IS NULL OR quantity_nanos>0),
 unit_price_decimal TEXT,
 gross_amount_minor INTEGER CHECK(gross_amount_minor IS NULL OR gross_amount_minor>=0),
 commission_minor INTEGER NOT NULL DEFAULT 0 CHECK(commission_minor>=0),
 currency TEXT NOT NULL DEFAULT 'USD' CHECK(length(currency)=3),
 external_reference TEXT,
 related_movement_id INTEGER REFERENCES movements(movement_id),
 classification_status TEXT NOT NULL DEFAULT 'pending'
 CHECK(classification_status IN ('pending','confirmed')),
 status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','void')),
 notes TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CHECK(movement_type NOT IN ('BUY','SELL') OR
 (ticker IS NOT NULL AND quantity_nanos IS NOT NULL AND
 unit_price_decimal IS NOT NULL AND gross_amount_minor IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS cash_entries (
 cash_entry_id INTEGER PRIMARY KEY,
 movement_id INTEGER NOT NULL REFERENCES movements(movement_id) ON DELETE RESTRICT,
 cash_bucket TEXT NOT NULL CHECK(cash_bucket IN ('BROKER_CASH','BANK_SWEEP','EXTERNAL')),
 amount_minor INTEGER NOT NULL,
 currency TEXT NOT NULL CHECK(length(currency)=3)
);
CREATE TABLE IF NOT EXISTS holding_snapshots (
 snapshot_id INTEGER PRIMARY KEY,
 statement_id INTEGER NOT NULL REFERENCES statements(statement_id),
 ticker TEXT NOT NULL REFERENCES instruments(ticker) ON DELETE RESTRICT,
 quantity_nanos INTEGER NOT NULL CHECK(quantity_nanos>=0),
 market_price_decimal TEXT, market_value_minor INTEGER,
 average_cost_decimal TEXT, cost_basis_minor INTEGER,
 unrealized_pl_minor INTEGER,
 UNIQUE(statement_id,ticker)
);
CREATE TABLE IF NOT EXISTS movement_audit (
 audit_id INTEGER PRIMARY KEY,
 movement_id INTEGER NOT NULL REFERENCES movements(movement_id),
 action TEXT NOT NULL CHECK(action IN ('UPDATE','VOID','RESTORE')),
 previous_values_json TEXT NOT NULL,
 new_values_json TEXT NOT NULL,
 reason TEXT NOT NULL CHECK(length(trim(reason))>0),
 changed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_movements_position
 ON movements(account_id,ticker,trade_date,source_sequence);
CREATE INDEX IF NOT EXISTS idx_cash_movement ON cash_entries(movement_id);
CREATE VIEW IF NOT EXISTS portfolio_quantities AS
 SELECT account_id,ticker,currency,
 SUM(CASE WHEN movement_type='BUY' THEN quantity_nanos
          WHEN movement_type='SELL' THEN -quantity_nanos ELSE 0 END) AS quantity_nanos
 FROM movements
 WHERE status='active' AND classification_status='confirmed'
 AND movement_type IN ('BUY','SELL')
 GROUP BY account_id,ticker,currency;
INSERT OR IGNORE INTO portfolio_schema_version(version) VALUES(1);
COMMIT;
