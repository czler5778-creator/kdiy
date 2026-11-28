"""轮 313 守卫：上回合英国步兵条件抽牌 / 最右手牌减费+随机撤退 / 回卡组顶+条件洗切。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import auras
import card_word_filters
import receipt_execution_coverage as receipt


class Batch313Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}
        cls.naval_card = next(cid for cid in cls.facts.catalog.cards
                              if card_word_filters.matches_word(cls.facts, cid, "海军") is True)

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_forward_observers_conditional_draw(self):
        for deployed, expect_draw in ((False, 0), (True, 1)):
            gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                             "hand": ["forward_observers"],
                                             "deck": ["102nd_rifles"] * 6},
                                    "opp": {"cp": 40, "slots": 8,
                                            "support": ["101_infantry_regiment"] * 2}})
            if deployed:
                gs.deploy_history = [{"turn": gs.turn - 2, "side": "self",
                                      "card_id": "london_irish_rifles",
                                      "faction": "Britain", "type": "infantry"}]
            before = len(gs.players["self"].hand)
            result = actions.play_order("self", gs.players["self"].hand[0])
            self.assertTrue(result.get("ok"), result)
            self.assertEqual(len(gs.players["self"].hand) - before, expect_draw - 1,
                             "打 1 张 + 抽 %d ⇒ 净 %d" % (expect_draw, expect_draw - 1))
            for unit in gs.players["opp"].units_on_board():
                self.assertEqual(unit.damage, 2, "全体敌方 2 伤")

    def test_guerilla_rightmost_discount_and_retreat(self):
        for rightmost, expected_delta in ((True, -1), (False, 0)):
            hand = (["punish", "guerilla_warfare_school"] if rightmost
                    else ["guerilla_warfare_school", "punish"])
            gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": hand},
                                    "opp": {"cp": 40, "slots": 8,
                                            "support": ["101_infantry_regiment"] * 2}})
            card = next(c for c in gs.players["self"].hand
                        if c.card_id == "guerilla_warfare_school")
            self.assertEqual(auras.cost_delta(gs, card), expected_delta, rightmost)
            before = len(gs.players["opp"].units_on_board())
            result = actions.play_order("self", card)
            self.assertTrue(result.get("ok"), result)
            self.assertEqual(len(gs.players["opp"].units_on_board()), before - 1, "随机撤退 1 个")

    def test_hms_belfast_deck_top_and_shuffle(self):
        # `hms_belfast` 由**既有** `naval_consumers` 实现（条件键 `naval_condition`）；本测试按既有口径断言。
        for naval_top, expected_active in ((False, False), (True, True)):
            gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["hms_belfast"],
                                            "deck": ["102nd_rifles"] * 6},
                                    "opp": {"cp": 40, "slots": 8,
                                            "support": ["101_infantry_regiment"]}})
            if naval_top:
                gs.players["self"].deck[0] = gs.new_instance(self.naval_card, "self", "deck")
            target = gs.players["opp"].units_on_board()[0]
            result = actions.play_order("self", gs.players["self"].hand[0], target=target)
            self.assertTrue(result.get("ok"), result)
            self.assertEqual(target.zone, "deck", "返回卡组顶")
            self.assertEqual(gs.players["opp"].deck[0].inst, target.inst, "确实在卡组顶")
            cond = result.get("naval_condition") or {}
            self.assertEqual(cond.get("active"), expected_active, naval_top)
            if naval_top:
                self.assertTrue(cond.get("applied"))
                self.assertEqual(cond.get("shuffled"), "opp")

    def test_receipt_states(self):
        for card_id in ("forward_observers", "guerilla_warfare_school", "hms_belfast"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
