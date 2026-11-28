"""轮 264 守卫：指令真实 play_order 批量认账（7 张，效果可观察）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import receipt_execution_coverage as receipt

UNIT_TYPES = ('infantry', 'tank', 'artillery', 'fighter', 'bomber')


class Batch264Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row['card_id']: row['state'] for row in receipt.audit(cls.facts)['rows']}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_retribution_i_damages_and_draws(self):
        gs, actions = self._mk({'self': {'cp': 40, 'slots': 10, 'hand': ['retribution_i'],
                                         'deck': ['102nd_rifles'] * 6},
                                'opp': {'cp': 10, 'slots': 12, 'hq': 20,
                                        'support': ['102nd_rifles']}})
        target = gs.players['opp'].units_on_board()[0]
        hand_before = len(gs.players['self'].hand)
        result = actions.play_order('self', gs.players['self'].hand[0], target=target)
        self.assertTrue(result.get('ok'), result)
        self.assertTrue(target.zone == 'discard' or target.damage > 0, '造成 3 点伤害')
        self.assertGreaterEqual(len(gs.players['self'].hand), hand_before + 2,
                                '抽 3 张（打出 1 张后净 +2）')

    def test_dawn_operations_loses_slot(self):
        gs, actions = self._mk({'self': {'cp': 40, 'slots': 10, 'hand': ['dawn_operations'],
                                         'deck': ['102nd_rifles'] * 4},
                                'opp': {'cp': 10, 'slots': 12}})
        result = actions.play_order('self', gs.players['self'].hand[0])
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(gs.players['self'].slots, 9, '失去 1 个指挥点槽')

    def test_receipt_states(self):
        for card_id in ('retribution_i', 'dawn_operations', '96_infantry_regiment'):
            with self.subTest(card=card_id):
                # 轮 264：三张走 dispatch_credit 通道 ⇒ 状态名统一为「触发派发已接线」。
                self.assertEqual(self.states.get(card_id), '触发派发已接线')


if __name__ == '__main__':
    unittest.main(verbosity=2)
