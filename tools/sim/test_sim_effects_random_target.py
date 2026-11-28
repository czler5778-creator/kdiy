"""`effects_random_target` 的正反用例（ITEM-0091，goal 第 8 批）。

证明：①五张真实牌编译到本层五个模板；②**同种子可复现**（裁定 R2：两次同种子 → 完全相同的落点序列）；
③撤退/压制/过滤消灭各自真的作用在**随机选中的那个候选**上；④随机分配的逐点总量守恒（除非目标清空）；
⑤说不清的写法（数量≠1、未登记筛选）仍拒绝。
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

CARDS = {'327th_pathfinders_vet': 'retreat_random_unit',
         'matilda_mk_iv_vet': 'suppress_random_unit',
         'tbf1_avenger': 'destroy_random_filtered',
         'ijn_shinano': 'damage_distribute_random',
         'deluge': 'defense_distribute_random'}
REFUSED = ('随机使 2 个敌方单位撤退。',
           '随机消灭 1 个花费不大于 3 的敌方单位。',
           '造成等同于手牌数的伤害，随机分配至所有敌方目标。')


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_real_cards_compile(self):
        for cid, template in CARDS.items():
            with self.subTest(cid=cid):
                entry = self.facts.get(cid)
                compiled = compile_effect(entry['effect'].strip(), entry['type'])
                self.assertIsNotNone(compiled, entry['effect'])
                self.assertEqual(compiled['name'], template, entry['effect'])

    def test_anchor_refuses_other_wording(self):
        for text in REFUSED:
            with self.subTest(text=text):
                names = [item['name'] for item in compile_all(text)]
                for template in CARDS.values():
                    self.assertNotIn(template, names, text)


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec, seed=7):
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.rng = Rng(seed)
        return gs, actions

    def _plan(self, cid):
        entry = self.facts.get(cid)
        return compile_effect(entry['effect'].strip(), entry['type'])

    def test_random_pick_is_reproducible_with_the_same_seed(self):
        plan = self._plan('327th_pathfinders_vet')
        picks = []
        for _ in range(2):
            gs, actions = self._setup({'self': {'cp': 20}, 'opp': {'cp': 20, 'support': [
                '102nd_rifles', '17th_rifle_regiment', '16th_rifles', '109th_combat_engineers']}})
            result = plan['run'](actions, 'self')
            self.assertTrue(result['ok'], result)
            picks.append(result['picked'])
        self.assertEqual(picks[0], picks[1], '同种子必须选到同一个单位')

    def test_retreat_moves_the_picked_unit_to_its_owners_hand(self):
        gs, actions = self._setup({'self': {'cp': 20}, 'opp': {'cp': 20, 'support': ['102nd_rifles']}})
        victim = gs.players['opp'].units_on_board()[0]
        result = self._plan('327th_pathfinders_vet')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(victim.zone, 'hand')
        self.assertIn(victim, gs.players['opp'].hand)

    def test_suppress_pins_the_picked_unit(self):
        gs, actions = self._setup({'self': {'cp': 20}, 'opp': {'cp': 20, 'support': ['102nd_rifles']}})
        victim = gs.players['opp'].units_on_board()[0]
        result = self._plan('matilda_mk_iv_vet')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertTrue(victim.suppressed, '被随机选中的单位必须处于压制状态')

    def test_destroy_random_respects_the_defense_threshold(self):
        gs, actions = self._setup({'self': {'cp': 20}, 'opp': {'cp': 20, 'support': [
            '102nd_rifles', '16th_rifles']}})
        weak = gs.players['opp'].units_on_board()[0]
        stats = weak.current_stats(self.facts, gs)
        weak.defense_delta += max(0, 5 - stats['defense'])          # 把它提到 5 以上
        plan = self._plan('tbf1_avenger')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        picked = next(inst for inst in (weak,)
                      if inst.inst == result['picked'])
        self.assertGreaterEqual(picked.current_stats(self.facts, gs)['defense'], 5)
        self.assertEqual(picked.zone, 'discard')

    def test_damage_distribution_is_total_conserving(self):
        plan = self._plan('ijn_shinano')
        gs, actions = self._setup({'self': {'cp': 20, 'support': ['102nd_rifles', '16th_rifles']},
                                   'opp': {'cp': 20, 'support': ['17th_rifle_regiment']}})
        total = (len(gs.players['self'].units_on_board())
                 + len(gs.players['opp'].units_on_board()))
        result = plan['run'](actions, 'self')
        self.assertEqual(result['damage'], total)
        self.assertEqual(result['assigned'] + result['unassigned'], total)
        self.assertLessEqual(len(result['sequence']), total)
        self.assertEqual(sum(result['landed'].values()), result['assigned'])

    def test_defense_distribution_only_hits_friendly_units(self):
        plan = self._plan('deluge')
        gs, actions = self._setup({'self': {'cp': 20, 'support': ['102nd_rifles', '16th_rifles']},
                                   'opp': {'cp': 20, 'support': ['17th_rifle_regiment']}})
        enemy = gs.players['opp'].units_on_board()[0]
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['assigned'], 6)
        self.assertEqual(sum(result['landed'].values()), 6)
        for unit in gs.players['self'].units_on_board():
            self.assertGreaterEqual(unit.defense_delta, 0)
        self.assertEqual(enemy.defense_delta, 0, '不得分配给敌方')


if __name__ == '__main__':
    unittest.main(verbosity=2)
