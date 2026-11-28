# -*- coding: utf-8 -*-
"""`choice_family_round2` 的自测（共享任务 task-19）。

覆盖：3 张卡 × 1 正例 + 1 反例；另加 ≥2 条"未命中／非法输入 ⇒ 零改动"；再钉住纪律：
  · 入口自行判定本体（`order_inst` 可选校验）与目标在场（真实格位）；
  · 命中才写状态并写一行 `gs.log`；未命中/非法 choice 返回 `{'ok': False, 'reason': ...}` 且零改动；
  · 随机走引擎 RNG（同种子可复现）；`compromise` choice=1 如实 `not_modeled`（不猜）。

运行：`python -X utf8 tools/sim/test_sim_choice_family_round2.py`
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

import choice_family_round2 as layer  # noqa: E402
from choice_family_round2 import (run_compromise, run_forged,  # noqa: E402
                                 run_form_battle_line)
import combat_keywords  # noqa: E402

FACTS = CardFacts()
TWO_KEYWORD_UNIT = '101st_airborne'      # blitz + ambush ＝对战词条数 2
ZERO_KEYWORD_UNIT = 'light_infantry'     # 无对战词条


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
        if zone in (SUPPORT,):
            gs.players[side].place(inst, zone)
        else:
            gs.players[side].hand.append(inst)
        return inst

    def unit(self, gs, side, card_id):
        for inst in gs.players[side].units_on_board():
            if inst is not None and inst.card_id == card_id:
                return inst
        raise AssertionError('场上没有 %s' % card_id)

    def log_lines(self, gs, kind=layer.LOG_KIND):
        return [row for row in gs.log if row and row[0] == kind]

    def snapshot(self, gs):
        out = {}
        for side, player in gs.players.items():
            out[side] = {
                'hq': player.hq,
                'hand': [card.card_id for card in player.hand],
                'deck': len(player.deck),
                'support': [(unit.card_id, unit.attack_delta, unit.defense_delta,
                             tuple(sorted(unit.granted_keywords)),
                             unit.current_stats(FACTS, gs)['attack'],
                             unit.current_stats(FACTS, gs)['defense'])
                            if unit is not None else None
                            for unit in player.support],
                'frontline': [unit.card_id if unit is not None else None
                              for unit in player.frontline],
            }
        out['log'] = len(gs.log)
        return out


class ForgedInFireTests(unittest.TestCase):
    """forged_in_fire：随机对战词条；词条数 ≥2 再抽 1 张。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_grants_keyword_and_draws_when_two(self):
        gs, actions = self.h.setup({'self': {'cp': 5, 'deck': ['102_grenadier'] * 3},
                                    'opp': {'support': [TWO_KEYWORD_UNIT]}})
        target = self.h.unit(gs, 'opp', TWO_KEYWORD_UNIT)
        before_count = combat_keywords.count(FACTS, target)
        self.assertEqual(before_count, 2, '夹具：目标本来就有 2 个对战词条')
        hand_before = len(gs.players['self'].hand)
        receipt = run_forged(actions, 'self', target)
        self.assertTrue(receipt['ok'], receipt)
        self.assertIn(receipt['picked'], combat_keywords.KEYWORDS, '词条来自既有池')
        self.assertGreaterEqual(receipt['keyword_count'], 2)
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1, '≥2 ⇒ 抽 1 张')
        self.assertEqual(receipt['drew'], 1)
        self.assertEqual(len(self.h.log_lines(gs)), 1, '命中只写一行 log')

    def test_positive_no_draw_when_count_is_one(self):
        gs, actions = self.h.setup({'self': {'cp': 5, 'deck': ['102_grenadier'] * 3},
                                    'opp': {'support': [ZERO_KEYWORD_UNIT]}})
        target = self.h.unit(gs, 'opp', ZERO_KEYWORD_UNIT)
        self.assertEqual(combat_keywords.count(FACTS, target), 0)
        hand_before = len(gs.players['self'].hand)
        receipt = run_forged(actions, 'self', target)
        self.assertTrue(receipt['ok'])
        self.assertEqual(receipt['keyword_count'], 1, '目标拿 1 个词条')
        self.assertEqual(receipt['drew'], 0, '词条数 <2 ⇒ 不抽牌')
        self.assertEqual(len(gs.players['self'].hand), hand_before)
        self.assertIn(receipt['picked'],
                      {combat_keywords.base_attribute(attr)
                       for attr in FACTS.effective_attributes(target)},
                      '授予的词条真的在目标身上')

    def test_same_seed_same_pick(self):
        def pick():
            gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {'support': [ZERO_KEYWORD_UNIT]}})
            return run_forged(actions, 'self', self.h.unit(gs, 'opp', ZERO_KEYWORD_UNIT))['picked']
        self.assertEqual(pick(), pick(), '同种子 ⇒ 同一个随机词条（引擎 RNG 可复现）')

    def test_negative_target_not_on_board(self):
        gs, actions = self.h.setup({'self': {'cp': 5, 'deck': ['102_grenadier'] * 2}, 'opp': {}})
        card = self.h.put(gs, 'self', '1005th_rifles', HAND)
        before = self.h.snapshot(gs)
        receipt = run_forged(actions, 'self', card)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'target_not_on_board')
        self.assertEqual(self.h.snapshot(gs), before, '未命中零改动')
        self.assertEqual(self.h.log_lines(gs), [], '未命中不写 log')

    def test_negative_wrong_order_instance(self):
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {'support': [ZERO_KEYWORD_UNIT]}})
        target = self.h.unit(gs, 'opp', ZERO_KEYWORD_UNIT)
        wrong = gs.new_instance('compromise', 'self', 'discard')
        before = self.h.snapshot(gs)
        receipt = run_forged(actions, 'self', target, order_inst=wrong)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'wrong_card')
        self.assertEqual(self.h.snapshot(gs), before)


