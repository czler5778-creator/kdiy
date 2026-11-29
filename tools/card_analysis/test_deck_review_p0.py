import unittest
from unittest.mock import patch

from . import deck_archetype, deck_optimizer, deck_packages, deck_probability, deck_review, deck_threats

SAMPLE = "%%38|5ChHjQp2s0zjzq;5Z6wpetFzw;5Bp1p6pczpzs;zi"


class DeckReviewP0Tests(unittest.TestCase):
    def test_role_profile_uses_points_and_primary(self):
        record = {
            "meta_effects": [
                {"verb": "draw", "points": 3.0},
                {"verb": "damage", "points": 1.0},
                {"verb": "damage", "points": 1.0},
            ],
            "roles": ["draw", "removal"],
        }
        profile = deck_review._role_profile(record)
        self.assertEqual(profile["draw"]["points"], 3.0)
        self.assertEqual(profile["removal"]["points"], 2.0)
        self.assertEqual(deck_review._primary_role(profile), "draw")

    def test_grade_letter_boundaries(self):
        self.assertEqual(deck_review._letter(90), "S")
        self.assertEqual(deck_review._letter(85), "A+")
        self.assertEqual(deck_review._letter(80), "A")
        self.assertEqual(deck_review._letter(74), "A-")
        self.assertEqual(deck_review._letter(68), "B+")
        self.assertEqual(deck_review._letter(0), "D")

    def test_opening_probability_is_bounded_and_has_turns(self):
        self.assertAlmostEqual(deck_probability.at_least_one(39, 0, 4), 0.0)
        self.assertAlmostEqual(deck_probability.at_least_one(39, 39, 4), 1.0)
        p = deck_probability.at_least_one(39, 8, 4)
        self.assertGreater(p, 0.0)
        self.assertLess(p, 1.0)
        report = deck_probability.opening_report([
            {"count": 8, "cost": 1, "primary_role": "removal"},
            {"count": 8, "cost": 3, "primary_role": "draw"},
            {"count": 8, "cost": 6, "primary_role": "ramp"},
        ])
        self.assertEqual(len(report["by_turn"]), 6)
        self.assertIn("p_no_early", report)
        self.assertIn("role_access", report)

    def test_archetype_goal_wins_and_fit_has_targets(self):
        key, source = deck_archetype.detect("快攻/节奏", "控制慢速", 2.1)
        self.assertEqual(key, "control")
        self.assertEqual(source, "目标关键词")
        fit = deck_archetype.fit(key, {"removal": 7, "draw": 12, "ramp": 4}, 23)
        self.assertEqual(fit["label"], "控制")
        self.assertEqual(fit["early_status"], "达标")
        self.assertEqual(len(fit["checks"]), 3)

    def test_package_graph_enabler_payoff(self):
        graph = deck_packages.build([
            {"card_id": "a", "name": "预报", "count": 2, "effect": "预报：晴天", "primary_role": "draw"},
            {"card_id": "b", "name": "收益", "count": 2, "effect": "天气牌：造成伤害", "primary_role": "removal"},
            {"card_id": "c", "name": "增益", "count": 2, "effect": "使友军 +1+1", "primary_role": "buff"},
        ])
        weather = [item for item in graph if item["axis"] == "weather"][0]
        buff = [item for item in graph if item["axis"] == "buff_wide"][0]
        self.assertEqual(weather["status"], "待估值")
        self.assertEqual(buff["status"], "不完整")

    def test_forecast_without_text_payoff_is_not_auto_penalized(self):
        before = deck_review._grade({"weather": 0}, {}, 8, 3, 39, 0, 0,
                                    0.7, None, "中速", True, "low", 18)
        forecast = deck_review._grade({"weather": 6, "weather_payoff": 0}, {},
                                      8, 3, 39, 0, 0, 0.7, None, "中速", True,
                                      "low", 18)
        self.assertEqual(before["dimensions"]["synergy"],
                         forecast["dimensions"]["synergy"])

    def test_optimizer_does_not_assign_weather_bundle_bonus(self):
        from . import common
        catalog = common.load_catalog()
        deck = catalog.parse(SAMPLE)
        occ = deck_optimizer._occupancy()
        replace = deck_optimizer._replaceability_map(occ)
        result = deck_optimizer._score(catalog, deck, "standard", {}, occ,
                                       replace, "balanced")
        self.assertEqual(result["weather_bonus"], 0)

    def test_threat_matrix_marks_unseen_as_unknown(self):
        graph = deck_threats.build([
            {"card_id": "a", "name": "对空", "count": 2, "effect": "对空军造成 3 点伤害", "primary_role": "removal"},
            {"card_id": "b", "name": "普解", "count": 1, "effect": "消灭一个单位", "primary_role": "removal"},
        ])
        by_key = {item["threat"]: item for item in graph["matrix"]}
        self.assertEqual(by_key["air"]["status"], "有候选答案")
        self.assertEqual(by_key["wide"]["status"], "未识别")
        self.assertEqual(graph["confidence"], "low")

    def test_hq_damage_and_own_unit_death_are_not_ground_answers(self):
        graph = deck_threats.build([
            {"card_id": "hq", "count": 2, "primary_role": "removal",
             "effect": "亡计：对敌方总部造成 3 点伤害。"},
            {"card_id": "own", "count": 1, "primary_role": "removal",
             "effect": "将 1 个友方单位加入阵线。回合结束时，将其消灭。"},
            {"card_id": "friendly", "count": 1, "primary_role": "removal",
             "effect": "对 1 个友方单位造成 2 点伤害。"},
            {"card_id": "real", "count": 1, "primary_role": "removal",
             "effect": "对 1 个敌方单位造成 3 点伤害。"},
        ])
        ground = next(row for row in graph["matrix"] if row["threat"] == "ground")
        self.assertEqual(ground["status"], "有候选答案")
        self.assertEqual(ground["count"], 1)
        self.assertEqual([row["card_id"] for row in ground["answers"]], ["real"])

    def test_passive_damage_and_combat_multiplier_are_not_answers(self):
        graph = deck_threats.build([
            {"card_id": "self", "primary_role": "removal",
             "effect": "友方回合结束时，对本单位造成 1 点伤害。"},
            {"card_id": "taken", "primary_role": "removal",
             "effect": "本单位受到的对战伤害翻倍。"},
            {"card_id": "double", "primary_role": "removal",
             "effect": "对坦克造成双倍伤害。"},
            {"card_id": "condition", "primary_role": "removal",
             "effect": "本单位消灭 1 个敌方单位后，抽 1 张牌。"},
            {"card_id": "target", "primary_role": "removal",
             "effect": "对 1 个敌方坦克造成 3 点伤害。"},
        ])
        ground = next(row for row in graph["matrix"] if row["threat"] == "ground")
        self.assertEqual(ground["count"], 1)
        self.assertEqual(ground["answers"][0]["card_id"], "target")

    def test_optimizer_exposes_grade_objective(self):
        result = deck_optimizer.optimize({
            "code": SAMPLE, "mode": "standard", "goal": "控制慢速", "max_changes": 1,
        })
        self.assertEqual(result["status"], "ok")
        grade = result["deck_review"].get("grade")
        self.assertIn("letter", grade)
        self.assertIn("dimensions", grade)
        self.assertEqual(result["style"], "control")
        self.assertIn("alternatives", result)
        for alt in result["alternatives"]:
            self.assertIn("after_code", alt)
            self.assertIn("grade", alt)
        for suggestion in result["suggestions"]:
            for change in suggestion["changes"]:
                self.assertNotEqual(change["remove"]["card_id"], "the_great_expanse")
                self.assertNotEqual(change["add"]["card_id"], "the_great_expanse")

    def test_rebuild_and_build_do_not_rank_partial_cards(self):
        occ = deck_review._occ()
        rebuilt = deck_optimizer.rebuild({
            "code": SAMPLE, "mode": "standard", "goal": "控制慢速",
            "target_axis": "draw", "max_changes": 1,
        })
        self.assertEqual(rebuilt["status"], "ok")
        for variant in rebuilt["variants"]:
            for row in variant["removed"] + variant["added"]:
                self.assertTrue(deck_optimizer._rankable(occ[row["card_id"]]))
        built = deck_optimizer.build({"main": "Japan", "ally": "Poland", "mode": "standard"})
        self.assertEqual(built["status"], "ok")
        self.assertEqual(sum(row["count"] for row in built["cards"]), 39)
        self.assertTrue(built["validation"]["valid"])
        self.assertTrue(all(deck_optimizer._rankable(occ[row["card_id"]])
                            for row in built["cards"]))

    def test_review_has_grade_confidence_and_dedup_roles(self):
        result = deck_review.review({"code": SAMPLE, "mode": "standard", "goal": "控制慢速"})
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["summary"]["total"], 39)
        self.assertIn("letter", result["grade"])
        self.assertIn("dimensions", result["grade"])
        self.assertIn(result["confidence"]["level"], ("high", "medium", "low"))
        self.assertGreater(len(result["role_primary_counts"]), 0)
        package = result["packages"][0]
        for key in ("count", "unique", "raw_count", "status"):
            self.assertIn(key, package)
        self.assertGreaterEqual(len(result["top_changes"]), 1)
        self.assertTrue(result["top_changes"][0]["action"])
        self.assertTrue(any("威胁" in change.get("reason", "") or "答案" in change["action"]
                            for change in result["top_changes"]))
        self.assertIn("opening_probability", result)
        self.assertEqual(len(result["opening_probability"]["by_turn"]), 6)
        self.assertEqual(result["confidence"]["level"], "low")
        self.assertGreater(result["summary"]["partial_theory"], 0)
        self.assertIsNone(result["summary"]["avg_deck_value"])
        self.assertIn("PARTIAL_THEORY", {item["code"] for item in result["findings"]})
        by_id = {card["card_id"]: card for card in result["cards"]}
        self.assertEqual(by_id["expansion"]["confidence"], "low")
        self.assertEqual(by_id["the_great_expanse"]["theory_status"], "partial")
        self.assertIsNone(by_id["the_great_expanse"]["deck_value"])
        self.assertEqual(deck_optimizer._quality(deck_review._occ()["the_great_expanse"]), 0.0)

    def test_unknown_card_is_explicit(self):
        with patch.object(deck_review, "_occ", return_value={}):
            result = deck_review.review({"code": SAMPLE, "mode": "standard"})
        codes = {item["code"] for item in result["findings"]}
        self.assertIn("OUT_OF_SNAPSHOT", codes)
        self.assertEqual(result["summary"]["unknown"], 39)
        self.assertEqual(result["confidence"]["level"], "low")
        self.assertTrue(all(card["unknown"] for card in result["cards"]))
        self.assertTrue(any(change["action"] == "先确认未收录卡" for change in result["top_changes"]))


if __name__ == "__main__":
    unittest.main()
