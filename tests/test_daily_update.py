import unittest
from unittest.mock import patch

from src.daily_update import run_daily_update


class DailyUpdateTests(unittest.TestCase):
    @patch("src.daily_update.export_screener_sheet")
    @patch("src.daily_update.export_ticker_summary_sheet")
    @patch("src.daily_update.export_dividends_to_sheets")
    @patch("src.daily_update.export_positions_sheet")
    @patch("src.daily_update.export_targets_sheet")
    @patch(
        "src.daily_update.sync_market_tabs",
        return_value={
            "updated": True,
            "rows": 113,
            "date": "2026-12-09",
            "market_current_synced": True,
        },
    )
    @patch(
        "src.daily_update.run_dividend_update",
        return_value={"updated": 0, "skipped": 113},
    )
    @patch("src.daily_update.run_targets_update")
    @patch("src.daily_update.run_market_pipeline")
    def test_run_daily_update_executes_pipeline_and_sync(
        self,
        mock_pipeline,
        mock_targets,
        mock_dividends,
        mock_sync_tabs,
        mock_export_targets,
        mock_export_positions,
        mock_export_dividends,
        mock_export_ticker_summary,
        mock_export_screener,
    ):
        result = run_daily_update(
            force_targets=False,
            target_days=15,
            force_dividends=False,
            dividend_days=7,
        )

        mock_pipeline.assert_called_once()
        mock_targets.assert_called_once_with(force=False, max_age_days=15)
        mock_dividends.assert_called_once_with(force=False, max_age_days=7)
        mock_sync_tabs.assert_called_once()
        mock_export_targets.assert_called_once()
        mock_export_positions.assert_called_once()
        mock_export_dividends.assert_called_once()
        mock_export_ticker_summary.assert_called_once()
        mock_export_screener.assert_called_once()
        self.assertTrue(result["updated"])
        self.assertEqual(result["rows"], 113)

    @patch("src.daily_update.export_screener_sheet")
    @patch("src.daily_update.export_ticker_summary_sheet")
    @patch("src.daily_update.export_dividends_to_sheets")
    @patch("src.daily_update.export_positions_sheet")
    @patch("src.daily_update.export_targets_sheet")
    @patch(
        "src.daily_update.sync_market_tabs",
        return_value={
            "updated": False,
            "reason": "market_current.csv está vacío",
        },
    )
    @patch(
        "src.daily_update.run_dividend_update",
        return_value={"updated": 0, "skipped": 0},
    )
    @patch("src.daily_update.run_targets_update")
    @patch("src.daily_update.run_market_pipeline")
    def test_run_daily_update_without_data(
        self,
        mock_pipeline,
        mock_targets,
        mock_dividends,
        mock_sync_tabs,
        mock_export_targets,
        mock_export_positions,
        mock_export_dividends,
        mock_export_ticker_summary,
        mock_export_screener,
    ):
        result = run_daily_update()

        mock_pipeline.assert_called_once()
        mock_targets.assert_called_once()
        mock_dividends.assert_called_once()
        mock_sync_tabs.assert_called_once()
        mock_export_targets.assert_called_once()
        mock_export_positions.assert_called_once()
        mock_export_dividends.assert_called_once()
        mock_export_ticker_summary.assert_called_once()
        mock_export_screener.assert_called_once()
        self.assertFalse(result["updated"])
        self.assertEqual(result["reason"], "market_current.csv está vacío")


if __name__ == "__main__":
    unittest.main()
