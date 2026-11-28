"""轮 274 守卫：合并增益模板（36_kradschtzen）＋洗切随机伤害（sabae_regiment）。"""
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


class Batch274Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_combined_buff_template_compiles(self):
        # 轮 274：仍由 attack_delta 承接整卡（编译尺不抖），但 run 内同时写行动花费。
        compiled = effect_lang.compile_effect("使其获得 +1 攻击力和 -1 行动花费。")
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled["name"], "attack_delta")

    def test_36_kr_move_writes_both_fields(self):
        german = [cid for cid, card in self.facts.catalog.cards.items()
                  if card.get("type") == "infantry"
                  and (card.get("faction") or "") == "Germany"][0]
        gs, actions = self._mk({"self": {"cp": 20, "slots": 12,
                                         "support": ["36_kradschtzen", german]},
                                "opp": {"cp": 20, "slots": 12}})
        unit = next(u for u in gs.players["self"].units_on_board() if u.card_id == german)
        self.assertEqual((unit.attack_delta, unit.action_cost_delta), (0, 0))
        actions.move_zone("self", unit, "frontline")
        self.assertEqual(unit.attack_delta, 1, "获得 +1 攻击力")
        self.assertEqual(unit.action_cost_delta, -1, "获得 -1 行动花费")

    def test_sabae_random_damage_on_shuffle(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 12, "hand": ["last_rites"],
                                         "support": ["sabae_regiment"],
                                         "deck": ["102nd_rifles"] * 10},
                                "opp": {"cp": 20, "slots": 12, "hq": 20,
                                        "support": ["102nd_rifles"] * 2,
                                        "frontline": ["bt7_1937"]}})
        before = (gs.players["opp"].hq, len(gs.players["opp"].units_on_board()))
        result = actions.play_order("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        after = (gs.players["opp"].hq, len(gs.players["opp"].units_on_board()))
        self.assertLess(after[0] + after[1], before[0] + before[1],
                        "洗切后应对敌方目标造成随机伤害（总生命/单位数下降）")

    def test_receipt_states(self):
        for card_id in ("36_kradschtzen", "sabae_regiment"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
