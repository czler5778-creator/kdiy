"""轮 259 守卫：static_spec 桥（3 张）+ 反制/对战伤害 producer（4 张），真实引擎验证。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import auras
import effects_restriction_conjunction as restr
from combat import Combat
import effects_trigger_dispatch as dispatch
import receipt_execution_coverage as receipt


class Batch259Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row['card_id']: row['state'] for row in receipt.audit(cls.facts)['rows']}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_static_cost_scaling(self):
        usa = [cid for cid, card in self.facts.catalog.cards.items()
               if card.get('type') == 'infantry' and (card.get('faction') or '') == 'USA'][:2]
        gs, actions = self._mk({'self': {'cp': 20, 'slots': 12, 'hand': ['122nd_korsun'],
                                         'support': ['102nd_rifles', '102nd_rifles']},
                                'opp': {'cp': 10, 'slots': 12}})
        self.assertEqual(auras.cost_delta(gs, gs.players['self'].hand[0]), -2)
        gs, actions = self._mk({'self': {'cp': 20, 'slots': 12, 'hand': ['a20b'],
                                         'support': usa},
                                'opp': {'cp': 10, 'slots': 12}})
        self.assertEqual(auras.cost_delta(gs, gs.players['self'].hand[0]), -len(usa))

    def test_static_keyword_grant(self):
        gs, actions = self._mk({'self': {'cp': 20, 'slots': 12,
                                         'support': ['909th_roslavl', '102nd_rifles']},
                                'opp': {'cp': 10, 'slots': 12}})
        inf = next(u for u in gs.players['self'].units_on_board() if u.card_id == '102nd_rifles')
        self.assertIn('blitz', Combat(actions).keywords(inf))

    def test_counter_and_combat_damage_observers(self):
        for card_id, by_side, expect in (('87_grenadier', 'self', (2, 2)),
                                         ('katalina', 'opp', (2, 2))):
            with self.subTest(card=card_id):
                gs, actions = self._mk({'self': {'cp': 20, 'slots': 12, 'support': [card_id]},
                                        'opp': {'cp': 10, 'slots': 12}})
                observer = gs.players['self'].units_on_board()[0]
                dispatch.fire_trigger(actions, 'self',
                                      {'kind': 'counter_triggered', 'inst': observer,
                                       'data': {'by_side': by_side}},
                                      kind='counter_triggered')
                self.assertEqual((observer.attack_delta, observer.defense_delta), expect)

        gs, actions = self._mk({'self': {'cp': 20, 'slots': 12, 'support': ['blohm_voss_bv_138']},
                                'opp': {'cp': 10, 'slots': 12}, 'deck': {}})
        # 抽牌需要牌库：重建场景
        gs, actions = self._mk({'self': {'cp': 20, 'slots': 12, 'support': ['blohm_voss_bv_138'],
                                         'deck': ['102nd_rifles'] * 4},
                                'opp': {'cp': 10, 'slots': 12}})
        observer = gs.players['self'].units_on_board()[0]
        hand_before = len(gs.players['self'].hand)
        dispatch.fire_trigger(actions, 'self',
                              {'kind': 'counter_triggered', 'inst': observer,
                               'data': {'by_side': 'self'}},
                              kind='counter_triggered')
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1)

        gs, actions = self._mk({'self': {'cp': 20, 'slots': 12, 'support': ['vildebeest']},
                                'opp': {'cp': 10, 'slots': 12, 'hq': 20}})
        observer = gs.players['self'].units_on_board()[0]
        dispatch.fire_trigger(actions, 'self',
                              {'kind': 'combat_damage', 'inst': observer,
                               'data': {'amount': 2}},
                              kind='combat_damage')
        self.assertEqual(gs.players['opp'].hq, 18, '对战伤害触发 ⇒ 敌方总部 2 伤')

    def test_receipt_states(self):
        expected = {
            '87_grenadier': '触发派发已接线',
            'blohm_voss_bv_138': '触发派发已接线',
            'katalina': '触发派发已接线',
            'vildebeest': '触发派发已接线',
            '122nd_korsun': '光环已接线',
            'a20b': '光环已接线',
            '909th_roslavl': '光环已接线',
        }
        for card_id, state in expected.items():
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), state)


if __name__ == '__main__':
    unittest.main(verbosity=2)
