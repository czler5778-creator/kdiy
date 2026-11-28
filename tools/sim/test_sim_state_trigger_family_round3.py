"""`state_trigger_family_round3` 的正反用例（task-16：受伤/状态触发第三批）。

覆盖 4 张卡（`676th_regiment`／`58th_infantry_regiment`／`91st_astrakhan`／`buffs`）：
  · 每卡 **1 个正例**（状态真的变：攻击/防御增量、冲击授予、日志恰好一行、mutation 记录）；
  · 每卡 **1 个反例**（非本体／非法 mode／非法伤害量 ⇒ None 且**零改动**）；
  · **≥2 条「未命中零改动」**（快照对比：面板增量＋授予关键词＋gs.log 长度＋mutations 长度全不变）；
  · `shock_attack_bonus` 覆盖：有 shock（2）／无 shock（0，含 `removed_keywords` 与 `shock_spent`
    两种「冲击失效」路径）／非该卡（0）／不在场（0），并断言它是**纯函数**（不写状态）。

测试按 Lead 指定：`scenario.build_state` ＋ `Actions(gs, RuleRegistry().as_actions_rules())`，
**直接调函数**（不经过编译/派发，验证的是消费端契约）。
"""
import pathlib
import sys
import unittest

_HERE = pathlib.Path(__file__).resolve().parent
if (_HERE / 'effect_lang.py').exists():
    _TOOLS_SIM = _HERE
else:
    _TOOLS_SIM = _HERE.parent / 'tools' / 'sim'
sys.path.insert(0, str(_TOOLS_SIM))

import pincer_rules                                   # noqa: E402
import state_trigger_family_round3 as m               # noqa: E402
from actions import Actions                           # noqa: E402
from facts import CardFacts                           # noqa: E402
from scenario import build_state                      # noqa: E402
from triggers import RuleRegistry                     # noqa: E402

FACTS = CardFacts()

CARDS_676 = '676th_regiment'
CARDS_58 = '58th_infantry_regiment'
CARDS_91 = '91st_astrakhan'
CARDS_BUFFS = 'buffs'
PLAIN = '102nd_rifles'                                 # 无状态的普通单位（反例靶子）
PINCER_PARTNER = '101_infantry_regiment'               # 带「钳击：」文本的真实卡
GRANTED_PINCER_TEXT = '钳击：获得 +1+1。'                # 授予给 91st 的钳击文本（正例②用）


class _Base(unittest.TestCase):
    def setUp(self):
        # 每个用例独立局面，避免幂等标记/日志串场
        self.gs = None
        self.actions = None

    def arena(self, spec):
        gs = build_state(FACTS, spec)
        self.gs = gs
        self.actions = Actions(gs, RuleRegistry().as_actions_rules())
        return gs, self.actions

    def unit(self, gs, card_id, side='self'):
        for inst in gs.players[side].units_on_board():
            if inst.card_id == card_id:
                return inst
        raise AssertionError('场上没有 %s' % card_id)

    def state(self, gs, inst):
        """零改动判据用的完整快照（面板＋授予词条＋日志＋mutation 数）。"""
        return {
            'attack_delta': inst.attack_delta,
            'defense_delta': inst.defense_delta,
            'granted': sorted(getattr(inst, 'granted_keywords', ()) or ()),
            'removed': sorted(getattr(inst, 'removed_keywords', ()) or ()),
            'log_len': len(gs.log),
            'mutations': len(self.actions.mutations) if self.actions is not None else -1,
        }

    def assert_zero_change(self, gs, inst, call, *args, **kwargs):
        """调用前/后完整快照不变，且返回 None。"""
        before = self.state(gs, inst)
        out = call(*args, **kwargs)
        self.assertIsNone(out, '未命中必须返回 None：%r' % (out,))
        self.assertEqual(self.state(gs, inst), before, '未命中必须零改动')
        return out


