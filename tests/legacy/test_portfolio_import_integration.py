import contextlib
import copy
import io
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import pipeline
from src.import_statement_pilot import apply_import, validate
from src.portfolio_schema import initialize_portfolio


class PortfolioImportIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = self.root / "test_trading.db"
        self.pdf = self.root / "synthetic.pdf"
        self.pdf.write_bytes(b"Synthetic hash fixture; no personal data")
        self.data = {
            "period_start": "2026-01-01", "period_end": "2026-01-31",
            "opening_cash_minor": 0, "closing_cash_minor": 1000,
            "quantity_nanos": 1500000000, "cost_basis_minor": 1500,
            "commission_minor": 15, "market_value_minor": 1650,
            "market_price": "11.00", "average_cost": "10.00",
            "unrealized_pl_minor": 150,
            "movements": [
                {"date":"2026-01-02","type":"BUY","ticker":"CRM",
                 "qty":1000000000,"price":"10.00","amount":1000,
                 "commission":10,"page":6,"row":1},
                {"date":"2026-01-03","type":"BUY","ticker":"CRM",
                 "qty":500000000,"price":"10.00","amount":500,
                 "commission":5,"page":6,"row":2},
                {"date":"2026-01-02","type":"CASH_IN","ticker":None,
                 "qty":None,"price":None,"amount":1010,
                 "commission":0,"page":7,"row":1},
                {"date":"2026-01-03","type":"CASH_IN","ticker":None,
                 "qty":None,"price":None,"amount":505,
                 "commission":0,"page":7,"row":2},
                {"date":"2026-01-04","type":"CASH_IN","ticker":None,
                 "qty":None,"price":None,"amount":1000,
                 "commission":0,"page":7,"row":3},
            ],
        }
        with contextlib.closing(self.connection()) as conn, conn:
            pipeline.initialize_db(conn)
            initialize_portfolio(conn)
        for name, replacement in (("connect", self.connection), ("DB_PATH", self.db)):
            patcher = patch.object(pipeline, name, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)

    def connection(self):
        conn = sqlite3.connect(self.db)
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def scalar(self, query):
        with contextlib.closing(self.connection()) as conn:
            return conn.execute(query).fetchone()[0]

    def import_fixture(self, data=None):
        payload = self.data if data is None else data
        validate(payload)
        with contextlib.redirect_stdout(io.StringIO()):
            apply_import(payload, self.pdf, "Synthetic integration account")

    def counts(self):
        tables = ("accounts", "statements", "statement_rows", "movements",
                  "cash_entries", "holding_snapshots", "instruments")
        return {table:self.scalar(f"SELECT COUNT(*) FROM {table}") for table in tables}

    def test_successful_import_and_backup(self):
        self.import_fixture()
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM movements"), 5)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM statement_rows"), 5)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM cash_entries"), 5)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM holding_snapshots"), 1)
        self.assertEqual(self.scalar("SELECT quantity_nanos FROM portfolio_quantities"), 1500000000)
        self.assertEqual(self.scalar("SELECT SUM(amount_minor) FROM cash_entries"), 1000)
        with contextlib.closing(self.connection()) as conn:
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        backups = list(self.root.glob("trading-before-feb-import-*.db"))
        self.assertEqual(len(backups), 1)
        with contextlib.closing(sqlite3.connect(backups[0])) as backup:
            self.assertEqual(backup.execute("SELECT COUNT(*) FROM movements").fetchone()[0], 0)

    def test_duplicate_document_is_rejected(self):
        self.import_fixture()
        before = self.counts()
        with self.assertRaisesRegex(ValueError, "ya fue importado"):
            self.import_fixture()
        self.assertEqual(self.counts(), before)

    def test_failed_write_rolls_back_partial_import(self):
        with contextlib.closing(self.connection()) as conn, conn:
            conn.execute("""CREATE TRIGGER reject_second_cash_entry
                BEFORE INSERT ON cash_entries
                WHEN (SELECT COUNT(*) FROM cash_entries) >= 1
                BEGIN SELECT RAISE(ABORT, 'synthetic write failure'); END""")
        before = self.counts()
        with self.assertRaisesRegex(sqlite3.IntegrityError, "synthetic write failure"):
            self.import_fixture()
        self.assertEqual(self.counts(), before)

    def test_failed_final_reconciliation_rolls_back(self):
        with contextlib.closing(self.connection()) as conn, conn:
            conn.execute("""CREATE TRIGGER distort_cash AFTER INSERT ON cash_entries
                BEGIN UPDATE cash_entries SET amount_minor=amount_minor+1
                WHERE cash_entry_id=NEW.cash_entry_id; END""")
        before = self.counts()
        with self.assertRaisesRegex(ValueError, "Validacion posterior fallida"):
            self.import_fixture()
        self.assertEqual(self.counts(), before)

    def test_existing_positions_unchanged(self):
        with contextlib.closing(self.connection()) as conn, conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS positions (
                position_id INTEGER PRIMARY KEY, note TEXT)""")
            conn.execute("INSERT INTO positions(note) VALUES ('preserve me')")
        self.import_fixture()
        self.assertEqual(self.scalar("SELECT note FROM positions"), "preserve me")

    def test_invalid_preview_rejected_without_writing(self):
        payload = copy.deepcopy(self.data)
        payload["closing_cash_minor"] += 1
        before = self.counts()
        with self.assertRaisesRegex(ValueError, "no concilia"):
            self.import_fixture(payload)
        self.assertEqual(self.counts(), before)


if __name__ == "__main__":
    unittest.main()
