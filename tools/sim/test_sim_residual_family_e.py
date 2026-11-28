"""`residual_family_e` 的正反用例（task-37：残余条件/加攻批次 E）。

覆盖 4 张卡：每卡 **1 个正例** ＋ **1 个反例** ＋ **≥2 条「未命中零改动」**（完整快照：面板／临时加成／
日志／mutations），另加真实格位（手中 vs 场上）、候选并入去重、加攻幂等等用例。

测试按 Lead 指定：`scenario.build_state` ＋ `Actions(gs, RuleRegistry().as_actions_rules())`，直接调函数。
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

import residual_family_e as m                         # noqa: E402
from actions import Actions                           # noqa: E402
from facts import CardFacts, HAND, SUPPORT            # noqa: E402
from scenario import build_state                      # noqa: E402
from triggers import RuleRegistry                     # noqa: E402

FACTS = CardFacts()

MITCHELL = 'raf_mitchell'
SPITFIRE = 'spitfire_mk_ii'
SCOTS = 'royal_scots'
PAK38 = 'sd_kfz_10_pak_38'

PLAIN = '102nd_rifles'
ENEMY = 'light_detachment_15'
OTHER_ENEMY = 'sapporo_regiment'


class _Base(unittest.TestCase):
    def setUp(self):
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

    def snapshot(self, gs, inst):
        return {
            'attack_delta': inst.attack_delta,
            'defense_delta': inst.defense_delta,
            'temporary': len(inst.temporary_buffs),
            'granted': sorted(getattr(inst, 'granted_keywords', ()) or ()),
            'log_len': len(gs.log),
            'mutations': len(self.actions.mutations) if self.actions is not None else -1,
        }

    def assert_zero_change(self, gs, inst, call, *args, **kwargs):
        before = self.snapshot(gs, inst)
        out = call(*args, **kwargs)
        self.assertEqual(self.snapshot(gs, inst), before, '未命中必须零改动')
        return out

    def log_rows(self, gs):
        return [row for row in gs.log if row[0] == m.LOG_KIND]


class ModuleContractTests(_Base):
    def test_required_functions_are_exposed(self):
        for name in ('granted_keywords', 'attack_bonus', 'random_target_weight',
                     'on_random_target_pick', 'on_attack_gained'):
            self.assertTrue(callable(getattr(m, name, None)), name)

    def test_all_four_cards_registered_and_assumptions_written(self):
        self.assertEqual(sorted(m.CARD_IDS), sorted([MITCHELL, SPITFIRE, SCOTS, PAK38]))
        blob = ' '.join(m.ASSUMPTIONS)
        self.assertIn('守护', blob)
        self.assertIn('随机', blob)
        self.assertIn('幂等', blob)


class GuardedKeywordTests(_Base):
    """`raf_mitchell`「若被守护，具有收缴。」（纯函数）"""

    def test_mitchell_grants_seize_only_when_guarded(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [MITCHELL]}, 'opp': {'cp': 20}})
        unit = self.unit(gs, MITCHELL)
        self.assertEqual(m.granted_keywords(gs, unit), [], '未被守护 ⇒ []')
        unit.granted_keywords.add('guard')                       # 被守护（有效词条含 guard）
        before = self.snapshot(gs, unit)
        self.assertEqual(m.granted_keywords(gs, unit), ['seize'])
        self.assertEqual(self.snapshot(gs, unit), before, '纯函数：不得写状态')

    def test_mitchell_zero_for_other_cards_offboard_or_inhibited(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [MITCHELL, PLAIN],
                                           'hand': [MITCHELL]}, 'opp': {'cp': 20}})
        plain = self.unit(gs, PLAIN)
        plain.granted_keywords.add('guard')
        self.assertEqual(m.granted_keywords(gs, plain), [], '非本卡')
        hand_card = gs.players['self'].hand[0]
        hand_card.granted_keywords.add('guard')
        self.assertEqual(m.granted_keywords(gs, hand_card), [], '本体在手牌（真实格位）')
        self.assertEqual(m.granted_keywords(gs, None), [])
        self.assertEqual(m.granted_keywords(None, plain), [])
        on_board = self.unit(gs, MITCHELL)
        on_board.granted_keywords.add('guard')
        on_board.inhibit()
        self.assertEqual(m.granted_keywords(gs, on_board), [], '被抑制 ⇒ 词条清空')


class GuardedAttackBonusTests(_Base):
    """`spitfire_mk_ii`「若被守护，具有 +2 攻击力。」（纯函数）"""

    def test_spitfire_bonus_two_when_guarded(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [SPITFIRE]}, 'opp': {'cp': 20}})
        unit = self.unit(gs, SPITFIRE)
        self.assertEqual(m.attack_bonus(gs, unit), 0, '未被守护 ⇒ 0')
        unit.granted_keywords.add('guard')
        before = self.snapshot(gs, unit)
        self.assertEqual(m.attack_bonus(gs, unit), 2)
        self.assertEqual(self.snapshot(gs, unit), before, '纯函数：不得写状态')

    def test_spitfire_zero_for_other_cards_offboard_or_removed_guard(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [SPITFIRE, PLAIN],
                                           'hand': [SPITFIRE]}, 'opp': {'cp': 20}})
        plain = self.unit(gs, PLAIN)
        plain.granted_keywords.add('guard')
        self.assertEqual(m.attack_bonus(gs, plain), 0, '非本卡')
        hand_card = gs.players['self'].hand[0]
        hand_card.granted_keywords.add('guard')
        self.assertEqual(m.attack_bonus(gs, hand_card), 0, '本体在手牌')
        unit = self.unit(gs, SPITFIRE)
        unit.granted_keywords.add('guard')
        unit.removed_keywords.add('guard')
        self.assertEqual(m.attack_bonus(gs, unit), 0, '守护被剥夺 ⇒ 0')


class ScotsTests(_Base):
    """`royal_scots`「本单位在手中或场上时，始终是随机效果的目标。」"""

    def test_weight_one_in_hand_or_on_board(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [SCOTS], 'hand': [SCOTS],
                                           'deck': [SCOTS]}, 'opp': {'cp': 20}})
        on_board = self.unit(gs, SCOTS)
        in_hand = gs.players['self'].hand[0]
        in_deck = gs.players['self'].deck[0]
        self.assertEqual(m.random_target_weight(gs, on_board), 1, '场上 ⇒ 1')
        self.assertEqual(m.random_target_weight(gs, in_hand), 1, '手中 ⇒ 1')
        self.assertEqual(m.random_target_weight(gs, in_deck), 0, '卡组 ⇒ 0')
        self.assertEqual(m.random_target_weight(gs, None), 0)
        self.assertEqual(m.random_target_weight(gs, self.unit(gs, SCOTS)), 1)

    def test_weight_zero_for_other_cards_and_discard(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [PLAIN]}, 'opp': {'cp': 20}})
        plain = self.unit(gs, PLAIN)
        self.assertEqual(m.random_target_weight(gs, plain), 0, '非本卡')
        gs2, actions2 = self.arena({'self': {'cp': 20, 'hand': [SCOTS]}, 'opp': {'cp': 20}})
        card = gs2.players['self'].hand.pop(0)                   # 真实格位搬到弃牌区
        gs2.players['self'].discard.append(card)
        self.assertEqual(m.random_target_weight(gs2, card), 0, '弃牌区 ⇒ 0')

    def test_pick_forces_scots_into_candidates(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [PLAIN]},
                                  'opp': {'cp': 20, 'support': [ENEMY, SCOTS]}})
        enemy = self.unit(gs, ENEMY, 'opp')
        scots = self.unit(gs, SCOTS, 'opp')
        picked = m.on_random_target_pick(actions, 'self', [enemy])
        self.assertEqual([getattr(item, 'inst', None) for item in picked[:1]], [enemy.inst],
                         '原候选顺序不变')
        self.assertIn(scots.inst, [item.inst for item in picked], '本体被强制并入')
        self.assertEqual(len(picked), 2, '不重复')
        # 已在候选里 ⇒ 不重复追加
        again = m.on_random_target_pick(actions, 'self', [enemy, scots])
        self.assertEqual(len(again), 2)
        self.assertEqual(len([item for item in again if item is scots]), 1)

    def test_pick_with_empty_candidates_uses_opponent_side(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [PLAIN]},
                                  'opp': {'cp': 20, 'support': [SCOTS]}})
        scots = self.unit(gs, SCOTS, 'opp')
        picked = m.on_random_target_pick(actions, 'self', [])
        self.assertEqual([item.inst for item in picked], [scots.inst])

    def test_pick_zero_change_when_not_in_hand_or_board(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [PLAIN]},
                                  'opp': {'cp': 20, 'support': [ENEMY], 'deck': [SCOTS]}})
        enemy = self.unit(gs, ENEMY, 'opp')
        before = (len(gs.log), len(actions.mutations))
        picked = m.on_random_target_pick(actions, 'self', [enemy])
        self.assertEqual([item.inst for item in picked], [enemy.inst], '卡组里的本体不算')
        self.assertEqual((len(gs.log), len(actions.mutations)), before)


class AttackGainedTests(_Base):
    """`sd_kfz_10_pak_38`「因其他卡牌增加攻击力时，具有 +1 攻击力，直到回合结束。」"""

    def test_gain_from_other_card_adds_one_temp_attack(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [PAK38, PLAIN],
                                           'hand': [PLAIN]}, 'opp': {'cp': 20}})
        pak38 = self.unit(gs, PAK38)
        source = gs.players['self'].hand[0]                      # 其它卡牌实例
        out = m.on_attack_gained(actions, 'self', pak38, source)
        self.assertIsInstance(out, dict)
        self.assertTrue(out['ok'], out)
        self.assertEqual(pak38.attack_delta, 1)
        self.assertEqual(len(pak38.temporary_buffs), 1)
        self.assertEqual(pak38.temporary_buffs[0][1:], (1, 0))
        self.assertEqual(len(self.log_rows(gs)), 1, '命中只写一行日志')

    def test_gain_is_idempotent_per_source_and_stacks_otherwise(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [PAK38, PLAIN],
                                           'hand': [PLAIN]}, 'opp': {'cp': 20}})
        pak38 = self.unit(gs, PAK38)
        source = gs.players['self'].hand[0]
        self.assertTrue(m.on_attack_gained(actions, 'self', pak38, source)['ok'])
        # 同一来源同回合 ⇒ 幂等
        out = self.assert_zero_change(gs, pak38, m.on_attack_gained, actions, 'self',
                                      pak38, source)
        self.assertIsNone(out)
        self.assertEqual(pak38.attack_delta, 1)
        # 换来源 ⇒ 可再叠加
        other_source = self.unit(gs, PLAIN)
        self.assertTrue(m.on_attack_gained(actions, 'self', pak38, other_source)['ok'])
        self.assertEqual(pak38.attack_delta, 2)
        self.assertEqual(len(pak38.temporary_buffs), 2)

    def test_gain_zero_change_for_self_source_missing_source_or_absence(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [PAK38, PLAIN]},
                                  'opp': {'cp': 20}})
        pak38 = self.unit(gs, PAK38)
        self.assertIsNone(m.on_attack_gained(actions, 'self', pak38, pak38), '自身加成不触发')
        self.assertIsNone(m.on_attack_gained(actions, 'self', pak38, None), '来源不明不猜')
        self.assertEqual(pak38.attack_delta, 0)
        gs2, actions2 = self.arena({'self': {'cp': 20, 'support': [PLAIN],
                                             'hand': [PAK38]}, 'opp': {'cp': 20}})
        other = self.unit(gs2, PLAIN)
        before = (len(gs2.log), len(actions2.mutations))
        self.assertIsNone(m.on_attack_gained(actions2, 'self', other, gs2.players['self'].hand[0]))
        self.assertEqual((len(gs2.log), len(actions2.mutations)), before)


class RealLocationTests(_Base):
    """「真实格位」纪律：伪造 `inst.zone` 不得影响判定。"""

    def test_stale_zone_in_hand_still_counts_as_in_hand(self):
        gs, actions = self.arena({'self': {'cp': 20, 'hand': [SCOTS]}, 'opp': {'cp': 20}})
        card = gs.players['self'].hand[0]
        card.zone = SUPPORT                                       # 伪造
        self.assertEqual(m.random_target_weight(gs, card), 1, '真实格位是手牌 ⇒ 1')

    def test_stale_zone_on_board_still_counts_as_on_board(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [MITCHELL]}, 'opp': {'cp': 20}})
        unit = self.unit(gs, MITCHELL)
        unit.zone = HAND                                          # 伪造
        unit.granted_keywords.add('guard')
        self.assertEqual(m.granted_keywords(gs, unit), ['seize'], '真实格位是战场')


if __name__ == '__main__':
    unittest.main(verbosity=2)
