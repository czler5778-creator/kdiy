"""`residual_family_c` 的正反用例（task-35：残余触发批次 C）。

覆盖 5 张卡：每卡 **1 个正例** ＋ **1 个反例** ＋ **≥2 条「未命中零改动」**（完整快照对比：
面板／日志／mutations／手牌／双方总部），另加累计晋升、手牌上限截断、随机三选一可复现等用例。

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

import residual_family_c as m                         # noqa: E402
from actions import Actions                           # noqa: E402
from facts import CardFacts, HAND_LIMIT               # noqa: E402
from scenario import build_state                      # noqa: E402
from triggers import RuleRegistry                     # noqa: E402

FACTS = CardFacts()

R392 = '392nd_rifles'
HENSCHEL = 'henschel_hs_129'
PANZER_VET = 'panzer_ib_vet'
KATYUSHA = 'stz5_katyusha'
BATTLEFIELD = 'run_the_battlefield'

STURDY = 'a34_comet'                                  # 6/6，重甲坦克
FRIENDLY = '102nd_rifles'                             # 普通友方单位
ENEMY = 'light_detachment_15'                         # 0/4 敌方
AIR = 'dornier_do_18g'                                # 空军（fighter）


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

    def snapshot(self, gs, inst=None):
        state = {
            'log_len': len(gs.log),
            'mutations': len(self.actions.mutations) if self.actions is not None else -1,
            'self_hand': len(gs.players['self'].hand),
            'opp_hand': len(gs.players['opp'].hand),
            'self_cp': gs.players['self'].command_points,
            'self_hq': gs.players['self'].hq,
            'opp_hq': gs.players['opp'].hq,
        }
        if inst is not None:
            state.update({'attack_delta': inst.attack_delta,
                          'defense_delta': inst.defense_delta,
                          'damage': inst.damage})
        return state

    def assert_zero_change(self, gs, inst, call, *args, **kwargs):
        before = self.snapshot(gs, inst)
        out = call(*args, **kwargs)
        self.assertEqual(self.snapshot(gs, inst), before, '未命中必须零改动')
        return out

    def log_rows(self, gs):
        return [row for row in gs.log if row[0] == m.LOG_KIND]


class ModuleContractTests(_Base):
    def test_required_functions_are_exposed(self):
        for name in ('on_unit_deployed', 'attack_bonus', 'run_deploy', 'on_promoted',
                     'on_damage_dealt', 'run_the_battlefield'):
            self.assertTrue(callable(getattr(m, name, None)), name)

    def test_all_five_cards_registered_and_assumptions_written(self):
        self.assertEqual(sorted(m.CARD_IDS),
                         sorted([R392, HENSCHEL, PANZER_VET, KATYUSHA, BATTLEFIELD]))
        blob = ' '.join(m.ASSUMPTIONS)
        self.assertIn('账本', blob)
        self.assertIn('陆军', blob)
        self.assertIn('手牌', blob)


class Deploy392Tests(_Base):
    """`392nd_rifles`「其他友方单位部署时…」"""

    def test_392_buffs_and_damages_deployed_unit(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [R392, STURDY]},
                                  'opp': {'cp': 20}})
        watcher = self.unit(gs, R392)
        deployed = self.unit(gs, STURDY)
        out = m.on_unit_deployed(actions, 'self', deployed)
        self.assertIsInstance(out, dict)
        self.assertTrue(out['ok'], out)
        self.assertEqual(deployed.attack_delta, 2, '使其获得 +2 攻击力')
        self.assertEqual(deployed.damage, 1, '对其造成 1 点伤害')
        self.assertEqual(len(self.log_rows(gs)), 1, '命中只写一行日志')
        ledger = gs.damaged_by_turn
        self.assertEqual(sum(row['amount'] for turn in ledger.values()
                             for row in turn.get(watcher.inst, [])), 1,
                         '伤害必须进既有来源账本')

    def test_392_promotes_after_four_cumulative_damage(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [R392, STURDY]},
                                  'opp': {'cp': 20}})
        watcher = self.unit(gs, R392)
        deployed = self.unit(gs, STURDY)
        self.assertEqual(watcher.card_id, R392)
        for index in range(4):
            out = m.on_unit_deployed(actions, 'self', deployed)
            self.assertTrue(out['ok'], (index, out))
        self.assertEqual(deployed.damage, 4)
        self.assertEqual(watcher.card_id, '392nd_rifles_vet', '累计 ≥4 ⇒ 升为老兵')
        self.assertEqual(watcher.damage, 0, '晋升保留自身伤害（此处本体未受伤）')
        self.assertTrue(any(row[0] == 'promote' for row in gs.log), '晋升走既有 Promotion')

    def test_392_refuses_enemy_or_missing_observer(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [R392]},
                                  'opp': {'cp': 20, 'support': [ENEMY]}})
        watcher = self.unit(gs, R392)
        enemy = self.unit(gs, ENEMY, 'opp')
        self.assert_zero_change(gs, enemy, m.on_unit_deployed, actions, 'self', enemy)
        gs2, actions2 = self.arena({'self': {'cp': 20, 'support': [FRIENDLY]},
                                    'opp': {'cp': 20}})
        deployed = self.unit(gs2, FRIENDLY)
        self.assert_zero_change(gs2, deployed, m.on_unit_deployed, actions2, 'self', deployed)
        # 本体在手牌（真实格位不在场）⇒ 未命中
        gs3, actions3 = self.arena({'self': {'cp': 20, 'support': [FRIENDLY],
                                             'hand': [R392]}, 'opp': {'cp': 20}})
        deployed3 = self.unit(gs3, FRIENDLY)
        before = (len(gs3.log), len(actions3.mutations))
        self.assertIsNone(m.on_unit_deployed(actions3, 'self', deployed3))
        self.assertEqual((len(gs3.log), len(actions3.mutations)), before)


class HenschelTests(_Base):
    """`henschel_hs_129`「对抗陆军和总部时，具有 +2 攻击力。部署：与 1 个敌方单位战斗。」"""

    def _setup(self):
        return self.arena({'self': {'cp': 20, 'support': [HENSCHEL, ENEMY],
                                    'hand': [HENSCHEL]},
                           'opp': {'cp': 20, 'support': [STURDY]}})

    def test_attack_bonus_static_and_conditional(self):
        gs, actions = self._setup()
        henschel = self.unit(gs, HENSCHEL)
        before = self.snapshot(gs, henschel)
        self.assertEqual(m.attack_bonus(gs, henschel), 2, '不传对手 ⇒ 静态值 2')
        self.assertEqual(m.attack_bonus(gs, henschel, self.unit(gs, STURDY, 'opp')), 2,
                         '对抗陆军（坦克）⇒ 2')
        self.assertEqual(m.attack_bonus(gs, henschel, opponent_is_hq=True), 2, '对抗总部 ⇒ 2')
        self.assertEqual(self.snapshot(gs, henschel), before, '纯函数：不得写状态')

    def test_attack_bonus_zero_for_air_other_cards_and_offboard(self):
        gs, actions = self._setup()
        henschel = self.unit(gs, HENSCHEL)
        gs2, actions2 = self.arena({'self': {'cp': 20, 'support': [HENSCHEL]},
                                    'opp': {'cp': 20, 'support': [AIR]}})
        air = self.unit(gs2, AIR, 'opp')
        self.assertEqual(m.attack_bonus(gs2, self.unit(gs2, HENSCHEL), air), 0,
                         '空军不是陆军 ⇒ 0')
        self.assertEqual(m.attack_bonus(gs2, None), 0)
        self.assertEqual(m.attack_bonus(None, air), 0)
        hand_card = gs.players['self'].hand[0]
        self.assertEqual(m.attack_bonus(gs, hand_card), 0, '本体在手牌 ⇒ 0')
        self.assertEqual(m.attack_bonus(gs, self.unit(gs, ENEMY)), 0, '非本卡 ⇒ 0')

    def test_run_deploy_fights_a_random_enemy(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [HENSCHEL]},
                                  'opp': {'cp': 20, 'support': [ENEMY]}})
        henschel = self.unit(gs, HENSCHEL)
        enemy = self.unit(gs, ENEMY, 'opp')
        out = m.run_deploy(actions, 'self', henschel)
        self.assertIsInstance(out, dict)
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['fought'], enemy.inst)
        self.assertTrue(any(row[0] == 'fight' for row in gs.log), '战斗走既有 fight 原语')
        if enemy.zone == 'support':
            self.assertEqual(enemy.damage, 4, '敌方单位承受 4 点伤害')
        else:
            self.assertIn(enemy.zone, ('discard', 'removed'), '4 伤打穿 4 防 ⇒ 被消灭')
        self.assertEqual(len(self.log_rows(gs)), 1)

    def test_run_deploy_zero_change_without_enemy(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [HENSCHEL]},
                                  'opp': {'cp': 20}})
        henschel = self.unit(gs, HENSCHEL)
        before = self.snapshot(gs, henschel)
        out = m.run_deploy(actions, 'self', henschel)
        self.assertTrue(out['ok'], out)
        self.assertIsNone(out['fought'])
        self.assertEqual(self.snapshot(gs, henschel), before)
        # 本体不在场 ⇒ None 零改动
        gs2, actions2 = self.arena({'self': {'cp': 20, 'hand': [HENSCHEL]},
                                    'opp': {'cp': 20, 'support': [ENEMY]}})
        self.assertIsNone(m.run_deploy(actions2, 'self', gs2.players['self'].hand[0]))


class PromotedTests(_Base):
    """`panzer_ib_vet`「升为老兵时，将 1 张「一号坦克 B 型」加入手牌。」"""

    def test_promoted_adds_named_card_to_hand(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [PANZER_VET]},
                                  'opp': {'cp': 20}})
        unit = self.unit(gs, PANZER_VET)
        hand_before = len(gs.players['self'].hand)
        out = m.on_promoted(actions, unit)
        self.assertIsInstance(out, dict)
        self.assertTrue(out['ok'], out)
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1)
        added = gs.players['self'].hand[-1]
        self.assertEqual(FACTS.get(added.card_id)['name'], m.NAMED_ADD_NAME)
        self.assertEqual(self.log_rows(gs)[0][1], 'promoted_add')

    def test_promoted_refuses_when_hand_full(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [PANZER_VET],
                                           'hand': [FRIENDLY] * 9}, 'opp': {'cp': 20}})
        unit = self.unit(gs, PANZER_VET)
        self.assertEqual(len(gs.players['self'].hand), int(HAND_LIMIT.value))
        before = (len(gs.log), len(gs.players['self'].hand))
        out = m.on_promoted(actions, unit)
        self.assertFalse(out['ok'], out)
        self.assertEqual(out['reason'], 'hand_full')
        self.assertEqual((len(gs.log), len(gs.players['self'].hand)), before)

    def test_promoted_zero_change_offboard(self):
        gs, actions = self.arena({'self': {'cp': 20, 'hand': [PANZER_VET]}, 'opp': {'cp': 20}})
        card = gs.players['self'].hand[0]
        before = (len(gs.log), len(gs.players['self'].hand))
        self.assertIsNone(m.on_promoted(actions, card))
        self.assertEqual((len(gs.log), len(gs.players['self'].hand)), before)


class KatyushaTests(_Base):
    """`stz5_katyusha`「本单位造成对战伤害时，将等量的「爆破」加入手中。」"""

    def test_katyusha_adds_blast_cards(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [KATYUSHA]}, 'opp': {'cp': 20}})
        out = m.on_damage_dealt(actions, 'self', 3)
        self.assertIsInstance(out, dict)
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['added_count'], 3)
        self.assertEqual(out['not_added'], 0)
        self.assertEqual([card.card_id for card in gs.players['self'].hand], ['blast'] * 3)
        self.assertEqual(self.log_rows(gs)[0][1], 'damage_dealt')

    def test_katyusha_truncates_at_hand_limit_and_records(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [KATYUSHA],
                                           'hand': [FRIENDLY] * 8}, 'opp': {'cp': 20}})
        out = m.on_damage_dealt(actions, 'self', 3)
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['added_count'], 1, '手牌上限 9 截断')
        self.assertEqual(out['not_added'], 2, '如实记录未加入的张数')
        self.assertEqual(len(gs.players['self'].hand), int(HAND_LIMIT.value))

    def test_katyusha_zero_change_without_observer_or_invalid_amount(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [FRIENDLY]}, 'opp': {'cp': 20}})
        plain = self.unit(gs, FRIENDLY)
        self.assert_zero_change(gs, plain, m.on_damage_dealt, actions, 'self', 2)
        gs2, actions2 = self.arena({'self': {'cp': 20, 'support': [KATYUSHA]}, 'opp': {'cp': 20}})
        watcher = self.unit(gs2, KATYUSHA)
        for bad in (0, -1, True, '2', 1.5, None):
            with self.subTest(amount=bad):
                self.assert_zero_change(gs2, watcher, m.on_damage_dealt, actions2, 'self', bad)


class BattlefieldTests(_Base):
    """`run_the_battlefield`「每个攻击力不小于 4 的友方单位随机触发一项…」"""

    def _setup(self):
        return self.arena({'self': {'cp': 5, 'support': [HENSCHEL, STURDY],
                                    'deck': [FRIENDLY, FRIENDLY, FRIENDLY]},
                           'opp': {'cp': 20}})

    def test_battlefield_triggers_for_each_high_attack_unit(self):
        gs, actions = self._setup()
        henschel = self.unit(gs, HENSCHEL)
        sturdy = self.unit(gs, STURDY)
        self.assertGreaterEqual(m._current_attack(gs, henschel), m.BATTLEFIELD_MIN_ATTACK)
        self.assertGreaterEqual(m._current_attack(gs, sturdy), m.BATTLEFIELD_MIN_ATTACK)
        cp_before = gs.players['self'].command_points
        hand_before = len(gs.players['self'].hand)
        out = m.run_the_battlefield(actions, 'self')
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['count'], 2, '两个攻≥4 友方单位各触发一次')
        options = [row['option'] for row in out['results']]
        self.assertEqual(len(options), 2)
        for option in options:
            self.assertIn(option, m.BATTLEFIELD_OPTIONS)
        cp_options = options.count('command_points')
        buff_options = options.count('buff')
        draw_options = options.count('draw')
        self.assertEqual(gs.players['self'].command_points, cp_before + 3 * cp_options)
        self.assertEqual(henschel.attack_delta + sturdy.attack_delta, 2 * buff_options)
        self.assertEqual(len(gs.players['self'].hand), hand_before + draw_options)
        self.assertEqual(self.log_rows(gs)[0][1], 'the_battlefield')

    def test_battlefield_is_seed_reproducible(self):
        picks = []
        for _ in range(2):
            gs, actions = self._setup()
            out = m.run_the_battlefield(actions, 'self')
            picks.append([row['option'] for row in out['results']])
        self.assertEqual(picks[0], picks[1], '同种子 ⇒ 同一组随机选项')

    def test_battlefield_zero_change_without_qualifying_units(self):
        gs, actions = self.arena({'self': {'cp': 5, 'support': [FRIENDLY],
                                           'deck': [FRIENDLY]}, 'opp': {'cp': 20}})
        unit = self.unit(gs, FRIENDLY)
        self.assertLess(m._current_attack(gs, unit), m.BATTLEFIELD_MIN_ATTACK)
        before = self.snapshot(gs, unit)
        out = m.run_the_battlefield(actions, 'self')
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['results'], [])
        self.assertEqual(self.snapshot(gs, unit), before)

    def test_battlefield_rejects_unknown_side(self):
        gs, actions = self._setup()
        self.assertFalse(m.run_the_battlefield(actions, 'nobody')['ok'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
