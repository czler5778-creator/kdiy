"""`effects_copy` 的正反用例（ITEM-0091，goal 第 3 批）。

证明：①三张真实牌编译到本层三个模板；②整句锚定（随机／未登记阵营／缺主体一律不命中）；
③`47th_infantry_regiment_vet` 在**真实移动路径**上把复制放到相邻空格；
④`mother_russia` 只复制"本回合被消灭的友方苏联单位"，跨回合/他方/他阵营不复制；
⑤手牌上限满时如实报 shortfall（不静默丢弃）；⑥相邻无空格时拒绝且零改动。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from effect_lang import compile_all, compile_effect
from facts import CardFacts, HAND, SUPPORT
from scenario import build_state
import copy_ops

CARDS = {'47th_infantry_regiment_vet': 'copy_self_to_adjacent',
         'm24_chaffee': 'copy_self_to_adjacent',
         'sb2c_helldiver': 'copy_self_to_hand',
         'mother_russia': 'copy_dead_this_turn_to_hand'}
REFUSED_TEXTS = (
    '随机将 1 个本单位的复制加入手牌。',
    '将每张本回合被消灭的友方火星单位的复制加入手牌。',
    '将每张本回合被消灭的苏联单位的复制加入手牌。',      # 缺"友方/敌方"
    '将被消灭单位的复制加入手牌。',                    # 主体说不清（ju_88_g6 那条留给观察者批）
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

    def test_modeled_turn_condition_is_accepted_with_metadata(self):
        """goal 第 5 批：**已建模**的回合归属条件被接受，并把条件写进计划（运行期求值）。

        `442nd_infantry_regiment`「亡计：若是敌方回合，将 1 张本单位的复制加入手牌。」
        """
        entry = self.facts.get('442nd_infantry_regiment')
        compiled = compile_effect(entry['effect'].strip(), entry['type'])
        self.assertIsNotNone(compiled, entry['effect'])
        self.assertEqual(compiled['name'], 'copy_self_to_hand')
        self.assertEqual(compiled['condition'], '若是敌方回合')

    def test_unmodeled_conditions_are_still_refused(self):
        for text in ('亡计：若本回合部署过单位，将 1 张本单位的复制加入手牌。',
                     '亡计：如果敌方回合，将 1 张本单位的复制加入手牌。',
                     '亡计：否则，将 1 张本单位的复制加入手牌。'):
            with self.subTest(text=text):
                self.assertIsNone(compile_effect(text), text)


    def test_anchor_refuses_other_wording(self):
        for text in REFUSED_TEXTS:
            with self.subTest(text=text):
                names = [item['name'] for item in compile_all(text)]
                for template in CARDS.values():
                    self.assertNotIn(template, names, text)


class RunTests(unittest.TestCase):
    def test_turn_condition_is_evaluated_at_runtime(self):
        gs, actions, _ = self._actions({'self': {'cp': 20, 'support': ['102nd_rifles']},
                                        'opp': {'cp': 20}})
        plan = compile_effect(self.facts.get('442nd_infantry_regiment')['effect'].strip(), 'infantry')
        unit = gs.players['self'].units_on_board()[0]
        hand_before = len(gs.players['self'].hand)
        # 假：本方回合 ⇒ 零改动
        gs.active = 'self'
        result = plan['run'](actions, 'self', target=unit)
        self.assertTrue(result['ok'])
        self.assertEqual(result.get('skipped'), 'condition_false')
        self.assertEqual(len(gs.players['self'].hand), hand_before)
        # 真：敌方回合 ⇒ 复制入手
        gs.active = 'opp'
        result = plan['run'](actions, 'self', target=unit)
        self.assertTrue(result['ok'])
        self.assertNotEqual(result.get('skipped'), 'condition_false')
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1)

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _actions(self, spec):
        from movement import Movement
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules()), Movement

    def test_move_to_frontline_copies_into_adjacent_cell(self):
        gs, actions, Movement = self._actions(
            {'self': {'cp': 20, 'frontline': ['102nd_rifles', None, '47th_infantry_regiment_vet']},
             'opp': {'cp': 20}})
        source = next(inst for inst in gs.players['self'].units_on_board()
                      if inst.card_id == '47th_infantry_regiment_vet')
        # 先把来源放进支援阵线，再移动到前线 ⇒ 落点确定后，相邻空格应出现复制
        gs.players['self'].remove_from_board(source)
        gs.players['self'].place(source, SUPPORT, 1)
        moves = Movement(actions)
        result = moves.move('self', source, 'frontline', index=2, as_action=False)
        self.assertTrue(result.get('ok'), result)
        copies = [inst for inst in gs.players['self'].units_on_board()
                  if inst.card_id == '47th_infantry_regiment_vet' and inst.inst != source.inst]
        self.assertTrue(copies, '移至前线时必须产生一个复制（相邻处）')
        lane = gs.players['self'].lane('frontline')
        self.assertEqual(copies[0].zone, 'frontline', '复制落在被移动单位的相邻格（同一阵线）')
        copy_index = lane.index(copies[0])
        self.assertEqual(abs(copy_index - lane.index(source)), 1, '必须紧邻（不跨空位）')
        self.assertTrue(any(row[0] == 'copy_to_adjacent' for row in gs.log))

    def test_dead_this_turn_copies_only_matching_cards(self):
        gs, actions, _ = self._actions(
            {'self': {'cp': 20, 'deck': [], 'support': ['102nd_rifles',
                                                        '109th_combat_engineers']},
             'opp': {'cp': 20}})
        from damage import destroy_unit
        soviets = [inst for inst in gs.players['self'].units_on_board()
                   if self.facts.get(inst.card_id)['faction'] == 'Soviet']
        others = [inst for inst in gs.players['self'].units_on_board()
                  if self.facts.get(inst.card_id)['faction'] != 'Soviet']
        self.assertTrue(soviets and others, '需要一个苏联单位与一个非苏联单位')
        for inst in soviets + others:
            destroy_unit(actions, inst, reason='test')
        plan = compile_effect(self.facts.get('mother_russia')['effect'].strip(), 'order')
        hand_before = len(gs.players['self'].hand)
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 1, '只有"本回合被消灭的友方苏联单位"被复制')
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1)
        self.assertEqual(gs.players['self'].hand[-1].card_id, soviets[0].card_id)

    def test_dead_ledger_is_per_turn(self):
        gs, actions, _ = self._actions({'self': {'cp': 20}, 'opp': {'cp': 20, 'support': ['102nd_rifles']}})
        from damage import destroy_unit
        victim = gs.players['opp'].units_on_board()[0]
        destroy_unit(actions, victim, reason='test')
        self.assertEqual(len(copy_ops.dead_this_turn(gs, side='opp')), 1)
        self.assertEqual(len(copy_ops.dead_this_turn(gs, side='opp', turn=gs.turn + 1)), 0,
                         '账本按回合号自键：下一回合读不到本回合的死亡')

    def test_hand_limit_reports_shortfall(self):
        gs, actions, _ = self._actions({'self': {'cp': 20, 'hand': ['102nd_rifles'] * 9,
                                                 'support': ['102nd_rifles']},
                                        'opp': {'cp': 20}})
        from damage import destroy_unit
        victim = gs.players['self'].units_on_board()[0]
        destroy_unit(actions, victim, reason='test')
        plan = compile_effect(self.facts.get('mother_russia')['effect'].strip(), 'order')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 0)
        self.assertEqual(result['shortfall'], 1, '手牌满时必须如实报 shortfall')
        self.assertEqual(len(gs.players['self'].hand), 9)

    def test_adjacent_copy_refuses_when_no_free_cell(self):
        gs, actions, _ = self._actions({'self': {'cp': 20, 'support': ['47th_infantry_regiment_vet',
                                                                      '102nd_rifles', '16th_rifles',
                                                                      '17th_rifle_regiment']},
                                        'opp': {'cp': 20}})
        source = next(inst for inst in gs.players['self'].units_on_board()
                      if inst.card_id == '47th_infantry_regiment_vet')
        result = copy_ops.copy_to_adjacent(gs, source)
        self.assertFalse(result['ok'])
        self.assertIn('空格', result['reason'])
        self.assertEqual(actions.mutations, [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
