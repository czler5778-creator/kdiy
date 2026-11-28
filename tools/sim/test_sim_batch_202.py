"""轮 202 守卫：5 个静态面（m10/raaf/71st/67th/nara）＋ raaf 左侧行动费光环正反例。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts
from scenario import build_state
import static_rule_faces as srf
import effect_lang as el
import auras

CARDS = ('m10_wolverine', 'raaf_walrus_vet', '71st_zhytomyr',
         '67th_baranovichi', 'nara_regiment')
LEFT_AURA = 'raaf_walrus_vet'
PLAIN = '101_infantry_regiment'


class Batch202Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _state(self, support_self):
        return build_state(self.facts, {'self': {'cp': 20, 'slots': 6, 'deck': ['102nd_rifles'] * 8,
                                                 'support': list(support_self)},
                                        'opp': {'cp': 20, 'slots': 6, 'deck': ['102nd_rifles'] * 8}})

    def test_five_cards_recognized_and_complete(self):
        for card_id in CARDS:
            with self.subTest(card=card_id):
                row = self.facts.get(card_id)
                text = (row.get('effect') or '').strip()
                self.assertTrue(srf.recognized(text), '%s 应命中静态规则面' % card_id)
                self.assertTrue(el.semantics_complete(text, row.get('type')))

    def test_unrelated_text_not_recognized(self):
        self.assertEqual(srf.recognized('造成 3 点伤害。'), [])

    def test_raaf_left_unit_gets_op_cost_discount(self):
        gs = self._state([PLAIN, LEFT_AURA])
        unit = gs.players['self'].units_on_board()[0]
        delta, sources = auras.op_cost_delta(gs, unit)
        self.assertEqual(delta, -1, 'raaf 左侧的单位获得 -1 行动花费')
        self.assertTrue(sources, '应有光环来源记录')

    def test_raaf_right_unit_no_discount(self):
        gs = self._state([LEFT_AURA, PLAIN])
        unit = gs.players['self'].units_on_board()[1]
        delta, _sources = auras.op_cost_delta(gs, unit)
        self.assertEqual(delta, 0, '反例：raaf 右侧的单位不受影响')

    def test_raaf_absent_no_discount(self):
        gs = self._state([PLAIN, PLAIN])
        for unit in gs.players['self'].units_on_board():
            delta, _sources = auras.op_cost_delta(gs, unit)
            self.assertEqual(delta, 0, '反例：无 raaf 时无行动费光环')


if __name__ == '__main__':
    unittest.main(verbosity=2)
