"""轮 314 守卫：手牌位次选择 + 澳新减费 / 手牌授予「使用时」触发面 / 卡组顶 3 选 1。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import receipt_execution_coverage as receipt


class Batch314Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}
        cls.anzac = next(cid for cid, card in cls.facts.catalog.cards.items()
                         if card.get("faction") == "Anzac" and card.get("type") != "order")
        cls.units = [cid for cid, card in cls.facts.catalog.cards.items()
                     if card.get("type") != "order"][:6]

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_hmas_moves_chosen_to_leftmost_and_anzac_discount(self):
        for index, expect in ((1, 0), (2, -1)):
            gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                            "hand": ["hmas_warramunga", "102nd_rifles",
                                                     self.anzac]},
                                    "opp": {"cp": 40, "slots": 8,
                                            "support": ["101_infantry_regiment"]}})
            result = actions.play_order("self", gs.players["self"].hand[0], choice=index)
            self.assertTrue(result.get("ok"), result)
            self.assertEqual(gs.players["self"].hand[0].card_id,
                             "102nd_rifles" if index == 1 else self.anzac, "移到最左")
            self.assertEqual(result["result"]["discount"], expect, index)

    def test_corps_command_granted_used_kills_enemy(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "hand": ["corps_command", "102nd_rifles", "punish"]},
                                "opp": {"cp": 40, "slots": 8,
                                        "support": ["101_infantry_regiment"] * 2}})
        result = actions.play_order("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        granted = result["result"]["granted"]
        self.assertEqual(len(granted), 2, "最左+最右（不含本牌）")
        enemy_before = len(gs.players["opp"].units_on_board())
        target_card = next(c for c in gs.players["self"].hand
                           if c.inst == granted[0])
        deploy = actions.deploy("self", target_card)
        self.assertTrue(deploy.get("ok"), deploy)
        self.assertEqual(len(gs.players["opp"].units_on_board()), enemy_before - 1,
                         "使用时随机消灭 1 个敌方单位")

    def test_exploit_the_gap_choose_top_three(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["exploit_the_gap"],
                                        "deck": list(self.units),
                                        "frontline": ["102_grenadier"]},
                                "opp": {"cp": 40, "slots": 8,
                                        "support": ["101_infantry_regiment"]}})
        deck_before = [c.card_id for c in gs.players["self"].deck]
        result = actions.play_order("self", gs.players["self"].hand[0], choice=1)
        self.assertTrue(result.get("ok"), result)
        chosen = result["result"]["chosen"]
        rest = result["result"]["rest_to_bottom"]
        self.assertEqual(chosen, deck_before[1], "choice=1 ⇒ 第 2 张")
        self.assertEqual(len(rest), 2)
        deck_after = [c.card_id for c in gs.players["self"].deck]
        self.assertEqual(deck_after[-2:], rest, "其余 2 张置于卡组底（保序）")
        card = next(c for c in gs.players["self"].hand if c.card_id == chosen)
        self.assertIn("blitz", card.granted_keywords)
        self.assertEqual(card.cost_delta, -(self.facts.get(chosen).get("cost") or 0), "花费为 0")

    def test_exploit_the_gap_requires_friendly_frontline(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["exploit_the_gap"],
                                        "deck": list(self.units)},
                                "opp": {"cp": 40, "slots": 8,
                                        "support": ["101_infantry_regiment"]}})
        result = actions.play_order("self", gs.players["self"].hand[0], choice=0)
        self.assertFalse(result.get("ok"))
        self.assertIn("前线", str(result.get("reason")))

    def test_receipt_states(self):
        for card_id in ("hmas_warramunga", "corps_command", "exploit_the_gap"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
