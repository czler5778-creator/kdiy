"""`damage_state_family_round3` 的正反用例（task-22：受伤/消灭/修复第二批）。

覆盖 4 张卡（`su100`／`43e_rgiment_motoris`／`sapporo_regiment`／`winter_regiment`）：
  · 每卡 **1 个正例**（状态真的变：+4 攻击力读数／完全修复 damage 归零＋Mutation／+1+1＋随机词条）；
  · 每卡 **1 个反例**（非本体／条件不成立 ⇒ None 且零改动）；
  · **≥2 条「未命中零改动」**（完整快照：面板增量＋damage＋授予/剥夺词条＋gs.log 长度＋mutations 长度）；
  · 额外覆盖：**真实格位**（伪造 `inst.zone` 也不影响判定）、纯函数无副作用、随机走引擎种子源（可复现）。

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

import combat_keywords                                  # noqa: E402
import damage_state_family_round3 as m                  # noqa: E402
from actions import Actions                             # noqa: E402
from facts import CardFacts, DISCARD, HAND, SUPPORT     # noqa: E402
from scenario import build_state                        # noqa: E402
from triggers import RuleRegistry                       # noqa: E402

FACTS = CardFacts()

SU100 = 'su100'
MOTORIS = '43e_rgiment_motoris'
SAPPORO = 'sapporo_regiment'
WINTER = 'winter_regiment'
PLAIN = '102nd_rifles'                                  # 普通单位（反例靶子／离场单位）
ORDER_CARD = 'production_order'                         # 非单位（「单位」筛选的反例）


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
        """零改动判据：面板＋伤害＋词条＋日志＋mutation。"""
        return {
            'attack_delta': inst.attack_delta,
            'defense_delta': inst.defense_delta,
            'damage': inst.damage,
            'granted': sorted(getattr(inst, 'granted_keywords', ()) or ()),
            'removed': sorted(getattr(inst, 'removed_keywords', ()) or ()),
            'log_len': len(gs.log),
            'mutations': len(self.actions.mutations) if self.actions is not None else -1,
        }

    def assert_zero_change(self, gs, inst, call, *args, **kwargs):
        before = self.snapshot(gs, inst)
        out = call(*args, **kwargs)
        self.assertIsNone(out, '未命中必须返回 None：%r' % (out,))
        self.assertEqual(self.snapshot(gs, inst), before, '未命中必须零改动')
        return out

    @staticmethod
    def mutation_kinds(actions):
        return [getattr(row, 'kind', None) for row in actions.mutations]


class ModuleContractTests(_Base):
    def test_required_functions_are_exposed(self):
        for name in ('attack_bonus', 'on_mobilization_lost',
                     'on_unit_left_without_destroy', 'on_seize'):
            self.assertTrue(callable(getattr(m, name, None)), name)

    def test_shapes_match_the_real_card_texts(self):
        self.assertEqual(m.SHAPE_SU100, FACTS.get(SU100)['effect'])
        self.assertEqual(m.SHAPE_MOBILIZE, FACTS.get(MOTORIS)['effect'])
        self.assertEqual(m.SHAPE_SAPPORO, FACTS.get(SAPPORO)['effect'])
        self.assertEqual(m.SHAPE_WINTER, FACTS.get(WINTER)['effect'])

    def test_assumptions_document_the_unverified_points(self):
        blob = ' '.join(m.ASSUMPTIONS)
        self.assertIn('动员', blob)
        self.assertIn('收缴', blob)
        self.assertIn('真实格位', blob)


class AttackBonusTests(_Base):
    """`su100`「受伤时具有 +4 攻击力。」（纯函数）"""

    def test_su100_gives_four_when_damaged_and_writes_nothing(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [SU100]}, 'opp': {'cp': 20}})
        unit = self.unit(gs, SU100)
        unit.damage = 2
        before = self.snapshot(gs, unit)
        self.assertEqual(m.attack_bonus(gs, unit), 4)
        self.assertEqual(self.snapshot(gs, unit), before, '纯函数：不得写状态/日志/mutation')

    def test_su100_is_zero_when_undamaged(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [SU100]}, 'opp': {'cp': 20}})
        unit = self.unit(gs, SU100)
        self.assertEqual(unit.damage, 0)
        self.assertEqual(m.attack_bonus(gs, unit), 0)

    def test_su100_is_zero_for_other_cards_offboard_or_inhibited(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [SU100, PLAIN],
                                           'hand': [SU100]}, 'opp': {'cp': 20}})
        other = self.unit(gs, PLAIN)
        other.damage = 3
        self.assertEqual(m.attack_bonus(gs, other), 0, '非该卡')
        hand_card = gs.players['self'].hand[0]
        hand_card.damage = 3
        self.assertEqual(m.attack_bonus(gs, hand_card), 0, '不在场（真实格位）')
        self.assertEqual(m.attack_bonus(gs, None), 0)
        self.assertEqual(m.attack_bonus(None, other), 0)
        on_board = self.unit(gs, SU100)
        on_board.damage = 3
        on_board.inhibit()
        self.assertEqual(m.attack_bonus(gs, on_board), 0, '被抑制 ⇒ 能力被抹掉')


class MobilizationLostTests(_Base):
    """`43e_rgiment_motoris`「本单位失去动员时，完全修复所有友方单位。」"""

    def test_motoris_repairs_every_friendly_unit(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [MOTORIS, PLAIN]},
                                  'opp': {'cp': 20, 'support': [PLAIN]}})
        motoris = self.unit(gs, MOTORIS)
        friend = self.unit(gs, PLAIN, 'self')
        enemy = self.unit(gs, PLAIN, 'opp')
        motoris.damage = 2
        friend.damage = 1
        enemy.damage = 5
        motoris.removed_keywords.add('mobilize')                # 失去动员（既有词条失去标记）
        out = m.on_mobilization_lost(actions, 'self', motoris)
        self.assertIsInstance(out, dict)
        self.assertTrue(out['ok'], out)
        self.assertEqual(motoris.damage, 0, '本体也被完全修复（所有友方单位）')
        self.assertEqual(friend.damage, 0)
        self.assertEqual(enemy.damage, 5, '敌方不在「友方单位」范围')
        self.assertEqual(out['count'], 2)
        self.assertIn('repair', self.mutation_kinds(actions), '完全修复必须留 Mutation')
        log_rows = [row for row in gs.log if row[0] == m.LOG_KIND]
        self.assertEqual(len(log_rows), 1, '命中只写一行日志')
        self.assertEqual(log_rows[0][1], 'mobilization_lost')

    def test_motoris_refuses_when_mobilization_is_still_there(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [MOTORIS, PLAIN]},
                                  'opp': {'cp': 20}})
        motoris = self.unit(gs, MOTORIS)
        motoris.damage = 2
        self.assertIn('mobilize', FACTS.effective_attributes(motoris), '夹具前提：动员还在')
        self.assert_zero_change(gs, motoris, m.on_mobilization_lost, actions, 'self', motoris)
        self.assertEqual(motoris.damage, 2, '未命中不得修复')

    def test_motoris_refuses_other_side_and_offboard(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [MOTORIS]},
                                  'opp': {'cp': 20, 'support': [PLAIN]}})
        other = self.unit(gs, PLAIN, 'opp')
        other.damage = 1
        # opp 侧没有本体 ⇒ 未命中、零改动
        before = self.snapshot(gs, other)
        self.assertIsNone(m.on_mobilization_lost(actions, 'opp', other))
        self.assertEqual(self.snapshot(gs, other), before)
        # 本体在手牌（真实格位不在场）⇒ 未命中
        gs2, actions2 = self.arena({'self': {'cp': 20, 'hand': [MOTORIS]}, 'opp': {'cp': 20}})
        card = gs2.players['self'].hand[0]
        card.removed_keywords.add('mobilize')
        before2 = (len(gs2.log), len(actions2.mutations))
        self.assertIsNone(m.on_mobilization_lost(actions2, 'self', card))
        self.assertEqual((len(gs2.log), len(actions2.mutations)), before2)


class LeftWithoutDestroyTests(_Base):
    """`sapporo_regiment`「单位不因消灭离开战场时，本单位获得 +1+1 和 1 个随机对战词条。」"""

    def _setup(self, hand=(), support=(SAPPORO,)):
        return self.arena({'self': {'cp': 20, 'support': list(support), 'hand': list(hand)},
                           'opp': {'cp': 20}})

    def test_sapporo_buffs_and_grants_one_combat_keyword(self):
        gs, actions = self._setup(hand=[PLAIN])
        sapporo = self.unit(gs, SAPPORO)
        leaver = gs.players['self'].hand[0]
        out = m.on_unit_left_without_destroy(actions, 'self', leaver)
        self.assertIsInstance(out, dict)
        self.assertTrue(out['ok'], out)
        self.assertEqual((sapporo.attack_delta, sapporo.defense_delta), (1, 1))
        self.assertIn(out['picked'], combat_keywords.KEYWORDS, '词条池＝官方 7 个对战词条')
        granted = set(sapporo.granted_keywords)
        if out['applied']:
            base = 'heavyArmor' if out['picked'] == 'heavyArmor' else out['picked']
            self.assertTrue(any(key == base or key.startswith(base) for key in granted),
                            '必须真的授予：%s / %s' % (out['picked'], granted))
        else:
            self.assertTrue(out['duplicate'])
        log_rows = [row for row in gs.log if row[0] == m.LOG_KIND]
        self.assertEqual(len(log_rows), 1)
        self.assertEqual(log_rows[0][1], 'left_without_destroy')

    def test_sapporo_random_keyword_is_seed_reproducible(self):
        picks = []
        for _ in range(2):
            gs, actions = self._setup(hand=[PLAIN])
            leaver = gs.players['self'].hand[0]
            out = m.on_unit_left_without_destroy(actions, 'self', leaver)
            picks.append(out['picked'])
        self.assertEqual(picks[0], picks[1], '同种子（引擎 deck.rng=0）必须抽出同一个词条')

    def test_sapporo_refuses_destroyed_left_unit(self):
        """进了弃牌区＝因消灭离场 ⇒ 不触发（零改动）。"""
        gs, actions = self._setup(hand=[PLAIN])
        sapporo = self.unit(gs, SAPPORO)
        destroyed = gs.players['self'].hand.pop(0)     # 真实格位搬到弃牌区
        gs.players['self'].discard.append(destroyed)
        self.assertIn(destroyed, gs.players['self'].discard, '夹具：真实位置＝弃牌区')
        self.assert_zero_change(gs, sapporo, m.on_unit_left_without_destroy, actions,
                                'self', destroyed)
        self.assertEqual((sapporo.attack_delta, sapporo.defense_delta), (0, 0))

    def test_sapporo_refuses_unit_still_on_board_and_non_units(self):
        gs, actions = self._setup(hand=[ORDER_CARD], support=(SAPPORO, PLAIN))
        sapporo = self.unit(gs, SAPPORO)
        stayer = self.unit(gs, PLAIN)
        # 仍在场（别的单位、以及本体自己）⇒ 不是「离开战场」
        self.assert_zero_change(gs, sapporo, m.on_unit_left_without_destroy, actions,
                                'self', stayer)
        self.assert_zero_change(gs, sapporo, m.on_unit_left_without_destroy, actions,
                                'self', sapporo)
        # 非单位（指令牌）在手牌 ⇒ 「单位」筛选不命中
        order_in_hand = gs.players['self'].hand[0]
        self.assert_zero_change(gs, sapporo, m.on_unit_left_without_destroy, actions,
                                'self', order_in_hand)

    def test_sapporo_refuses_when_absent_from_that_side(self):
        gs, actions = self.arena({'self': {'cp': 20, 'hand': [PLAIN]},
                                  'opp': {'cp': 20, 'hand': [PLAIN]}})
        leaver = gs.players['self'].hand[0]
        before = (len(gs.log), len(actions.mutations))
        self.assertIsNone(m.on_unit_left_without_destroy(actions, 'self', leaver))
        self.assertEqual((len(gs.log), len(actions.mutations)), before)


class SeizeRepairTests(_Base):
    """`winter_regiment`「本单位收缴单位时，完全修复本单位。」"""

    def test_winter_fully_repairs_itself(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [WINTER]}, 'opp': {'cp': 20}})
        unit = self.unit(gs, WINTER)
        self.assertIn('salvage', FACTS.effective_attributes(unit), '夹具前提：卡池属性 salvage')
        unit.damage = 3
        out = m.on_seize(actions, 'self', unit)
        self.assertIsInstance(out, dict)
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['healed'], 3)
        self.assertEqual(unit.damage, 0, '完全修复：damage 归零')
        self.assertIn('repair', self.mutation_kinds(actions), '完全修复必须留 Mutation')
        self.assertEqual(len([r for r in gs.log if r[0] == m.LOG_KIND]), 1)

    def test_winter_refuses_without_seize_keyword(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [WINTER]}, 'opp': {'cp': 20}})
        unit = self.unit(gs, WINTER)
        unit.damage = 2
        unit.removed_keywords.add('salvage')                    # 失去收缴
        self.assert_zero_change(gs, unit, m.on_seize, actions, 'self', unit)
        self.assertEqual(unit.damage, 2)

    def test_winter_refuses_offboard_and_is_noop_when_undamaged(self):
        gs, actions = self.arena({'self': {'cp': 20, 'hand': [WINTER]}, 'opp': {'cp': 20}})
        card = gs.players['self'].hand[0]
        before = (len(gs.log), len(actions.mutations))
        self.assertIsNone(m.on_seize(actions, 'self', card))
        self.assertEqual((len(gs.log), len(actions.mutations)), before)
        # 未受伤时触发是「命中但无需修复」：写一行日志、**不**留 repair mutation
        gs2, actions2 = self.arena({'self': {'cp': 20, 'support': [WINTER]}, 'opp': {'cp': 20}})
        unit = self.unit(gs2, WINTER)
        out = m.on_seize(actions2, 'self', unit)
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['healed'], 0)
        self.assertNotIn('repair', self.mutation_kinds(actions2))


class RealLocationTests(_Base):
    """「真实格位」纪律：伪造 `inst.zone` 不得影响判定。"""

    def test_stale_zone_on_board_is_still_on_board(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [SU100, SAPPORO]},
                                  'opp': {'cp': 20}})
        su = self.unit(gs, SU100)
        su.damage = 1
        su.zone = HAND                                # 伪造
        self.assertEqual(m.attack_bonus(gs, su), 4, '真实格位是战场 ⇒ 仍算在场')
        sapporo = self.unit(gs, SAPPORO)
        leaver = gs.players['self'].hand[0] if gs.players['self'].hand else None
        self.assertIsNone(leaver)
        self.assertTrue(m.attack_bonus(gs, sapporo) == 0)

    def test_stale_zone_in_hand_is_not_on_board(self):
        gs, actions = self.arena({'self': {'cp': 20, 'hand': [SU100, MOTORIS]},
                                  'opp': {'cp': 20}})
        su = gs.players['self'].hand[0]
        su.damage = 2
        su.zone = SUPPORT                             # 伪造
        self.assertEqual(m.attack_bonus(gs, su), 0, '真实格位是手牌 ⇒ 不算在场')
        motoris = gs.players['self'].hand[1]
        motoris.removed_keywords.add('mobilize')
        before = (len(gs.log), len(actions.mutations))
        self.assertIsNone(m.on_mobilization_lost(actions, 'self', motoris))
        self.assertEqual((len(gs.log), len(actions.mutations)), before)


class CrossCardIsolationTests(_Base):
    """四个观察者互不相认（不得靠调用方门控）。"""

    def test_each_function_ignores_the_other_three_cards(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': [SU100, MOTORIS, SAPPORO, WINTER],
                                           'hand': [PLAIN]},
                                  'opp': {'cp': 20, 'support': [PLAIN]}})
        su = self.unit(gs, SU100)
        motoris = self.unit(gs, MOTORIS)
        sapporo = self.unit(gs, SAPPORO)
        winter = self.unit(gs, WINTER)
        su.damage = 2
        motoris.removed_keywords.add('mobilize')
        winter.damage = 2
        leaver = gs.players['self'].hand[0]
        self.assertEqual(m.attack_bonus(gs, motoris), 0)
        # 传「非本体 + 该方有本体」时按设计会走 side 回退（本体在场即命中）——
        # 这里用**没有本体的那方**验证互不相认（零改动）
        self.assertIsNone(m.on_mobilization_lost(actions, 'opp', None))
        self.assertIsNone(m.on_seize(actions, 'opp', None))
        # 三个本体各自的命中：只改自己该改的字段（互不串场）
        healed = m.on_mobilization_lost(actions, 'self', motoris)
        self.assertTrue(healed['ok'], healed)
        self.assertEqual(su.damage, 0, '「所有友方单位」包含 su100（设计如此）')
        self.assertEqual(winter.damage, 0, '同一次修复也覆盖 winter')
        seized = m.on_seize(actions, 'self', winter)
        self.assertTrue(seized['ok'], seized)
        self.assertEqual(seized['healed'], 0, '已被上面修好 ⇒ 本次无需再修')
        left = m.on_unit_left_without_destroy(actions, 'self', leaver)
        self.assertTrue(left['ok'], left)
        self.assertEqual((sapporo.attack_delta, sapporo.defense_delta), (1, 1))


if __name__ == '__main__':
    unittest.main(verbosity=2)