class ModuleContractTests(_Base):
    def test_required_functions_are_exposed(self):
        for name in ('on_unit_damaged', 'shock_attack_bonus', 'on_pincer_gained', 'on_targeted'):
            self.assertTrue(callable(getattr(m, name, None)), name)

    def test_card_texts_come_from_facts_and_shapes_match(self):
        """形状常量与真实牌文一致（防止抄错字）。"""
        self.assertEqual(m.SHAPE_DAMAGED, FACTS.get(CARDS_676)['effect'])
        self.assertEqual(m.SHAPE_SHOCK_ATTACK, FACTS.get(CARDS_58)['effect'])
        self.assertEqual(m.SHAPE_PINCER_GAIN, FACTS.get(CARDS_91)['effect'])
        self.assertEqual(m.SHAPE_TARGETED, FACTS.get(CARDS_BUFFS)['effect'])
        self.assertEqual(m.MODES, ('order', 'deploy'))

    def test_assumptions_are_documented(self):
        self.assertTrue(m.ASSUMPTIONS)
        self.assertTrue(any('钳击' in row for row in m.ASSUMPTIONS))


class DamagedGainTests(_Base):
    """`676th_regiment`「受到伤害时，获得 +2 攻击力和冲击。」"""

    def test_676_damaged_gains_attack_and_shock(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [CARDS_676]}, 'opp': {'cp': 20}})
        unit = self.unit(gs, CARDS_676)
        self.assertNotIn('shock', FACTS.effective_attributes(unit), '夹具前提：初始没有冲击')
        out = m.on_unit_damaged(actions, unit, 3)
        self.assertIsInstance(out, dict)
        self.assertTrue(out['ok'], out)
        self.assertEqual(unit.attack_delta, 2)
        self.assertIn('shock', FACTS.effective_attributes(unit), '必须真的获得冲击')
        log_rows = [row for row in gs.log if row[0] == m.LOG_KIND]
        self.assertEqual(len(log_rows), 1, '命中只写一行日志')
        self.assertEqual(log_rows[0][1], 'damaged_gain')
        self.assertEqual(len(actions.mutations), 2, '面板 + 授予各一条 mutation')

    def test_676_each_damage_event_stacks(self):
        """「受到伤害时」是每次受伤触发 ⇒ 第二次再 +2（不是一次性）。"""
        gs, actions = self.arena({'self': {'cp': 20, 'support': [CARDS_676]}, 'opp': {'cp': 20}})
        unit = self.unit(gs, CARDS_676)
        m.on_unit_damaged(actions, unit, 2)
        out = m.on_unit_damaged(actions, unit, 2)
        self.assertTrue(out['ok'], out)
        self.assertEqual(unit.attack_delta, 4)
        self.assertTrue(out['already_had_shock'], '第二次冲击已在身上')
        self.assertEqual(len([r for r in gs.log if r[0] == m.LOG_KIND]), 2)

    def test_676_ignores_other_units(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [CARDS_676, PLAIN]},
                                  'opp': {'cp': 20}})
        other = self.unit(gs, PLAIN)
        self.assert_zero_change(gs, other, m.on_unit_damaged, actions, other, 3)

    def test_676_refuses_invalid_amount(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [CARDS_676]}, 'opp': {'cp': 20}})
        unit = self.unit(gs, CARDS_676)
        for bad in (0, -3, True, '3', 1.5, None):
            with self.subTest(amount=bad):
                self.assert_zero_change(gs, unit, m.on_unit_damaged, actions, unit, bad)

    def test_676_off_board_is_zero_change(self):
        gs, actions = self.arena({'self': {'cp': 20, 'hand': [CARDS_676]}, 'opp': {'cp': 20}})
        card = gs.players['self'].hand[0]
        before = (len(gs.log), len(actions.mutations))
        self.assertIsNone(m.on_unit_damaged(actions, card, 2))
        self.assertEqual((len(gs.log), len(actions.mutations)), before)
        self.assertEqual(card.attack_delta, 0)


