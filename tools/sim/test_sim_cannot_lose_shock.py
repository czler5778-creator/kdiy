"""`t3485_1945`（goal 轮 111）：中「无法被抑制或失去冲击。」

两个分句的状态：
  · 「**无法被抑制**」——此前已有消费者（`effects_restriction_conjunction.has_restriction` 读牌文，
    抑制模板会拒绝），本批只加**回归**；
  · 「**无法失去冲击**」——此前**无消费者**（"失去冲击"未建模；`effects_restriction_batch` / 
    `effects_permission_batch2` 两处文档都记着这个缺口）⇒ 本批在**剥夺词条的唯一写点**
    `effects_strip_keywords` 加豁免：冲击不在可失去清单里，其余词条照常剥离。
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
import effects_restriction_conjunction as restrictions

CARD = 't3485_1945'


class CannotLoseShockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10,
                                               'deck': ['102nd_rifles'] * 6,
                                               'support': [CARD, '101_infantry_regiment']},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 6}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_card_compiles_to_the_static_binding(self):
        text = (self.facts.get(CARD).get('effect') or '').strip()
        compiled = compile_effect(text, 'tank')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'static_rule_passthrough')
        self.assertEqual(compiled['rule_owner'], CARD)

    def test_still_immune_to_inhibit(self):
        """回归：抑制侧消费者早就存在（牌文常驻判定）。"""
        gs, _actions = self._setup()
        unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == CARD)
        self.assertTrue(restrictions.has_restriction(gs, unit, '无法被抑制'))

    def test_cannot_lose_shock(self):
        gs, actions = self._setup()
        unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == CARD)
        compiled = compile_effect('使 1 个单位失去冲击。')
        self.assertIsNotNone(compiled)
        out = compiled['run'](actions, 'self', target=unit)
        self.assertTrue(out['ok'], out)
        self.assertEqual(out.get('stripped'), [], '冲击不得被剥离')
        self.assertEqual(out.get('blocked'), ['shock'])
        self.assertNotIn('shock', getattr(unit, 'removed_keywords', set()) or set())

    def test_other_units_still_lose_shock(self):
        """反例：普通单位仍会被剥离冲击。"""
        gs, actions = self._setup()
        other = next(i for i in gs.players['self'].units_on_board()
                     if i.card_id == '101_infantry_regiment')
        compiled = compile_effect('使 1 个单位失去冲击。')
        out = compiled['run'](actions, 'self', target=other)
        self.assertTrue(out['ok'], out)
        self.assertEqual(out.get('stripped'), ['shock'])
        self.assertIn('shock', getattr(other, 'removed_keywords', set()) or set())

    def test_mixed_keyword_strip_keeps_the_others(self):
        """「失去守护、冲击」⇒ 守护照剥、冲击被豁免。"""
        gs, actions = self._setup()
        unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == CARD)
        compiled = compile_effect('使 1 个单位失去守护、冲击。')
        self.assertIsNotNone(compiled, '该写法应可编译')
        out = compiled['run'](actions, 'self', target=unit)
        self.assertTrue(out['ok'], out)
        self.assertEqual(out.get('stripped'), ['guard'], '守护应被剥离、冲击被豁免')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup()
            unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == CARD)
            out = compile_effect('使 1 个单位失去冲击。')['run'](actions, 'self', target=unit)
            snaps.append((out.get('stripped'), sorted(getattr(unit, 'removed_keywords', set()) or set())))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
