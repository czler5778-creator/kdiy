"""轮 297 守卫：R55 构筑之外（减费/使用牌观察者）与 R56 唯一最高攻击力。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import auras
import build_external_family as bef
import receipt_execution_coverage as receipt


class Batch297Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _play(self, gs, actions, cid, **kw):
        card = next(c for c in gs.players["self"].hand if c.card_id == cid)
        return actions.play_order("self", card, **kw)

    def test_93rd_outside_build_discount(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                        "support": ["93rd_messina"],
                                        "deck": ["102nd_rifles"] * 5},
                                "opp": {"cp": 10, "slots": 12}})
        inside = gs.players["self"].deck[0]
        outside = gs.new_instance("101_infantry_regiment", "self", "hand")
        gs.players["self"].hand.append(outside)
        self.assertEqual(auras.cost_delta(gs, inside), 0, "构筑之内不减费")
        self.assertEqual(auras.cost_delta(gs, outside), -2, "构筑之外 -2 花费")
        self.assertFalse(bef.outside_build(gs, inside))
        self.assertTrue(bef.outside_build(gs, outside))

    def test_the_tigers_buff_on_outside_card(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                        "support": ["the_tigers"],
                                        "deck": ["102nd_rifles"] * 5},
                                "opp": {"cp": 10, "slots": 12}})
        tigers = gs.players["self"].units_on_board()[0]
        outside = gs.new_instance("101_infantry_regiment", "self", "hand")
        gs.players["self"].hand.append(outside)
        result = actions.deploy("self", outside)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual((tigers.attack_delta, tigers.defense_delta), (1, 1),
                         "友方使用构筑之外的牌 ⇒ +1+1")

    def test_dagger_unique_highest(self):
        # 唯一最高 ⇒ 压制 + 消灭
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                        "hand": ["the_dagger_strikes"],
                                        "support": ["101_infantry_regiment"]},
                                "opp": {"cp": 10, "slots": 12,
                                        "support": ["1005th_rifles"]}})
        target = gs.players["opp"].units_on_board()[0]
        result = self._play(gs, actions, "the_dagger_strikes", target=target)
        self.assertTrue(result.get("ok"), result)
        self.assertTrue(target.suppressed, "先压制")
        self.assertEqual(target.zone, "discard", "唯一最高 ⇒ 消灭")
        # 并列最高 ⇒ 只压制（R56：并列⇒不满足）
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                        "hand": ["the_dagger_strikes"],
                                        "support": ["1005th_rifles"]},
                                "opp": {"cp": 10, "slots": 12,
                                        "support": ["1005th_rifles"]}})
        target = gs.players["opp"].units_on_board()[0]
        result = self._play(gs, actions, "the_dagger_strikes", target=target)
        self.assertTrue(result.get("ok"), result)
        self.assertTrue(target.suppressed)
        self.assertNotEqual(target.zone, "discard", "并列 ⇒ 不消灭")

    def test_receipt_states(self):
        for card_id in ("93rd_messina", "the_tigers", "the_dagger_strikes"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
