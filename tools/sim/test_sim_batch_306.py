"""轮 306 守卫：R61 条件扩展（目标状态/数量比较/总部比较/无敌方单位）的七张订单。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import receipt_execution_coverage as receipt


class Batch306Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _play(self, card_id, spec, target_zone="support", **kw):
        gs, actions = self._mk(spec)
        card = next(c for c in gs.players["self"].hand if c.card_id == card_id)
        target = gs.players["opp"].units_on_board()[0]
        result = actions.play_order("self", card, target=target, **kw)
        return gs, actions, target, result

    def test_tactical_strike_support_branch(self):
        for zone, expected in (("support", 4), ("frontline", 2)):
            gs, actions, target, result = self._play(
                "tactical_strike",
                {"self": {"cp": 40, "slots": 8, "hand": ["tactical_strike"]},
                 "opp": {"cp": 40, "slots": 8, zone: ["101_infantry_regiment"]}})
            self.assertTrue(result.get("ok"), result)
            self.assertEqual(target.damage, expected, zone)

    def test_through_the_breach_support_branch(self):
        for zone, expected in (("support", 2), ("frontline", 1)):
            gs, actions, target, result = self._play(
                "through_the_breach",
                {"self": {"cp": 40, "slots": 8, "hand": ["through_the_breach"]},
                 "opp": {"cp": 40, "slots": 8, zone: ["101_infantry_regiment"]}})
            self.assertTrue(result.get("ok"), result)
            self.assertEqual(target.damage, expected, zone)

    def test_turmoil_damaged_branch(self):
        for pre_damage, expected in ((0, 2), (1, 4)):
            gs, actions = self._mk(
                {"self": {"cp": 40, "slots": 8, "hand": ["turmoil"]},
                 "opp": {"cp": 40, "slots": 8, "support": ["101_infantry_regiment"]}})
            target = gs.players["opp"].units_on_board()[0]
            target.damage = pre_damage
            card = gs.players["self"].hand[0]
            result = actions.play_order("self", card, target=target)
            self.assertTrue(result.get("ok"), result)
            self.assertEqual(target.damage - pre_damage, expected)

    def test_mediterranean_raid_count_branch(self):
        # 2 单位 vs 1 单位 ⇒ 4 伤；1 vs 2 ⇒ 2 伤
        for support, opp_units, expected in ((2, 1, 4), (0, 2, 2)):
            gs, actions = self._mk(
                {"self": {"cp": 40, "slots": 8, "hand": ["mediterranean_raid"],
                          "support": ["102nd_rifles"] * support},
                 "opp": {"cp": 40, "slots": 8,
                         "support": ["101_infantry_regiment"] * opp_units}})
            target = gs.players["opp"].units_on_board()[0]
            card = gs.players["self"].hand[0]
            result = actions.play_order("self", card, target=target)
            self.assertTrue(result.get("ok"), result)
            self.assertEqual(target.damage, expected, (support, opp_units))

    def test_mare_nostrum_hq_branch(self):
        for my_hq, expected in ((25, 3), (15, 1)):
            gs, actions = self._mk(
                {"self": {"cp": 40, "slots": 8, "hand": ["mare_nostrum"],
                          "support": ["102nd_rifles"]},
                 "opp": {"cp": 40, "slots": 8, "support": ["101_infantry_regiment"]}})
            gs.players["self"].hq = my_hq
            target = gs.players["opp"].units_on_board()[0]
            card = gs.players["self"].hand[0]
            result = actions.play_order("self", card, target=target)
            self.assertTrue(result.get("ok"), result)
            self.assertEqual(target.damage, expected, my_hq)

    def test_fiery_ambush_hq_followup(self):
        # 3 伤打死唯一敌方单位 ⇒ 敌方总部也吃 3 点（另有 1 点疲劳来自其亡计抽牌，这里只断言"总部受损≥3"）
        gs, actions, target, result = self._play(
            "fiery_ambush",
            {"self": {"cp": 40, "slots": 8, "hand": ["fiery_ambush"]},
             "opp": {"cp": 40, "slots": 8, "support": ["102nd_rifles"]}})
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(target.zone, "discard")
        self.assertGreaterEqual(20 - gs.players["opp"].hq, 3, "对敌方总部造成 3 点伤害")

    def test_united_we_stand_kill_grants_slots(self):
        gs, actions = self._mk(
            {"self": {"cp": 40, "slots": 8, "hand": ["united_we_stand"]},
             "opp": {"cp": 40, "slots": 8, "support": ["102nd_rifles"]}})
        before = (gs.players["self"].slots, gs.players["opp"].slots)
        target = gs.players["opp"].units_on_board()[0]
        result = actions.play_order("self", gs.players["self"].hand[0], target=target)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(target.zone, "discard")
        self.assertEqual((gs.players["self"].slots, gs.players["opp"].slots),
                         (before[0] + 1, before[1] + 1), "双方各 +1 槽")

    def test_receipt_states(self):
        for card_id in ("tactical_strike", "through_the_breach", "turmoil",
                        "united_we_stand", "fiery_ambush", "mediterranean_raid",
                        "mare_nostrum"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
