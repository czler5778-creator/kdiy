"""天气评估验收：R53 结构、入口边界与 3^3 选择期望。"""
import json
import math
import unittest
from pathlib import Path

from tools.card_analysis import weather_eval, meta_effects


class WeatherEvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cards = json.loads((weather_eval.ROOT / "platform/local/card-occupancy-v0.json")
                               .read_text(encoding="utf-8"))["cards"]
        cls.by_id = {card["id"]: card for card in cls.cards}

    def test_catalogue_and_official_pool_boundary(self):
        report = weather_eval.build_report(self.cards)
        self.assertEqual(len(report["variants"]), 27)
        self.assertEqual(len(report["entry_ids"]), 3)
        self.assertEqual({v["tier"] for v in report["variants"]}, {2, 4, 6})
        self.assertFalse({v["id"] for v in report["variants"]} & set(self.by_id))
        self.assertIsNone(report["value"])

    def test_entry_is_not_playable_or_deck_card(self):
        for card_id in ("blue_sky", "mist", "gale"):
            value = weather_eval.classify_card(self.by_id[card_id])
            self.assertEqual(value["roles"], ["direction_entry"])
            self.assertFalse(value["playable"])
            self.assertFalse(value["deck_eligible"])
            self.assertIsNone(value["value"])

    def test_forecast_sources_and_payoffs_are_distinct(self):
        self.assertEqual(weather_eval.classify_card(self.by_id["coastwatchers"])
                         ["forecast_trigger"], "on_deploy")
        self.assertEqual(weather_eval.classify_card(self.by_id["us_weather_bureau"])
                         ["forecast_trigger"], "optional_choice")
        pioneer = weather_eval.classify_card(self.by_id["22nd_pioneers"])
        self.assertIn("forecast_observer", pioneer["roles"])
        self.assertNotIn("forecast_source", pioneer["roles"])
        self.assertIn("rain", weather_eval.classify_card(self.by_id["surprise_engagement"])
                      ["payoff_directions"])

    def test_exact_choice_expectation_includes_premium_once(self):
        rows = weather_eval.catalogue()["variants"]
        utilities = {row["id"]: (10 if row["tier"] == 2 else 0) for row in rows}
        result = weather_eval.evaluate_direction(
            "mist", utilities, cp_shadow_price=1,
            hand_space_probability=0.5, use_probability=0.8, delay_factor=0.75)
        self.assertEqual(result["outcomes"], 27)
        self.assertEqual(result["expected_best_net_before_delivery"], 8)
        self.assertAlmostEqual(result["random_choice_net_before_delivery"], 8 / 3, places=5)
        self.assertEqual(result["expected_after_constraints"], 2.4)
        self.assertEqual(result["chosen_tier_counts"], {"2": 27})
        self.assertAlmostEqual(result["choice_premium_included"], 8 - 8 / 3, places=5)

    def test_weather_meta_does_not_mislabel_discount_or_forecast(self):
        cases = (
            ({"name": "cost_delta", "value": -1}, "友方天气牌具有 -1 花费。", "weather_cost_discount"),
            ({"name": "cost_delta", "value": -3}, "若本回合使用过降雨牌，具有 -3 花费。", "conditional_cost_discount"),
            ({"name": "weather_forecast_marker"}, "攻击总部后，预报。", "forecast"),
            ({"name": "deploy_forecast_only"}, "部署：预报。", "forecast"),
        )
        for template, effect, verb in cases:
            item = meta_effects.meta_from_template(template, {"effect": effect})
            self.assertEqual(item["verb"], verb)
            self.assertTrue(item["uncalibrated"])

    def test_missing_or_nonfinite_inputs_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "缺少"):
            weather_eval.evaluate_direction("gale", {}, cp_shadow_price=1,
                hand_space_probability=1, use_probability=1, delay_factor=1)
        rows = weather_eval.catalogue()["variants"]
        values = {row["id"]: 1 for row in rows}
        values["wx_gale_2a"] = math.nan
        with self.assertRaisesRegex(ValueError, "有限数字"):
            weather_eval.evaluate_direction("gale", values, cp_shadow_price=1,
                hand_space_probability=1, use_probability=1, delay_factor=1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
