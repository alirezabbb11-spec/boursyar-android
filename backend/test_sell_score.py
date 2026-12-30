import unittest

from main import calculate_sell_score


class SellScoreTests(unittest.TestCase):
    def test_downtrend_and_outflow_increase_sell_score(self):
        price = {"close_rial": 90, "individual_net_flow_rial": -100, "individual_buyer_power": 0.8}
        technical = {
            "sma_20_rial": 100,
            "ema_20_rial": 95,
            "rsi_14": 42,
            "macd_histogram_rial": -2,
            "adx_14": 30,
            "minus_di_14": 28,
            "plus_di_14": 12,
        }
        result = calculate_sell_score(price, technical)
        self.assertEqual(result["sell_score"], 12)
        self.assertIn("خروج پول حقیقی", result["sell_reasons"])
        self.assertIn("قدرت فروشنده حقیقی بیشتر از خریدار", result["sell_reasons"])

    def test_missing_money_flow_does_not_add_false_points(self):
        price = {"close_rial": 110}
        technical = {
            "sma_20_rial": 100,
            "ema_20_rial": 100,
            "rsi_14": 60,
            "macd_histogram_rial": 1,
            "adx_14": 20,
            "minus_di_14": 10,
            "plus_di_14": 12,
        }
        result = calculate_sell_score(price, technical)
        self.assertEqual(result["sell_score"], 0)
        self.assertEqual(result["sell_score_max"], 12)


if __name__ == "__main__":
    unittest.main()