class ShockAttackBonusTests(_Base):
    """`58th_infantry_regiment`「具有冲击时，具有 +2 攻击力。」（纯函数）"""

    def test_shock_bonus_is_two_with_shock(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [CARDS_58]}, 'opp': {'cp': 20}})
        unit = self.unit(gs, CARDS_58)
        self.assertIn('shock', FACTS.effective_attributes(unit), '夹具前提：本身带冲击')
        before = self.state(gs, unit)
        self.assertEqual(m.shock_attack_bonus(gs, unit), 2)
        self.assertEqual(self.state(gs, unit), before, '纯函数：不得写状态/日志/mutation')

    def test_shock_bonus_is_zero_without_shock(self):
        """两条「冲击失效」路径：removed_keywords 抹掉 / shock_spent 用掉。"""
        gs, actions = self.arena({'self': {'cp': 20, 'support': [CARDS_58]}, 'opp': {'cp': 20}})
        unit = self.unit(gs, CARDS_58)
        unit.removed_keywords.add('shock')
        self.assertEqual(m.shock_attack_bonus(gs, unit), 0)
        unit.removed_keywords.discard('shock')
        unit.shock_spent = True
        self.assertEqual(m.shock_attack_bonus(gs, unit), 0)
        self.assertNotIn('shock', FACTS.effective_attributes(unit))

    def test_shock_bonus_is_zero_for_other_cards_and_off_board(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [CARDS_676, PLAIN],
                                           'hand': [CARDS_58]}, 'opp': {'cp': 20}})
        self.assertEqual(m.shock_attack_bonus(gs, self.unit(gs, CARDS_676)), 0, '非该卡')
        self.assertEqual(m.shock_attack_bonus(gs, self.unit(gs, PLAIN)), 0, '普通单位')
        self.assertEqual(m.shock_attack_bonus(gs, gs.players['self'].hand[0]), 0, '不在场')
        self.assertEqual(m.shock_attack_bonus(gs, None), 0)
        self.assertEqual(m.shock_attack_bonus(None, self.unit(gs, CARDS_676)), 0)

    def test_shock_bonus_ignores_inhibited(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [CARDS_58]}, 'opp': {'cp': 20}})
        unit = self.unit(gs, CARDS_58)
        unit.inhibit()
        self.assertEqual(m.shock_attack_bonus(gs, unit), 0, '被抑制 ⇒ 能力被抹掉')


class PincerGainTests(_Base):
    """`91st_astrakhan`「本单位获得钳击加成时，获得 +1+2。」"""

    def test_91st_applies_plus_one_plus_two(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [CARDS_91, PINCER_PARTNER]},
                                  'opp': {'cp': 20}})
        unit = self.unit(gs, CARDS_91)
        out = m.on_pincer_gained(actions, 'self', unit)
        self.assertIsInstance(out, dict)
        self.assertTrue(out['ok'], out)
        self.assertEqual((unit.attack_delta, unit.defense_delta), (1, 2))
        log_rows = [row for row in gs.log if row[0] == m.LOG_KIND]
        self.assertEqual(len(log_rows), 1)
        self.assertEqual(log_rows[0][1], 'pincer_gain')

    def test_91st_is_once_per_pairing_and_turn(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [CARDS_91, PINCER_PARTNER]},
                                  'opp': {'cp': 20}})
        unit = self.unit(gs, CARDS_91)
        self.assertTrue(m.on_pincer_gained(actions, 'self', unit)['ok'])
        # 同回合重复调用（同一配对）⇒ 未命中、零改动
        self.assert_zero_change(gs, unit, m.on_pincer_gained, actions, 'self', unit)
        # 换回合 ⇒ 可再次获得
        gs.turn += 1
        out = m.on_pincer_gained(actions, 'self', unit)
        self.assertTrue(out['ok'], out)
        self.assertEqual((unit.attack_delta, unit.defense_delta), (2, 4))

    def test_91st_refuses_non_observer_side(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [CARDS_91, PINCER_PARTNER]},
                                  'opp': {'cp': 20, 'support': [PLAIN]}})
        other = gs.players['opp'].lane('support')[0]
        self.assert_zero_change(gs, other, m.on_pincer_gained, actions, 'opp', other)

    def test_91st_pincer_text_requires_active_pairing(self):
        """防御分支：若该实例**确实带钳击文本**（引擎能判定配对），未生效的 pairing ⇒ 未命中。

        本卡自身没有「钳击：」文本（`pincer_rules.has_pincer` 对它恒 False，见模块 assumption），
        因此这条分支只能**在测试里用 mock 构造**（不改共享文件）：has_pincer=True ＋ active=False
        ⇒ 未命中零改动；active=True ⇒ 命中 +1+2。
        """
        from unittest import mock
        gs, actions = self.arena({'self': {'cp': 20, 'support': [CARDS_91, PINCER_PARTNER]},
                                  'opp': {'cp': 20}})
        unit = self.unit(gs, CARDS_91)
        with mock.patch.object(pincer_rules, 'has_pincer', return_value=True), \
                mock.patch.object(pincer_rules, 'active', return_value=False):
            self.assert_zero_change(gs, unit, m.on_pincer_gained, actions, 'self', unit)
        with mock.patch.object(pincer_rules, 'has_pincer', return_value=True), \
                mock.patch.object(pincer_rules, 'active', return_value=True):
            out = m.on_pincer_gained(actions, 'self', unit)
        self.assertTrue(out['ok'], out)
        self.assertEqual((unit.attack_delta, unit.defense_delta), (1, 2))


