# -*- coding: utf-8 -*-
"""`reveal_effects_round3` 的自测（共享任务 task-23）。

覆盖：4 张卡 × 1 正例 + 1 反例；另加 ≥2 条"未命中／条件不满足 ⇒ 零改动"；再钉住纪律：
  · 揭示判定/动作走 `reveal_covert`（本层不另写揭示路径）；
  · 每个入口自己判本体/在场（真实格位），缺条件 ⇒ `None`/`{'ok':False,...}` 且零改动、不写 log；
  · 「抽指定单位」按卡组顺序取第一张符合条件的单位，找不到**拒绝**（不抽顶牌兜底）；
  · `lublin_rxiii` 的「情报 1」无消费点 ⇒ `intel_skipped='intel_not_modeled'`。

运行：`python -X utf8 tools/sim/test_sim_reveal_effects_round3.py`
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
from facts import HAND, SUPPORT, CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import reveal_covert as rc  # noqa: E402
import reveal_effects_round3 as layer  # noqa: E402
from reveal_effects_round3 import (on_enemy_hq_attacked, on_revealed,  # noqa: E402
                                  run_deploy, run_hidden_plans, run_spars)

FACTS = CardFacts()
COVERT_UNIT = '101st_bezhitsa'         # 卡面自带 covert（＋guard）
PLAIN_UNIT = '1005th_rifles'
ORDER_CARD = 'air_power'              # 非单位（type=order）


class Harness:
    def __init__(self, seed=7):
        self.seed = seed

    def setup(self, spec):
        gs = build_state(FACTS, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=self.seed)
        return gs, actions

    def put(self, gs, side, card_id, zone):
        inst = gs.new_instance(card_id, side, zone)
        if zone == SUPPORT:
            gs.players[side].place(inst, zone)
        else:
            gs.players[side].hand.append(inst)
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
                'board': [(unit.card_id, unit.attack_delta, unit.defense_delta,
                           tuple(sorted(unit.granted_keywords)),
                           rc.is_covert(gs, unit),
                           getattr(unit, 'revealed_turn', None)) if unit is not None else None
                          for unit in list(player.frontline) + list(player.support)],
            }
        out['log'] = len(gs.log)
        return out

    def unit(self, gs, side, card_id):
        for inst in gs.players[side].units_on_board():
            if inst is not None and inst.card_id == card_id:
                return inst
        raise AssertionError('场上没有 %s' % card_id)


class GrummanGooseTests(unittest.TestCase):
    """grumman_goose：揭示时登记本回合标记；敌方总部被攻击时抽 1。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_mark_then_draw_on_attack(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': ['1005th_rifles'] * 3},
                                    'opp': {}})
        goose = self.h.put(gs, 'self', 'grumman_goose', SUPPORT)
        gs.turn = 3
        mark = on_revealed(actions, 'self', goose)
        self.assertIsNotNone(mark)
        self.assertTrue(mark['ok'], mark)
        self.assertEqual(mark['registered'], [goose.inst])
        self.assertEqual(len(self.h.log_lines(gs)), 1)
        # 敌方总部被攻击 ⇒ 抽 1
        hand_before = len(gs.players['self'].hand)
        attack = on_enemy_hq_attacked(actions, 'self')
        self.assertIsNotNone(attack)
        self.assertTrue(attack['ok'], attack)
        self.assertEqual(attack['drew'], 1, '抽 1 张牌')
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1)
        # 「被攻击时」＝每次事件各结算（assumption 口径）
        second = on_enemy_hq_attacked(actions, 'self')
        self.assertIsNotNone(second)
        self.assertEqual(len(gs.players['self'].hand), hand_before + 2, '第二次攻击事件再抽 1')

    def test_negative_no_mark_no_draw(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': ['1005th_rifles'] * 3}, 'opp': {}})
        self.h.put(gs, 'self', 'grumman_goose', SUPPORT)
        before = self.h.snapshot(gs)
        self.assertIsNone(on_enemy_hq_attacked(actions, 'self'), '没有揭示标记 ⇒ None')
        self.assertEqual(self.h.snapshot(gs), before, '未命中零改动')
        self.assertEqual(self.h.log_lines(gs), [])

    def test_negative_mark_expires_next_turn(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': ['1005th_rifles'] * 3}, 'opp': {}})
        goose = self.h.put(gs, 'self', 'grumman_goose', SUPPORT)
        gs.turn = 3
        on_revealed(actions, 'self', goose)
        gs.turn = 4                                  # 本回合标记过期
        before = self.h.snapshot(gs)
        self.assertIsNone(on_enemy_hq_attacked(actions, 'self'))
        self.assertEqual(self.h.snapshot(gs), before)

    def test_negative_other_card_does_not_register(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': ['1005th_rifles'] * 2},
                                    'opp': {}})
        other = self.h.put(gs, 'self', PLAIN_UNIT, SUPPORT)
        before = self.h.snapshot(gs)
        self.assertIsNone(on_revealed(actions, 'self', other), '不是 grumman_goose ⇒ None')
        self.assertEqual(self.h.snapshot(gs), before)
        self.assertIsNone(on_enemy_hq_attacked(actions, 'self'))

    def test_negative_off_board_goose_refused(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': ['1005th_rifles'] * 2},
                                    'opp': {}})
        goose = self.h.put(gs, 'self', 'grumman_goose', SUPPORT)
        gs.players['self'].remove_from_board(goose)   # 只清格位，inst.zone 仍是 support
        before = self.h.snapshot(gs)
        receipt = on_revealed(actions, 'self', goose)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'not_on_board')
        self.assertEqual(self.h.snapshot(gs), before)


