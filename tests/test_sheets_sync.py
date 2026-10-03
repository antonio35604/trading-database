from unittest.mock import MagicMock, patch
import unittest
from unittest.mock import MagicMock

from src.sheets_sync import build_dashboard_row, sync_latest_daily_row

class SheetsSyncTests(unittest.TestCase):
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