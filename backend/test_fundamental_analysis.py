import unittest
from unittest.mock import patch

from main import _fundamental_cost_estimate


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FundamentalCostEstimateTests(unittest.TestCase):
    @patch("main.requests.get")
    def test_estimate_uses_current_dataset_prices_and_row_blocks(self, mocked_get):
        mocked_get.return_value = FakeResponse({
            "data": [
                {"key": "ratios", "cost": 20, "per_rows": 20, "available": True},
                {"key": "statements_ttm", "cost": 20, "per_rows": 1, "available": True},
                {"key": "sales_raw", "cost": 15, "per_rows": 1, "available": True},
                {"key": "prices", "cost": 1, "per_rows": 10, "available": True},
                {"key": "technical", "cost": 1, "per_rows": 6, "available": True}
            ]
        })
        result = _fundamental_cost_estimate("test-key")
        self.assertEqual(result, {
            "ratios": 20,
            "statements_ttm": 20,
            "sales_raw": 45,
            "prices": 2,
            "technical": 1
        })

    @patch("main.requests.get")
    def test_unavailable_dataset_uses_documented_fallback_for_estimate(self, mocked_get):
        mocked_get.return_value = FakeResponse({
            "data": [{"key": "ratios", "cost": 20, "per_rows": 20, "available": False}]
        })
        result = _fundamental_cost_estimate("test-key")
        self.assertEqual(result["ratios"], 20)


if __name__ == "__main__":
    unittest.main()