class HiddenPlansTests(unittest.TestCase):
    """hidden_plans：choice=0 抽 1 张隐蔽单位；choice=1 揭示本方隐蔽单位并 +1+1。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_choice0_draws_covert_unit(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        # 卡组顺序：非隐蔽单位 → 隐蔽单位 → 隐蔽单位
        first = self.h.put(gs, 'self', PLAIN_UNIT, HAND)
        gs.players['self'].hand.remove(first)
        gs.players['self'].deck.append(first)
        covert = gs.new_instance(COVERT_UNIT, 'self', 'deck')
        gs.players['self'].deck.append(covert)
        extra = gs.new_instance(COVERT_UNIT, 'self', 'deck')
        gs.players['self'].deck.append(extra)
        receipt = run_hidden_plans(actions, 'self', 0)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['card'], COVERT_UNIT, '抽的是隐蔽单位')
        self.assertEqual([card.card_id for card in gs.players['self'].hand], [COVERT_UNIT])
        self.assertEqual([card.card_id for card in gs.players['self'].deck],
                         [PLAIN_UNIT, COVERT_UNIT], '跳过非隐蔽单位，只取第一张隐蔽单位')
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_negative_choice0_no_covert_in_deck(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': [PLAIN_UNIT, ORDER_CARD]},
                                    'opp': {}})
        before = self.h.snapshot(gs)
        receipt = run_hidden_plans(actions, 'self', 0)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'no_covert_unit_in_deck')
        self.assertEqual(self.h.snapshot(gs), before, '找不到 ⇒ 零改动（不抽顶牌兜底）')
        self.assertEqual(self.h.log_lines(gs), [])

    def test_positive_choice1_reveal_and_buff(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [COVERT_UNIT]}, 'opp': {}})
        unit = self.h.unit(gs, 'self', COVERT_UNIT)
        self.assertTrue(rc.is_covert(gs, unit), '夹具：友方隐蔽单位在场')
        receipt = run_hidden_plans(actions, 'self', 1)
        self.assertTrue(receipt['ok'], receipt)
        self.assertTrue(receipt['revealed'])
        self.assertFalse(rc.is_covert(gs, unit), '揭示后不再隐蔽')
        self.assertIsNotNone(getattr(unit, 'revealed_turn', None))
        self.assertEqual(unit.attack_delta, 1, '+1 攻击力')
        self.assertEqual(unit.defense_delta, 1, '+1 防御力')
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_negative_choice1_no_covert_on_board(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [PLAIN_UNIT]}, 'opp': {}})
        before = self.h.snapshot(gs)
        receipt = run_hidden_plans(actions, 'self', 1)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'no_covert_unit_on_board')
        self.assertEqual(self.h.snapshot(gs), before)

    def test_negative_invalid_choice(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [COVERT_UNIT]}, 'opp': {}})
        before = self.h.snapshot(gs)
        for bad in (None, 2, -1, 'zero'):
            with self.subTest(choice=bad):
                receipt = run_hidden_plans(actions, 'self', bad)
                self.assertFalse(receipt['ok'])
                self.assertEqual(receipt['reason'], 'invalid_choice')
                self.assertEqual(self.h.snapshot(gs), before, '非法 choice 零改动')


class LublinDeployTests(unittest.TestCase):
    """lublin_rxiii：部署面揭示 1 个敌方隐蔽单位；「情报 1」无消费点 ⇒ 如实 skipped。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_reveals_enemy_covert(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': ['lublin_rxiii']},
                                    'opp': {'support': [COVERT_UNIT]}})
        lublin = self.h.unit(gs, 'self', 'lublin_rxiii')
        victim = self.h.unit(gs, 'opp', COVERT_UNIT)
        self.assertTrue(rc.is_covert(gs, victim))
        receipt = run_deploy(actions, 'self', lublin)
        self.assertTrue(receipt['ok'], receipt)
        self.assertTrue(receipt['revealed'])
        self.assertFalse(rc.is_covert(gs, victim), '敌方隐蔽单位被揭示')
        self.assertEqual(receipt['intel_skipped'], 'intel_not_modeled')
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_negative_no_enemy_covert(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': ['lublin_rxiii']},
                                    'opp': {'support': [PLAIN_UNIT]}})
        lublin = self.h.unit(gs, 'self', 'lublin_rxiii')
        before = self.h.snapshot(gs)
        receipt = run_deploy(actions, 'self', lublin)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'no_enemy_covert_unit')
        self.assertEqual(receipt['intel_skipped'], 'intel_not_modeled')
        self.assertEqual(self.h.snapshot(gs), before, '零改动')
        self.assertEqual(self.h.log_lines(gs), [])

    def test_negative_wrong_card_and_off_board(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': ['lublin_rxiii']},
                                    'opp': {'support': [COVERT_UNIT]}})
        other = self.h.put(gs, 'self', PLAIN_UNIT, SUPPORT)
        receipt = run_deploy(actions, 'self', other)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'wrong_card')
        lublin = self.h.unit(gs, 'self', 'lublin_rxiii')
        gs.players['self'].remove_from_board(lublin)
        receipt = run_deploy(actions, 'self', lublin)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'not_on_board')
        self.assertTrue(rc.is_covert(gs, self.h.unit(gs, 'opp', COVERT_UNIT)), '未被揭示')


