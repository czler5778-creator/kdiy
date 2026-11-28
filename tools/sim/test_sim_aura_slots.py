"""`auras` 三个新槽（`name_prefix`／`attribute`／`keywords`）的端到端用例（goal 第 40 批）。

解封的牌（由族批 `pending_aura` 转入生效）：
  · `type_4_chito`「友方**冲击**单位具有 +2 攻击力。」 → `attribute` 筛选；
  · `royal_west_kents`「其他友方**守护**单位具有 +2 攻击力和闪击。」 → `attribute` ＋ **存在性** `keywords`
    （「其他」＝排除来源）；
  · `909th_roslavl`「友方**步兵**具有闪击。」 → 类型筛选 ＋ 存在性 `keywords`；
  · `2e_rmt`（既有）；
  · `214th_amur`「使所有友方 T-34 具有 **+1 重甲**和 -1 行动花费。」 → **仍未生效**（数值型词条无通道＋
    行动费槽未实现）⇒ 继续留 `pending_aura`，本条测试断言它**不**被半应用。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from combat import Combat
from effect_lang import compile_effect
from facts import CardFacts
from scenario import build_state
import auras


class AuraSlotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, source, extra_self=(), extra_opp=()):
        gs = build_state(self.facts, {'self': {'cp': 30, 'support': [source] + list(extra_self)},
                                      'opp': {'cp': 30, 'support': list(extra_opp)}})
        return gs

    def test_three_new_slots_are_declared(self):
        for slot in ('name_prefix', 'attribute', 'keywords'):
            self.assertIn(slot, auras.PROVIDED_SPEC_SLOTS)

    def test_type_4_chito_buffs_only_shock_units(self):
        gs = self._setup('type_4_chito', extra_self=('102_grenadier', 'bt7'))
        shock = next(i for i in gs.players['self'].units_on_board()
                     if 'shock' in (self.facts.effective_attributes(i) or ()))
        plain = next(i for i in gs.players['self'].units_on_board()
                     if 'shock' not in (self.facts.effective_attributes(i) or ()))
        self.assertGreater(auras.attack_delta(gs, shock), 0,
                           '冲击单位应吃到 +2 攻击力')
        self.assertEqual(auras.attack_delta(gs, plain), 0,
                         '非冲击单位不得被加成（`attribute` 筛选必须生效）')

    def test_roslavl_grants_blitz_to_infantry_only(self):
        gs = self._setup('909th_roslavl', extra_self=('102nd_rifles', 'bt7'))
        combat = Combat(gs=None, actions=None) if False else None      # 仅占位，实际用下方判定
        infantry = next(i for i in gs.players['self'].units_on_board()
                        if self.facts.get(i.card_id)['type'] == 'infantry')
        tank = next(i for i in gs.players['self'].units_on_board()
                    if self.facts.get(i.card_id)['type'] == 'tank')
        from triggers import RuleRegistry
        from actions import Actions
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        keywords = Combat(actions).keywords
        self.assertIn('blitz', keywords(infantry), '步兵应由光环获得闪击')
        self.assertNotIn('blitz', keywords(tank), '坦克不得获得（类型筛选）')

    def test_west_kents_excludes_itself_and_needs_guard(self):
        gs = self._setup('royal_west_kents', extra_self=('102nd_rifles',))
        source = next(i for i in gs.players['self'].units_on_board()
                      if i.card_id == 'royal_west_kents')
        self.assertEqual(auras.attack_delta(gs, source), 0, '「其他」⇒ 排除来源自身')

    def test_amur_is_now_wired_by_both_value_channels(self):
        """**goal 第 41 批（最终轮）**：`214th_amur` 的两条通道落地后**已生效**——
        数值型重甲（`heavyArmorN`，`Combat.heavy_armor` 既有编码）＋行动费（`auras.op_cost_delta`
        接入 `Actions.act` 同一处相加、同一处下限 0），筛选为**卡名前缀**「T-34」。
        """
        import effects_group_modifier_batch as layer
        row = self.facts.get('214th_amur')
        compiled = layer._group_aura_modifier(None, None, row['effect'].strip(), '214th_amur')
        self.assertEqual(compiled['needs_slots'], [], '两条通道都已实现 ⇒ 不应再算缺槽')
        self.assertFalse(compiled['not_wired'], '`214th_amur` 已生效')
        self.assertTrue(compiled.get('aura'), '规格应真的进 `aura`')
        gs = self._setup('214th_amur', extra_self=('t34_1942', 'bt7'))
        t34 = next(i for i in gs.players['self'].units_on_board() if i.card_id == 't34_1942')
        other = next(i for i in gs.players['self'].units_on_board() if i.card_id == 'bt7')
        from combat import Combat
        from triggers import RuleRegistry
        from actions import Actions
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        self.assertEqual(Combat(actions).heavy_armor(t34), 1, 'T-34（原生无重甲）应获得 +1 重甲')
        self.assertEqual(auras.op_cost_delta(gs, t34)[0], -1, 'T-34 行动费应 −1')
        self.assertEqual(auras.op_cost_delta(gs, other)[0], 0, '非 T-34 不得减费（卡名前缀筛选）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
