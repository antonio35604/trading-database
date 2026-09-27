import sqlite3
import unittest

from src.pipeline import initialize_db, save_price, upsert_instrument


class MarketDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.execute("PRAGMA foreign_keys = ON")
        initialize_db(self.conn)
        upsert_instrument(self.conn, "AAPL")

    def tearDown(self):
        self.conn.close()

    def test_first_session_has_no_daily_change(self):
        save_price(
            self.conn,
            "AAPL",
            {
                "date": "2026-09-22T00:00:00.000Z",
                "open": 99.0,
                "high": 101.0,
                "low": 98.0,
                "close": 100.0,
                "adjClose": 100.0,
                "volume": 1000,
            },
        )

        result = self.conn.execute(
            """
            SELECT close, daily_change, daily_change_pct
            FROM market_daily
            WHERE ticker = ? AND trade_date = ?
            """,
            ("AAPL", "2026-09-22"),
        ).fetchone()

        self.assertEqual(result[0], 100.0)
        self.assertIsNone(result[1])
        self.assertIsNone(result[2])

    def test_second_session_calculates_daily_change(self):
        for date, close in [
            ("2026-09-22T00:00:00.000Z", 100.0),
            ("2026-09-23T00:00:00.000Z", 105.0),
        ]:
            save_price(
                self.conn,
                "AAPL",
                {"date": date, "close": close, "adjClose": close, "volume": 1000},
            )

        result = self.conn.execute(
            """
            SELECT daily_change, daily_change_pct
            FROM market_daily
            WHERE ticker = ? AND trade_date = ?
            """,
            ("AAPL", "2026-09-23"),
        ).fetchone()

        self.assertAlmostEqual(result[0], 5.0)
        self.assertAlmostEqual(result[1], 5.0)

    def test_reimport_updates_without_duplicating(self):
        row = {
            "date": "2026-09-22T00:00:00.000Z",
            "close": 100.0,
            "adjClose": 100.0,
            "volume": 1000,
        }
        save_price(self.conn, "AAPL", row)
        save_price(self.conn, "AAPL", {**row, "close": 101.0, "volume": 1100})

        result = self.conn.execute(
            "SELECT COUNT(*), close, volume FROM market_daily WHERE ticker = ?",
            ("AAPL",),
        ).fetchone()

        self.assertEqual(result, (1, 101.0, 1100))


if __name__ == "__main__":
    unittest.main()