# -*- coding: utf-8 -*-
"""`residual_family_f` 的自测（共享任务 task-38）。

覆盖：4 张卡 × 1 正例 + 1 反例；另加 ≥2 条"未命中／本体不在场 ⇒ 零改动"；再钉住纪律：
  · observer 自判本体/在场（真实格位；`remove_from_board` 只清格位）；
  · 纯函数（multiplier／blocked）零副作用、不写 log；事件入口命中才写一行；
  · `b26_marauder` 的重放带 repeat 标记（防递归）；`35th_mountain_rifles` 每实例只复活一次；
  · 代码里不得构造 `CardFacts()`（性能纪律，ast 断言）。

运行：`python -X utf8 tools/sim/test_sim_residual_family_f.py`
"""
import ast
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions, Event  # noqa: E402
from deck import Deck  # noqa: E402
from facts import HAND, SUPPORT, CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import residual_family_f as layer  # noqa: E402
from residual_family_f import (deploy_trigger_multiplier,  # noqa: E402
                              deploy_triggers_blocked, on_deploy_trigger,
                              on_friendly_deploy_trigger, on_mobilization_lost,
                              on_removed_from_deck)

FACTS = CardFacts()
GROUND_UNIT = '1005th_rifles'
OTHER_UNIT = '102_grenadier'
MOUNTAIN = '35th_mountain_rifles'
B26 = 'b26_marauder'
PE2FT = 'petlyakov_pe2ft'
FORTY_THREE = '43e_rgiment_motoris'


class Harness:
    def __init__(self, seed=7):
        self.seed = seed

    def setup(self, spec):
        gs = build_state(FACTS, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=self.seed)
        return gs, actions

    def put(self, gs, side, card_id, zone=SUPPORT):
        inst = gs.new_instance(card_id, side, zone)
        if zone == SUPPORT:
            gs.players[side].place(inst, zone)
        elif zone == HAND:
            gs.players[side].hand.append(inst)
        elif zone == 'deck':
            gs.players[side].deck.append(inst)
        else:
            gs.players[side].discard.append(inst)
        return inst

    def log_lines(self, gs, kind=layer.LOG_KIND):
        return [row for row in gs.log if row and row[0] == kind]

    def snapshot(self, gs):
        out = {}
        for side, player in gs.players.items():
            out[side] = {
                'hand': [card.card_id for card in player.hand],
                'deck': [card.card_id for card in player.deck],
                'discard': [card.card_id for card in player.discard],
                'support': [(unit.card_id, unit.damage) if unit is not None else None
                            for unit in player.support],
                'frontline': [(unit.card_id, unit.damage) if unit is not None else None
                              for unit in player.frontline],
            }
        out['log'] = len(gs.log)
        return out


