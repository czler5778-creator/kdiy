"""轮 335 Lead 批次测试：35th_mountain_rifles 执行面 + 13 张编译桥（编译尺通道）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import effect_lang
import receipt_execution_coverage as receipt

BRIDGE_CARDS = ('betasom', 'semper_fi', 'pact_of_steel', 'carrier_battle',
                'lysander_pl', 'whirlwind', 'stz5_katyusha', 'royal_fusiliers',
                'royal_scots', '123s', 'pzl_37_o', 'partisans', 'royal_sussex_regiment')


class Batch335Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_35th_mountain_rifles_rejoins_on_deck_removal(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["costly_victory"],
                                        "deck": ["35th_mountain_rifles", "102nd_rifles",
                                                 "1005th_rifles", "101_infantry_regiment",
                                                 "2nd_para"]},
                                "opp": {"cp": 40, "slots": 8, "support": ["102nd_rifles"]}})
        victim = gs.players["opp"].units_on_board()[0]
        result = actions.play_order("self", gs.players["self"].hand[0], target=victim)
        self.assertTrue(result.get("ok"), result)
        board = [u.card_id for u in gs.players["self"].units_on_board()]
        self.assertIn("35th_mountain_rifles", board, "被从卡组移除 ⇒ 加入战场")
        self.assertNotIn("35th_mountain_rifles",
                         [c.card_id for c in gs.players["self"].discard])

    def test_bridge_cards_compile(self):
        for card_id in BRIDGE_CARDS:
            with self.subTest(card=card_id):
                row = self.facts.get(card_id)
                plans = effect_lang.compile_all(row["effect"])
                self.assertTrue(plans, card_id)
                self.assertTrue(effect_lang.semantics_complete(row["effect"], row["type"]), card_id)

    def test_bridge_patterns_do_not_over_claim(self):
        claimed = {}
        for card_id in self.facts.catalog.cards:
            text = self.facts.get(card_id).get("effect") or ""
            if not text.strip():
                continue
            for plan in effect_lang.compile_all(text):
                if plan["name"].endswith("_compile"):
                    claimed.setdefault(plan["name"], []).append(card_id)
        for name, cards in claimed.items():
            self.assertEqual(len(cards), 1, "%s 只应命中它自己的卡：%s" % (name, cards))

    def test_receipt_state_35th(self):
        self.assertEqual(self.states.get("35th_mountain_rifles"), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
