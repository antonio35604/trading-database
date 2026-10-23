import unittest
from unittest.mock import MagicMock, patch

from src.sheets_sync import (
    DASHBOARD_HEADERS,
    build_dashboard_row,
    build_full_dashboard_row,
    format_market_cap,
    sync_dashboard_table,
    sync_latest_daily_row,
)


class SheetsSyncTests(unittest.TestCase):
    def test_dashboard_headers_include_new_columns(self):
        self.assertEqual(DASHBOARD_HEADERS[3], "Industria")
        self.assertEqual(DASHBOARD_HEADERS[13], "Precio objetivo ($)")
        self.assertEqual(DASHBOARD_HEADERS[14], "Potencial (%)")
        self.assertEqual(len(DASHBOARD_HEADERS), 15)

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
            "sector": "Technology",
            "industry": "Consumer Electronics",
            "trade_date": "2026-10-02",
            "close": 333.69,
            "daily_change": 3.37,
            "daily_change_pct": 1.02,
            "volume": 33278552,
            "open": 333.26,
            "high": 334.54,
            "low": 330.61,
            "market_cap": 4869931925504.0,
            "target_mean": 400.0,
        }
        formatted = build_full_dashboard_row(row)
        self.assertEqual(formatted[0], "AAPL")
        self.assertEqual(formatted[1], "Apple Inc.")
        self.assertEqual(formatted[2], "Technology")
        self.assertEqual(formatted[3], "Consumer Electronics")
        self.assertEqual(formatted[4], "2026-10-02")
        self.assertEqual(formatted[5], 333.69)
        self.assertEqual(formatted[6], 3.37)
        self.assertEqual(formatted[7], "+1.02%")
        self.assertEqual(formatted[8], "33,278,552")
        self.assertEqual(formatted[12], "$4.87T")
        self.assertEqual(formatted[13], 400.0)
        self.assertEqual(formatted[14], "+19.87%")

    def test_build_full_dashboard_row_without_target(self):
        row = {
            "ticker": "MSFT",
            "name": "Microsoft Corporation",
            "sector": "Technology",
            "industry": "Software",
            "trade_date": "2026-10-02",
            "close": 400.0,
            "daily_change": 2.0,
            "daily_change_pct": 0.5,
            "volume": 1000000,
            "open": 398.0,
            "high": 401.0,
            "low": 397.0,
            "market_cap": 3000000000000.0,
            "target_mean": None,
        }
        formatted = build_full_dashboard_row(row)
        self.assertEqual(formatted[13], "-")
        self.assertEqual(formatted[14], "-")

    def test_sync_dashboard_table_writes_headers_and_rows(self):
        service = MagicMock()
        rows = [
            {
                "ticker": "AAPL",
                "name": "Apple Inc.",
                "sector": "Technology",
                "industry": "Consumer Electronics",
                "trade_date": "2026-10-02",
                "close": 333.69,
                "daily_change": 3.37,
                "daily_change_pct": 1.02,
                "volume": 33278552,
                "open": 333.26,
                "high": 334.54,
                "low": 330.61,
                "market_cap": 4869931925504.0,
                "target_mean": 400.0,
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
            range="Dashboard!A:O",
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

    @patch("src.sheets_sync.get_latest_daily_row", return_value=None)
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
