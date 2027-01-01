import unittest
from unittest.mock import patch

from main import _fundamental_cost_estimate, _fundamental_cost_estimate_for_company, _fundamental_assessment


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

    @patch("main.get_supabase_cache")
    @patch("main._fundamental_cost_estimate")
    def test_cached_datasets_are_zero_cost_in_preflight(self, mocked_cost, mocked_cache):
        mocked_cost.return_value = {"ratios": 20, "statements_ttm": 20, "sales_raw": 45, "prices": 2, "technical": 1}
        mocked_cache.side_effect = lambda key, ttl: {"cached": True} if key.endswith("_ratios") or key.endswith("_technical") else None
        result, cached = _fundamental_cost_estimate_for_company("test-key", "foulad")
        self.assertEqual(result, {"ratios": 0, "statements_ttm": 20, "sales_raw": 45, "prices": 2, "technical": 0})
        self.assertEqual(set(cached), {"ratios", "technical"})

    @patch("main.get_supabase_cache", side_effect=RuntimeError("cache unavailable"))
    @patch("main._fundamental_cost_estimate")
    def test_cache_lookup_failure_uses_conservative_full_cost(self, mocked_cost, mocked_cache):
        mocked_cost.return_value = {"ratios": 20, "statements_ttm": 20, "sales_raw": 45, "prices": 2, "technical": 1}
        result, cached = _fundamental_cost_estimate_for_company("test-key", "foulad")
        self.assertEqual(sum(result.values()), 88)
        self.assertEqual(cached, [])

    def test_sparse_fundamental_data_never_gets_a_strong_label(self):
        self.assertEqual(_fundamental_assessment(3, 3), "داده بنیادی ناکافی برای نتیجه‌گیری")
        self.assertEqual(_fundamental_assessment(0, 2), "داده بنیادی ناکافی برای نتیجه‌گیری")

    def test_sufficient_fundamental_data_uses_score_ratio(self):
        self.assertEqual(_fundamental_assessment(5, 6), "قوی‌تر از نظر داده‌های موجود")
        self.assertEqual(_fundamental_assessment(2, 6), "دارای ریسک بنیادی قابل توجه")

    def test_preflight_estimate_does_not_reference_analysis_scoring_state(self):
        import inspect
        from main import estimate_fundamental_analysis
        source = inspect.getsource(estimate_fundamental_analysis)
        self.assertNotIn("scored", source)
        self.assertNotIn("warnings.append", source)


if __name__ == "__main__":
    unittest.main()


class FundamentalQualityTests(unittest.TestCase):
    def test_cached_unavailable_dataset_does_not_block_analysis(self):
        from main import _fundamental_missing_uncached_datasets
        catalog = {"prices": {"available": True}}
        required = ["ratios", "prices"]
        self.assertEqual(
            _fundamental_missing_uncached_datasets(catalog, required, ["ratios"]),
            []
        )

    def test_unavailable_uncached_dataset_blocks_analysis(self):
        from main import _fundamental_missing_uncached_datasets
        catalog = {"prices": {"available": True}}
        required = ["ratios", "prices"]
        self.assertEqual(
            _fundamental_missing_uncached_datasets(catalog, required, []),
            ["ratios"]
        )

    def test_financial_industry_excludes_generic_debt_equity_scoring(self):
        from main import _fundamental_industry_profile
        profile = _fundamental_industry_profile("بانک")
        self.assertEqual(profile["profile"], "financial")
        self.assertIn("debt_to_equity", profile["excluded_metrics"])

    def test_technical_assessment_is_descriptive_not_trade_signal(self):
        from main import _fundamental_technical_assessment
        result = _fundamental_technical_assessment({
            "rsi_14": 75, "macd_histogram_rial": 2, "adx_14": 30,
            "latest_close_price_rial": 110, "sma_20_rial": 100, "ema_20_rial": 105
        })
        self.assertEqual(result["status"], "indicative")
        self.assertIn("سیگنال خرید یا فروش نیست", result["summary"])
        self.assertTrue(result["signals"])
