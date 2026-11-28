"""轮 250 守卫：`252nd_rifles`「获得 +1 攻击力，然后若攻击力不小于 6，升为老兵」。

要点：该牌无「一回合一次」⇒ **可累计**；判定用**加后**攻击力；晋升走唯一出口。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import event_hooks
from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state

CARD = '252nd_rifles'
VET = '252nd_rifles_vet'


class Batch250Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'cp': 10, 'slots': 12, 'support': [CARD]},
                                      'opp': {'cp': 10, 'slots': 12, 'hq': 20}})
        gs.active = 'self'
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        unit = gs.players['self'].units_on_board()[0]
        return gs, actions, unit

    def test_accumulates_and_promotes_at_six(self):
        gs, actions, unit = self._setup()
        base = unit.current_stats(gs.facts, gs)['attack']
        self.assertEqual(base, 2)
        for expected in (3, 4, 5):
            event_hooks.on_hq_damaged(actions, 'self', 1)
            self.assertEqual(unit.current_stats(gs.facts, gs)['attack'], expected)
            self.assertEqual(unit.card_id, CARD, '未到 6 点攻击力前不得晋升')
        event_hooks.on_hq_damaged(actions, 'self', 1)   # 2→3→4→5→6
        self.assertEqual(unit.card_id, VET, '加后攻击力到 6 ⇒ 晋升为老兵卡')

    def test_below_threshold_does_not_promote(self):
        gs, actions, unit = self._setup()
        # 反例：把当前攻击力压低（模拟被减攻），加 1 后仍 < 6
        unit.attack_delta -= 3
        event_hooks.on_hq_damaged(actions, 'self', 1)
        self.assertEqual(unit.card_id, CARD, '加后攻击力 <6 ⇒ 不晋升')
        self.assertLess(unit.current_stats(gs.facts, gs)['attack'], 6)

    def test_receipt_and_log(self):
        gs, actions, unit = self._setup()
        event_hooks.on_hq_damaged(actions, 'self', 1)
        records = getattr(gs, 'hq_event_triggers', None) or []
        self.assertTrue(any(r.get('template') == 'hq_event_buff_then_promote' for r in records))


if __name__ == '__main__':
    unittest.main(verbosity=2)
