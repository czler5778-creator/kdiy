"""轮 323 守卫（teammate 并行第二批）：触发观察者 4 张 + 受伤/状态 3 张的端到端集成。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
import damage
import turn_flow
import weather_cards
import receipt_execution_coverage as receipt


class Batch323TeammateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}
        cls.mist = [w["card_id"] for w in weather_cards.all_weather_cards()
                    if w["direction"] == "mist"][0]

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_crusader_draws_on_british_order(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["crusader_mk_ii"],
                                        "hand": ["precision_bombing"],
                                        "deck": ["102nd_rifles"] * 4},
                                "opp": {"cp": 40, "slots": 8,
                                        "support": ["101_infantry_regiment"]}})
        before = len(gs.players["self"].deck)
        enemy = gs.players["opp"].units_on_board()
        result = actions.play_order("self", gs.players["self"].hand[0],
                                    target=enemy[0] if enemy else None)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(before - len(gs.players["self"].deck), 1, "友方英国指令 ⇒ 抽 1")

    def test_b4_reduces_attack_then_expires(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "frontline": ["b4_203mm_howitzer"]},
                                "opp": {"cp": 40, "slots": 8,
                                        "support": ["1005th_rifles"]}})
        b4 = gs.players["self"].units_on_board()[0]
        target = gs.players["opp"].units_on_board()[0]
        damage.damage_unit(actions, target, 2, source="对战", source_inst=b4)
        self.assertEqual(target.attack_delta, -3, "受本单位伤害 ⇒ -3 攻击")
        flow = turn_flow.TurnFlow(gs, actions)
        flow.end("self")
        self.assertEqual(target.attack_delta, 0, "回合结束撤回")

    def test_16th_buffs_on_weather(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["16th_infantry_brigade_vet", "102nd_rifles"],
                                        "hand": [self.mist]},
                                "opp": {"cp": 40, "slots": 8}})
        before = {u.inst: (u.attack_delta, u.defense_delta)
                  for u in gs.players["self"].units_on_board()}
        enemy = gs.players["opp"].units_on_board()
        result = actions.play_order("self", gs.players["self"].hand[0],
                                    target=enemy[0] if enemy else None)
        self.assertTrue(result.get("ok"), result)
        for unit in gs.players["self"].units_on_board():
            self.assertGreaterEqual(unit.attack_delta - before[unit.inst][0], 2,
                                    "%s 应至少 +2 攻" % unit.card_id)

    def test_cromwell_inhibits_pinned_enemy(self):
        gs, _ = self._mk({"self": {"slots": 8, "support": ["cromwell_mk_iv"]},
                          "opp": {"slots": 8, "support": ["1005th_rifles"]}})
        target = gs.players["opp"].units_on_board()[0]
        target.pin(gs)
        self.assertTrue(target.suppressed)
        self.assertTrue(target.inhibited, "敌方单位被压制 ⇒ 抑制")

    def test_676th_damaged_gains_attack_and_shock(self):
        gs, actions = self._mk({"self": {"slots": 8, "support": ["676th_regiment"]},
                                "opp": {"cp": 40, "slots": 8}})
        unit = gs.players["self"].units_on_board()[0]
        damage.damage_unit(actions, unit, 1, source="对战")
        self.assertEqual(unit.attack_delta, 2)
        self.assertIn("shock", self.facts.effective_attributes(unit))

    def test_58th_shock_attack_bonus(self):
        gs, _ = self._mk({"self": {"slots": 8, "support": ["58th_infantry_regiment"]},
                          "opp": {"cp": 40, "slots": 8}})
        unit = gs.players["self"].units_on_board()[0]
        with_shock = unit.current_stats(self.facts, gs)["attack"]
        unit.removed_keywords.add("shock")
        without = unit.current_stats(self.facts, gs)["attack"]
        self.assertEqual(with_shock - without, 2, "具有冲击时 +2 攻击力")

    def test_buffs_gains_on_order_target(self):
        gs, actions = self._mk({"self": {"slots": 8, "support": ["buffs"]},
                                "opp": {"cp": 40, "slots": 8, "hand": ["tactical_strike"]}},
                               "opp")
        target = gs.players["self"].units_on_board()[0]
        result = actions.play_order("opp", gs.players["opp"].hand[0], target=target)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual((target.attack_delta, target.defense_delta), (1, 1))

    def test_receipt_states(self):
        for card_id in ("crusader_mk_ii", "b4_203mm_howitzer", "16th_infantry_brigade_vet",
                        "cromwell_mk_iv", "676th_regiment", "58th_infantry_regiment", "buffs"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
