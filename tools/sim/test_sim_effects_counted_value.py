"""`effects_counted_value` 的正反用例（ITEM-0091，2026-10-16；tier A 第三切片）。

证明：①三张真实牌编译到本层两个模板；②整句锚定（未登记来源／群体／额外子句一律拒绝）；
③运行期计数真的取自棋盘（友方数／敌方数／差值）；④目标形态缺目标或阵营不符时拒绝且零改动；
⑤抽牌形态复用既有 draw 模板（手牌 +N、牌库 −N），计数为 0 时不抽牌。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from effect_lang import compile_all, compile_effect
from facts import CardFacts
from scenario import build_state

CARDS = ('mass_attack', 'brute_force', 'by_the_sword')
REFUSED_TEXTS = (
    '对 1 个目标造成等同于友方单位数目的伤害。',        # 来源写法未登记
    '对所有敌方单位造成等同于敌方单位数的伤害。',        # 群体形态
    '对 1 个目标造成等同于友方单位数的伤害，抽 1 张牌。',  # 多子句
    '抽取等同于敌方单位数的卡牌，然后弃 1 张。',         # 多子句
    '抽取等同于敌方手牌数的卡牌。',                    # 未登记来源
)


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_real_cards_compile(self):
        expected = {'mass_attack': 'damage_counted_value',
                    'brute_force': 'damage_counted_value',
                    'by_the_sword': 'draw_counted_value'}
        for card_id, template in expected.items():
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                compiled = compile_effect(entry['effect'].strip(), entry['type'])
                self.assertIsNotNone(compiled, entry['effect'])
                self.assertEqual(compiled['name'], template, entry['effect'])

    def test_count_sources_are_registered(self):
        mass = compile_effect(self.facts.get('mass_attack')['effect'].strip(), 'order')
        brute = compile_effect(self.facts.get('brute_force')['effect'].strip(), 'order')
        draw = compile_effect(self.facts.get('by_the_sword')['effect'].strip(), 'order')
        self.assertEqual(mass['count_source'], 'self_units')
        self.assertEqual(brute['count_source'], 'unit_diff')
        self.assertEqual(draw['count_source'], 'opp_units')

    def test_anchor_refuses_other_wording(self):
        for text in REFUSED_TEXTS:
            with self.subTest(text=text):
                names = [item['name'] for item in compile_all(text)]
                self.assertNotIn('damage_counted_value', names, text)
                self.assertNotIn('draw_counted_value', names, text)


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _actions(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_mass_attack_uses_friendly_unit_count(self):
        gs, actions = self._actions({'self': {'cp': 20, 'support': ['102nd_rifles', '16th_rifles'],
                                              'frontline': ['18_infantry_regiment']},
                                     'opp': {'cp': 20, 'support': ['17th_rifle_regiment']}})
        compiled = compile_effect(self.facts.get('mass_attack')['effect'].strip(), 'order')
        victim = gs.players['opp'].units_on_board()[0]
        before = victim.damage
        result = compiled['run'](actions, 'self', target=victim)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['damage_requested'], 3, '友方在场单位数＝3')
        self.assertEqual(victim.damage, before + 3)

    def test_brute_force_uses_the_difference(self):
        gs, actions = self._actions({'self': {'cp': 20, 'support': ['102nd_rifles', '16th_rifles']},
                                     'opp': {'cp': 20, 'support': ['17th_rifle_regiment']}})
        compiled = compile_effect(self.facts.get('brute_force')['effect'].strip(), 'order')
        victim = gs.players['opp'].units_on_board()[0]
        result = compiled['run'](actions, 'self', target=victim)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['damage_requested'], 1, '2 友方 − 1 敌方 ＝ 1')

    def test_brute_force_refuses_wrong_side_target(self):
        gs, actions = self._actions({'self': {'cp': 20, 'support': ['102nd_rifles']},
                                     'opp': {'cp': 20, 'support': ['17th_rifle_regiment']}})
        compiled = compile_effect(self.facts.get('brute_force')['effect'].strip(), 'order')
        own = gs.players['self'].units_on_board()[0]
        before = own.damage
        result = compiled['run'](actions, 'self', target=own)
        self.assertFalse(result['ok'])
        self.assertIn('阵营', result['reason'])
        self.assertEqual(own.damage, before)
        self.assertEqual(actions.mutations, [], '拒绝时不得产生变更')

    def test_damage_form_without_target_changes_nothing(self):
        gs, actions = self._actions({'self': {'cp': 20, 'support': ['102nd_rifles']}, 'opp': {'cp': 20}})
        compiled = compile_effect(self.facts.get('mass_attack')['effect'].strip(), 'order')
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('目标', result['reason'])
        self.assertEqual(actions.mutations, [])

    def test_by_the_sword_draws_the_enemy_unit_count(self):
        gs, actions = self._actions({'self': {'cp': 20, 'deck': ['102nd_rifles', '16th_rifles', '18_infantry_regiment']},
                                     'opp': {'cp': 20, 'support': ['17th_rifle_regiment', '15th_wolves_regiment']}})
        compiled = compile_effect(self.facts.get('by_the_sword')['effect'].strip(), 'order')
        hand_before, deck_before = len(gs.players['self'].hand), len(gs.players['self'].deck)
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 2, '敌方在场单位数＝2')
        self.assertEqual(len(gs.players['self'].hand), hand_before + 2)
        self.assertEqual(len(gs.players['self'].deck), deck_before - 2)

    def test_by_the_sword_with_no_enemy_units_draws_nothing(self):
        gs, actions = self._actions({'self': {'cp': 20, 'deck': ['102nd_rifles']}, 'opp': {'cp': 20}})
        compiled = compile_effect(self.facts.get('by_the_sword')['effect'].strip(), 'order')
        before = len(gs.players['self'].hand)
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'])
        self.assertEqual(result['count'], 0)
        self.assertEqual(len(gs.players['self'].hand), before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