class SparsTests(unittest.TestCase):
    """spars：choice=0 抽取卡组顶的单位；choice=1 使 1 个友方单位获得伏击 + 冲击。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_choice0_draws_unit(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        order = gs.new_instance(ORDER_CARD, 'self', 'deck')
        gs.players['self'].deck.append(order)
        unit = gs.new_instance(PLAIN_UNIT, 'self', 'deck')
        gs.players['self'].deck.append(unit)
        receipt = run_spars(actions, 'self', 0)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['card'], PLAIN_UNIT)
        self.assertEqual([card.card_id for card in gs.players['self'].hand], [PLAIN_UNIT])
        self.assertEqual([card.card_id for card in gs.players['self'].deck], [ORDER_CARD],
                         '只取单位，指令留在卡组')
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_negative_choice0_no_unit_in_deck(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': [ORDER_CARD, ORDER_CARD]},
                                    'opp': {}})
        before = self.h.snapshot(gs)
        receipt = run_spars(actions, 'self', 0)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'no_unit_in_deck')
        self.assertEqual(self.h.snapshot(gs), before, '零改动')
        self.assertEqual(self.h.log_lines(gs), [])

    def test_positive_choice1_grants_keywords(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [PLAIN_UNIT]}, 'opp': {}})
        unit = self.h.unit(gs, 'self', PLAIN_UNIT)
        receipt = run_spars(actions, 'self', 1)
        self.assertTrue(receipt['ok'], receipt)
        attributes = FACTS.effective_attributes(unit)
        self.assertIn('ambush', attributes, '获得伏击')
        self.assertIn('shock', attributes, '获得冲击')
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_positive_choice1_explicit_target(self):
        gs, actions = self.h.setup({'self': {'cp': 3,
                                            'support': [PLAIN_UNIT, COVERT_UNIT]}, 'opp': {}})
        chosen = self.h.unit(gs, 'self', COVERT_UNIT)
        receipt = run_spars(actions, 'self', 1, target=chosen)
        self.assertTrue(receipt['ok'])
        self.assertEqual(receipt['unit'], chosen.inst)
        self.assertIn('ambush', FACTS.effective_attributes(chosen))

    def test_negative_choice1_no_friendly_unit_and_wrong_target(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {'support': [PLAIN_UNIT]}})
        before = self.h.snapshot(gs)
        receipt = run_spars(actions, 'self', 1)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'no_friendly_unit')
        self.assertEqual(self.h.snapshot(gs), before)
        enemy = self.h.unit(gs, 'opp', PLAIN_UNIT)
        receipt = run_spars(actions, 'self', 1, target=enemy)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'target_not_friendly')
        self.assertNotIn('ambush', enemy.granted_keywords, '敌方单位不得被授予')

    def test_negative_invalid_choice(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [PLAIN_UNIT]}, 'opp': {}})
        before = self.h.snapshot(gs)
        for bad in (None, 3, 'two'):
            with self.subTest(choice=bad):
                receipt = run_spars(actions, 'self', bad)
                self.assertFalse(receipt['ok'])
                self.assertEqual(receipt['reason'], 'invalid_choice')
                self.assertEqual(self.h.snapshot(gs), before)


class DisciplineTests(unittest.TestCase):
    """跨界纪律：不构造 CardFacts（性能）、非法 side 零改动、揭示走 reveal_covert。"""

    def setUp(self):
        self.h = Harness()

    def test_never_constructs_cardfacts(self):
        """本层**代码**里不得实例化 CardFacts（性能纪律：每帧构造会打开官方卡资料库；docstring 里提到不算）。"""
        import ast
        tree = ast.parse(pathlib.Path(layer.__file__).read_text(encoding='utf-8'))
        calls = [node for node in ast.walk(tree)
                 if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Name) and node.func.id == 'CardFacts']
        self.assertEqual(calls, [], '不得构造 CardFacts')
        source = pathlib.Path(layer.__file__).read_text(encoding='utf-8')
        self.assertIn('_UNIT_TYPE_CACHE', source, '兵种判定必须走模块级缓存')

    def test_invalid_side_zero_change(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': [PLAIN_UNIT]}, 'opp': {}})
        before = self.h.snapshot(gs)
        for entry in (run_hidden_plans, run_spars):
            with self.subTest(entry=entry.__name__):
                receipt = entry(actions, 'nobody', 0)
                self.assertFalse(receipt['ok'])
                self.assertEqual(receipt['reason'], 'invalid_side_or_state')
        self.assertEqual(self.h.snapshot(gs), before)
        self.assertEqual(self.h.log_lines(gs), [])

    def test_reveal_path_is_reveal_covert(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': [COVERT_UNIT]}, 'opp': {}})
        unit = self.h.unit(gs, 'self', COVERT_UNIT)
        receipt = run_hidden_plans(actions, 'self', 1)
        self.assertTrue(receipt['ok'])
        self.assertTrue(any(row and row[0] == 'revealed' for row in gs.log),
                        '揭示动作走 reveal_covert.reveal（写 revealed 日志）')
        self.assertTrue(getattr(unit, 'removed_keywords', set()) & {'covert'},
                        'covert 被移出（removed_keywords）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
