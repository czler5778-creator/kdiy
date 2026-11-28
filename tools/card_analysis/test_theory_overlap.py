import unittest

from .ability_model import effect_points, text_points
from .meta_effects import meta_from_template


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
        points, _, unknown = effect_points([{"name": "defense_set", "value": 12}],
                                           [], 0, 0, "使双方总部的防御力为 12。")
        self.assertEqual(points, 0.0)
        self.assertEqual(unknown, ["defense_set"])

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

    def test_text_fallback_does_not_repeat_priced_buff(self):
        card = {"effect": "若可能，将目标单位升为老兵，使其获得 +2+4。"}
        self.assertEqual(text_points(card, [{"class": "buff", "points": 6.0}])[0], 0.0)

    def test_text_fallback_still_handles_default_buff_quantity(self):
        card = {"effect": "前线每有 1 个敌方单位，获得一次 +2+2。"}
        self.assertEqual(text_points(card, [{"class": "buff", "points": 0.7,
                                              "default": True}])[0], 4.0)


if __name__ == "__main__":
    unittest.main()
