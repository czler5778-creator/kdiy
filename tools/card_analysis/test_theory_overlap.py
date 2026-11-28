import unittest

from .ability_model import effect_points, text_points
from .meta_effects import meta_from_template
from .meta_effects import meta_effects


class TheoryOverlapTests(unittest.TestCase):
    def test_single_damage_sentence_is_priced_once(self):
        templates = [{"name": name, "value": 4} for name in
                     ("damage_enemy_unit", "damage_any_unit", "damage_typed")]
        points, detail, unknown = effect_points(templates, [], 0, 0,
                                               "对 1 个敌方单位造成 4 点伤害。")
        self.assertEqual(points, 4.0)
        self.assertEqual(unknown, [])
        self.assertEqual(sum(item["points"] for item in detail), points)
        self.assertEqual(sum(bool(item.get("overlap_of")) for item in detail), 2)

    def test_double_damage_marker_is_not_counted_twice(self):
        templates = [{"name": "double_damage_vs_type"},
                     {"name": "damage_multiplier_vs"}]
        points, detail, _ = effect_points(templates, [], 0, 0, "对坦克造成双倍伤害。")
        self.assertEqual(points, 1.0)
        self.assertEqual(detail[1]["overlap_of"], "double_damage_vs_type")

    def test_fixed_defense_is_not_a_positive_buff(self):
        points, detail, unknown = effect_points([{"name": "defense_set", "value": 12}],
                                                [], 0, 0, "使双方总部的防御力为 12。")
        self.assertEqual(points, 0.0)
        self.assertEqual(unknown, [])
        self.assertEqual(detail[0].get("assumption"), "defense_set_state_dependent_zero_prior")

    def test_random_one_of_three_uses_one_option_expectation(self):
        templates = [{"name": "draw", "value": 1},
                     {"name": "self_buff", "value": 4},
                     {"name": "grant_cp", "value": 3}]
        points, detail, _ = effect_points(templates, [], 0, 0, "随机触发一项：抽 1 张牌、获得 +2+2 或 3 个指挥点。")
        self.assertEqual(points, 3.5)
        self.assertTrue(all(item.get("assumption") == "random_choice_equal_probability"
                            for item in detail))

    def test_direct_friendly_damage_is_a_drawback(self):
        templates = [{"name": name, "value": 4} for name in
                     ("damage_enemy_unit", "damage_any_unit", "damage_typed")]
        points, detail, _ = effect_points(templates, [], 0, 0,
                                         "对 1 个友方单位造成 1 点伤害。随机对 1 个敌方单位造成 4 点伤害。")
        self.assertEqual(points, 3.0)
        self.assertTrue(any(item["template"] == "self_damage_text" for item in detail))

    def test_selecting_existing_hand_card_is_not_a_draw(self):
        points, detail, unknown = effect_points([{"name": "select_from_hand"}],
                                                [], 0, 0, "选择 1 张手牌。")
        self.assertEqual((points, unknown), (0.5, []))
        self.assertEqual(detail[0]["class"], "selection")
        self.assertEqual(meta_from_template({"name": "select_from_hand"},
                                            {"effect": "选择 1 张手牌。"})["verb"],
                         "select_from_hand")

    def test_choice_template_defers_to_single_premium(self):
        points, detail, unknown = effect_points([{"name": "choice"}], [], 0, 0,
                                               "抉择：抽牌 或 增益。")
        self.assertEqual((points, unknown), (0.0, []))
        self.assertEqual(detail[0]["overlap_of"], "choice_premium")

    def test_keyword_condition_is_not_a_keyword_grant(self):
        templates = [{"name": "grant_keyword"}, {"name": "action_cost_delta", "value": -1}]
        effect = "友方回合开始时，若具有动员，获得 -1 行动花费。"
        points, detail, _ = effect_points(templates, [], 0, 0, effect)
        self.assertEqual(points, 1.5)
        self.assertEqual(detail[0]["points"], 0)
        self.assertEqual([m["verb"] for m in meta_effects(templates, {"effect": effect})],
                         ["grant_cp"])
        self.assertIsNone(meta_from_template(templates[0], {"effect": effect}))

    def test_condition_followed_by_real_keyword_grant(self):
        effect = "若具有动员，使其获得闪击。"
        points, detail, _ = effect_points([{"name": "grant_keyword"}], [], 0, 0, effect)
        self.assertEqual(points, 2.0)
        self.assertEqual(detail[0]["class"], "keyword_grant")

    def test_legacy_mechanism_is_not_mislabelled_as_cp_or_summon(self):
        cases = (
            ("devdeck_german_join_hand_cost_floor", "德国单位加入手牌时，使其获得 -1 花费，至少为 1。",
             "hand_join_cost_discount"),
            ("death_grant_persian_corridor", "使 1 个友方英国或美国单位获得亡计：触发友方苏联单位的亡计。",
             "grant_death_trigger"),
        )
        for template, effect, verb in cases:
            with self.subTest(template=template):
                meta = meta_effects([{"name": template}], {"effect": effect})
                self.assertEqual(meta[0]["verb"], verb)
                self.assertEqual(meta[0]["points"], 0.0)

    def test_promotion_observer_is_not_priced_as_promotion(self):
        effect = "一回合一次，友方单位升为老兵时，抽 1 张牌，获得 1 个指挥点。"
        template = {"name": "promote"}
        points, detail, _ = effect_points([template], [], 0, 0, effect)
        self.assertEqual(points, 0.0)
        self.assertEqual(detail[0]["assumption"], "promotion_observer_not_grant")
        self.assertIsNone(meta_from_template(template, {"effect": effect}))

    def test_text_fallback_does_not_repeat_priced_buff(self):
        card = {"effect": "若可能，将目标单位升为老兵，使其获得 +2+4。"}
        self.assertEqual(text_points(card, [{"class": "buff", "points": 6.0}])[0], 0.0)

    def test_text_fallback_still_handles_default_buff_quantity(self):
        card = {"effect": "前线每有 1 个敌方单位，获得一次 +2+2。"}
        self.assertEqual(text_points(card, [{"class": "buff", "points": 0.7,
                                              "default": True}])[0], 4.0)

    def test_one_temporary_buff_sentence_is_priced_once_in_both_views(self):
        examples = (
            ([{"name": "temporary_buff"}, {"name": "attack_delta", "value": 5}],
             "使 1 个步兵或坦克具有 +5 攻击力，直到回合结束。", 5.0),
            ([{"name": "self_buff", "value": 4}, {"name": "temporary_buff"}],
             "若是烟幕单位，使其获得 +2+2，直到回合结束。", 4.0),
        )
        for templates, effect, expected in examples:
            with self.subTest(effect=effect):
                points, details, _ = effect_points(templates, [], 0, 0, effect)
                self.assertEqual(points, expected)
                self.assertEqual(sum(bool(d.get("overlap_of")) for d in details), 1)
                metas = meta_effects(templates, {"effect": effect})
                self.assertEqual(len(metas), 1)

    def test_distinct_temporary_buffs_are_not_merged(self):
        templates = [{"name": "temporary_buff", "value": 2},
                     {"name": "attack_delta", "value": 3}]
        effect = "获得 +2 攻击力直到回合结束。再获得 +3 攻击力。"
        _, details, _ = effect_points(templates, [], 0, 0, effect)
        self.assertFalse(any(d.get("overlap_of") for d in details))

    def test_cost_direction_follows_target_in_both_views(self):
        cases = (
            ("友方非英国卡牌具有 +2 花费。", 2, -3.0, -2.0),
            ("敌方指令具有 +2 花费。", 2, 3.0, 2.0),
            ("友方单位具有 -2 花费。", -2, 3.0, 2.0),
            ("本单位攻击后，获得 +1 行动花费。", 1, -1.5, -1.0),
            ("若前线有敌方单位，具有 -2 花费。", -2, 3.0, 2.0),
            ("敌方单位部署时，使其获得 +2 行动花费。", 2, 3.0, 2.0),
            ("部署：使友方手牌获得 +1 花费。", 1, -1.5, -1.0),
        )
        for effect, value, price, meta_quantity in cases:
            with self.subTest(effect=effect):
                name = ("hand_cost_delta" if "手牌" in effect else
                        "action_cost_delta" if "行动花费" in effect else "cost_delta")
                template = {"name": name, "value": value}
                points, details, _ = effect_points([template], [], 0, 0, effect)
                self.assertEqual(points, price)
                self.assertEqual(details[0]["points"], price)
                self.assertEqual(meta_from_template(template, {"effect": effect})["quantity"],
                                 meta_quantity)

    def test_weather_cost_discount_stays_weather_effect(self):
        template = {"name": "cost_delta", "value": -1}
        effect = "友方天气牌具有 -1 花费。"
        self.assertEqual(meta_from_template(template, {"effect": effect})["verb"],
                         "weather_cost_discount")


if __name__ == "__main__":
    unittest.main()