class TargetedGainTests(_Base):
    """`buffs`「被指令或部署指向时，获得 +1+1。」"""

    def test_buffs_gains_on_order_and_deploy(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [CARDS_BUFFS]}, 'opp': {'cp': 20}})
        unit = self.unit(gs, CARDS_BUFFS)
        out = m.on_targeted(actions, unit, 'order')
        self.assertTrue(out['ok'], out)
        self.assertEqual((unit.attack_delta, unit.defense_delta), (1, 1))
        out = m.on_targeted(actions, unit, 'deploy')
        self.assertTrue(out['ok'], out)
        self.assertEqual((unit.attack_delta, unit.defense_delta), (2, 2))
        modes = [row[3].get('mode') for row in gs.log if row[0] == m.LOG_KIND]
        self.assertEqual(modes, ['order', 'deploy'])

    def test_buffs_refuses_unknown_mode_or_other_target(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [CARDS_BUFFS, PLAIN]},
                                  'opp': {'cp': 20}})
        unit = self.unit(gs, CARDS_BUFFS)
        other = self.unit(gs, PLAIN)
        for mode in ('attack', 'move', '', None):
            with self.subTest(mode=mode):
                self.assert_zero_change(gs, unit, m.on_targeted, actions, unit, mode)
        self.assert_zero_change(gs, other, m.on_targeted, actions, other, 'order')

    def test_buffs_off_board_is_zero_change(self):
        gs, actions = self.arena({'self': {'cp': 20, 'hand': [CARDS_BUFFS]}, 'opp': {'cp': 20}})
        card = gs.players['self'].hand[0]
        before = (len(gs.log), len(actions.mutations))
        self.assertIsNone(m.on_targeted(actions, card, 'order'))
        self.assertEqual((len(gs.log), len(actions.mutations)), before)
        self.assertEqual((card.attack_delta, card.defense_delta), (0, 0))


class CrossCardIsolationTests(_Base):
    """四张卡的观察者互不相认（核心回归点：不得靠调用方门控）。"""

    def test_each_function_ignores_the_other_three_cards(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [CARDS_676, CARDS_58, CARDS_91,
                                                                CARDS_BUFFS]},
                                  'opp': {'cp': 20}})
        c676 = self.unit(gs, CARDS_676)
        c58 = self.unit(gs, CARDS_58)
        c91 = self.unit(gs, CARDS_91)
        cbuffs = self.unit(gs, CARDS_BUFFS)
        before = {inst.inst: self.state(gs, inst) for inst in (c676, c58, c91, cbuffs)}
        # 每个函数都拿「别的卡」当本体 ⇒ 全部未命中
        self.assertIsNone(m.on_unit_damaged(actions, c58, 3))
        self.assertIsNone(m.on_unit_damaged(actions, cbuffs, 3))
        self.assertEqual(m.shock_attack_bonus(gs, c676), 0)
        self.assertEqual(m.shock_attack_bonus(gs, cbuffs), 0)
        self.assertIsNone(m.on_targeted(actions, c58, 'order'))
        self.assertIsNone(m.on_targeted(actions, c91, 'deploy'))
        # 91st 的 side 回退：该方场上**有** 91st ⇒ 会命中（设计如此），此处用 opp 侧验证互不相认
        self.assertIsNone(m.on_pincer_gained(actions, 'opp', None))
        for inst in (c676, c58, c91, cbuffs):
            self.assertEqual(self.state(gs, inst), before[inst.inst],
                             '未命中期间任何卡都不许被改：%s' % inst.card_id)


if __name__ == '__main__':
    unittest.main(verbosity=2)
