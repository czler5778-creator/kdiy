"""轮 270 守卫：静态批**动态求值桥**接进 auras / Combat.keywords 后的真实读数。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
import auras
import receipt_execution_coverage as receipt


class Batch270Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row['card_id']: row['state'] for row in receipt.audit(cls.facts)['rows']}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _unit(self, gs, side, card_id):
        return next(u for u in gs.players[side].units_on_board() if u.card_id == card_id)

    def test_frontline_self_buffs(self):
        gs, _a = self._mk({'self': {'cp': 20, 'slots': 12,
                                    'frontline': ['39_panzergrenadier', 'brewster_f2a']},
                           'opp': {'cp': 20, 'slots': 12}})
        self.assertEqual(auras.attack_delta(gs, self._unit(gs, 'self', '39_panzergrenadier')), 2)
        self.assertEqual(auras.attack_delta(gs, self._unit(gs, 'self', 'brewster_f2a')), 1)

    def test_panel_aura_other_friendly(self):
        gs, _a = self._mk({'self': {'cp': 20, 'slots': 12,
                                    'support': ['5th_medical_battalion'],
                                    'frontline': ['102nd_rifles']},
                           'opp': {'cp': 20, 'slots': 12}})
        self.assertEqual(auras.attack_delta(gs, self._unit(gs, 'self', '102nd_rifles')), 1)
        self.assertEqual(auras.attack_delta(gs, self._unit(gs, 'self', '5th_medical_battalion')), 0)

    def test_keyword_aura_guard(self):
        gs, actions = self._mk({'self': {'cp': 20, 'slots': 12,
                                         'support': ['royal_west_kents'],
                                         'frontline': ['101st_bezhitsa']},
                                'opp': {'cp': 20, 'slots': 12}})
        guard = self._unit(gs, 'self', '101st_bezhitsa')
        self.assertEqual(auras.attack_delta(gs, guard), 2)
        self.assertIn('blitz', Combat(actions).keywords(guard))

    def test_keyword_threshold_aura(self):
        tanks = [cid for cid, _c in self.facts.catalog.cards.items()
                 if self.facts.get(cid).get('type') == 'tank'
                 and (self.facts.get(cid).get('attack') or 0) >= 4]
        big = tanks[0]
        gs, actions = self._mk({'self': {'cp': 20, 'slots': 12,
                                         'support': ['panzer_ivh_vet'],
                                         'frontline': [big, '102nd_rifles']},
                                'opp': {'cp': 20, 'slots': 12}})
        self.assertIn('blitz', Combat(actions).keywords(self._unit(gs, 'self', big)))
        self.assertNotIn('blitz', Combat(actions).keywords(self._unit(gs, 'self', '102nd_rifles')))

    def test_no_double_count_with_compiled_aura(self):
        """wolves_of_tuscany／m8_greyhound 已有编译光环 ⇒ 动态桥必须去重（否则读数翻倍）。"""
        gs, _a = self._mk({'self': {'cp': 20, 'slots': 12,
                                    'frontline': ['wolves_of_tuscany', 'm8_greyhound'],
                                    'support': ['102nd_rifles']},
                           'opp': {'cp': 20, 'slots': 12}})
        inf = self._unit(gs, 'self', '102nd_rifles')
        self.assertEqual(auras.attack_delta(gs, inf), 1, 'm8 的支援 +1 只能算一次')

    def test_receipt_states(self):
        for card_id in ('39_panzergrenadier', 'brewster_f2a', 'royal_west_kents',
                        '5th_medical_battalion', 'panzer_ivh_vet'):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), '光环已接线')


if __name__ == '__main__':
    unittest.main(verbosity=2)
