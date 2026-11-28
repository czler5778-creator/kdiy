"""轮 300 守卫：R62 揭示/隐蔽（攻击揭示、隐蔽回合数、揭示观察者、指令限制）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, pathlib.Path(__file__).resolve().parent)

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import reveal_covert as rv
import receipt_execution_coverage as receipt


class Batch300Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_394th_reveal_if_frontline(self):
        for zone, expected in (("frontline", (2, 2)), ("support", (0, 0))):
            gs, actions = self._mk({"self": {zone: ["394th_infantry_regiment"]}, "opp": {}})
            unit = gs.players["self"].units_on_board()[0]
            self.assertTrue(rv.reveal(actions, unit, reason="test"))
            self.assertFalse(rv.is_covert(gs, unit), "揭示后不再是隐蔽")
            self.assertEqual((unit.attack_delta, unit.defense_delta), expected)

    def test_kawanishi_only_on_friendly_turn(self):
        for active, expected in (("self", 2), ("opp", 0)):
            gs, actions = self._mk({"self": {"support": ["kawanishi_e7k"]}, "opp": {}},
                                    active=active)
            unit = gs.players["self"].units_on_board()[0]
            rv.reveal(actions, unit, reason="test")
            self.assertEqual(unit.attack_delta, expected)

    def test_103rd_covert_turn_threshold(self):
        for turns_ago, expected in ((0, (0, 0)), (4, (1, 1))):
            gs, actions = self._mk({"self": {"support": ["103rd_cavalry_recon",
                                                        "102nd_rifles"]}, "opp": {}})
            unit = gs.players["self"].units_on_board()[0]
            unit.deployed_turn = gs.turn - turns_ago
            other = gs.players["self"].units_on_board()[-1]
            rv.reveal(actions, unit, reason="test")
            self.assertEqual((other.attack_delta, other.defense_delta), expected)

    def test_186th_observer(self):
        gs, actions = self._mk({"self": {"support": ["186th_recon_company",
                                                    "394th_infantry_regiment"]}, "opp": {}})
        units = gs.players["self"].units_on_board()
        observer, other = units[0], units[1]
        rv.reveal(actions, other, reason="test")
        self.assertEqual((observer.attack_delta, observer.defense_delta), (1, 1))

    def test_covert_cannot_be_targeted_by_orders(self):
        gs, actions = self._mk({"self": {"cp": 30, "hand": ["punish"]},
                                "opp": {"support": ["394th_infantry_regiment"]}})
        enemy = gs.players["opp"].units_on_board()[0]
        result = actions.play_order("self", gs.players["self"].hand[0], target=enemy)
        self.assertFalse(result.get("ok"), result)
        self.assertIn("隐蔽", result.get("reason", ""))
        # 特殊案例：牌文含「揭示」则允许
        self.assertTrue(rv.order_may_target(gs, enemy, "揭示 1 个隐蔽单位"))
        self.assertFalse(rv.order_may_target(gs, enemy, "对 1 个单位造成 2 点伤害"))

    def test_receipt_states(self):
        for card_id in ("394th_infantry_regiment", "kawanishi_e7k",
                        "103rd_cavalry_recon", "186th_recon_company"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
