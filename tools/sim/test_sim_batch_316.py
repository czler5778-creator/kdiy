"""轮 316 守卫：行动费覆盖 / 陆军伤害=防御力 / 行动扣费转全体加攻 / 总部差计数 buff。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
import turn_flow
import receipt_execution_coverage as receipt


class Batch316Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _play(self, gs, actions, card_id, **kw):
        card = next(c for c in gs.players["self"].hand if c.card_id == card_id)
        return actions.play_order("self", card, **kw)

    def test_snowstorm_sets_op_cost_four_and_expires(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["snowstorm"],
                                        "frontline": ["102_grenadier"]},
                                "opp": {"cp": 40, "slots": 8}})
        self.assertTrue(self._play(gs, actions, "snowstorm").get("ok"))
        unit = next(u for u in gs.players["self"].units_on_board()
                    if u.card_id == "102_grenadier")
        result = actions.act("self", unit)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(result["cost"], 4, "行动花费被覆盖为 4")
        gs.turn += 1
        turn_flow.TurnFlow(gs, actions).begin("self")
        self.assertIsNone(getattr(gs, "op_cost_override", None), "下个友方回合开始后到期")

    def test_overrun_uses_defense_as_damage(self):
        for enabled, expected in ((True, 9), (False, 6)):
            gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                            "hand": ["overrun"] if enabled else [],
                                            "frontline": ["104th_infantry_regiment"]},
                                    "opp": {"cp": 40, "slots": 8,
                                            "support": ["1005th_rifles"]}})
            if enabled:
                self.assertTrue(self._play(gs, actions, "overrun").get("ok"))
            attacker = next(u for u in gs.players["self"].units_on_board()
                            if u.card_id == "104th_infantry_regiment")
            attacker.defense_delta = 3  # 防御 9 > 攻击 6，便于区分口径
            target = gs.players["opp"].units_on_board()[0]
            Combat(actions).attack("self", attacker, target=target)
            self.assertEqual(target.damage, expected, enabled)

    def test_claim_objective_action_cost_buffs_all_units(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["claim_objective"],
                                        "frontline": ["102_grenadier"],
                                        "support": ["102nd_rifles"]},
                                "opp": {"cp": 40, "slots": 8}})
        self.assertTrue(self._play(gs, actions, "claim_objective").get("ok"))
        unit = next(u for u in gs.players["self"].units_on_board()
                    if u.card_id == "102_grenadier")
        act = actions.act("self", unit)
        self.assertTrue(act.get("ok"), act)
        self.assertEqual(act["cost"], 1)
        for other in gs.players["self"].units_on_board():
            self.assertEqual(other.attack_delta, 1, other.card_id)

    def test_spirit_of_rome_counts_hq_difference(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["spirit_of_rome"],
                                        "support": ["102nd_rifles"]},
                                "opp": {"cp": 40, "slots": 8}})
        gs.players["self"].hq = 23   # 敌方 20 ⇒ 差 3
        target = gs.players["self"].units_on_board()[0]
        result = self._play(gs, actions, "spirit_of_rome", target=target)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(result["result"]["count"], 3)
        self.assertEqual((target.attack_delta, target.defense_delta), (3, 3))

    def test_receipt_states(self):
        for card_id in ("snowstorm", "overrun", "claim_objective", "spirit_of_rome"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