class CompromiseTests(unittest.TestCase):
    """compromise：choice=0 抽 1 + 总部 +3 防御力；choice=1 如实 not_modeled。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_choice0(self):
        gs, actions = self.h.setup({'self': {'cp': 5, 'hq': 20,
                                            'deck': ['102_grenadier'] * 3}, 'opp': {}})
        hand_before, hq_before = len(gs.players['self'].hand), gs.players['self'].hq
        receipt = run_compromise(actions, 'self', 0)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1, '抽 1 张')
        self.assertEqual(gs.players['self'].hq, hq_before + 3, '总部 +3 防御力')
        self.assertEqual(receipt['hq'], hq_before + 3)
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_negative_choice1_not_modeled(self):
        gs, actions = self.h.setup({'self': {'cp': 5, 'hq': 20,
                                            'deck': ['102_grenadier'] * 3}, 'opp': {}})
        before = self.h.snapshot(gs)
        receipt = run_compromise(actions, 'self', 1)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['skipped'], 'not_modeled')
        self.assertIn('双方进行两次', receipt['reason'])
        self.assertEqual(self.h.snapshot(gs), before, '引擎没这机制 ⇒ 零改动')
        self.assertEqual(self.h.log_lines(gs), [])

    def test_negative_invalid_choice(self):
        gs, actions = self.h.setup({'self': {'cp': 5, 'deck': ['102_grenadier'] * 2}, 'opp': {}})
        before = self.h.snapshot(gs)
        for bad in (None, 2, -1, 'zero'):
            with self.subTest(choice=bad):
                receipt = run_compromise(actions, 'self', bad)
                self.assertFalse(receipt['ok'])
                self.assertEqual(receipt['reason'], 'invalid_choice')
                self.assertEqual(self.h.snapshot(gs), before, '非法 choice 零改动')


class FormBattleLineTests(unittest.TestCase):
    """form_battle_line：3 个「轻步兵」加入支援阵线；choice=0 闪击，choice=1 +1+1。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_choice0_blitz(self):
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        before = [unit for unit in gs.players['self'].support if unit is not None]
        receipt = run_form_battle_line(actions, 'self', 0)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['card'], 'light_infantry', '「轻步兵」按卡名查')
        self.assertEqual(receipt['count'], 3)
        added = [unit for unit in gs.players['self'].support if unit is not None]
        self.assertEqual(len(added) - len(before), 3, '3 个单位进支援阵线')
        self.assertTrue(all('blitz' in unit.granted_keywords for unit in added),
                        'choice=0：新加入的 3 个都获闪击')
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_positive_choice1_buff(self):
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        base_attack = FACTS.get('light_infantry')['attack'] or 0
        receipt = run_form_battle_line(actions, 'self', 1)
        self.assertTrue(receipt['ok'], receipt)
        added = [unit for unit in gs.players['self'].support if unit is not None]
        self.assertEqual(len(added), 3)
        self.assertTrue(all(unit.attack_delta == 1 and unit.defense_delta == 1 for unit in added),
                        'choice=1：+1+1')
        self.assertEqual(added[0].current_stats(FACTS, gs)['attack'], base_attack + 1)

    def test_negative_support_lane_full(self):
        gs, actions = self.h.setup({'self': {'cp': 5,
                                            'support': ['1005th_rifles', '102_grenadier']},
                                    'opp': {}})
        before = self.h.snapshot(gs)
        receipt = run_form_battle_line(actions, 'self', 0)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'support_lane_full')
        self.assertEqual(receipt['free'], 2)
        self.assertEqual(self.h.snapshot(gs), before, '空格不足 ⇒ 零改动（不做部分加入）')
        self.assertEqual(self.h.log_lines(gs), [])

    def test_negative_invalid_choice(self):
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        before = self.h.snapshot(gs)
        for bad in (None, 2, 'one'):
            with self.subTest(choice=bad):
                receipt = run_form_battle_line(actions, 'self', bad)
                self.assertFalse(receipt['ok'])
                self.assertEqual(receipt['reason'], 'invalid_choice')
                self.assertEqual(self.h.snapshot(gs), before)

    def test_negative_wrong_order_instance(self):
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        wrong = gs.new_instance('compromise', 'self', 'discard')
        before = self.h.snapshot(gs)
        receipt = run_form_battle_line(actions, 'self', 0, order_inst=wrong)
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'wrong_card')
        self.assertEqual(self.h.snapshot(gs), before)


