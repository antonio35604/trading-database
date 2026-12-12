import os
from unittest.mock import MagicMock, patch

import requests
import src.market_pipeline as pipeline

import sqlite3
import unittest

from src.market_pipeline import initialize_db, save_price, upsert_instrument
from src.market_pipeline import get_active_tickers

import csv
import tempfile
from pathlib import Path

class MarketDatabaseTests(unittest.TestCase):
    def test_export_current_contains_latest_row_per_ticker(self):
        upsert_instrument(self.conn, "MSFT")

        for ticker, date, close in [
            ("AAPL", "2026-09-22T00:00:00.000Z", 100.0),
            ("AAPL", "2026-09-23T00:00:00.000Z", 105.0),
            ("MSFT", "2026-09-23T00:00:00.000Z", 200.0),
        ]:
            save_price(
                self.conn,
                ticker,
                {
                    "date": date,
                    "close": close,
                    "adjClose": close,
                    "volume": 1000,
                },
            )

        with tempfile.TemporaryDirectory() as temp_dir:
            with patch.object(pipeline, "DATA_DIR", Path(temp_dir)):
                pipeline.export_current(self.conn)
                current_file = Path(temp_dir) / "market_current.csv"
                history_file = Path(temp_dir) / "market_history.csv"

                self.assertTrue(current_file.exists())
                self.assertFalse(history_file.exists())

                pipeline.export_current(self.conn, export_history=True)
                self.assertTrue(history_file.exists())

            with current_file.open(encoding="utf-8", newline="") as file:
                rows = list(csv.DictReader(file))

        self.assertEqual(len(rows), 2)

        exported = {row["ticker"]: row for row in rows}
        self.assertEqual(exported["AAPL"]["trade_date"], "2026-09-23")
        self.assertEqual(exported["AAPL"]["close"], "105.0")
        self.assertEqual(exported["MSFT"]["trade_date"], "2026-09-23")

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

    def test_get_active_tickers_returns_only_active_instruments(self):
        upsert_instrument(self.conn, "AAPL")
        upsert_instrument(self.conn, "MSFT")
        upsert_instrument(self.conn, "OLD")

        self.conn.execute(
            "UPDATE instruments SET is_active = 0 WHERE ticker = ?",
            ("OLD",),
        )
        self.conn.commit()

        tickers = get_active_tickers(self.conn)

        self.assertEqual(tickers, ["AAPL", "MSFT"])

    def test_get_active_tickers_returns_empty_list_without_active_instruments(self):
        self.conn.execute(
            """
            UPDATE instruments
            SET is_active = 0
            """
        )
        self.conn.commit()

        tickers = get_active_tickers(self.conn)

        self.assertEqual(tickers, [])
        
class TiingoClientTests(unittest.TestCase):
    def setUp(self):
        self.original_token = pipeline.TOKEN
        pipeline.TOKEN = "test-token"

    def tearDown(self):
        pipeline.TOKEN = self.original_token

    def test_tiingo_prices_requires_token(self):
        pipeline.TOKEN = ""

        with self.assertRaisesRegex(RuntimeError, "Falta TIINGO_API_TOKEN"):
            pipeline.tiingo_prices("AAPL")

    @patch("src.market_pipeline.TIINGO_SESSION.get")
    def test_tiingo_prices_rejects_empty_response(self, mock_get):
        response = MagicMock()
        response.status_code = 200
        response.json.return_value = []
        mock_get.return_value = response

        with self.assertRaisesRegex(ValueError, "Tiingo no devolvió datos"):
            pipeline.tiingo_prices("AAPL")

        response.raise_for_status.assert_called_once()

    @patch("src.market_pipeline.TIINGO_SESSION.get")
    def test_tiingo_prices_propagates_http_error(self, mock_get):
        response = MagicMock()
        response.status_code = 401
        response.raise_for_status.side_effect = requests.HTTPError("401 Client Error")
        mock_get.return_value = response

        with self.assertRaises(requests.HTTPError):
            pipeline.tiingo_prices("AAPL")

        response.json.assert_not_called()

if __name__ == "__main__":
    unittest.main()