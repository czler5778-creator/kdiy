"""轮 320 守卫：槽位对齐加攻 / 移除空军随机分配 / 开发后 AOE / 授予移至前线 / 授予被攻击。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
from movement import Movement
import receipt_execution_coverage as receipt


class Batch320Tests(unittest.TestCase):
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

    def test_the_great_expanse_aligns_slots_and_buffs(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "hand": ["the_great_expanse"],
                                        "support": ["102nd_rifles"]},
                                "opp": {"cp": 40, "slots": 11}})
        unit = gs.players["self"].units_on_board()[0]
        result = self._play(gs, actions, "the_great_expanse")
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(gs.players["self"].slots, 11)
        self.assertEqual(result["result"]["gained"], 3)
        self.assertEqual(unit.attack_delta, 3, "每补 1 槽 ⇒ 全体 +1 攻")

    def test_flight_to_oblivion_removes_air_and_splits_damage(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "hand": ["flight_to_oblivion"],
                                        "deck": ["a20_havoc", "102nd_rifles"]},
                                "opp": {"cp": 40, "slots": 8, "hq": 20,
                                        "support": ["101_infantry_regiment"]}})
        result = self._play(gs, actions, "flight_to_oblivion")
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(result["result"]["removed"], "a20_havoc")
        self.assertNotIn("a20_havoc", [c.card_id for c in gs.players["self"].deck])
        total = (20 - gs.players["opp"].hq) + sum(u.damage for u in gs.players["opp"].units_on_board())
        self.assertEqual(total, 2, "2 点伤害随机分配（单位+总部）")

    def test_bomber_mafia_develop_then_aoe(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["bomber_mafia"]},
                                "opp": {"cp": 40, "slots": 8,
                                        "support": ["101_infantry_regiment", "1005th_rifles"]}})
        result = self._play(gs, actions, "bomber_mafia", choice=0)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(self.facts.get(result["result"]["developed"]).get("type"), "bomber")
        self.assertEqual(self.facts.get(result["result"]["developed"]).get("faction"), "USA")
        for unit in gs.players["opp"].units_on_board():
            self.assertEqual(unit.damage, 2, "剩余 CP≥5 ⇒ 全体敌方 2 伤")

    def test_bocage_warfare_frontline_buff(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["bocage_warfare"],
                                        "support": ["102nd_rifles"]},
                                "opp": {"cp": 40, "slots": 8}})
        target = gs.players["self"].units_on_board()[0]
        result = self._play(gs, actions, "bocage_warfare", target=target)
        self.assertTrue(result.get("ok"), result)
        moved = Movement(actions).move("self", target, "frontline")
        self.assertTrue(moved.get("ok"), moved)
        self.assertEqual((target.attack_delta, target.defense_delta), (2, 2), "移至前线 +2+2")

    def test_echelon_other_friendly_attacked(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["echelon"],
                                        "support": ["102nd_rifles", "102nd_rifles"]},
                                "opp": {"cp": 40, "slots": 8,
                                        "frontline": ["1005th_rifles"]}})
        result = self._play(gs, actions, "echelon")
        self.assertTrue(result.get("ok"), result)
        units = gs.players["self"].units_on_board()
        attacked, other = units[0], units[1]
        Combat(actions).attack("opp", gs.players["opp"].units_on_board()[0], target=attacked)
        self.assertEqual((other.attack_delta, other.defense_delta), (1, 1),
                         "其他友方被攻击 ⇒ 本单位 +1+1")

    def test_receipt_states(self):
        for card_id in ("the_great_expanse", "flight_to_oblivion", "bomber_mafia",
                        "bocage_warfare", "echelon"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
