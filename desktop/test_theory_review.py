import json
import unittest

from desktop.theory_review import OCCUPANCY, evaluate, report


class TheoryReviewTests(unittest.TestCase):
    def test_unknown_effect_never_gets_complete_score_or_band(self):
        card = {"total_points": 8.0, "band": "明显高于", "confidence": "high",
                "unknown_templates": ["unpriced_effect"], "effects_detail": []}
        result = evaluate(card)
        self.assertEqual(result["status"], "partial")
        self.assertIsNone(result["theoretical_points"])
        self.assertEqual(result["included_points"], 8.0)
        self.assertEqual(result["band"], "数据不足")
        self.assertEqual(result["confidence"], "low")

    def test_assumed_card_has_explicit_interval(self):
        card = {"total_points": 8.0, "band": "同组正常", "confidence": "low",
                "unknown_templates": [], "effects_detail": [
                    {"template": "draw", "default": True}]}
        result = evaluate(card)
        self.assertEqual(result["status"], "assumed")
        self.assertEqual(len(result["interval"]), 2)
        self.assertLessEqual(result["interval"][0], 8.0)
        self.assertGreaterEqual(result["interval"][1], 8.0)
        self.assertIn("不是统计置信区间", result["interval_note"])

    def test_default_quantity_caps_display_confidence(self):
        card = {"total_points": 8.0, "band": "同组正常", "confidence": "high",
                "unknown_templates": [], "effects_detail": [
                    {"template": "draw", "default": True}]}
        result = evaluate(card)
        self.assertEqual(result["status"], "assumed")
        self.assertEqual(result["confidence"], "low")
        self.assertEqual(result["theoretical_points"], 8.0)

    def test_unresolved_legacy_prior_abstains_from_full_score(self):
        card = {"total_points": 8.0, "band": "明显高于同组", "confidence": "low",
                "unknown_templates": [], "effects_detail": [
                    {"template": "devdeck_example", "points": 1.5,
                     "assumption": "legacy_named_card_prior"}]}
        result = evaluate(card)
        self.assertEqual(result["status"], "partial")
        self.assertIsNone(result["theoretical_points"])
        self.assertEqual(result["unpriced_templates"], ["devdeck_example"])
        self.assertEqual(result["included_points"], 8.0)

    def test_conditional_effect_does_not_look_certain(self):
        card = {"effect": "部署：若友方总部防御力不大于 10，获得 +6+6。",
                "effect_points": 12, "total_points": 17.6, "band": "明显高于同组",
                "confidence": "high", "effects_detail": [
                    {"template": "self_buff", "points": 12, "default": False}]}
        result = evaluate(card)
        self.assertEqual(result["status"], "assumed")
        self.assertEqual(result["confidence"], "low")
        self.assertIn("conditional_or_variable_trigger", result["assumption_flags"])

    def test_group_target_count_is_declared_as_assumption(self):
        card = {"effect": "使所有友方单位获得 +1+1。", "total_points": 10,
                "confidence": "medium", "effects_detail": [
                    {"template": "aoe_buff_friendly", "points": 10,
                     "note": "群体增益 × 2 目标", "default": False}]}
        result = evaluate(card)
        self.assertEqual(result["status"], "assumed")
        self.assertIn("assumed_affected_targets", result["assumption_flags"])

    def test_unresolved_derivative_abstains_and_resolved_one_is_assumed(self):
        base = {"total_points": 8, "band": "同组正常", "confidence": "high",
                "effects_detail": [], "unknown_templates": []}
        missing = {**base, "derivatives": {"events": [{"kind": "develop_counted",
                    "resolution": "ambiguous_refused"}]}}
        self.assertEqual(evaluate(missing)["status"], "partial")
        self.assertIsNone(evaluate(missing)["theoretical_points"])
        resolved = {**base, "derivatives": {"events": [{"kind": "add_named",
                     "resolution": "unique"}]}}
        self.assertEqual(evaluate(resolved)["status"], "assumed")
        self.assertEqual(evaluate(resolved)["confidence"], "low")

    def test_full_pool_is_accounted_without_claiming_calibration(self):
        cards = json.loads(OCCUPANCY.read_text(encoding="utf-8"))["cards"]
        result = report(cards)
        self.assertEqual(result["cards_total"], 1646)
        self.assertEqual(sum(result["status_counts"].values()), 1646)
        self.assertEqual(result["uncalibrated"], 1646)
        self.assertEqual(len(result["partial_cards"]), sum(
            evaluate(card)["status"] == "partial" for card in cards))


if __name__ == "__main__":
    unittest.main()
