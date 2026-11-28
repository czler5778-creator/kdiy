"""`effects_random_destroy` 的正反用例（ITEM-0091，2026-10-15；tier A 首切片）。

证明四件事：①三张真实牌编译到 `random_destroy_multi`；②整句锚定——多子句/多限定词一律拒绝；
③运行期正例（敌方/前线/「另」三种形态真的消灭，且**同种子可复现**）；
④候选不足时**拒绝且零状态改动**（不许"消灭多少算多少"）。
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

REAL_CARDS = ('high_altitude_bombing', 'p47d25re', 'little_cobra')
REFUSED_TEXTS = (
    '随机消灭 2 个敌方单位，抽 1 张牌。',      # 多一个子句
    '随机消灭所有敌方单位。',                  # 「所有」不是 N 个
    '消灭 2 个敌方单位。',                     # 没有「随机」
    '随机消灭 2 个敌方坦克。',                 # 限定词超出本层形状
    '随机消灭前线 2 个敌方单位。若其为坦克，抽 1 张牌。',
)


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_real_cards_compile_to_this_template(self):
        for card_id in REAL_CARDS:
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                compiled = compile_effect(entry['effect'].strip(), entry['type'])
                self.assertIsNotNone(compiled, entry['effect'])
                self.assertEqual(compiled['name'], 'random_destroy_multi', entry['effect'])

    def test_anchor_refuses_other_wording(self):
        for text in REFUSED_TEXTS:
            with self.subTest(text=text):
                names = [item['name'] for item in compile_all(text)]
                self.assertNotIn('random_destroy_multi', names, text)

    def test_requires_source_only_for_the_other_form(self):
        facts = self.facts
        plain = compile_effect(facts.get('p47d25re')['effect'].strip(), 'fighter')
        other = compile_effect(facts.get('little_cobra')['effect'].strip(), 'fighter')
        self.assertFalse(plain.get('requires_source'))
        self.assertTrue(other.get('requires_source'), '「另 1 个」必须拿来源实例排除本单位')


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _actions(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_order_destroys_two_enemy_units(self):
        gs, actions = self._actions({'self': {'cp': 20},
                                     'opp': {'support': ['102nd_rifles', '16th_rifles', '17th_rifle_regiment']}})
        compiled = compile_effect(self.facts.get('high_altitude_bombing')['effect'].strip(), 'order')
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['destroyed']), 2)
        self.assertEqual(len(gs.players['opp'].units_on_board()), 1)

    def test_frontline_filter_only_takes_the_frontline(self):
        gs, actions = self._actions({'self': {'cp': 20},
                                     'opp': {'support': ['102nd_rifles'],
                                             'frontline': ['16th_rifles']}})
        compiled = compile_effect(self.facts.get('p47d25re')['effect'].strip(), 'fighter')
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['destroyed']), 1)
        remaining = [inst.card_id for inst in gs.players['opp'].units_on_board()]
        self.assertEqual(remaining, ['102nd_rifles'], '前线那张必须被消灭、支援阵线不动')

    def test_other_form_excludes_the_source(self):
        gs, actions = self._actions({'self': {'cp': 20, 'support': ['little_cobra', '102_grenadier']},
                                     'opp': {'cp': 20}})
        source = next(inst for inst in gs.players['self'].units_on_board() if inst.card_id == 'little_cobra')
        compiled = compile_effect(self.facts.get('little_cobra')['effect'].strip(), 'fighter')
        result = compiled['run'](actions, 'self', source=source)
        self.assertTrue(result['ok'], result)
        self.assertNotIn(source.inst, result['destroyed'], '「另」不得消灭本单位')
        remaining = [inst.card_id for inst in gs.players['self'].units_on_board()]
        self.assertEqual(remaining, ['little_cobra'])

    def test_shortfall_refuses_and_changes_nothing(self):
        gs, actions = self._actions({'self': {'cp': 20}, 'opp': {'support': ['102nd_rifles']}})
        compiled = compile_effect(self.facts.get('high_altitude_bombing')['effect'].strip(), 'order')
        before = [inst.card_id for inst in gs.players['opp'].units_on_board()]
        result = compiled['run'](actions, 'self')
        self.assertFalse(result['ok'], '候选不足必须拒绝')
        self.assertEqual(result['destroyed'], [])
        self.assertEqual([inst.card_id for inst in gs.players['opp'].units_on_board()], before)
        self.assertEqual(actions.mutations, [], '拒绝时不得产生变更记录')

    def test_same_seed_same_victims(self):
        spec = {'self': {'cp': 20},
                'opp': {'support': ['102nd_rifles', '16th_rifles', '17th_rifle_regiment']}}
        seen = []
        for _ in range(2):
            gs, actions = self._actions(spec)
            rng = getattr(getattr(actions, 'deck', None), 'rng', None)
            if rng is not None:
                rng.seed = 7
                rng.random.seed(7)
            else:
                from randomness import Rng
                gs.effect_rng = Rng(7)
            compiled = compile_effect(self.facts.get('high_altitude_bombing')['effect'].strip(), 'order')
            result = compiled['run'](actions, 'self')
            seen.append(tuple(sorted(result['destroyed'])))
        self.assertEqual(seen[0], seen[1], '同种子必须给出同一批被消灭单位')


if __name__ == '__main__':
    unittest.main(verbosity=2)