class B26MultiplierTests(unittest.TestCase):
    """b26_marauder：友方非指向部署触发两次。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_multiplier_two_when_on_board(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [B26]}, 'opp': {}})
        self.assertEqual(deploy_trigger_multiplier(gs, 'self'), 2,
                         '本体在场且无指向证据 ⇒ 2')
        self.assertEqual(deploy_trigger_multiplier(
            gs, 'self', {'kind': 'unit_deployed'}), 2, '事件型 trigger 无指向 ⇒ 2')

    def test_negative_targeted_trigger_and_absent_observer(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [B26]}, 'opp': {}})
        self.assertEqual(deploy_trigger_multiplier(
            gs, 'self', {'kind': 'unit_deployed', 'requires_target': True}), 1,
            '指向型触发 ⇒ 1')
        self.assertEqual(deploy_trigger_multiplier(
            gs, 'self', ('head', 'kind', {'requires_target': True})), 1,
            'plan 三元组的 params 带指向 ⇒ 1')
        gs2, _ = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        self.assertEqual(deploy_trigger_multiplier(gs2, 'self'), 1, '本体不在场 ⇒ 1')
        # 本体在格位上被清掉 ⇒ 不再翻倍
        observer = gs.players['self'].support[0]
        gs.players['self'].remove_from_board(observer)
        self.assertEqual(deploy_trigger_multiplier(gs, 'self'), 1, '本体离线 ⇒ 1')

    def test_pure_function_no_side_effects(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [B26]}, 'opp': {}})
        before = self.h.snapshot(gs)
        for _ in range(3):
            deploy_trigger_multiplier(gs, 'self')
        self.assertEqual(self.h.snapshot(gs), before, '纯函数零副作用')
        self.assertEqual(self.h.log_lines(gs), [], '纯函数不写 log')

    def test_positive_replay_once_with_recursion_guard(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [B26]}, 'opp': {}})
        deployed = self.h.put(gs, 'self', GROUND_UNIT, SUPPORT)
        event = Event('unit_deployed', side='self', inst=deployed)
        receipt = on_friendly_deploy_trigger(actions, 'self', deployed, event)
        self.assertIsNotNone(receipt)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['multiplier'], 2)
        self.assertEqual(len(self.h.log_lines(gs)), 1, '命中写一行 log')
        # 递归保护：直接置位后调用 ⇒ None
        setattr(gs, layer._REPEAT_FLAG, True)
        self.assertIsNone(on_friendly_deploy_trigger(actions, 'self', deployed, event),
                          '重放进行中不递归')
        setattr(gs, layer._REPEAT_FLAG, False)

    def test_negative_absent_observer_or_enemy_deploy(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        deployed = self.h.put(gs, 'self', GROUND_UNIT, SUPPORT)
        before = self.h.snapshot(gs)
        self.assertIsNone(on_friendly_deploy_trigger(
            actions, 'self', deployed, Event('unit_deployed', side='self', inst=deployed)))
        self.assertEqual(self.h.snapshot(gs), before, '本体不在场 ⇒ 零改动')
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [B26]}, 'opp': {}})
        enemy = self.h.put(gs, 'opp', GROUND_UNIT, SUPPORT)
        self.assertIsNone(on_friendly_deploy_trigger(
            actions, 'self', enemy, Event('unit_deployed', side='opp', inst=enemy)),
            '友方部署才触发')
        self.assertEqual(self.h.log_lines(gs), [])


class Pe2ftTests(unittest.TestCase):
    """petlyakov_pe2ft：双方部署无法触发。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_blocks_both_sides(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [PE2FT]}, 'opp': {}})
        self.assertTrue(deploy_triggers_blocked(gs), '本体在场 ⇒ 封印')
        receipt = on_deploy_trigger(actions, 'opp', None, {'kind': 'unit_deployed'})
        self.assertIsNotNone(receipt)
        self.assertTrue(receipt['blocked'], '敌方部署也被封印')
        self.assertEqual(len(self.h.log_lines(gs)), 1, '封印生效写一行 log')

    def test_negative_without_seal(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        self.assertFalse(deploy_triggers_blocked(gs))
        receipt = on_deploy_trigger(actions, 'self', None, {'kind': 'unit_deployed'})
        self.assertEqual(receipt, {'blocked': False}, '没有封印 ⇒ blocked=False')
        self.assertEqual(self.h.log_lines(gs), [], '未命中不写 log')

    def test_negative_observer_off_board(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        observer = self.h.put(gs, 'self', PE2FT, SUPPORT)
        self.assertTrue(deploy_triggers_blocked(gs))
        gs.players['self'].remove_from_board(observer)
        self.assertFalse(deploy_triggers_blocked(gs), '本体离线 ⇒ 封印解除')


class MountainRiflesTests(unittest.TestCase):
    """35th_mountain_rifles：被从卡组中移除时，改为加入战场。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_joins_support_from_deck(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        inst = self.h.put(gs, 'self', MOUNTAIN, 'deck')
        receipt = on_removed_from_deck(actions, 'self', inst)
        self.assertIsNotNone(receipt)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['where'], SUPPORT)
        self.assertIn(inst, gs.players['self'].support, '同一实例上了支援阵线')
        self.assertNotIn(inst, gs.players['self'].deck)
        self.assertEqual(inst.deployed_turn, gs.turn)
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_positive_once_only_guard(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        inst = self.h.put(gs, 'self', MOUNTAIN, 'deck')
        on_removed_from_deck(actions, 'self', inst)
        gs.players['self'].remove_from_board(inst)
        gs.players['self'].deck.append(inst)
        before = self.h.snapshot(gs)
        self.assertIsNone(on_removed_from_deck(actions, 'self', inst),
                          '每实例只复活一次（防"再次移除"循环）')
        self.assertEqual(self.h.snapshot(gs), before)

    def test_negative_support_full_and_wrong_card(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        victim = self.h.put(gs, 'self', MOUNTAIN, 'deck')
        for _ in range(4):
            self.h.put(gs, 'self', GROUND_UNIT, SUPPORT)
        before = self.h.snapshot(gs)
        receipt = on_removed_from_deck(actions, 'self', victim)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'support_full')
        self.assertEqual(self.h.snapshot(gs), before, '支援满 ⇒ 拒绝且零改动')
        other = self.h.put(gs, 'self', GROUND_UNIT, 'deck')
        self.assertIsNone(on_removed_from_deck(actions, 'self', other), '不是本体 ⇒ None')
        self.assertEqual(self.h.log_lines(gs), [])


class MotorisTests(unittest.TestCase):
    """43e_rgiment_motoris：本单位失去动员时，完全修复所有友方单位。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_heals_all_friendly(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [FORTY_THREE]}, 'opp': {}})
        source = gs.players['self'].support[0]
        wounded = self.h.put(gs, 'self', GROUND_UNIT, SUPPORT)
        wounded.damage = 2
        source.damage = 1
        receipt = on_mobilization_lost(actions, 'self', source)
        self.assertIsNotNone(receipt)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['count'], 2)
        self.assertEqual([unit.damage for unit in gs.players['self'].support if unit],
                         [0, 0], '全体完全修复')
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_negative_other_card_or_off_board(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [GROUND_UNIT]}, 'opp': {}})
        card = self.h.put(gs, 'self', GROUND_UNIT, SUPPORT) if False else gs.players['self'].support[0]
        card.damage = 2
        before = self.h.snapshot(gs)
        self.assertIsNone(on_mobilization_lost(actions, 'self', card), '不是本体 ⇒ None')
        self.assertEqual(self.h.snapshot(gs), before, '未命中零改动')
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [FORTY_THREE]}, 'opp': {}})
        source = gs.players['self'].support[0]
        gs.players['self'].remove_from_board(source)
        self.assertIsNone(on_mobilization_lost(actions, 'self', source), '本体离线 ⇒ None')
        self.assertEqual(self.h.log_lines(gs), [])


