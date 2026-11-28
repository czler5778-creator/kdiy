"""轮 325 守卫（Lead 批次）：前线反制抽 3 / 3 伤 + 敌方手牌复制逐值 +1。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from movement import Movement
import receipt_execution_coverage as receipt


class Batch325Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_enemy_spotted_draws_three_on_frontline_entry(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["102nd_rifles"]},
                                "opp": {"cp": 40, "slots": 8, "hand": ["enemy_spotted"],
                                        "deck": ["102nd_rifles"] * 6}})
        counter = gs.players["opp"].hand[0]
        counter.counter_activated = True
        unit = gs.players["self"].units_on_board()[0]
        result = Movement(actions).move("self", unit, "frontline")
        self.assertTrue(result.get("ok"), result)
        self.assertNotIn(counter, gs.players["opp"].hand, "反制被消耗")
        self.assertEqual(len(gs.players["opp"].hand), 3, "抽 3 张牌")
        self.assertTrue(any(row[0] == "counter_draw" for row in gs.log))

    def test_carrier_battle_damage_and_copy(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["carrier_battle"]},
                                "opp": {"cp": 40, "slots": 8,
                                        "support": ["1005th_rifles"]}})
        target = gs.players["opp"].units_on_board()[0]
        result = actions.play_order("self", gs.players["self"].hand[0], target=target)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(target.damage, 3, "造成 3 点伤害")
        copy = gs.players["opp"].hand[-1]
        self.assertEqual(copy.card_id, "carrier_battle", "加入敌方手牌")
        self.assertEqual((copy.cost_delta, copy.attack_delta, copy.defense_delta), (1, 1, 1),
                         "使该副本所有数值 +1")
        # 总部目标分支
        gs2, actions2 = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["carrier_battle"]},
                                  "opp": {"cp": 40, "slots": 8, "hq": 20}})
        result2 = actions2.play_order("self", gs2.players["self"].hand[0])
        self.assertTrue(result2.get("ok"), result2)
        self.assertEqual(gs2.players["opp"].hq, 17)


    def test_forged_in_fire_random_keyword(self):
        import combat_keywords
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["forged_in_fire"],
                                        "support": ["101st_airborne"],
                                        "deck": ["102nd_rifles"] * 4},
                                "opp": {"cp": 40, "slots": 8}})
        target = gs.players["self"].units_on_board()[0]
        before = combat_keywords.count(self.facts, target)
        hand_before = len(gs.players["self"].hand)
        result = actions.play_order("self", gs.players["self"].hand[0], target=target)
        self.assertTrue(result.get("ok"), result)
        after = combat_keywords.count(self.facts, target)
        self.assertEqual(after, before + 1, "获得 1 个随机对战词条")
        self.assertEqual(len(gs.players["self"].hand), hand_before, "打出 1 抽 1（词条数≥2）")

    def test_form_battle_line_branches(self):
        for choice, blitz in ((0, True), (1, False)):
            gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                            "hand": ["form_battle_line"]},
                                    "opp": {"cp": 40, "slots": 8}})
            result = actions.play_order("self", gs.players["self"].hand[0], choice=choice)
            self.assertTrue(result.get("ok"), result)
            units = gs.players["self"].units_on_board()
            self.assertEqual([u.card_id for u in units], ["light_infantry"] * 3)
            for unit in units:
                if blitz:
                    self.assertIn("blitz", self.facts.effective_attributes(unit))
                else:
                    self.assertEqual((unit.attack_delta, unit.defense_delta), (1, 1))

    def test_choice_receipt_states(self):
        # 轮 338：抉择分支表扩充后，这些卡的回执归「打出即结算」（同一实现层，非缺口）。
        for card_id in ("forged_in_fire", "form_battle_line"):
            with self.subTest(card=card_id):
                self.assertIn(self.states.get(card_id),
                              ("触发派发已接线", "打出即结算"))


    def test_black_watch_surcharges_enemy_orders(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["black_watch"]},
                                "opp": {"cp": 40, "slots": 8, "hand": ["tactical_strike"]}},
                               "opp")
        card = gs.players["opp"].hand[0]
        before = gs.players["opp"].command_points
        target = gs.players["self"].units_on_board()[0]
        result = actions.play_order("opp", card, target=target)
        self.assertTrue(result.get("ok"), result)
        base = int(self.facts.get("tactical_strike")["cost"])
        self.assertEqual(before - gs.players["opp"].command_points, base + 2,
                         "敌方指令 +2 花费")

    def test_canadian_discounts_seized_unit(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["3rd_canadian_division"],
                                        "hand": ["102nd_rifles"]},
                                "opp": {"cp": 40, "slots": 8}})
        card = gs.players["self"].hand[0]
        base = actions.deploy_cost("self", card)
        gs.seized_copies = {card.inst}
        self.assertEqual(actions.deploy_cost("self", card), base - 2,
                         "被收缴单位部署费 -2")

    def test_214th_amur_grants_heavy_armor_and_discount(self):
        import auras
        from combat import Combat
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["214th_amur", "t34_1942"]},
                                "opp": {"cp": 40, "slots": 8}})
        t34 = next(u for u in gs.players["self"].units_on_board()
                   if u.card_id == "t34_1942")
        self.assertEqual(auras.op_cost_delta(gs, t34)[0], -1, "行动费 -1")
        self.assertEqual(Combat(actions).heavy_armor(t34), 1, "重甲 +1")

    def test_cost_aura_receipt_states(self):
        for card_id in ("3rd_canadian_division", "black_watch", "214th_amur"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")

    def test_receipt_states(self):
        for card_id in ("enemy_spotted", "carrier_battle"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
