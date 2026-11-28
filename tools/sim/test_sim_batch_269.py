"""轮 269 守卫：真实洗切（`last_rites` 洗入 8 张）触发的观察者。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import receipt_execution_coverage as receipt


class Batch269Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row['card_id']: row['state'] for row in receipt.audit(cls.facts)['rows']}

    def _mk(self, hand, support):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 12, 'hand': hand,
                                              'support': support,
                                              'deck': ['102nd_rifles'] * 10},
                                     'opp': {'cp': 20, 'slots': 12, 'hq': 20}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_real_shuffle_triggers_observers(self):
        gs, actions = self._mk(['last_rites'],
                               ['3rd_mixed_regiment', 'la_division_leclerc'])
        result = actions.play_order('self', gs.players['self'].hand[0])
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(gs.players['opp'].hq, 18, '3rd_mixed：洗切时对敌方总部造成 2 点伤害')
        cl = next(u for u in gs.players['self'].units_on_board()
                  if u.card_id == 'la_division_leclerc')
        self.assertEqual((cl.attack_delta, cl.defense_delta), (3, 3), 'la_division：+3+3')

    def test_no_shuffle_no_trigger(self):
        gs, actions = self._mk(['last_rites'],
                               ['3rd_mixed_regiment', 'la_division_leclerc'])
        # 未打出洗切牌 ⇒ 观察者零改动
        self.assertEqual(gs.players['opp'].hq, 20)
        cl = next(u for u in gs.players['self'].units_on_board()
                  if u.card_id == 'la_division_leclerc')
        self.assertEqual((cl.attack_delta, cl.defense_delta), (0, 0))

    def test_second_shuffle_same_turn_is_limited(self):
        gs, actions = self._mk(['last_rites', 'last_rites'],
                               ['3rd_mixed_regiment', 'la_division_leclerc'])
        actions.play_order('self', gs.players['self'].hand[0])
        actions.play_order('self', gs.players['self'].hand[0])
        # 3rd_mixed 为「一回合一次」⇒ 只造成一次 2 点
        self.assertEqual(gs.players['opp'].hq, 18)
        # la_division 为「每回合首次」⇒ 只加一次 +3+3
        cl = next(u for u in gs.players['self'].units_on_board()
                  if u.card_id == 'la_division_leclerc')
        self.assertEqual((cl.attack_delta, cl.defense_delta), (3, 3))

    def test_receipt_states(self):
        for card_id in ('3rd_mixed_regiment', 'la_division_leclerc'):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), '触发派发已接线')


if __name__ == '__main__':
    unittest.main(verbosity=2)
