"""`effects_group_scaled_buff` 的正反用例（ITEM-0091，goal 第 1 批）。

证明：①四张真实牌编译到本层四个模板；②整句锚定（既有 aoe_buff_friendly 的地盘／未知阵营／
不可解析卡名／无数量形状一律不命中本层）；③运行期按"具名／排除阵营／同阵线其他单位数／不同国家数"
真的只改对集合；④卡名解析不了时拒绝且零改动。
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

CARDS = {'503rd_motors': 'aoe_buff_named_unit',
         'the_alliance': 'aoe_buff_excluding_faction',
         'ancestral_call': 'aoe_buff_by_lane_peers',
         'the_big_three': 'aoe_buff_by_distinct_factions'}
REFUSED_TEXTS = (
    '使所有友方步兵获得 +1+1。',                    # 既有 aoe_buff_friendly 的地盘
    '使所有友方非火星单位获得 +1+1。',                # 未登记阵营
    '使所有友方“不存在的卡”获得 +1+1。',              # 形状命中但卡名解析不了（运行期拒绝）
    '使 1 个友方单位获得等同于同一阵线其他单位数量的攻击力。',  # 单体而非整组
    '使所有友方单位获得等同于手牌数量的攻击力。',        # 未登记计数来源
)


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_real_cards_compile(self):
        for card_id, template in CARDS.items():
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                compiled = compile_effect(entry['effect'].strip(), entry['type'])
                self.assertIsNotNone(compiled, entry['effect'])
                self.assertEqual(compiled['name'], template, entry['effect'])

    def test_anchor_does_not_steal_other_shapes(self):
        for text in REFUSED_TEXTS:
            with self.subTest(text=text):
                names = [item['name'] for item in compile_all(text)]
                for template in CARDS.values():
                    if template == 'aoe_buff_named_unit' and text.endswith('获得 +1+1。') and '“' in text:
                        continue  # 形状命中、解析在运行期（下一条测试覆盖）
                    self.assertNotIn(template, names, text)


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _actions(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _compiled(self, card_id):
        entry = self.facts.get(card_id)
        return compile_effect(entry['effect'].strip(), entry['type'])

    def test_named_form_only_buffs_the_named_card(self):
        gs, actions = self._actions({'self': {'cp': 20, 'support': ['light_infantry', '102nd_rifles']},
                                     'opp': {'cp': 20}})
        plan = self._compiled('503rd_motors')
        targets = {inst.card_id: inst for inst in gs.players['self'].units_on_board()}
        if 'light_infantry' not in targets:
            self.skipTest('卡池没有 light_infantry 这张具名卡')
        named, other = targets['light_infantry'], targets['102nd_rifles']
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['named_card_id'], 'light_infantry')
        self.assertIn(named.inst, result['hits'])
        self.assertNotIn(other.inst, result['hits'])
        self.assertEqual((named.attack_delta, named.defense_delta), (1, 1))
        self.assertEqual((other.attack_delta, other.defense_delta), (0, 0))

    def test_named_form_refuses_unresolvable_name_without_change(self):
        gs, actions = self._actions({'self': {'cp': 20, 'support': ['102nd_rifles']}, 'opp': {'cp': 20}})
        plan = compile_effect('使所有友方“不存在的卡”获得 +1+1。', 'order')
        unit = gs.players['self'].units_on_board()[0]
        result = plan['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('卡池里没有', result['reason'])
        self.assertEqual((unit.attack_delta, unit.defense_delta), (0, 0))
        self.assertEqual(actions.mutations, [])

    def test_excluding_faction_skips_that_country(self):
        gs, actions = self._actions({'self': {'cp': 20, 'support': ['109th_combat_engineers', '102nd_rifles']},
                                     'opp': {'cp': 20}})
        plan = self._compiled('the_alliance')
        by_faction = {}
        for inst in gs.players['self'].units_on_board():
            by_faction.setdefault(self.facts.get(inst.card_id)['faction'], []).append(inst)
        if 'USA' not in by_faction or len(by_faction) < 2:
            self.skipTest('需要一美一非美的友方单位')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['excluded_faction'], 'USA')
        for inst in by_faction['USA']:
            self.assertEqual((inst.attack_delta, inst.defense_delta), (0, 0))
        others = [inst for fac, units in by_faction.items() if fac != 'USA' for inst in units]
        for inst in others:
            self.assertEqual((inst.attack_delta, inst.defense_delta), (2, 2))

    def test_lane_peers_counts_only_other_units_in_same_lane(self):
        gs, actions = self._actions({'self': {'cp': 20, 'support': ['102nd_rifles', '16th_rifles'],
                                              'frontline': ['18_infantry_regiment']},
                                     'opp': {'cp': 20}})
        plan = self._compiled('ancestral_call')
        before = {inst.inst: inst.attack_delta for inst in gs.players['self'].units_on_board()}
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        grants = {row['unit']: row['attack'] for row in result['grants']}
        # 显式盘面：支援阵线 2 个单位（互为"同阵线其他单位" ⇒ 各 +1）、前线 1 个单位（⇒ +0）
        by_card = {inst.card_id: inst for inst in gs.players['self'].units_on_board()}
        self.assertEqual(grants[by_card['102nd_rifles'].inst], 1)
        self.assertEqual(grants[by_card['16th_rifles'].inst], 1)
        self.assertEqual(grants[by_card['18_infantry_regiment'].inst], 0)
        for inst in gs.players['self'].units_on_board():
            self.assertEqual(inst.attack_delta - before[inst.inst], grants[inst.inst])
        self.assertEqual(len(result['hits']), 3)

    def test_distinct_factions_multiplies_the_grant(self):
        gs, actions = self._actions({'self': {'cp': 20, 'support': ['102nd_rifles', '109th_combat_engineers',
                                                                   '18_infantry_regiment']},
                                     'opp': {'cp': 20}})
        plan = self._compiled('the_big_three')
        units = gs.players['self'].units_on_board()
        distinct = len({self.facts.get(inst.card_id)['faction'] for inst in units})
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['distinct_factions'], distinct)
        for inst in units:
            self.assertEqual((inst.attack_delta, inst.defense_delta), (distinct, distinct))


if __name__ == '__main__':
    unittest.main(verbosity=2)
