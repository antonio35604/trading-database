import unittest
from unittest.mock import patch

from src.daily_update import run_daily_update


class DailyUpdateTests(unittest.TestCase):
    @patch("src.daily_update.run_sync", return_value={
        "updated": True,
        "symbol": "AAPL",
        "date": "2026-09-28",
    })
    @patch("src.daily_update.run")
    def test_run_daily_update_executes_pipeline_and_sync(
        self, mock_run, mock_run_sync
    ):
        result = run_daily_update()

        mock_run.assert_called_once()
        mock_run_sync.assert_called_once()
        self.assertTrue(result["updated"])
        self.assertEqual(result["symbol"], "AAPL")

    @patch("src.daily_update.run_sync", return_value={
        "updated": False,
        "reason": "No hay datos en SQLite",
    })
    @patch("src.daily_update.run")
    def test_run_daily_update_without_data(
        self, mock_run, mock_run_sync
    ):
        result = run_daily_update()

        mock_run.assert_called_once()
        mock_run_sync.assert_called_once()
        self.assertFalse(result["updated"])
        self.assertEqual(result["reason"], "No hay datos en SQLite")


if __name__ == "__main__":
    unittest.main()