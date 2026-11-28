# -*- coding: utf-8 -*-
"""`effects_static_batch` 动态每帧求值接口的正反用例（轮 269 workerJ / 共享任务 task-10）。

上一轮（task-8）的 `apply` 是**一次性快照**：条件在 apply 时刻判定，之后来源移动/目标进出场都不会
重算。本轮补上**动态每帧求值**（供 `auras` 调用）：

  · `dynamic_mods(gs, side, source, target, spec=None)` → `{'attack','defense','cost','op_cost','keywords'}`
  · `dynamic_flags(gs, source, spec=None)` → 常驻禁制 flags（不在场 ⇒ `()`）
  · `dynamic_total(gs, side, target, spec_of=None)` → `(total, sources)`（把所有常驻来源合并）
  · `dynamic_reading(gs, side, target, spec_of=None)` → 本帧有效读数（既有消费者读数＋动态修正）
  · `standing_spec(gs, inst, spec=None)` / `on_board(gs, inst)` → 来源是否"常驻"

本文件证明：
  ①**契约**：纯函数（不写实例字段、不追加回执、不叠加）、`side` 校验、不在场/判不出/禁制类一律零修正；
  ②**逐卡复核**：上一轮 12 张真实卡用动态接口重算，读数与一次性 apply 的实测逐项对齐；
  ③**动态性**（≥2 张，实际 5 张）：来源移动／目标移动／目标面板变化／新单位进场／来源离场 ⇒
    读数随之变化（一次性 apply 做不到）；
  ④**差异清单**：动态语义与一次性 apply **不同**的牌文（指令类、一次性快照漏新进场单位、
    限制随离场失效）逐条钉住。

运行：`python -X utf8 tools/sim/test_effects_static_batch_dynamic.py`（unittest，零 skip）
本测试**只读**：不写台账/pin/JSON；`scratch/r269-workerJ.json` 由同一套夹具另行导出。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
from facts import FRONTLINE, HAND, SUPPORT, CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effects_static_batch as batch  # noqa: E402
from effects_static_batch import (apply, dynamic_flags, dynamic_mods,  # noqa: E402
                                  dynamic_reading, dynamic_total, on_board,
                                  parse, standing_spec)

FACTS = CardFacts()
ZERO = {'attack': 0, 'defense': 0, 'cost': 0, 'op_cost': 0, 'keywords': ()}

# 上一轮（task-8）12 张卡的**一次性 apply 实测增量**；本轮用动态接口逐项复核。
# 每项：(卡号, 期望 dynamic_mods 的字段, 观察对象说明)
ONESHOT_DELTAS = {
    'wolves_of_tuscany': {'attack': 2},        # 友方空军
    'm8_greyhound': {'attack': 1},             # 友方支援阵线单位
    '39_panzergrenadier': {'attack': 2},       # 自身（在前线）
    'brewster_f2a': {'attack': 1},             # 自身（在前线）
    'royal_west_kents': {'attack': 2, 'keywords': ('blitz',)},   # 其他友方守护单位
    '5th_medical_battalion': {'attack': 1},    # 其他友方单位
    'panzer_ivh_vet': {'keywords': ('blitz',)},                  # 攻击力≥4 的友方陆军
    'for_the_emperor': {},                     # 指令：动态零修正（差异，见 DifferenceTests）
    'campaign_trail': {},
    'out_of_the_sun': {},
}
RESTRICTION_CARDS = {'252nd_rifles_vet': ('无法被压制', '无法被抑制'),
                     'm4a1': ('无法被敌方指令指向',)}
SHAPE3_CLAUSE = '使所有敌方单位获得 -2 攻击力，直到回合结束。'


class Harness:
    def __init__(self, facts=None, seed=7):
        self.facts = facts or FACTS
        self.seed = seed

    def setup(self, spec):
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=self.seed)
        return gs, actions

    def put(self, gs, side, card_id, zone):
        inst = gs.new_instance(card_id, side, zone)
        if zone in (SUPPORT, FRONTLINE):
            gs.players[side].place(inst, zone)
        elif zone == HAND:
            gs.players[side].hand.append(inst)
        else:
            gs.players[side].discard.append(inst)
        return inst

    def unit(self, gs, side, card_id):
        for inst in gs.players[side].units_on_board():
            if inst is not None and inst.card_id == card_id:
                return inst
        raise AssertionError('场上没有 %s' % card_id)

    def move(self, gs, side, inst, zone):
        gs.players[side].remove_from_board(inst)
        index = gs.players[side].place(inst, zone)
        assert index is not None, '没格位'
        return inst

    def guard_card(self):
        for card_id, raw in self.facts.catalog.cards.items():
            if 'guard' in (raw.get('attributes') or ()):
                return card_id
        raise AssertionError('卡池里没有固有"守护"单位')

    def attack(self, gs, inst):
        stats = inst.current_stats(self.facts, gs)
        return stats['attack'] if isinstance(stats, dict) else stats[0]


class ContractTests(unittest.TestCase):
    """纯函数、side 校验、零修正分支。"""

    def setUp(self):
        self.h = Harness()

    def test_zero_for_missing_pieces(self):
        gs, _actions = self.h.setup({'self': {'frontline': ['brewster_f2a']}, 'opp': {}})
        source = self.h.unit(gs, 'self', 'brewster_f2a')
        self.assertEqual(dynamic_mods(gs, 'self', None, source), ZERO)
        self.assertEqual(dynamic_mods(gs, 'self', source, None), ZERO)
        self.assertEqual(dynamic_mods(gs, 'self', source, source), {'attack': 1, 'defense': 0,
                                                                   'cost': 0, 'op_cost': 0,
                                                                   'keywords': ()})
        # side 校验：被评估单位不属于该方 ⇒ 零
        self.assertEqual(dynamic_mods(gs, 'opp', source, source), ZERO)
        # 判不出静态 spec 的卡 ⇒ 零
        gs, _actions = self.h.setup({'self': {'support': ['1005th_rifles']}, 'opp': {}})
        plain = self.h.unit(gs, 'self', '1005th_rifles')
        self.assertEqual(dynamic_mods(gs, 'self', plain, plain), ZERO)
        self.assertEqual(dynamic_flags(gs, plain), ())

    def test_pure_function_no_side_effects(self):
        gs, _actions = self.h.setup({'self': {'frontline': ['wolves_of_tuscany'],
                                             'support': ['katalina']}, 'opp': {}})
        source = self.h.unit(gs, 'self', 'wolves_of_tuscany')
        air = self.h.unit(gs, 'self', 'katalina')

        def fingerprint():
            return (air.attack_delta, air.defense_delta, air.action_cost_delta, air.cost_delta,
                    tuple(sorted(air.granted_keywords)), tuple(sorted(air.protect_flags)),
                    hasattr(gs, 'static_batch_applied'), len(gs.log))

        before = fingerprint()
        first = dynamic_mods(gs, 'self', source, air)
        second = dynamic_mods(gs, 'self', source, air)
        third = dynamic_mods(gs, 'self', source, air)
        self.assertEqual(first, second)
        self.assertEqual(second, third, '重复调用不叠加')
        self.assertEqual(fingerprint(), before, '不写实例字段、不追加回执、不写 gs.log')

    def test_off_board_source_contributes_nothing(self):
        gs, _actions = self.h.setup({'self': {'frontline': ['wolves_of_tuscany'],
                                             'support': ['katalina']}, 'opp': {}})
        source = self.h.unit(gs, 'self', 'wolves_of_tuscany')
        air = self.h.unit(gs, 'self', 'katalina')
        self.assertTrue(on_board(gs, source))
        self.assertEqual(dynamic_mods(gs, 'self', source, air)['attack'], 2)
        gs.players['self'].remove_from_board(source)
        self.assertFalse(on_board(gs, source), 'remove_from_board 只清格位 ⇒ 必须自己判在不在场')
        self.assertIsNone(standing_spec(gs, source))
        self.assertEqual(dynamic_mods(gs, 'self', source, air), ZERO)

    def test_restriction_class_produces_no_numeric_mods(self):
        gs, _actions = self.h.setup({'self': {'support': ['252nd_rifles_vet']}, 'opp': {}})
        source = self.h.unit(gs, 'self', '252nd_rifles_vet')
        self.assertEqual(dynamic_mods(gs, 'self', source, source), ZERO)
        self.assertEqual(dynamic_flags(gs, source), ('无法被压制', '无法被抑制'))

    def test_explicit_spec_argument(self):
        spec = parse(SHAPE3_CLAUSE)
        gs, _actions = self.h.setup({'self': {'support': ['1005th_rifles']},
                                    'opp': {'support': ['1005th_rifles']}})
        source = self.h.unit(gs, 'self', '1005th_rifles')
        enemy = self.h.unit(gs, 'opp', '1005th_rifles')
        friendly = self.h.unit(gs, 'self', '1005th_rifles')
        self.assertEqual(dynamic_mods(gs, 'opp', source, enemy, spec=spec)['attack'], -2)
        self.assertEqual(dynamic_mods(gs, 'self', source, friendly, spec=spec)['attack'], 0,
                         '敌方减攻不上友方')
        self.assertEqual(dynamic_mods(gs, 'self', source, enemy, spec=spec)['attack'], 0,
                         'side 校验：被评估单位属 opp ⇒ 传给 self 时零修正')

    def test_total_and_reading_aggregate(self):
        gs, _actions = self.h.setup({'self': {'support': ['5th_medical_battalion',
                                                         'panzer_ivh_vet',
                                                         '14th_guard_rifles']}, 'opp': {}})
        target = self.h.unit(gs, 'self', '14th_guard_rifles')
        total, sources = dynamic_total(gs, 'self', target)
        self.assertEqual(total['attack'], 1, '5th_medical_battalion 的「其他友方 +1 攻击力」')
        self.assertEqual(total['keywords'], ('blitz',), 'panzer_ivh_vet 的闪击')
        self.assertEqual(sorted(row['card_id'] for row in sources),
                         ['5th_medical_battalion', 'panzer_ivh_vet'])
        reading = dynamic_reading(gs, 'self', target)
        self.assertEqual(reading['attack'], self.h.attack(gs, target) + 1)
        self.assertIn('blitz', reading['keywords'])
        self.assertEqual(reading['op_cost_delta'], target.action_cost_delta,
                         '没有行动费静态来源 ⇒ 不额外加')
        self.assertEqual(reading['mods'], total)


class PerCardDynamicTests(unittest.TestCase):
    """上一轮 12 张卡的动态读数复核（与一次性 apply 的实测增量对齐）。"""

    def setUp(self):
        self.h = Harness()

    def test_frontline_condition_cards(self):
        # wolves_of_tuscany：友方空军 +2；非空军与来源自身零
        gs, _actions = self.h.setup({'self': {'frontline': ['wolves_of_tuscany'],
                                             'support': ['katalina', '1005th_rifles']},
                                    'opp': {}})
        source = self.h.unit(gs, 'self', 'wolves_of_tuscany')
        air = self.h.unit(gs, 'self', 'katalina')
        ground = self.h.unit(gs, 'self', '1005th_rifles')
        self.assertEqual(dynamic_mods(gs, 'self', source, air)['attack'], 2)
        self.assertEqual(dynamic_mods(gs, 'self', source, ground), ZERO)
        self.assertEqual(dynamic_mods(gs, 'self', source, source), ZERO,
                         '「所有友方空军」不含来源自身')
        # m8_greyhound：友方支援阵线 +1；前线单位零
        gs, _actions = self.h.setup({'self': {'frontline': ['m8_greyhound', '1005th_rifles'],
                                             'support': ['102_grenadier']}, 'opp': {}})
        source = self.h.unit(gs, 'self', 'm8_greyhound')
        support_unit = self.h.unit(gs, 'self', '102_grenadier')
        frontline_unit = self.h.unit(gs, 'self', '1005th_rifles')
        self.assertEqual(dynamic_mods(gs, 'self', source, support_unit)['attack'], 1)
        self.assertEqual(dynamic_mods(gs, 'self', source, frontline_unit), ZERO)
        # 39_panzergrenadier / brewster_f2a：自身在前线时 +2／+1
        for card_id, gain in (('39_panzergrenadier', 2), ('brewster_f2a', 1)):
            with self.subTest(card_id=card_id):
                gs, _actions = self.h.setup({'self': {'frontline': [card_id]}, 'opp': {}})
                source = self.h.unit(gs, 'self', card_id)
                self.assertEqual(dynamic_mods(gs, 'self', source, source)['attack'], gain)

    def test_panel_aura_cards(self):
        guard_card = self.h.guard_card()
        gs, _actions = self.h.setup({'self': {'support': ['royal_west_kents', guard_card,
                                                         '1005th_rifles']}, 'opp': {}})
        source = self.h.unit(gs, 'self', 'royal_west_kents')
        guard_unit = self.h.unit(gs, 'self', guard_card)
        non_guard = self.h.unit(gs, 'self', '1005th_rifles')
        mods = dynamic_mods(gs, 'self', source, guard_unit)
        self.assertEqual((mods['attack'], mods['keywords']), (2, ('blitz',)))
        self.assertEqual(dynamic_mods(gs, 'self', source, non_guard), ZERO)
        self.assertEqual(dynamic_mods(gs, 'self', source, source), ZERO, '「其他」排除来源')
        # 5th_medical_battalion：其他友方 +1；来源零
        gs, _actions = self.h.setup({'self': {'support': ['5th_medical_battalion',
                                                         '1005th_rifles']}, 'opp': {}})
        source = self.h.unit(gs, 'self', '5th_medical_battalion')
        peer = self.h.unit(gs, 'self', '1005th_rifles')
        self.assertEqual(dynamic_mods(gs, 'self', source, peer)['attack'], 1)
        self.assertEqual(dynamic_mods(gs, 'self', source, source), ZERO)
        # panzer_ivh_vet：攻击力≥4 的友方陆军获闪击；攻击力<4 零
        gs, _actions = self.h.setup({'self': {'support': ['panzer_ivh_vet',
                                                         '14th_guard_rifles',
                                                         '102_grenadier']}, 'opp': {}})
        source = self.h.unit(gs, 'self', 'panzer_ivh_vet')
        strong = self.h.unit(gs, 'self', '14th_guard_rifles')
        weak = self.h.unit(gs, 'self', '102_grenadier')
        self.assertEqual(dynamic_mods(gs, 'self', source, strong)['keywords'], ('blitz',))
        self.assertEqual(dynamic_mods(gs, 'self', source, weak), ZERO)

    def test_enemy_attack_down_shape(self):
        spec = parse(SHAPE3_CLAUSE)
        gs, _actions = self.h.setup({'self': {'support': ['1005th_rifles']},
                                    'opp': {'support': ['1005th_rifles', '102_grenadier']}})
        source = self.h.unit(gs, 'self', '1005th_rifles')
        for enemy in [unit for unit in gs.players['opp'].support if unit is not None]:
            with self.subTest(enemy=enemy.card_id):
                self.assertEqual(dynamic_mods(gs, 'opp', source, enemy, spec=spec)['attack'], -2)
        # 反例：同一条规则对友方单位零修正
        friendly = self.h.unit(gs, 'self', '1005th_rifles')
        self.assertEqual(dynamic_mods(gs, 'self', source, friendly, spec=spec), ZERO)

    def test_restriction_cards_dynamic_flags(self):
        for card_id, flags in RESTRICTION_CARDS.items():
            with self.subTest(card_id=card_id):
                gs, _actions = self.h.setup({'self': {'support': [card_id, '1005th_rifles']},
                                            'opp': {}})
                source = self.h.unit(gs, 'self', card_id)
                peer = self.h.unit(gs, 'self', '1005th_rifles')
                self.assertEqual(dynamic_flags(gs, source), flags)
                self.assertEqual(dynamic_flags(gs, peer), (), '同场景其它单位不受限')

    def test_order_cards_are_not_standing_sources(self):
        # 目标单位要满足各指令的筛选（日本／全体／空军），否则一次性 apply 也会空
        targets = {'for_the_emperor': 'e13a_jake', 'campaign_trail': '102_grenadier',
                   'out_of_the_sun': 'katalina'}
        for card_id, target_card in targets.items():
            with self.subTest(card_id=card_id):
                gs, actions = self.h.setup({'self': {'cp': 10, 'support': [target_card]},
                                            'opp': {}})
                order = self.h.put(gs, 'self', card_id, HAND)
                target = self.h.unit(gs, 'self', target_card)
                self.assertEqual(dynamic_mods(gs, 'self', order, target), ZERO,
                                 '指令不是常驻来源（效果由打出时的一次性 apply 负责）')
                self.assertIsNone(standing_spec(gs, order))
                receipt = apply(actions, 'self', order)
                self.assertTrue(receipt['ok'], receipt)
                self.assertNotEqual(receipt['applied'], [], '一次性 apply 仍然生效（差异清单）')


class DynamicChangeTests(unittest.TestCase):
    """≥2 张"场面变化 ⇒ 读数随之变化"的动态用例（一次性 apply 做不到）。"""

    def setUp(self):
        self.h = Harness()

    def test_source_moves_off_frontline_loses_aura(self):
        gs, _actions = self.h.setup({'self': {'frontline': ['wolves_of_tuscany'],
                                             'support': ['katalina']}, 'opp': {}})
        source = self.h.unit(gs, 'self', 'wolves_of_tuscany')
        air = self.h.unit(gs, 'self', 'katalina')
        self.assertEqual(dynamic_mods(gs, 'self', source, air)['attack'], 2)
        self.h.move(gs, 'self', source, SUPPORT)
        self.assertEqual(dynamic_mods(gs, 'self', source, air), ZERO, '来源离开前线 ⇒ 光环消失')
        self.assertEqual(dynamic_reading(gs, 'self', air)['attack'], self.h.attack(gs, air),
                         '动态读数回落到基础值')
        self.h.move(gs, 'self', source, FRONTLINE)
        self.assertEqual(dynamic_mods(gs, 'self', source, air)['attack'], 2, '再上前线 ⇒ 恢复')

    def test_target_moves_between_lanes(self):
        gs, _actions = self.h.setup({'self': {'frontline': ['m8_greyhound'],
                                             'support': ['102_grenadier']}, 'opp': {}})
        source = self.h.unit(gs, 'self', 'm8_greyhound')
        target = self.h.unit(gs, 'self', '102_grenadier')
        self.assertEqual(dynamic_mods(gs, 'self', source, target)['attack'], 1)
        self.h.move(gs, 'self', target, FRONTLINE)
        self.assertEqual(dynamic_mods(gs, 'self', source, target), ZERO,
                         '目标离开支援阵线 ⇒ 该光环不再覆盖它')
        self.h.move(gs, 'self', target, SUPPORT)
        self.assertEqual(dynamic_mods(gs, 'self', source, target)['attack'], 1)

    def test_target_panel_change_flips_attack_threshold(self):
        gs, _actions = self.h.setup({'self': {'support': ['panzer_ivh_vet',
                                                         '102_grenadier']}, 'opp': {}})
        source = self.h.unit(gs, 'self', 'panzer_ivh_vet')
        weak = self.h.unit(gs, 'self', '102_grenadier')
        self.assertEqual(dynamic_mods(gs, 'self', source, weak), ZERO, '攻击力 1 < 4')
        weak.attack_delta += 3                     # 另一层给了 +3 攻击力
        self.assertEqual(dynamic_mods(gs, 'self', source, weak)['keywords'], ('blitz',),
                         '面板跨过门槛 ⇒ 闪击动态出现')
        weak.attack_delta -= 3
        self.assertEqual(dynamic_mods(gs, 'self', source, weak), ZERO, '回落 ⇒ 闪击消失')

    def test_new_unit_entering_board_gets_aura(self):
        """一次性 apply 只写当时在场的单位；动态接口对新进场单位照样生效。"""
        gs, actions = self.h.setup({'self': {'frontline': ['wolves_of_tuscany'],
                                            'support': ['katalina']}, 'opp': {}})
        source = self.h.unit(gs, 'self', 'wolves_of_tuscany')
        first_air = self.h.unit(gs, 'self', 'katalina')
        apply(actions, 'self', source)             # 一次性快照
        newcomer = self.h.put(gs, 'self', 'katalina', SUPPORT)   # 后进场
        self.assertEqual(newcomer.attack_delta, 0, '一次性 apply 没覆盖新进场单位')
        self.assertEqual(dynamic_mods(gs, 'self', source, newcomer)['attack'], 2,
                         '动态接口覆盖新进场单位')
        self.assertEqual(dynamic_mods(gs, 'self', source, first_air)['attack'], 2)
        # 一次性 apply + 动态接口若同时挂上去会重复计数 ⇒ 这是 Lead 合并时必须二选一的点
        legacy = first_air.attack_delta
        self.assertEqual(legacy, 2, '一次性 apply 已写 2')
        self.assertEqual(legacy + dynamic_mods(gs, 'self', source, first_air)['attack'], 4,
                         '同时启用＝双重计数；合并时只能用一种（差异清单）')

    def test_restriction_expires_when_source_leaves_board(self):
        gs, _actions = self.h.setup({'self': {'support': ['252nd_rifles_vet']}, 'opp': {}})
        source = self.h.unit(gs, 'self', '252nd_rifles_vet')
        self.assertEqual(dynamic_flags(gs, source), ('无法被压制', '无法被抑制'))
        gs.players['self'].remove_from_board(source)
        self.assertEqual(dynamic_flags(gs, source), (), '来源离场 ⇒ 常驻禁制失效（动态语义）')


class DifferenceTests(unittest.TestCase):
    """动态语义与一次性 apply **不同**的牌文（如实列出，测试钉住）。"""

    def setUp(self):
        self.h = Harness()

    def test_orders_are_one_shot_not_standing(self):
        targets = {'for_the_emperor': 'e13a_jake', 'campaign_trail': '102_grenadier',
                   'out_of_the_sun': 'katalina'}
        for card_id, target_card in targets.items():
            with self.subTest(card_id=card_id):
                gs, actions = self.h.setup({'self': {'cp': 10, 'support': [target_card]},
                                            'opp': {}})
                order = self.h.put(gs, 'self', card_id, HAND)
                target = self.h.unit(gs, 'self', target_card)
                self.assertEqual(dynamic_mods(gs, 'self', order, target), ZERO)
                receipt = apply(actions, 'self', order)
                self.assertTrue(receipt['ok'])
                self.assertTrue(receipt['applied'], '指令靠一次性 apply 生效')

    def test_snapshot_misses_later_entrants_but_dynamic_does_not(self):
        gs, actions = self.h.setup({'self': {'support': ['5th_medical_battalion',
                                                         '1005th_rifles']}, 'opp': {}})
        source = self.h.unit(gs, 'self', '5th_medical_battalion')
        apply(actions, 'self', source)
        late = self.h.put(gs, 'self', '102_grenadier', SUPPORT)
        self.assertEqual(late.attack_delta, 0)
        self.assertEqual(dynamic_mods(gs, 'self', source, late)['attack'], 1)

    def test_conditional_aura_is_evaluated_each_frame(self):
        """一次性 apply 把"当时满足条件"的结果写死；动态语义每帧重判条件。"""
        gs, actions = self.h.setup({'self': {'frontline': ['brewster_f2a']}, 'opp': {}})
        source = self.h.unit(gs, 'self', 'brewster_f2a')
        apply(actions, 'self', source)
        self.assertEqual(source.attack_delta, 1)
        self.h.move(gs, 'self', source, SUPPORT)
        self.assertEqual(source.attack_delta, 1, '一次性快照撤不回来')
        self.assertEqual(dynamic_mods(gs, 'self', source, source), ZERO, '动态语义已归零（差异）')


class RegressionOfPreviousRoundTests(unittest.TestCase):
    """本轮的模块改动不得改变上一轮 `parse`/`apply` 的语义。"""

    def setUp(self):
        self.h = Harness()

    def test_parse_and_apply_unchanged(self):
        gs, actions = self.h.setup({'self': {'frontline': ['brewster_f2a']}, 'opp': {}})
        source = self.h.unit(gs, 'self', 'brewster_f2a')
        self.assertEqual(parse(FACTS.get('brewster_f2a')['effect'])['class'],
                         'frontline_condition')
        receipt = apply(actions, 'self', source)
        self.assertTrue(receipt['ok'])
        self.assertEqual(source.attack_delta, 1)
        self.assertEqual(len(gs.static_batch_applied), 1)
        # 动态接口不污染一次性回执
        dynamic_mods(gs, 'self', source, source)
        self.assertEqual(len(gs.static_batch_applied), 1)

    def test_oneshot_deltas_table_matches_dynamic(self):
        """表驱动：上一轮记录的增量 × 动态接口逐项一致（③/⑤ 另行说明）。"""
        world = {
            'wolves_of_tuscany': ('katalina', 'self'),
            'm8_greyhound': ('102_grenadier', 'self'),
            '39_panzergrenadier': ('39_panzergrenadier', 'self'),
            'brewster_f2a': ('brewster_f2a', 'self'),
            'royal_west_kents': (None, 'self'),
            '5th_medical_battalion': ('1005th_rifles', 'self'),
            'panzer_ivh_vet': ('14th_guard_rifles', 'self'),
        }
        for card_id, (target_card, side) in world.items():
            with self.subTest(card_id=card_id):
                if card_id == 'royal_west_kents':
                    guard_card = self.h.guard_card()
                    gs, _actions = self.h.setup({'self': {'support': [card_id, guard_card]},
                                                'opp': {}})
                    target_card = guard_card
                elif card_id == 'wolves_of_tuscany':
                    gs, _actions = self.h.setup({'self': {'frontline': [card_id],
                                                         'support': [target_card]}, 'opp': {}})
                elif card_id == 'm8_greyhound':
                    gs, _actions = self.h.setup({'self': {'frontline': [card_id],
                                                         'support': [target_card]}, 'opp': {}})
                elif card_id in ('39_panzergrenadier', 'brewster_f2a'):
                    gs, _actions = self.h.setup({'self': {'frontline': [card_id]}, 'opp': {}})
                else:
                    gs, _actions = self.h.setup({'self': {'support': [card_id, target_card]},
                                                 'opp': {}})
                source = self.h.unit(gs, 'self', card_id)
                target = self.h.unit(gs, 'self', target_card)
                mods = dynamic_mods(gs, side, source, target)
                expected = ONESHOT_DELTAS[card_id]
                for field in ('attack', 'defense', 'cost', 'op_cost'):
                    self.assertEqual(mods[field], expected.get(field, 0),
                                     '%s.%s' % (card_id, field))
                self.assertEqual(mods['keywords'], tuple(expected.get('keywords', ())),
                                 '%s.keywords' % card_id)


if __name__ == '__main__':
    unittest.main(verbosity=2)
