"""`residual_family_a` 的正反用例（task-33：残余触发批次 A）。

覆盖 5 张卡：每卡 **1 个正例** ＋ **1 个反例** ＋ **≥2 条「未命中零改动」**（完整快照对比：
面板增量／临时加成／日志／mutations／总部防御力），另加真实格位与多 observer 并存的用例。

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

import residual_family_a as m                         # noqa: E402
from actions import Actions                           # noqa: E402
from facts import CardFacts, HAND, SUPPORT            # noqa: E402
from scenario import build_state                      # noqa: E402
from triggers import RuleRegistry                     # noqa: E402

FACTS = CardFacts()

KI10 = 'kawasaki_ki10'
IL2M = 'il2m_pl'
REG25 = 'infantry_regiment_25'
LIGHT15 = 'light_detachment_15'
REG61 = 'infantry_regiment_61'

JAPAN_UNIT = '58th_infantry_regiment'                 # Japan，blitz+shock（2 个对战词条）
SOVIET_UNIT = '102nd_rifles'                          # Soviet，0 个对战词条
HEAVY_UNIT = 'a34_comet'                              # heavyArmor1


class _Base(unittest.TestCase):
    def setUp(self):
        self.gs = None
        self.actions = None

    def arena(self, spec, hq_defense=20):
        gs = build_state(FACTS, spec, hq_defense=hq_defense)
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
            'log_len': len(gs.log),
            'mutations': len(self.actions.mutations) if self.actions is not None else -1,
            'self_hq': gs.players['self'].hq,
            'opp_hq': gs.players['opp'].hq,
        }

    def assert_zero_change(self, gs, inst, call, *args, **kwargs):
        before = self.snapshot(gs, inst)
        out = call(*args, **kwargs)
        self.assertIsNone(out, '未命中必须返回 None：%r' % (out,))
        self.assertEqual(self.snapshot(gs, inst), before, '未命中必须零改动')
        return out

    def log_rows(self, gs):
        return [row for row in gs.log if row[0] == m.LOG_KIND]


class ModuleContractTests(_Base):
    def test_required_functions_are_exposed(self):
        for name in ('on_friendly_attack', 'on_fight_survived',
                     'on_friendly_attack_hq_defense', 'on_unit_deployed'):
            self.assertTrue(callable(getattr(m, name, None)), name)

    def test_all_five_cards_registered_and_assumptions_written(self):
        self.assertEqual(sorted(m.CARD_IDS), sorted([KI10, IL2M, REG25, LIGHT15, REG61]))
        blob = ' '.join(m.ASSUMPTIONS)
        self.assertIn('重甲', blob)
        self.assertIn('收缴', blob)
        self.assertIn('真实格位', blob)


class Ki10Tests(_Base):
    """`kawasaki_ki10`「友方日本单位攻击后，本单位具有 +1 攻击力，直到回合结束。」"""

    def test_ki10_buffs_on_japanese_friendly_attack_and_stacks(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [KI10, JAPAN_UNIT]},
                                  'opp': {'cp': 20}})
        ki10 = self.unit(gs, KI10)
        attacker = self.unit(gs, JAPAN_UNIT)
        self.assertEqual(FACTS.get(JAPAN_UNIT)['faction'], 'Japan', '夹具前提')
        out = m.on_friendly_attack(actions, 'self', attacker)
        self.assertIsInstance(out, dict)
        self.assertTrue(out['ok'], out)
        self.assertEqual(ki10.attack_delta, 1)
        self.assertEqual(len(ki10.temporary_buffs), 1)
        self.assertEqual(ki10.temporary_buffs[0][1], 1, '临时攻击加成')
        self.assertEqual(len(self.log_rows(gs)), 1, '命中只写一行日志')
        # 可累积：第二次攻击事件再 +1
        self.assertTrue(m.on_friendly_attack(actions, 'self', attacker)['ok'])
        self.assertEqual(ki10.attack_delta, 2)
        self.assertEqual(len(ki10.temporary_buffs), 2)

    def test_ki10_refuses_non_japanese_or_enemy_attacker(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [KI10, SOVIET_UNIT]},
                                  'opp': {'cp': 20, 'support': [JAPAN_UNIT]}})
        ki10 = self.unit(gs, KI10)
        soviet = self.unit(gs, SOVIET_UNIT)
        self.assert_zero_change(gs, ki10, m.on_friendly_attack, actions, 'self', soviet)
        enemy = self.unit(gs, JAPAN_UNIT, 'opp')
        self.assert_zero_change(gs, ki10, m.on_friendly_attack, actions, 'self', enemy)
        self.assert_zero_change(gs, ki10, m.on_friendly_attack, actions, 'self', None)

    def test_ki10_zero_change_without_observer(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [JAPAN_UNIT]},
                                  'opp': {'cp': 20}})
        attacker = self.unit(gs, JAPAN_UNIT)
        self.assert_zero_change(gs, attacker, m.on_friendly_attack, actions, 'self', attacker)
        # 本体在手牌（真实格位不在场）⇒ 未命中
        gs2, actions2 = self.arena({'self': {'cp': 20, 'support': [JAPAN_UNIT],
                                             'hand': [KI10]}, 'opp': {'cp': 20}})
        attacker2 = self.unit(gs2, JAPAN_UNIT)
        before = (len(gs2.log), len(actions2.mutations))
        self.assertIsNone(m.on_friendly_attack(actions2, 'self', attacker2))
        self.assertEqual((len(gs2.log), len(actions2.mutations)), before)


class FightSurvivedTests(_Base):
    """`il2m_pl`「友方重甲单位交战并存活后，使其获得 +1+1。」"""

    def test_il2m_buffs_surviving_heavy_armor_unit(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [IL2M, HEAVY_UNIT]},
                                  'opp': {'cp': 20}})
        heavy = self.unit(gs, HEAVY_UNIT)
        self.assertTrue(m._has_heavy_armor(gs, heavy), '夹具前提：重甲单位')
        out = m.on_fight_survived(actions, 'self', heavy)
        self.assertIsInstance(out, dict)
        self.assertTrue(out['ok'], out)
        self.assertEqual((heavy.attack_delta, heavy.defense_delta), (1, 1))
        self.assertEqual(self.log_rows(gs)[0][1], 'fight_survived')

    def test_il2m_refuses_non_heavy_dead_or_enemy_units(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [IL2M, SOVIET_UNIT],
                                           'hand': [HEAVY_UNIT]},
                                  'opp': {'cp': 20, 'support': [HEAVY_UNIT]}})
        plain = self.unit(gs, SOVIET_UNIT)
        self.assert_zero_change(gs, plain, m.on_fight_survived, actions, 'self', plain)
        dead = gs.players['self'].hand[0]                       # 真实格位=手牌 ⇒ 未存活
        self.assert_zero_change(gs, self.unit(gs, IL2M), m.on_fight_survived, actions,
                                'self', dead)
        enemy = self.unit(gs, HEAVY_UNIT, 'opp')
        self.assert_zero_change(gs, enemy, m.on_fight_survived, actions, 'self', enemy)

    def test_il2m_zero_change_without_observer(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [HEAVY_UNIT]},
                                  'opp': {'cp': 20}})
        heavy = self.unit(gs, HEAVY_UNIT)
        self.assert_zero_change(gs, heavy, m.on_fight_survived, actions, 'self', heavy)


class HqDefenseOnAttackTests(_Base):
    """`infantry_regiment_25`「对战词条数不小于 2 的友方单位攻击时，使友方总部获得 +2 防御力。」"""

    def test_reg25_gives_hq_two_defense_for_high_keyword_attacker(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [REG25, JAPAN_UNIT]},
                                  'opp': {'cp': 20}})
        attacker = self.unit(gs, JAPAN_UNIT)
        import combat_keywords
        self.assertGreaterEqual(combat_keywords.count(gs.facts, attacker), 2, '夹具前提')
        hq_before = gs.players['self'].hq
        out = m.on_friendly_attack_hq_defense(actions, 'self', attacker)
        self.assertIsInstance(out, dict)
        self.assertTrue(out['ok'], out)
        self.assertEqual(gs.players['self'].hq, hq_before + m.HQ_DEFENSE_BONUS)
        self.assertEqual(out['hq_after'] - out['hq_before'], m.HQ_DEFENSE_BONUS)
        self.assertEqual(self.log_rows(gs)[0][1], 'friendly_attack_hq_defense')

    def test_reg25_refuses_low_keyword_attacker(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [REG25, SOVIET_UNIT]},
                                  'opp': {'cp': 20}})
        low = self.unit(gs, SOVIET_UNIT)
        self.assert_zero_change(gs, low, m.on_friendly_attack_hq_defense, actions, 'self', low)

    def test_reg25_zero_change_without_observer(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [JAPAN_UNIT]},
                                  'opp': {'cp': 20}})
        attacker = self.unit(gs, JAPAN_UNIT)
        before = (gs.players['self'].hq, len(gs.log))
        self.assertIsNone(m.on_friendly_attack_hq_defense(actions, 'self', attacker))
        self.assertEqual((gs.players['self'].hq, len(gs.log)), before)


class DeployedTests(_Base):
    """`light_detachment_15` 与 `infantry_regiment_61`（共用 `on_unit_deployed` 入口）"""

    def test_light15_buffs_when_higher_attack_unit_deployed(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [LIGHT15, SOVIET_UNIT]},
                                  'opp': {'cp': 20}})
        watcher = self.unit(gs, LIGHT15)
        deployed = self.unit(gs, SOVIET_UNIT)
        self.assertGreater(FACTS.get(SOVIET_UNIT)['attack'], FACTS.get(LIGHT15)['attack'])
        out = m.on_unit_deployed(actions, 'self', deployed)
        self.assertIsInstance(out, dict)
        self.assertTrue(out['ok'], out)
        self.assertEqual(watcher.attack_delta, 1)
        self.assertEqual(self.log_rows(gs)[0][1], 'deployed_higher_attack')

    def test_light15_refuses_when_deployed_attack_not_higher(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [LIGHT15, SOVIET_UNIT]},
                                  'opp': {'cp': 20}})
        watcher = self.unit(gs, LIGHT15)
        watcher.attack_delta += 5                                # 本体当前攻击力 5
        deployed = self.unit(gs, SOVIET_UNIT)
        self.assert_zero_change(gs, watcher, m.on_unit_deployed, actions, 'self', deployed)

    def test_reg61_buffs_seized_friendly_deployed_unit(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [REG61, SOVIET_UNIT]},
                                  'opp': {'cp': 20}})
        deployed = self.unit(gs, SOVIET_UNIT)
        gs.seized_copies = [deployed.inst]                       # 既有被收缴口径
        out = m.on_unit_deployed(actions, 'self', deployed)
        self.assertIsInstance(out, dict)
        self.assertTrue(out['ok'], out)
        self.assertEqual((deployed.attack_delta, deployed.defense_delta), (3, 3))
        self.assertEqual(self.log_rows(gs)[0][1], 'deployed_seized')

    def test_reg61_refuses_unseized_or_enemy_deployed(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [REG61, SOVIET_UNIT]},
                                  'opp': {'cp': 20, 'support': [HEAVY_UNIT]}})
        deployed = self.unit(gs, SOVIET_UNIT)
        self.assert_zero_change(gs, deployed, m.on_unit_deployed, actions, 'self', deployed)
        enemy = self.unit(gs, HEAVY_UNIT, 'opp')
        gs.seized_copies = [enemy.inst]                          # 收缴了但那是敌方单位
        self.assert_zero_change(gs, enemy, m.on_unit_deployed, actions, 'self', enemy)

    def test_both_deploy_observers_apply_together(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [LIGHT15, REG61, SOVIET_UNIT]},
                                  'opp': {'cp': 20}})
        light = self.unit(gs, LIGHT15)
        deployed = self.unit(gs, SOVIET_UNIT)
        gs.seized_copies = [deployed.inst]
        out = m.on_unit_deployed(actions, 'self', deployed)
        self.assertTrue(out['ok'], out)
        self.assertEqual(len(out['applied']), 2)
        self.assertEqual(light.attack_delta, 1)
        self.assertEqual((deployed.attack_delta, deployed.defense_delta), (3, 3))
        self.assertEqual(len(self.log_rows(gs)), 2)

    def test_deployed_zero_change_without_observers(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [SOVIET_UNIT]},
                                  'opp': {'cp': 20}})
        deployed = self.unit(gs, SOVIET_UNIT)
        gs.seized_copies = [deployed.inst]
        self.assert_zero_change(gs, deployed, m.on_unit_deployed, actions, 'self', deployed)
        gs2, actions2 = self.arena({'self': {'cp': 20, 'support': [SOVIET_UNIT],
                                             'hand': [LIGHT15]}, 'opp': {'cp': 20}})
        deployed2 = self.unit(gs2, SOVIET_UNIT)
        before = (len(gs2.log), len(actions2.mutations))
        self.assertIsNone(m.on_unit_deployed(actions2, 'self', deployed2))
        self.assertEqual((len(gs2.log), len(actions2.mutations)), before)


class RealLocationTests(_Base):
    """「真实格位」纪律：伪造 `inst.zone` 不得影响 observer 判定。"""

    def test_stale_zone_on_board_still_counts(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [LIGHT15, SOVIET_UNIT]},
                                  'opp': {'cp': 20}})
        watcher = self.unit(gs, LIGHT15)
        watcher.zone = HAND                                      # 伪造
        deployed = self.unit(gs, SOVIET_UNIT)
        out = m.on_unit_deployed(actions, 'self', deployed)
        self.assertTrue(out and out['ok'], out)
        self.assertEqual(watcher.attack_delta, 1)

    def test_stale_zone_in_hand_does_not_count(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [SOVIET_UNIT],
                                           'hand': [LIGHT15]}, 'opp': {'cp': 20}})
        card = gs.players['self'].hand[0]
        card.zone = SUPPORT                                      # 伪造
        deployed = self.unit(gs, SOVIET_UNIT)
        before = (len(gs.log), len(actions.mutations))
        self.assertIsNone(m.on_unit_deployed(actions, 'self', deployed))
        self.assertEqual((len(gs.log), len(actions.mutations)), before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
