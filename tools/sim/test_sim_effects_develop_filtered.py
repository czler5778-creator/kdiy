"""`effects_develop_filtered` 的正反用例（ITEM-0091，goal 第 9 批）。

证明：①五张真实牌编译到本层（国家各不相同，含同义词「德军」→Germany）；
②**没有 choice 时如实拒绝**（返回候选、零改动）；③给出 choice 后把**选中的卡**加入手牌，且它确属该国家精英；
④**同种子候选顺序一致**（裁定 R2）；⑤说不清的写法（无「精英」、未登记国家、数量不为 3/1）一律拒绝。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from effect_lang import compile_all, compile_effect
from facts import CardFacts
from randomness import Rng
from scenario import build_state

CARDS = {'a_few_good_men': 'USA',
         'afrika_korps': 'Germany',
         'heroes_of_the_soviet_union': 'Soviet',
         'his_majestys_chosen': 'Britain',
         'soul_of_old_japan': 'Japan'}
REFUSED = ('从 3 张随机美国单位中选择 1 张加入手牌。',
           '从 3 张随机火星精英单位中选择 1 张加入手牌。',
           '从 1 张随机美国精英单位中选择 1 张加入手牌。',
           '从 3 张随机美国精英单位中选择 2 张加入手牌。')


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_real_cards_compile_with_their_faction(self):
        for cid, faction in CARDS.items():
            with self.subTest(cid=cid):
                entry = self.facts.get(cid)
                compiled = compile_effect(entry['effect'].strip(), entry['type'])
                self.assertIsNotNone(compiled, entry['effect'])
                self.assertEqual(compiled['name'], 'develop_filtered', entry['effect'])
                self.assertEqual(compiled['faction'], faction)

    def test_anchor_refuses_other_wording(self):
        for text in REFUSED:
            with self.subTest(text=text):
                names = [item['name'] for item in compile_all(text)]
                self.assertNotIn('develop_filtered', names, text)


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, seed=7):
        gs = build_state(self.facts, {'self': {'cp': 20, 'deck': ['mito_regiment']},
                                      'opp': {'cp': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.rng = Rng(seed)
        return gs, actions

    def _plan(self, cid):
        entry = self.facts.get(cid)
        return compile_effect(entry['effect'].strip(), entry['type'])

    def test_without_choice_it_refuses_and_changes_nothing(self):
        gs, actions = self._setup()
        hand_before = len(gs.players['self'].hand)
        result = self._plan('a_few_good_men')['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertEqual(len(result['options']), 3)
        self.assertEqual(len(gs.players['self'].hand), hand_before)
        for option in result['options']:
            row = self.facts.catalog.cards[option]
            self.assertEqual(row.get('faction'), 'USA')
            self.assertEqual(row.get('rarity'), 'Elite')

    def test_with_choice_the_picked_elite_enters_hand(self):
        gs, actions = self._setup()
        plan = self._plan('soul_of_old_japan')
        options = plan['run'](actions, 'self')['options']
        self.assertEqual(len(options), 3)
        result = plan['run'](actions, 'self', choice=1, options=options)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['developed'], options[1])
        self.assertEqual(gs.players['self'].hand[-1].card_id, options[1])
        row = self.facts.catalog.cards[options[1]]
        self.assertEqual(row.get('faction'), 'Japan')
        self.assertEqual(row.get('rarity'), 'Elite')

    def test_options_are_reproducible_with_the_same_seed(self):
        seen = []
        for _ in range(2):
            gs, actions = self._setup(seed=11)
            seen.append(list(self._plan('afrika_korps')['run'](actions, 'self')['options']))
        self.assertEqual(seen[0], seen[1], '同种子必须给出同一候选顺序（裁定 R2）')

    def test_out_of_range_choice_is_refused(self):
        gs, actions = self._setup()
        plan = self._plan('heroes_of_the_soviet_union')
        options = plan['run'](actions, 'self')['options']
        result = plan['run'](actions, 'self', choice=len(options), options=options)
        self.assertFalse(result['ok'])
        self.assertIn('必须显式选择', result['reason'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
