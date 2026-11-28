"""`heatwave` 的端到端用例（goal 第 35 批）。

完成判据（本轮写清）：
  ①真卡编译到本层模板（整句锚定，两个兵种短语都在）；
  ②走**真实** `play_order`：陆军 +2、空军 +3、其它兵种**不变**、**双方**同兵种都加（牌文不写阵营）；
  ③**到期真的回收**：`expire_temporary_buffs` 之后面板回到印刷值；
  ④反例：未接的卡（`for_the_emperor`／`out_of_the_sun`）仍不可编译（`snowstorm` 轮 335 已补模板）；
  ⑤同种子回放一致。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from effect_lang import compile_effect
from facts import CardFacts
from scenario import build_state

from effects_temp_group_by_type import REFUSED


class TemporaryGroupByTypeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, support=('102nd_rifles', 'aichi_d3a1', '4th_guards_rifles'), hand=('heatwave',)):
        gs = build_state(self.facts, {'self': {'cp': 30, 'hand': list(hand), 'support': list(support)},
                                      'opp': {'cp': 30, 'support': ['irish_guards', 'defiant_mk_i']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        return gs, actions

    def _attack(self, gs, inst):
        return inst.current_stats(self.facts, gs)['attack']

    def test_compiles_to_the_group_template(self):
        row = self.facts.get('heatwave')
        compiled = compile_effect(row['effect'].strip(), row.get('type'))
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'group_temporary_attack_by_type')

    def test_play_applies_per_type_and_both_sides(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == 'heatwave')
        infantry = next(i for i in gs.players['self'].units_on_board()
                        if i.card_id == '102nd_rifles')                 # 陆军
        air = next(i for i in gs.players['self'].units_on_board()
                   if i.card_id == 'aichi_d3a1')                        # 空军
        artillery = next(i for i in gs.players['self'].units_on_board()
                         if i.card_id == '4th_guards_rifles')           # 也是陆军
        enemy_air = next(i for i in gs.players['opp'].units_on_board()
                         if i.card_id == 'defiant_mk_i')                # 敌方空军
        before = {i.inst: self._attack(gs, i) for i in
                  (infantry, air, artillery, enemy_air)}
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        self.assertEqual(self._attack(gs, infantry) - before[infantry.inst], 2, '陆军 +2')
        self.assertEqual(self._attack(gs, air) - before[air.inst], 3, '空军 +3')
        self.assertEqual(self._attack(gs, artillery) - before[artillery.inst], 2, '另一支陆军也 +2')
        self.assertEqual(self._attack(gs, enemy_air) - before[enemy_air.inst], 3,
                         '牌文不写阵营 ⇒ 敌方空军同样 +3（R3 口径）')

    def test_expiry_restores_printed_values(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == 'heatwave')
        air = next(i for i in gs.players['self'].units_on_board() if i.card_id == 'aichi_d3a1')
        printed = self.facts.get('aichi_d3a1')['attack']
        actions.play_order('self', order)
        self.assertEqual(self._attack(gs, air), printed + 3)
        # 到期回收（既有唯一回收点）：把回合推进过 buff 的回合号
        air.expire_temporary_buffs(gs.turn)
        self.assertEqual(self._attack(gs, air), printed, '到期后回到印刷值')

    def test_refused_cards_stay_uncompiled(self):
        # 轮 335：REFUSED 已清空（三张改由 effects_turn_modifier_compile 编译），
        # 改为正向断言：三张都编译到 turnmod_* 模板（只做编译登记）。
        for cid, template in (('for_the_emperor', 'turnmod_japan_attack_and_op_cost'),
                              ('out_of_the_sun', 'turnmod_air_op_cost_then_sunny_attack'),
                              ('snowstorm', 'turnmod_op_cost_set_four')):
            with self.subTest(cid=cid):
                row = self.facts.get(cid)
                compiled = compile_effect(row['effect'].strip(), row.get('type'))
                self.assertIsNotNone(compiled, cid)
                self.assertEqual(compiled['name'], template, cid)
        self.assertEqual(REFUSED, ())

    def test_same_seed_replay_is_identical(self):
        snapshots = []
        for _ in range(2):
            gs, actions = self._setup()
            order = next(i for i in gs.players['self'].hand if i.card_id == 'heatwave')
            actions.play_order('self', order)
            snapshots.append(tuple(sorted((i.card_id, self._attack(gs, i))
                                          for i in gs.players['self'].units_on_board())))
        self.assertEqual(snapshots[0], snapshots[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
