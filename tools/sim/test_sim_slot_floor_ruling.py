"""槽下限口径（所有者 2026-10-17）：「槽的下限是 **0** 槽，但到这个槽的使用者的回合时，
会因**自然增长**变为 **1** 槽」。

覆盖：`lose_cp_slot` 允许归零；该方回合开始时自然增长回 1；且"失去量"如实报**实际减少量**。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from effect_lang import compile_effect
from turn_flow import TurnFlow


class SlotFloorRulingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, slots):
        gs = build_state(self.facts, {'self': {'cp': 20, 'slots': slots,
                                               'deck': ['102nd_rifles'] * 6},
                                      'opp': {'cp': 20, 'slots': 6,
                                              'deck': ['102nd_rifles'] * 6}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _lose(self, actions, amount):
        compiled = compile_effect('使友方失去 %d 个指挥点槽。' % amount)
        self.assertIsNotNone(compiled, '生产句应编译为 lose_cp_slot')
        return compiled['run'](actions, 'self')

    def test_floor_is_zero_not_one(self):
        """口径：槽可归零（旧实现按 max(1, …) 会停在 1，是错的）。"""
        gs, actions = self._setup(3)
        out = self._lose(actions, 5)
        self.assertEqual(gs.players['self'].slots, 0, '下限＝0，必须允许归零')
        self.assertEqual(out['lost']['self'], 3, '失去量应如实报**实际减少量**（3 而非 5）')

    def test_natural_growth_restores_one_slot_next_turn(self):
        """口径：到该方回合时，因**自然增长**变为 1 槽。"""
        gs, actions = self._setup(3)
        self._lose(actions, 5)
        self.assertEqual(gs.players['self'].slots, 0)
        actions.drain_events()
        res = TurnFlow(gs, actions).begin('self')
        actions.drain_events()
        self.assertEqual(gs.players['self'].slots, 1, '回合开始自然增长 ⇒ 1 槽')
        self.assertEqual(res.get('slots'), 1)

    def test_exact_to_zero_is_clean(self):
        """边界：正好扣到 0（3 槽失 3）⇒ 0 槽、失去量 3。"""
        gs, actions = self._setup(3)
        out = self._lose(actions, 3)
        self.assertEqual(gs.players['self'].slots, 0)
        self.assertEqual(out['lost']['self'], 3)

    def test_already_zero_loses_nothing(self):
        """反例：已是 0 槽再失 ⇒ 失去量 0（不出现负数）。"""
        gs, actions = self._setup(0)
        out = self._lose(actions, 2)
        self.assertEqual(gs.players['self'].slots, 0)
        self.assertEqual(out['lost']['self'], 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
