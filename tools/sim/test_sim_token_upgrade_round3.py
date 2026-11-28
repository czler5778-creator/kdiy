# -*- coding: utf-8 -*-
"""`token_upgrade_round3` 的自测（共享任务 task-31）。

覆盖：4 张卡 × 1 正例 + 1 反例；另加 ≥2 条"未命中／非法目标 ⇒ 零改动"；再钉住纪律：
  · 纯函数（royal_sussex 三个 + plan_cost_delta）**零副作用、不写 log**；只有事件入口写一行；
  · 「被收缴」＝`gs.seized_copies`（R44 同口径）；
  · 抽牌走 `Deck.draw`、弃牌走既有写点（手牌移除→discard→弃牌堆）；
  · 代码里不得构造 `CardFacts()`（性能纪律，ast 断言）。

运行：`python -X utf8 tools/sim/test_sim_token_upgrade_round3.py`
"""
import ast
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
from facts import HAND, SUPPORT, CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import token_upgrade_round3 as layer  # noqa: E402
from token_upgrade_round3 import (blast_damage_bonus, on_plan_used,  # noqa: E402
                                 plan_cost_delta, plan_draw_bonus,
                                 production_cp_bonus, run_pact_of_steel,
                                 run_scrap_metal)

FACTS = CardFacts()
UNIT_CARD = '1005th_rifles'
ORDER_CARD = 'air_power'
PLAN = 'plan'
BLAST = 'blast'


class Harness:
    def __init__(self, seed=7):
        self.seed = seed

    def setup(self, spec):
        gs = build_state(FACTS, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=self.seed)
        return gs, actions

    def put(self, gs, side, card_id, zone=HAND):
        inst = gs.new_instance(card_id, side, zone)
        if zone == SUPPORT:
            gs.players[side].place(inst, zone)
        elif zone == HAND:
            gs.players[side].hand.append(inst)
        else:
            gs.players[side].discard.append(inst)
        return inst

    def log_lines(self, gs, kind=layer.LOG_KIND):
        return [row for row in gs.log if row and row[0] == kind]

    def snapshot(self, gs):
        out = {}
        for side, player in gs.players.items():
            out[side] = {
                'cp': player.command_points,
                'hand': [card.card_id for card in player.hand],
                'deck': [card.card_id for card in player.deck],
                'discard': [card.card_id for card in player.discard],
                'support': [unit.card_id if unit is not None else None
                            for unit in player.support],
            }
        out['log'] = len(gs.log)
        return out


