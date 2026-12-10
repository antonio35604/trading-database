import sqlite3
import unittest
from unittest.mock import MagicMock, patch

from src.sync_market_sheets import (
    DASHBOARD_HEADERS,
    build_dashboard_row,
    build_full_dashboard_row,
    format_market_cap,
    get_all_dashboard_rows,
    sync_dashboard_table,
    sync_latest_daily_row,
)


class SheetsSyncTests(unittest.TestCase):
    def test_dashboard_headers_match_requested_order(self):
        expected = [
            "Ticker",
            "Nombre",
            "Industria",
            "Precio objetivo ($)",
            "Recomendación",
            "Cierre ($)",
            "Var. ($)",
            "Var. (%)",
            "Cap. Mercado",
            "Volumen",
            "Fecha",
        ]
        self.assertEqual(DASHBOARD_HEADERS, expected)
        self.assertEqual(len(DASHBOARD_HEADERS), 11)

    def test_build_dashboard_row(self):
        row = {
            "trade_date": "2026-10-02",
            "symbol": "AAPL",
            "open": 100.0,
            "high": 105.0,
            "low": 99.0,
            "close": 104.0,
            "volume": 123456,
        }

        expected = [
            "2026-10-02",
            "AAPL",
            100.0,
            105.0,
            99.0,
            104.0,
            123456,
        ]

        self.assertEqual(build_dashboard_row(row), expected)

    def test_format_market_cap(self):
        self.assertEqual(format_market_cap(None), "-")
        self.assertEqual(format_market_cap(0), "-")
        self.assertEqual(format_market_cap(4.5e12), "$4.50T")
        self.assertEqual(format_market_cap(2.3e9), "$2.30B")
        self.assertEqual(format_market_cap(150e6), "$150.00M")

    def test_build_full_dashboard_row(self):
        row = {
            "ticker": "AAPL",
            "name": "Apple Inc.",
            "industry": "Consumer Electronics",
            "trade_date": "2026-10-02",
            "close": 333.69,
            "daily_change": 3.37,
            "daily_change_pct": 1.02,
            "volume": 33278552,
            "market_cap": 4869931925504.0,
            "target_mean": 400.0,
            "recommendation": "strong_buy",
        }
        formatted = build_full_dashboard_row(row)
        self.assertEqual(
            formatted,
            [
                "AAPL",
                "Apple Inc.",
                "Consumer Electronics",
                400.0,
                "Strong Buy",
                333.69,
                3.37,
                "+1.02%",
                "$4.87T",
                "33,278,552",
                "2026-10-02",
            ],
        )

    def test_build_full_dashboard_row_without_target(self):
        row = {
            "ticker": "MSFT",
            "name": "Microsoft Corporation",
            "industry": "Software",
            "trade_date": "2026-10-02",
            "close": 400.0,
            "daily_change": 2.0,
            "daily_change_pct": 0.5,
            "volume": 1000000,
            "market_cap": 3000000000000.0,
            "target_mean": None,
            "recommendation": None,
        }
        formatted = build_full_dashboard_row(row)
        self.assertEqual(formatted[3], "-")
        self.assertEqual(formatted[4], "-")

    def test_get_all_dashboard_rows_orders_by_market_cap_desc(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.executescript(
            """
            CREATE TABLE instruments (
                ticker TEXT PRIMARY KEY,
                name TEXT,
                exchange TEXT,
                sector TEXT,
                industry TEXT,
                asset_type TEXT NOT NULL DEFAULT 'stock',
                currency TEXT DEFAULT 'USD',
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE market_daily (
                ticker TEXT NOT NULL,
                trade_date TEXT NOT NULL,
                open REAL,
                high REAL,
                low REAL,
                close REAL,
                adj_close REAL,
                volume INTEGER,
                daily_change REAL,
                daily_change_pct REAL,
                market_cap REAL,
                source TEXT NOT NULL,
                downloaded_at TEXT NOT NULL,
                PRIMARY KEY (ticker, trade_date)
            );
            CREATE TABLE analyst_price_targets (
                ticker TEXT PRIMARY KEY,
                target_mean REAL,
                target_high REAL,
                target_low REAL,
                target_median REAL,
                analysts INTEGER,
                recommendation TEXT,
                recommendation_mean REAL,
                source TEXT NOT NULL DEFAULT 'yfinance',
                updated_at TEXT NOT NULL
            );
            INSERT INTO instruments VALUES ('SMALL', 'Small Co', 'NASDAQ', 'Tech', 'Software', 'stock', 'USD', 1, '2026-01-01', '2026-01-01');
            INSERT INTO instruments VALUES ('BIG', 'Big Co', 'NASDAQ', 'Tech', 'Hardware', 'stock', 'USD', 1, '2026-01-01', '2026-01-01');
            INSERT INTO instruments VALUES ('NOCAP', 'No Cap Co', 'NYSE', 'Energy', 'Oil', 'stock', 'USD', 1, '2026-01-01', '2026-01-01');

            INSERT INTO market_daily VALUES ('SMALL', '2026-10-02', 50, 52, 49, 51, 51, 100000, 1, 2.0, 5e9, 'yfinance', '2026-10-02');
            INSERT INTO market_daily VALUES ('BIG', '2026-10-02', 200, 210, 199, 205, 205, 5000000, 5, 2.5, 2e12, 'yfinance', '2026-10-02');
            INSERT INTO market_daily VALUES ('NOCAP', '2026-10-02', 10, 11, 9, 10, 10, 50000, 0, 0.0, NULL, 'yfinance', '2026-10-02');

            INSERT INTO analyst_price_targets VALUES ('BIG', 250.0, 280.0, 220.0, 250.0, 30, 'buy', 1.8, 'yfinance', '2026-10-02');
            INSERT INTO analyst_price_targets VALUES ('SMALL', 60.0, 70.0, 55.0, 60.0, 10, 'hold', 2.8, 'yfinance', '2026-10-02');
            """
        )
        try:
            rows = get_all_dashboard_rows(conn)
            self.assertEqual([r["ticker"] for r in rows], ["BIG", "SMALL", "NOCAP"])
            self.assertEqual(rows[0]["recommendation"], "buy")
            self.assertIsNone(rows[2]["recommendation"])
        finally:
            conn.close()

    def test_sync_dashboard_table_writes_headers_and_rows(self):
        service = MagicMock()
        rows = [
            {
                "ticker": "AAPL",
                "name": "Apple Inc.",
                "industry": "Consumer Electronics",
                "trade_date": "2026-10-02",
                "close": 333.69,
                "daily_change": 3.37,
                "daily_change_pct": 1.02,
                "volume": 33278552,
                "market_cap": 4869931925504.0,
                "target_mean": 400.0,
                "recommendation": "buy",
            }
        ]
        res = sync_dashboard_table(
            service=service,
            spreadsheet_id="test-id",
            tab_name="Dashboard",
            rows=rows,
        )
        self.assertTrue(res["updated"])
        self.assertEqual(res["count"], 1)
        self.assertEqual(res["symbols"], ["AAPL"])
        service.spreadsheets().values().clear.assert_called_once_with(
            spreadsheetId="test-id",
            range="Dashboard!A:K",
        )
        service.spreadsheets().values().update.assert_called_once()

    def test_sync_writes_latest_row(self):
        latest_row = {
            "trade_date": "2026-10-02",
            "symbol": "AAPL",
            "open": 100.0,
            "high": 105.0,
            "low": 99.0,
            "close": 104.0,
            "volume": 123456,
        }

        service = MagicMock()
        result = sync_latest_daily_row(
            service=service,
            spreadsheet_id="test-id",
            tab_name="Dashboard",
            latest_row=latest_row,
        )

        service.spreadsheets().values().update.assert_called_once_with(
            spreadsheetId="test-id",
            range="Dashboard!A1",
            valueInputOption="USER_ENTERED",
            body={
                "values": [
                    [
                        "2026-10-02",
                        "AAPL",
                        100.0,
                        105.0,
                        99.0,
                        104.0,
                        123456,
                    ]
                ]
            },
        )

        self.assertTrue(result["updated"])
        self.assertEqual(result["symbol"], "AAPL")

    @patch("src.sync_market_sheets.get_latest_daily_row", return_value=None)
    def test_sync_without_data_does_not_write(self, _mock_latest_row):
        service = MagicMock()

        result = sync_latest_daily_row(
            service=service,
            spreadsheet_id="test-id",
            tab_name="Dashboard",
        )

        service.spreadsheets().values().update.assert_not_called()
        self.assertFalse(result["updated"])
        self.assertEqual(result["reason"], "No hay datos en SQLite")


if __name__ == "__main__":
    unittest.main()