"""轮 265 守卫：`develop_filtered` 池筛选修复（5 张）＋「攻击力≥4 坦克部署⇒升为老兵」（3 张）。"""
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


class Batch265Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row['card_id']: row['state'] for row in receipt.audit(cls.facts)['rows']}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_choose_elite_units_only(self):
        for card_id in ('a_few_good_men', 'afrika_korps', 'heroes_of_the_soviet_union',
                        'his_majestys_chosen', 'soul_of_old_japan'):
            with self.subTest(card=card_id):
                gs, actions = self._mk({'self': {'cp': 40, 'slots': 12, 'hand': [card_id],
                                                 'deck': ['102nd_rifles'] * 12},
                                        'opp': {'cp': 10, 'slots': 12}})
                result = actions.play_order('self', gs.players['self'].hand[0], choice=0)
                self.assertTrue(result.get('ok'), result)
                gained = gs.players['self'].hand[-1]
                self.assertIn(self.facts.get(gained.card_id).get('type'), UNIT_TYPES,
                              '牌文要求精英**单位**（池筛选必须是单位）')

    def test_tank_threshold_promotes_observer(self):
        tanks = [cid for cid, _c in self.facts.catalog.cards.items()
                 if self.facts.get(cid).get('type') == 'tank'
                 and (self.facts.get(cid).get('attack') or 0) >= 4]
        tank = tanks[0]
        for card_id in ('12th_guards_mechanised', '269th_rifles', '14_panzergrenadier'):
            with self.subTest(card=card_id):
                gs, actions = self._mk({'self': {'cp': 40, 'slots': 12, 'support': [card_id],
                                                 'hand': [tank]},
                                        'opp': {'cp': 10, 'slots': 12}})
                observer = next(u for u in gs.players['self'].units_on_board()
                                if u.card_id == card_id)
                result = actions.deploy('self', gs.players['self'].hand[0])
                self.assertTrue(result.get('ok'), result)
                self.assertEqual(observer.card_id, card_id + '_vet', '应升为老兵')

    def test_receipt_states(self):
        expected = {
            'a_few_good_men': '打出即结算',
            'afrika_korps': '打出即结算',
            'heroes_of_the_soviet_union': '打出即结算',
            'his_majestys_chosen': '打出即结算',
            'soul_of_old_japan': '打出即结算',
            '12th_guards_mechanised': '触发派发已接线',
            '269th_rifles': '触发派发已接线',
            '14_panzergrenadier': '触发派发已接线',
        }
        for card_id, state in expected.items():
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), state)


if __name__ == '__main__':
    unittest.main(verbosity=2)