class DisciplineTests(unittest.TestCase):
    """跨界纪律：正文只用既有口径、随机源可复现、非法 side 零改动。"""

    def setUp(self):
        self.h = Harness()

    def test_invalid_side_zero_change(self):
        gs, actions = self.h.setup({'self': {'cp': 5, 'deck': ['102_grenadier'] * 2}, 'opp': {}})
        before = self.h.snapshot(gs)
        for entry, args in ((run_compromise, ('nobody', 0)),
                            (run_form_battle_line, ('nobody', 0))):
            with self.subTest(entry=entry.__name__):
                receipt = entry(actions, *args)
                self.assertFalse(receipt['ok'])
                self.assertEqual(receipt['reason'], 'invalid_side')
        self.assertEqual(self.h.snapshot(gs), before)
        self.assertEqual(self.h.log_lines(gs), [])

    def test_forged_does_not_touch_other_fields(self):
        gs, actions = self.h.setup({'self': {'cp': 5, 'deck': ['102_grenadier'] * 2},
                                    'opp': {'support': [ZERO_KEYWORD_UNIT]}})
        target = self.h.unit(gs, 'opp', ZERO_KEYWORD_UNIT)
        before = (target.attack_delta, target.defense_delta, target.action_cost_delta,
                  target.cost_delta, target.damage, target.suppressed, target.inhibited)
        run_forged(actions, 'self', target)
        after = (target.attack_delta, target.defense_delta, target.action_cost_delta,
                 target.cost_delta, target.damage, target.suppressed, target.inhibited)
        self.assertEqual(after, before, '只加词条，不动其它字段')

    def test_keyword_pool_comes_from_existing_module(self):
        self.assertEqual(tuple(combat_keywords.KEYWORDS), tuple(layer.combat_keywords.KEYWORDS))
        self.assertEqual(len(combat_keywords.KEYWORDS), 7, '官方 7 个对战词条（既有模块口径）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
