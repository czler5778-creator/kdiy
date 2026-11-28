# -*- coding: utf-8 -*-
"""W-59 / MOVE-OCCUPIED-CELL：移动到已占格必须拒绝且无异常、无状态破坏（轮 389）。"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from movement import Movement  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402


class MoveOccupiedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _mk(self, support=("102nd_rifles", "1_infantry_regiment"), front=None):
        gs = build_state(self.facts, {
            "self": {"cp": 10, "slots": 10, "support": list(support),
                     "deck": ["102nd_rifles"] * 3},
            "opp": {"cp": 10, "slots": 10, "support": [],
                    "deck": ["102nd_rifles"] * 3}})
        gs.active = "self"
        if front:
            for idx, cid in front:
                unit = gs.players["self"].support[0]
                gs.players["self"].support[0] = None
                unit.card_id = cid
                unit.zone = "frontline"
                gs.players["self"].frontline[idx] = unit
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_support_occupied_index_rejected(self):
        gs, actions = self._mk()
        mover = gs.players["self"].support[1]
        before = [u.card_id if u else None for u in gs.players["self"].support]
        result = Movement(actions).move("self", mover, "support", index=0)
        self.assertFalse(result.get("ok"))
        self.assertIn("占据", result.get("reason", ""))
        self.assertEqual([u.card_id if u else None for u in gs.players["self"].support], before)

    def test_frontline_own_occupied_rejected(self):
        gs, actions = self._mk(support=("102nd_rifles", "1_infantry_regiment"),
                               front=[(0, "102nd_rifles")])
        mover = gs.players["self"].support[1]
        result = Movement(actions).move("self", mover, "frontline", index=0)
        self.assertFalse(result.get("ok"))
        self.assertIn("占据", result.get("reason", ""))

    def test_enemy_frontline_rejected(self):
        gs, actions = self._mk()
        # 敌方占前线
        e = gs.players["opp"].deck[0]
        e.zone = "frontline"
        gs.players["opp"].frontline[0] = e
        mover = gs.players["self"].support[0]
        result = Movement(actions).move("self", mover, "frontline")
        self.assertFalse(result.get("ok"))
        self.assertIn("对方", result.get("reason", ""))

    def test_free_slot_move_succeeds(self):
        gs, actions = self._mk(support=("102nd_rifles",))
        mover = gs.players["self"].support[0]
        result = Movement(actions).move("self", mover, "frontline", index=0)
        self.assertTrue(result.get("ok"), result)


if __name__ == "__main__":
    unittest.main(verbosity=2)
