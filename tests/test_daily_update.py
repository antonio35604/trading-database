import unittest
from unittest.mock import patch

from src.daily_update import run_daily_update


class DailyUpdateTests(unittest.TestCase):
    @patch("src.daily_update.export_positions_sheet")
    @patch("src.daily_update.export_targets_sheet")
    @patch(
        "src.daily_update.sync_market_tabs",
        return_value={
            "updated": True,
            "count": 1,
            "symbol": "AAPL",
            "date": "2026-09-28",
        },
    )
    @patch("src.daily_update.run_targets_update")
    @patch("src.daily_update.run_market_pipeline")
    def test_run_daily_update_executes_pipeline_and_sync(
        self,
        mock_pipeline,
        mock_targets,
        mock_sync_tabs,
        mock_export_targets,
        mock_export_positions,
    ):
        result = run_daily_update(force_targets=False, target_days=15)

        mock_pipeline.assert_called_once()
        mock_targets.assert_called_once_with(force=False, max_age_days=15)
        mock_sync_tabs.assert_called_once()
        mock_export_targets.assert_called_once()
        mock_export_positions.assert_called_once()
        self.assertTrue(result["updated"])
        self.assertEqual(result["symbol"], "AAPL")

    @patch("src.daily_update.export_positions_sheet")
    @patch("src.daily_update.export_targets_sheet")
    @patch(
        "src.daily_update.sync_market_tabs",
        return_value={
            "updated": False,
            "reason": "No hay datos en SQLite",
        },
    )
    @patch("src.daily_update.run_targets_update")
    @patch("src.daily_update.run_market_pipeline")
    def test_run_daily_update_without_data(
        self,
        mock_pipeline,
        mock_targets,
        mock_sync_tabs,
        mock_export_targets,
        mock_export_positions,
    ):
        result = run_daily_update()

        mock_pipeline.assert_called_once()
        mock_targets.assert_called_once()
        mock_sync_tabs.assert_called_once()
        mock_export_targets.assert_called_once()
        mock_export_positions.assert_called_once()
        self.assertFalse(result["updated"])
        self.assertEqual(result["reason"], "No hay datos en SQLite")


if __name__ == "__main__":
    unittest.main()
