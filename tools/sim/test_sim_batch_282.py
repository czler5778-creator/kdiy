"""轮 282 守卫：协力牌事件（the_pompadours）与失去槽位双分支正文（5th_regiment）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import effect_lang
import effects_dynamic_amount_face as dyn
import effects_hand_passive as hand_passive
import receipt_execution_coverage as receipt


class Batch282Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_coop_parse(self):
        spec = hand_passive.parse("若在手中，每次友方使用协力牌，使友方总部获得 +1 防御力。")
        self.assertEqual(spec["event"], "friendly_coop_played")
        self.assertEqual(spec["delta"], 1)
        self.assertEqual(spec["effect"], "hq_defense")

    def test_pompadours_hq_on_coop_play(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 12,
                                        "hand": ["the_pompadours", "101_infantry_regiment"]},
                                "opp": {"cp": 20, "slots": 12}})
        hq_before = gs.players["self"].hq
        coop = next(c for c in gs.players["self"].hand
                    if c.card_id == "101_infantry_regiment")
        actions.deploy("self", coop)
        self.assertEqual(gs.players["self"].hq, hq_before + 1,
                         "部署钳击牌（协力）⇒ 总部 +1 防御力")

    def test_zone_branch_parse(self):
        self.assertEqual(dyn.plan("若在场上，获得 +2+1，若在手中，获得 -2 花费。"), "zone_branch")

    def test_fifth_regiment_board_branch(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 12, "support": ["5th_regiment"]},
                                "opp": {"cp": 20, "slots": 12}})
        card = gs.players["self"].units_on_board()[0]
        effect_lang.compile_effect("失去 1 个指挥点槽。")["run"](actions, "self")
        self.assertEqual((card.attack_delta, card.defense_delta), (2, 1),
                         "在场上 ⇒ 获得 +2+1")

    def test_fifth_regiment_hand_branch(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 12, "hand": ["5th_regiment"]},
                                "opp": {"cp": 20, "slots": 12}})
        card = gs.players["self"].hand[0]
        base = card.current_cost(gs.facts, gs=gs)
        effect_lang.compile_effect("失去 1 个指挥点槽。")["run"](actions, "self")
        self.assertEqual(card.cost_delta, -2, "手中 ⇒ 获得 -2 花费")
        self.assertEqual(card.current_cost(gs.facts, gs=gs), base - 2)

    def test_receipt_states(self):
        for card_id in ("the_pompadours", "5th_regiment"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
