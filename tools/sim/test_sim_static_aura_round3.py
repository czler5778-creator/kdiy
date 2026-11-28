"""`static_aura_round3` 的正反用例（task-26：静态/条件面板光环第三批）。

覆盖 5 张卡：每卡 **1 个正例** ＋ **1 个反例** ＋ **≥2 条「返回 0/False 且零改动」**：
  · 纯函数（`grants_blitz` / `attack_bonus`）只读：完整快照（面板＋临时加成＋日志＋mutations）前后全等；
  · 事件钩子（`on_friendly_draw` / `on_attack_gained`）：写 `attack_delta` ＋ `temporary_buffs`，
    一行 log，且**同一事件幂等**（重复调用 ⇒ None、零改动），新事件才再叠加。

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

import static_aura_round3 as m                        # noqa: E402
from actions import Actions                           # noqa: E402
from facts import CardFacts, HAND, SUPPORT            # noqa: E402
from scenario import build_state                      # noqa: E402
from triggers import RuleRegistry                     # noqa: E402

FACTS = CardFacts()

M2A4 = 'm2a4'
KFZ2509 = 'sd_kfz_2509'
PAK38 = 'sd_kfz_10_pak_38'
KENI = 'type_98_keni'
PANZER = 'panzer_iiil'

INFANTRY = '102nd_rifles'
ARTILLERY = 'bl_4_5_medium_gun'
FIGHTER = 'dornier_do_18g'
TANK2 = 'type_98_keni'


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


class ModuleContractTests(_Base):
    def test_required_functions_are_exposed(self):
        for name in ('grants_blitz', 'on_friendly_draw', 'on_attack_gained', 'attack_bonus'):
            self.assertTrue(callable(getattr(m, name, None)), name)

    def test_all_five_cards_are_registered_and_assumptions_written(self):
        self.assertEqual(sorted(m.CARD_IDS),
                         sorted([M2A4, KFZ2509, PAK38, KENI, PANZER]))
        blob = ' '.join(m.ASSUMPTIONS)
        self.assertIn('临时', blob)
        self.assertIn('账本', blob)
        self.assertIn('真实格位', blob)


class GrantsBlitzTests(_Base):
    """`m2a4`「若攻击力不小于 3，具有闪击。」（纯函数）"""

    def test_blitz_false_below_threshold_and_true_at_threshold(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [M2A4]}, 'opp': {'cp': 20}})
        unit = self.unit(gs, M2A4)
        self.assertEqual(FACTS.get(M2A4)['attack'], 2, '夹具前提：印刷攻击力 2')
        self.assertFalse(m.grants_blitz(gs, unit))
        unit.attack_delta += 1                                  # 当前攻击力 3
        before = self.snapshot(gs, unit)
        self.assertTrue(m.grants_blitz(gs, unit))
        self.assertEqual(self.snapshot(gs, unit), before, '纯函数：不得写状态')

    def test_blitz_false_for_other_cards_offboard_or_inhibited(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [M2A4, PANZER],
                                           'hand': [M2A4]}, 'opp': {'cp': 20}})
        panzer = self.unit(gs, PANZER)
        self.assertGreaterEqual(FACTS.get(PANZER)['attack'], 3, '夹具前提：panzer 攻击力 ≥3')
        self.assertFalse(m.grants_blitz(gs, panzer), '非 m2a4')
        hand_card = gs.players['self'].hand[0]
        hand_card.attack_delta += 5
        self.assertFalse(m.grants_blitz(gs, hand_card), '不在场（真实格位）')
        self.assertFalse(m.grants_blitz(gs, None))
        self.assertFalse(m.grants_blitz(None, panzer))
        on_board = self.unit(gs, M2A4)
        on_board.attack_delta += 5
        on_board.inhibit()
        self.assertFalse(m.grants_blitz(gs, on_board), '被抑制 ⇒ 能力被抹掉')


class FriendlyDrawTests(_Base):
    """`sd_kfz_2509`「抽 1 张牌时，具有 +2 攻击力，直到回合结束。」（事件钩子）"""

    def test_draw_buffs_two_attack_until_turn_end(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [KFZ2509, KFZ2509],
                                           'deck': [INFANTRY, INFANTRY]}, 'opp': {'cp': 20}})
        watchers = [u for u in gs.players['self'].units_on_board() if u.card_id == KFZ2509]
        self.assertEqual(len(watchers), 2, '夹具：两份本体')
        out = m.on_friendly_draw(actions, 'self')
        self.assertIsInstance(out, dict)
        self.assertTrue(out['ok'], out)
        self.assertEqual(len(out['buffed']), 2)
        for watcher in watchers:
            self.assertEqual(watcher.attack_delta, m.DRAW_ATTACK_BONUS)
            self.assertEqual(len(watcher.temporary_buffs), 1)
            self.assertEqual(watcher.temporary_buffs[0][1:], (m.DRAW_ATTACK_BONUS, 0))
        log_rows = [r for r in gs.log if r[0] == m.LOG_KIND]
        self.assertEqual(len(log_rows), 1, '命中只写一行日志')

    def test_draw_hook_is_idempotent_per_draw_event(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [KFZ2509],
                                           'deck': [INFANTRY, INFANTRY]}, 'opp': {'cp': 20}})
        watcher = self.unit(gs, KFZ2509)
        self.assertTrue(m.on_friendly_draw(actions, 'self')['ok'])
        self.assertIsNone(m.on_friendly_draw(actions, 'self'), '同一抽牌事件重复调用必须幂等')
        self.assertEqual(watcher.attack_delta, m.DRAW_ATTACK_BONUS)
        actions.deck.draw('self', 1, actions=actions)           # 新的事件号（Deck 在 actions 上）
        # 轮 328 集成：Deck.draw 已接本层的生产派发点 ⇒ 这次抽牌事件可能已被消费掉；
        # 本用例只钉"每事件一次、不叠加"（无论手动调用返回 None 还是回执）。
        again = m.on_friendly_draw(actions, 'self')
        if again is not None:
            self.assertTrue(again['ok'])
        self.assertEqual(watcher.attack_delta, 2 * m.DRAW_ATTACK_BONUS)

    def test_draw_hook_zero_change_without_observer(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [INFANTRY]},
                                  'opp': {'cp': 20, 'support': [KFZ2509]}})
        other = self.unit(gs, INFANTRY)
        self.assert_zero_change(gs, other, m.on_friendly_draw, actions, 'self')
        # 本体在手牌（真实格位不在场）⇒ 未命中
        gs2, actions2 = self.arena({'self': {'cp': 20, 'hand': [KFZ2509]}, 'opp': {'cp': 20}})
        card = gs2.players['self'].hand[0]
        before = self.snapshot(gs2, card)
        self.assertIsNone(m.on_friendly_draw(actions2, 'self'))
        self.assertEqual(self.snapshot(gs2, card), before)


class AttackGainedTests(_Base):
    """`sd_kfz_10_pak_38`「因其他卡牌增加攻击力时，具有 +1 攻击力，直到回合结束。」"""

    def test_gain_hook_adds_one_attack(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [PAK38]}, 'opp': {'cp': 20}})
        unit = self.unit(gs, PAK38)
        unit.attack_delta += 2                                  # 模拟「其它卡牌加攻」
        out = m.on_attack_gained(actions, 'self', unit)
        self.assertIsInstance(out, dict)
        self.assertTrue(out['ok'], out)
        self.assertEqual(unit.attack_delta, 3, '本体 +1（在别卡 +2 之后）')
        self.assertEqual(len(unit.temporary_buffs), 1)
        self.assertEqual(unit.temporary_buffs[0][1:], (m.GAIN_ATTACK_BONUS, 0))
        self.assertEqual(len([r for r in gs.log if r[0] == m.LOG_KIND]), 1)

    def test_gain_hook_idempotent_per_gain_and_stacks_on_new_gain(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [PAK38]}, 'opp': {'cp': 20}})
        unit = self.unit(gs, PAK38)
        unit.attack_delta += 2
        self.assertTrue(m.on_attack_gained(actions, 'self', unit)['ok'])
        # 同一增益重复调用 ⇒ None ＋ 零改动
        out = self.assert_zero_change(gs, unit, m.on_attack_gained, actions, 'self', unit)
        self.assertIsNone(out)
        self.assertEqual(unit.attack_delta, 3)
        # 新的加攻事件 ⇒ 再 +1
        unit.attack_delta += 2
        self.assertTrue(m.on_attack_gained(actions, 'self', unit)['ok'])
        self.assertEqual(unit.attack_delta, 6)
        self.assertEqual(len(unit.temporary_buffs), 2)

    def test_gain_hook_zero_change_without_observer(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [INFANTRY]},
                                  'opp': {'cp': 20}})
        other = self.unit(gs, INFANTRY)
        other.attack_delta += 1
        before = self.snapshot(gs, other)
        self.assertIsNone(m.on_attack_gained(actions, 'self', other))
        self.assertEqual(self.snapshot(gs, other), before)
        gs2, actions2 = self.arena({'self': {'cp': 20, 'hand': [PAK38]}, 'opp': {'cp': 20}})
        self.assertIsNone(m.on_attack_gained(actions2, 'self', gs2.players['self'].hand[0]))


class KeniAttackBonusTests(_Base):
    """`type_98_keni`「本回合，此前若有其他友方单位攻击过，具有 +1 攻击力。」（纯函数）"""

    def _setup(self):
        return self.arena({'self': {'cp': 20, 'support': [KENI, INFANTRY]}, 'opp': {'cp': 20}})

    def test_keni_bonus_when_other_friendly_attacked(self):
        gs, actions = self._setup()
        keni = self.unit(gs, KENI)
        friend = self.unit(gs, INFANTRY)
        gs.attacked_by_turn = {gs.turn: {friend.inst: [{'victim': 'x', 'victim_card': 'y'}]}}
        before = self.snapshot(gs, keni)
        self.assertEqual(m.attack_bonus(gs, keni), 1)
        self.assertEqual(self.snapshot(gs, keni), before, '纯函数：不得写状态')

    def test_keni_zero_when_only_self_or_enemy_attacked(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [KENI]},
                                  'opp': {'cp': 20, 'support': [INFANTRY]}})
        keni = self.unit(gs, KENI)
        enemy = self.unit(gs, INFANTRY, 'opp')
        gs.attacked_by_turn = {gs.turn: {keni.inst: [{'victim': 'x', 'victim_card': 'y'}]}}
        self.assertEqual(m.attack_bonus(gs, keni), 0, '只有自己攻击过 ⇒ 0')
        gs.attacked_by_turn = {gs.turn: {enemy.inst: [{'victim': 'x', 'victim_card': 'y'}]}}
        self.assertEqual(m.attack_bonus(gs, keni), 0, '敌方攻击过 ⇒ 0')
        gs.attacked_by_turn = {}
        self.assertEqual(m.attack_bonus(gs, keni), 0, '空账本 ⇒ 0')
        # 上回合的攻击不算（本回合口径）
        gs.attacked_by_turn = {gs.turn - 1: {enemy.inst: [{}]}}
        self.assertEqual(m.attack_bonus(gs, keni), 0)


class PanzerAttackBonusTests(_Base):
    """`panzer_iiil`「友方单位每有一种非坦克类型，具有 +1 攻击力。」（纯函数）"""

    def test_panzer_counts_distinct_non_tank_types(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [PANZER, INFANTRY, ARTILLERY]},
                                  'opp': {'cp': 20}})
        panzer = self.unit(gs, PANZER)
        types = {cid: FACTS.get(cid)['type'] for cid in (PANZER, INFANTRY, ARTILLERY)}
        self.assertEqual(len({t for t in types.values() if t != 'tank'}), 2, types)
        before = self.snapshot(gs, panzer)
        self.assertEqual(m.attack_bonus(gs, panzer), 2)
        self.assertEqual(self.snapshot(gs, panzer), before)

    def test_panzer_dedupes_types_and_ignores_tanks(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [PANZER, INFANTRY, INFANTRY]},
                                  'opp': {'cp': 20}})
        panzer = self.unit(gs, PANZER)
        self.assertEqual(m.attack_bonus(gs, panzer), 1, '同兵种去重')
        gs2, actions2 = self.arena({'self': {'cp': 20, 'support': [PANZER, TANK2, TANK2]},
                                    'opp': {'cp': 20}})
        panzer2 = self.unit(gs2, PANZER)
        self.assertEqual(m.attack_bonus(gs2, panzer2), 0, '只有坦克类型 ⇒ 0')
        gs3, actions3 = self.arena({'self': {'cp': 20, 'support': [PANZER]}, 'opp': {'cp': 20}})
        self.assertEqual(m.attack_bonus(gs3, self.unit(gs3, PANZER)), 0, '场上只有本体 ⇒ 0')

    def test_panzer_and_keni_zero_for_other_cards_and_offboard(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [INFANTRY, PANZER],
                                           'hand': [PANZER, KENI]}, 'opp': {'cp': 20}})
        infantry = self.unit(gs, INFANTRY)
        before = self.snapshot(gs, infantry)
        self.assertEqual(m.attack_bonus(gs, infantry), 0, '非本层卡')
        self.assertEqual(m.attack_bonus(gs, None), 0)
        self.assertEqual(m.attack_bonus(None, infantry), 0)
        self.assertEqual(self.snapshot(gs, infantry), before)
        hand_panzer = gs.players['self'].hand[0]
        self.assertEqual(m.attack_bonus(gs, hand_panzer), 0, '不在场（真实格位）')
        hand_keni = gs.players['self'].hand[1]
        self.assertEqual(m.attack_bonus(gs, hand_keni), 0)


class RealLocationTests(_Base):
    """「真实格位」纪律：伪造 `inst.zone` 不得影响判定。"""

    def test_stale_zone_on_board_still_counts(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [PANZER, INFANTRY]},
                                  'opp': {'cp': 20}})
        panzer = self.unit(gs, PANZER)
        panzer.zone = HAND                                     # 伪造
        self.assertEqual(m.attack_bonus(gs, panzer), 1, '真实格位是战场 ⇒ 仍算在场')

    def test_stale_zone_in_hand_does_not_count(self):
        gs, actions = self.arena({'self': {'cp': 20, 'hand': [PANZER]}, 'opp': {'cp': 20}})
        panzer = gs.players['self'].hand[0]
        panzer.zone = SUPPORT                                  # 伪造
        self.assertEqual(m.attack_bonus(gs, panzer), 0, '真实格位是手牌 ⇒ 不算在场')


if __name__ == '__main__':
    unittest.main(verbosity=2)
