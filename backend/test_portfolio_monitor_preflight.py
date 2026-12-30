import unittest
from unittest.mock import patch

from main import _portfolio_monitor_preflight


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class PortfolioMonitorPreflightTests(unittest.TestCase):
    @patch("main._fundai_dataset_catalog")
    @patch("main.get_supabase_cache", return_value={"cached": True})
    def test_all_cached_symbols_need_no_fundai_credits(self, mocked_cache, mocked_catalog):
        result = _portfolio_monitor_preflight("test-key", ["foulad", "femeli"], "2026-12-30")

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["estimated_credits"], 0)
        mocked_catalog.assert_not_called()

    @patch("main.requests.get")
    @patch("main._fundai_dataset_catalog")
    @patch("main.get_supabase_cache", return_value=None)
    def test_insufficient_balance_blocks_entire_monitoring_batch(self, mocked_cache, mocked_catalog, mocked_get):
        mocked_catalog.return_value = {
            "prices": {"cost": 2, "per_rows": 1, "available": True},
            "technical": {"cost": 1, "per_rows": 1, "available": True}
        }
        mocked_get.return_value = FakeResponse({"data": {"credits": 2}})

        result = _portfolio_monitor_preflight("test-key", ["foulad"], "2026-12-30")

        self.assertEqual(result["status"], "insufficient_credits")
        self.assertEqual(result["estimated_credits"], 3)
        self.assertEqual(result["credits_remaining"], 2)
        mocked_get.assert_called_once()


if __name__ == "__main__":
    unittest.main()
