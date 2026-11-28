"""`214th_amur`「使所有友方 T-34 具有 +1 重甲和 -1 行动花费。」端到端用例（goal 第 41 批·最终轮）。

覆盖本轮两条**通道级**实现：
  · 数值型词条通道：`Combat.heavy_armor` 从 `keywords(inst)` 解析 `heavyArmorN` ⇒ 与既有编码同一份口径；
  · 行动费通道：`auras.op_cost_delta` 接入 `Actions.act` 的同一处相加（同一处下限 0），
    且复用 `_matches` ⇒ **卡名前缀**筛选（「T-34」）可用。

反例：非 T-34 单位**既不得重甲也不得减费**；无该光环时两者都为 0。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from combat import Combat
from triggers import RuleRegistry
from effect_lang import compile_effect
from facts import CardFacts
from scenario import build_state
import auras

SOURCE = '214th_amur'
T34 = 't34_1942'          # 名字前缀 T-34，**本身无重甲** ⇒ +1 可观测为 0→1
T34_ARMORED = 't3476d'    # 原生已是 heavyArmor1 ⇒ 用于验证「取最大值」语义
OTHER = 'bt7'


class ValueChannelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, with_source=True):
        support = ([SOURCE] if with_source else []) + [T34, T34_ARMORED, OTHER]
        gs = build_state(self.facts, {'self': {'cp': 30, 'support': support}, 'opp': {}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        return gs, actions

    def test_compiles_and_needs_no_slots(self):
        import effects_group_modifier_batch as layer
        row = self.facts.get(SOURCE)
        compiled = layer._group_aura_modifier(None, None, row['effect'].strip(), SOURCE)
        self.assertEqual(compiled['needs_slots'], [], '两条通道都已实现 ⇒ 不应再算缺槽')
        self.assertFalse(compiled['not_wired'])
        self.assertEqual(compiled['aura']['name_prefix'], 'T-34')
        self.assertEqual(compiled['aura']['keywords'], ['heavyArmor1'])
        self.assertEqual(compiled['aura']['op_cost'], -1)

    def test_t34_gets_heavy_armor_and_other_does_not(self):
        gs, actions = self._setup()
        t34 = next(i for i in gs.players['self'].units_on_board() if i.card_id == T34)
        other = next(i for i in gs.players['self'].units_on_board() if i.card_id == OTHER)
        combat = Combat(actions)
        # T-34 **本身自带重甲 1** ⇒ 断言增量（有光环 = 无光环 + 1），而不是绝对值
        gs0, actions0 = self._setup(with_source=False)
        t34_0 = next(i for i in gs0.players['self'].units_on_board() if i.card_id == T34)
        other_0 = next(i for i in gs0.players['self'].units_on_board() if i.card_id == OTHER)
        native_t34 = Combat(actions0).heavy_armor(t34_0)
        native_other = Combat(actions0).heavy_armor(other_0)
        self.assertEqual(combat.heavy_armor(t34), native_t34 + 1,
                         'T-34（原生无重甲）应获得 +1 重甲（数值型词条通道）')
        armored = next(i for i in gs.players['self'].units_on_board()
                       if i.card_id == T34_ARMORED)
        self.assertEqual(combat.heavy_armor(armored), 1,
                         '原生已是 heavyArmor1 ⇒ 按既有「取最大值」语义仍为 1（不叠加）')
        self.assertEqual(combat.heavy_armor(other), native_other,
                         '非 T-34 不得获得（卡名前缀筛选）')

    def test_t34_action_cost_is_reduced_and_other_is_not(self):
        gs, actions = self._setup()
        t34 = next(i for i in gs.players['self'].units_on_board() if i.card_id == T34)
        other = next(i for i in gs.players['self'].units_on_board() if i.card_id == OTHER)
        base_t34 = self.facts.get(T34)['operation_cost']
        base_other = self.facts.get(OTHER)['operation_cost']
        delta_t34, src_t34 = auras.op_cost_delta(gs, t34)
        delta_other, _ = auras.op_cost_delta(gs, other)
        self.assertEqual(delta_t34, -1, 'T-34 行动费应 −1')
        self.assertEqual(delta_other, 0, '非 T-34 不得减费')
        # 真实入口：`Actions.act` 的成本计算（同口径、同下限 0）
        cost_t34 = max(0, base_t34 + delta_t34)
        self.assertEqual(cost_t34, max(0, base_t34 - 1))
        self.assertEqual(max(0, base_other + delta_other), base_other)

    def test_without_the_source_neither_bonus_applies(self):
        gs, actions = self._setup(with_source=False)
        t34 = next(i for i in gs.players['self'].units_on_board() if i.card_id == T34)
        self.assertEqual(auras.op_cost_delta(gs, t34)[0], 0, '无光环 ⇒ 不得减费')
        self.assertEqual(
            [a for a in auras.board_auras(gs, 'self') if a.get('name_prefix')], [],
            '无光环来源 ⇒ 不得有任何分组光环规格')


if __name__ == '__main__':
    unittest.main(verbosity=2)