class DisciplineTests(unittest.TestCase):
    """跨界纪律：零 CardFacts、纯函数不写 log、非法 side 零改动。"""

    def setUp(self):
        self.h = Harness()

    def test_never_constructs_cardfacts(self):
        tree = ast.parse(pathlib.Path(layer.__file__).read_text(encoding='utf-8'))
        calls = [node for node in ast.walk(tree)
                 if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Name) and node.func.id == 'CardFacts']
        self.assertEqual(calls, [], '不得构造 CardFacts（性能纪律）')

    def test_pure_functions_no_side_effects(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [B26]}, 'opp': {}})
        before = self.h.snapshot(gs)
        deploy_trigger_multiplier(gs, 'self')
        deploy_triggers_blocked(gs)
        deploy_triggers_blocked(gs, 'opp')
        self.assertEqual(self.h.snapshot(gs), before)
        self.assertEqual(self.h.log_lines(gs), [])

    def test_invalid_side_zero_change(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [B26]}, 'opp': {}})
        before = self.h.snapshot(gs)
        self.assertIsNone(on_deploy_trigger(actions, 'nobody', None, None))
        self.assertIsNone(on_mobilization_lost(actions, 'nobody', None))
        self.assertEqual(self.h.snapshot(gs), before)
        self.assertEqual(self.h.log_lines(gs), [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