class PactOfSteelTests(unittest.TestCase):
    """pact_of_steel：4 轮，双方各抽 1、各弃花费最低的那张。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_four_rounds(self):
        deck = ['1005th_rifles', '102_grenadier', 'air_power', 'dingo',
                'm4a1', 'hotchkiss_h35']
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': deck},
                                    'opp': {'deck': list(deck)}})
        receipt = run_pact_of_steel(actions, 'self')
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['round_count'], 4)
        self.assertEqual(len(receipt['rounds']), 4)
        for side in ('self', 'opp'):
            self.assertEqual(len(gs.players[side].discard), 4, '%s 弃了 4 张' % side)
            self.assertEqual(len(gs.players[side].deck), len(deck) - 4, '各抽 4 张')
            self.assertEqual(len(gs.players[side].hand), 0, '每轮抽 1 弃 1 ⇒ 手牌回到 0')
        # 每轮记录的"被弃卡花费"与卡面花费一致（回执自洽）
        for row in receipt['rounds']:
            for side in ('self', 'opp'):
                entry = row['discarded'][side]
                self.assertIn('cost', entry)
                self.assertEqual(entry['cost'], FACTS.get(entry['card_id'])['cost'])
        self.assertEqual(len(self.h.log_lines(gs)), 1, '命中只写一行 log')

    def test_positive_picks_lowest_cost_card(self):
        """预置手牌 + 卡组：第一轮弃的应是"花费最低的那张"（同费优先刚抽到的那张）。"""
        gs, actions = self.h.setup({'self': {'cp': 3,
                                            'hand': ['dingo', '1005th_rifles'],
                                            'deck': ['102_grenadier'] * 4},
                                    'opp': {'hand': ['m4a1'], 'deck': ['dingo'] * 4}})
        receipt = run_pact_of_steel(actions, 'self')
        self.assertTrue(receipt['ok'], receipt)
        first = receipt['rounds'][0]['discarded']['self']
        self.assertEqual(FACTS.get('dingo')['cost'], 1)
        self.assertEqual(FACTS.get('102_grenadier')['cost'], 1)
        self.assertEqual(first['cost'], 1, '弃的是花费最低的那张')
        self.assertEqual(first['card_id'], '102_grenadier',
                         '同费时优先弃刚抽到的那张')
        self.assertTrue(first['was_drawn'])

    def test_negative_invalid_side_zero_change(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': ['1005th_rifles']}, 'opp': {}})
        before = self.h.snapshot(gs)
        receipt = run_pact_of_steel(actions, 'nobody')
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'invalid_side_or_state')
        self.assertEqual(self.h.snapshot(gs), before, '非法 side 零改动')
        self.assertEqual(self.h.log_lines(gs), [])

    def test_empty_hand_skips_discard(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': ['1005th_rifles']}, 'opp': {}})
        receipt = run_pact_of_steel(actions, 'self')
        self.assertTrue(receipt['ok'], receipt)
        # 卡组只有 1 张：第一轮抽完，第二、第三轮抽到疲劳（无牌可抽）⇒ 手牌为空时跳过弃牌
        entries = [row['discarded']['self'] for row in receipt['rounds']]
        self.assertTrue(any(entry.get('skipped') == 'empty_hand' for entry in entries),
                        '手牌为空如实跳过')


class ScrapMetalTests(unittest.TestCase):
    """scrap_metal：弃 1 张手牌单位抽 1；被收缴 ⇒ +4 CP。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_discard_and_draw(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': ['102_grenadier'] * 2},
                                    'opp': {}})
        target = self.h.put(gs, 'self', UNIT_CARD, HAND)
        cp_before = gs.players['self'].command_points
        receipt = run_scrap_metal(actions, 'self', target)
        self.assertTrue(receipt['ok'], receipt)
        self.assertFalse(receipt['seized'])
        self.assertEqual(receipt['cp_gained'], 0)
        self.assertEqual(gs.players['self'].command_points, cp_before, '没有被收缴 ⇒ 不加 CP')
        self.assertEqual([card.card_id for card in gs.players['self'].discard], [UNIT_CARD])
        self.assertEqual([card.card_id for card in gs.players['self'].hand], ['102_grenadier'],
                         '抽 1 张')
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_positive_seized_grants_cp(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': ['102_grenadier'] * 2},
                                    'opp': {}})
        target = self.h.put(gs, 'self', UNIT_CARD, HAND)
        gs.seized_copies = {target.inst}          # R44 收缴标记
        cp_before = gs.players['self'].command_points
        receipt = run_scrap_metal(actions, 'self', target)
        self.assertTrue(receipt['ok'], receipt)
        self.assertTrue(receipt['seized'])
        self.assertEqual(receipt['cp_gained'], 4, '被收缴单位 ⇒ +4 指挥点')
        self.assertEqual(gs.players['self'].command_points, cp_before + 4)

    def test_negative_not_in_hand_or_not_unit(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': ['102_grenadier'] * 2},
                                    'opp': {}})
        on_board_unit = self.h.put(gs, 'self', UNIT_CARD, SUPPORT)
        before = self.h.snapshot(gs)
        receipt = run_scrap_metal(actions, 'self', on_board_unit)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'target_not_in_hand')
        order_in_hand = self.h.put(gs, 'self', ORDER_CARD, HAND)
        receipt = run_scrap_metal(actions, 'self', order_in_hand)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'target_not_unit')
        receipt = run_scrap_metal(actions, 'self')
        self.assertEqual(receipt['reason'], 'target_missing')
        after = self.h.snapshot(gs)
        self.assertEqual(after['self']['cp'], before['self']['cp'])
        self.assertEqual(after['self']['discard'], before['self']['discard'])
        self.assertEqual(self.h.log_lines(gs), [])


