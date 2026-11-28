"""轮 201 守卫：静态规则面识别（static_rule_faces.recognized）＋三类消费者实测。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts
from scenario import build_state
import static_rule_faces as srf
import effect_lang as el
import action_permissions

SAMPLE = ('stug_iiig', 'kagoshima_regiment', '14_panzergrenadier_vet',
          '60th_cavalry_regiment', 'big_red_one', 't3485_1945', 'finnish_boys')


class Batch201Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _state(self, support_self):
        gs = build_state(self.facts, {'self': {'cp': 20, 'slots': 6, 'deck': ['102nd_rifles'] * 8,
                                               'support': list(support_self)},
                                      'opp': {'cp': 20, 'slots': 6, 'deck': ['102nd_rifles'] * 8}})
        return gs

    def test_faces_recognized_and_complete(self):
        for card_id in SAMPLE:
            with self.subTest(card=card_id):
                row = self.facts.get(card_id)
                text = (row.get('effect') or '').strip()
                self.assertTrue(srf.recognized(text), '%s 应命中静态规则面' % card_id)
                self.assertTrue(el.semantics_complete(text, row.get('type')))

    def test_unrelated_text_not_recognized(self):
        self.assertEqual(srf.recognized('造成 3 点伤害。'), [])

    def test_ignore_heavy_armor_consumer(self):
        gs = self._state(['stug_iiig'])
        stug = gs.players['self'].units_on_board()[0]
        self.assertTrue(srf.ignores_heavy_armor(gs, stug), 'stug_iiig 造成伤害无视重甲')
        gs2 = self._state(['101_infantry_regiment'])
        other = gs2.players['self'].units_on_board()[0]
        self.assertFalse(srf.ignores_heavy_armor(gs2, other), '反例：普通单位不无视重甲')

    def test_hq_defense_block_consumer(self):
        gs = self._state(['kagoshima_regiment'])
        # `hq_defense_blocked` 返回 (bool, 来源列表)
        self.assertTrue(srf.hq_defense_blocked(gs)[0], '双方总部无法获得防御力')
        gs2 = self._state(['101_infantry_regiment'])
        self.assertFalse(srf.hq_defense_blocked(gs2)[0], '反例：不在场则不阻断')

    def test_suppressed_may_act_consumer(self):
        gs = self._state(['14_panzergrenadier_vet'])
        source = gs.players['self'].units_on_board()[0]
        unit = gs.new_instance('101_infantry_regiment', 'self', 'support')
        gs.players['self'].support.append(unit)
        unit.suppressed = True
        self.assertTrue(action_permissions.can(gs, unit, 'suppressed'),
                        '友方被压制的单位可以行动（来源在场）')
        gs2 = self._state([])
        unit2 = gs2.new_instance('101_infantry_regiment', 'self', 'support')
        gs2.players['self'].support.append(unit2)
        unit2.suppressed = True
        self.assertFalse(action_permissions.can(gs2, unit2, 'suppressed'),
                         '反例：无来源时被压制单位不能行动')
        self.assertIsNotNone(source)


if __name__ == '__main__':
    unittest.main(verbosity=2)
