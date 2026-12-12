import sqlite3
import unittest
from pathlib import Path

SCHEMA = Path(__file__).resolve().parents[1] / "src" / "portfolio_schema.sql"

class PortfolioSchemaTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("CREATE TABLE instruments(ticker TEXT PRIMARY KEY)")
        self.conn.execute("INSERT INTO instruments VALUES ('TEST')")
        self.conn.commit()
        self.conn.executescript(SCHEMA.read_text(encoding="utf-8"))
        self.conn.execute("INSERT INTO accounts(alias) VALUES ('Demo')")
        self.conn.commit()

    def tearDown(self):
        self.conn.close()

    def trade(self, side='BUY', qty=1000000000, ticker='TEST'):
        return self.conn.execute("""
            INSERT INTO movements(account_id,movement_type,ticker,trade_date,
            quantity_nanos,unit_price_decimal,gross_amount_minor,classification_status)
            VALUES (1,?,?, '2026-02-01',?,'10.00',1000,'confirmed')
        """, (side,ticker,qty)).lastrowid

    def test_schema_is_repeatable(self):
        self.conn.executescript(SCHEMA.read_text(encoding="utf-8"))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM portfolio_schema_version").fetchone()[0],1)

    def test_unknown_ticker_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.trade(ticker='UNKNOWN')

    def test_negative_quantity_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.trade(qty=-1)

    def test_fractional_quantity_is_exact(self):
        self.trade(qty=111875)
        self.assertEqual(self.conn.execute("SELECT quantity_nanos FROM portfolio_quantities").fetchone()[0],111875)

    def test_identical_executions_are_allowed(self):
        self.trade()
        self.trade()
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM movements").fetchone()[0],2)

    def test_void_movement_excluded(self):
        movement = self.trade()
        self.conn.execute("UPDATE movements SET status='void' WHERE movement_id=?",(movement,))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM portfolio_quantities").fetchone()[0],0)

    def test_sell_reduces_quantity(self):
        self.trade(qty=2000000000)
        self.trade(side='SELL',qty=500000000)
        self.assertEqual(self.conn.execute("SELECT quantity_nanos FROM portfolio_quantities").fetchone()[0],1500000000)

    def test_pending_movement_excluded(self):
        movement = self.trade()
        self.conn.execute("UPDATE movements SET classification_status='pending' WHERE movement_id=?",(movement,))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM portfolio_quantities").fetchone()[0],0)

if __name__ == '__main__':
    unittest.main()