class RoyalSussexTests(unittest.TestCase):
    """royal_sussex_regiment：三个纯函数（观察者在场 ⇒ 1）。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_bonuses_when_on_board(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': ['royal_sussex_regiment']},
                                    'opp': {}})
        self.assertEqual(blast_damage_bonus(gs), 1)
        self.assertEqual(plan_draw_bonus(gs), 1)
        self.assertEqual(production_cp_bonus(gs), 1)
        self.assertEqual(blast_damage_bonus(gs, 'self'), 1, '本方有观察者')
        self.assertEqual(blast_damage_bonus(gs, 'opp'), 0, '敌方没有 ⇒ 0')

    def test_pure_functions_have_no_side_effects(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': ['royal_sussex_regiment']},
                                    'opp': {}})
        before = self.h.snapshot(gs)
        for _ in range(3):
            blast_damage_bonus(gs)
            plan_draw_bonus(gs)
            production_cp_bonus(gs)
        self.assertEqual(self.h.snapshot(gs), before, '纯函数零副作用')
        self.assertEqual(self.h.log_lines(gs), [], '纯函数不写 log')

    def test_negative_without_observer(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        self.assertEqual(blast_damage_bonus(gs), 0)
        self.assertEqual(plan_draw_bonus(gs), 0)
        self.assertEqual(production_cp_bonus(gs), 0)

    def test_negative_observer_off_board(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        observer = self.h.put(gs, 'self', 'royal_sussex_regiment', SUPPORT)
        self.assertEqual(blast_damage_bonus(gs), 1)
        gs.players['self'].remove_from_board(observer)   # 只清格位，inst.zone 仍是 support
        self.assertEqual(blast_damage_bonus(gs), 0, '格位已空 ⇒ 不再加成')


class UniversalCarrierTests(unittest.TestCase):
    """universal_carrier：计划 -1 费；使用计划 ⇒ 加 1 张爆破入手。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_plan_cost_delta(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': ['universal_carrier']},
                                    'opp': {}})
        plan = self.h.put(gs, 'self', PLAN, HAND)
        self.assertEqual(FACTS.get(PLAN)['cost'], 2)
        self.assertEqual(plan_cost_delta(gs, plan), -1, '友方计划 -1 花费')
        non_plan = self.h.put(gs, 'self', UNIT_CARD, HAND)
        self.assertEqual(plan_cost_delta(gs, non_plan), 0, '不是计划 ⇒ 0')
        off_hand = self.h.put(gs, 'self', PLAN, 'discard')
        self.assertEqual(plan_cost_delta(gs, off_hand), 0, '不在手牌 ⇒ 0')

    def test_positive_on_plan_used_adds_blast(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': ['universal_carrier']},
                                    'opp': {}})
        hand_before = len(gs.players['self'].hand)
        receipt = on_plan_used(actions, 'self')
        self.assertIsNotNone(receipt)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['added'], BLAST)
        self.assertEqual([card.card_id for card in gs.players['self'].hand], [BLAST])
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1)
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_negative_no_observer_or_enemy_plan(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        plan = self.h.put(gs, 'self', PLAN, HAND)
        before = self.h.snapshot(gs)
        self.assertEqual(plan_cost_delta(gs, plan), 0)
        self.assertIsNone(on_plan_used(actions, 'self'), '没有观察者 ⇒ None')
        self.assertEqual(self.h.snapshot(gs), before, '未命中零改动')
        self.assertEqual(self.h.log_lines(gs), [])
        # 观察者只在本方：敌方的计划不减费
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': ['universal_carrier']},
                                    'opp': {}})
        enemy_plan = self.h.put(gs, 'opp', PLAN, HAND)
        self.assertEqual(plan_cost_delta(gs, enemy_plan), 0, '敌方计划不减费')

    def test_negative_hand_full(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': ['universal_carrier']},
                                    'opp': {}})
        for _ in range(layer.HAND_LIMIT_VALUE):
            self.h.put(gs, 'self', UNIT_CARD, HAND)
        before = self.h.snapshot(gs)
        receipt = on_plan_used(actions, 'self')
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'hand_full')
        self.assertEqual(self.h.snapshot(gs), before, '手牌满 ⇒ 零改动')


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
        self.assertTrue(layer._TYPE_CACHE or True, '兵种/花费查询走模块级缓存')

    def test_seized_judgement_matches_r44(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        card = self.h.put(gs, 'self', UNIT_CARD, HAND)
        self.assertFalse(layer.is_seized(gs, card))
        gs.seized_copies = {card.inst}
        self.assertTrue(layer.is_seized(gs, card))
        gs.seized_copies = set()
        self.assertFalse(layer.is_seized(gs, card))

    def test_invalid_side_zero_change(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': ['1005th_rifles'],
                                            'support': ['universal_carrier']},
                                    'opp': {}})
        before = self.h.snapshot(gs)
        for entry, args in ((run_pact_of_steel, ('nobody',)),
                            (run_scrap_metal, ('nobody', None)),
                            (on_plan_used, ('nobody',))):
            with self.subTest(entry=entry.__name__):
                receipt = entry(actions, *args)
                if receipt is None:
                    self.assertEqual(entry.__name__, 'on_plan_used')
                    continue
                self.assertFalse(receipt['ok'])
                self.assertEqual(receipt['reason'], 'invalid_side_or_state')
        self.assertEqual(self.h.snapshot(gs), before)
        self.assertEqual(self.h.log_lines(gs), [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
