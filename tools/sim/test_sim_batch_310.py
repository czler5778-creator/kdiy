"""轮 310 守卫：回合内指令计数族（85/b26/cameronians/7tp/wolfhounds/158/feldherrnhalle）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
from damage import destroy_unit
import auras
import receipt_execution_coverage as receipt


class Batch310Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_85_first_order_discount(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 8,
                                        "support": ["85_pioneer_company"],
                                        "hand": ["punish", "punish"]},
                                "opp": {"cp": 30, "slots": 8,
                                        "hand": ["102nd_rifles"] * 2}})
        first = gs.players["self"].hand[0]
        self.assertEqual(auras.cost_delta(gs, first), -1, "第一张指令 -1")
        self.assertTrue(actions.play_order("self", first).get("ok"))
        second = gs.players["self"].hand[0]
        self.assertEqual(auras.cost_delta(gs, second), 0, "第二张不再减")

    def test_b26_first_order_hq_damage(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 8,
                                        "support": ["b26_groupe_bretagne"], "hand": ["punish"]},
                                "opp": {"cp": 30, "slots": 8, "hq": 20,
                                        "hand": ["102nd_rifles"]}})
        before = gs.players["opp"].hq
        result = actions.play_order("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(before - gs.players["opp"].hq, result["cost"], "总部吃等同花费伤害")

    def test_cameronians_second_order_draw(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 8, "support": ["cameronians"],
                                        "hand": ["punish", "punish"],
                                        "deck": ["102nd_rifles"] * 5},
                                "opp": {"cp": 30, "slots": 8,
                                        "hand": ["102nd_rifles"] * 3}})
        actions.play_order("self", gs.players["self"].hand[0])
        hand_before = len(gs.players["self"].hand)
        self.assertTrue(actions.play_order("self", gs.players["self"].hand[0]).get("ok"))
        self.assertEqual(len(gs.players["self"].hand), hand_before + 1, "打 1 抽 2 ⇒ 净 +1")

    def test_7tp_combat_survive_draw(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "frontline": ["1005th_rifles"],
                                        "support": ["7tp"], "deck": ["102nd_rifles"] * 5},
                                "opp": {"cp": 40, "slots": 8,
                                        "support": ["101_infantry_regiment"]}})
        attacker = next(u for u in gs.players["self"].units_on_board()
                        if u.card_id == "1005th_rifles")
        deck_before = len(gs.players["self"].deck)
        self.assertTrue(Combat(actions).attack("self", attacker,
                                               target=gs.players["opp"].units_on_board()[0]).get("ok"))
        self.assertEqual(len(gs.players["self"].deck), deck_before - 1, "首次对战并存活 ⇒ 抽 1")

    def test_wolfhounds_infantry_buff(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 8,
                                        "support": ["wolfhounds_vet", "102nd_rifles"],
                                        "hand": ["102nd_rifles"]},
                                "opp": {"cp": 30, "slots": 8}})
        self.assertTrue(actions.deploy("self", gs.players["self"].hand[0]).get("ok"))
        for unit in gs.players["self"].units_on_board():
            if self.facts.get(unit.card_id)["type"] == "infantry":
                self.assertEqual((unit.attack_delta, unit.defense_delta), (1, 2))

    def test_158_and_feldherrnhalle_once_per_turn(self):
        gs, actions = self._mk({"self": {"cp": 10, "slots": 8,
                                        "frontline": ["102nd_rifles"],
                                        "support": ["158_nachschub"]},
                                "opp": {"cp": 10, "slots": 8,
                                        "support": ["101_infantry_regiment"] * 2}})
        killer = next(u for u in gs.players["self"].units_on_board()
                      if u.card_id == "102nd_rifles")
        cp0 = gs.players["self"].command_points
        destroy_unit(actions, gs.players["opp"].units_on_board()[0], reason="t", killer=killer)
        cp1 = gs.players["self"].command_points
        destroy_unit(actions, gs.players["opp"].units_on_board()[0], reason="t", killer=killer)
        self.assertEqual(cp1 - cp0, 2, "击杀 +2")
        self.assertEqual(gs.players["self"].command_points, cp1, "一回合一次")
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["feldherrnhalle_rifles"],
                                        "hand": ["1005th_rifles", "1005th_rifles"]},
                                "opp": {"cp": 10, "slots": 8}})
        cp0 = gs.players["self"].command_points
        actions.deploy("self", gs.players["self"].hand[0])
        cp1 = gs.players["self"].command_points
        actions.deploy("self", gs.players["self"].hand[0])
        cp2 = gs.players["self"].command_points
        self.assertEqual(cp0 - cp1, 2, "部署 4 费 + 触发 2 点 ⇒ 净 -2")
        self.assertEqual(cp1 - cp2, 4, "第二次只扣费、不再触发（一回合一次）")

    def test_receipt_states(self):
        for card_id in ("85_pioneer_company", "b26_groupe_bretagne", "cameronians",
                        "wolfhounds_vet", "7tp", "158_nachschub",
                        "feldherrnhalle_rifles"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
