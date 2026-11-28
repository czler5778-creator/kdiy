# -*- coding: utf-8 -*-
"""`copy_family_round2`（R57 复制族第二批，task-13）自测。

跑：python -X utf8 tools/sim/test_sim_copy_family_round2.py
覆盖：4 张卡的正例 + 负例（条件不满足／落点满／目标兵种/阵营不符）。
被测函数直接调用（不依赖尚未接线的 play_order 路径）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import copy_family_round2 as layer  # noqa: E402

FACTS = CardFacts()


def _actions(spec):
    gs = build_state(FACTS, spec)
    return gs, Actions(gs, RuleRegistry().as_actions_rules())


def _text(card_id):
    return FACTS.get(card_id)['effect']


def _orders(limit=4):
    out = [cid for cid in FACTS.catalog.cards if FACTS.get(cid)['type'] == 'order']
    return out[:limit]


class PlanTests(unittest.TestCase):
    def test_plan_matches_the_four_cards(self):
        expected = {'38th_independent': '38th_independent',
                    'colossus': 'colossus',
                    'hell_on_wheels': 'hell_on_wheels',
                    'second_front': 'second_front'}
        for card_id, kind in expected.items():
            with self.subTest(card_id=card_id):
                spec = layer.plan(_text(card_id))
                self.assertIsNotNone(spec, card_id)
                self.assertEqual(spec['kind'], kind)

    def test_plan_parses_parameters_from_card_text(self):
        self.assertEqual(layer.plan(_text('38th_independent'))['copy_threshold'], 4)
        colossus = layer.plan(_text('colossus'))
        self.assertEqual(colossus['count'], 3)
        self.assertEqual(colossus['card_type'], 'order')
        self.assertEqual(colossus['grant_text'], '抽 1 张牌。')
        wheels = layer.plan(_text('hell_on_wheels'))
        self.assertEqual(wheels['op_cost'], -2)
        self.assertEqual(wheels['family_word'], '谢尔曼')
        front = layer.plan(_text('second_front'))
        self.assertEqual(front['faction'], 'Germany')

    def test_plan_rejects_other_text(self):
        self.assertIsNone(layer.plan('抽 1 张牌。'))
        self.assertIsNone(layer.plan(''))
        self.assertIsNone(layer.run(None, 'self', '抽 1 张牌。'))


class Card38Tests(unittest.TestCase):
    def _state(self, copies=0):
        spec = {'self': {'cp': 20, 'support': ['38th_independent']},
                'opp': {'cp': 20}}
        gs, actions = _actions(spec)
        unit = gs.players['self'].units_on_board()[0]
        for _ in range(copies):
            gs.players['self'].hand.append(gs.new_instance('38th_independent', 'self'))
        return gs, actions, unit

    def test_static_inhibit_only_at_threshold(self):
        gs, actions, unit = self._state(copies=3)
        result = layer.run(actions, 'self', _text('38th_independent'))
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['copy_count'], 3)
        self.assertFalse(result['inhibited'], '复制数 3 < 阈值 4 ⇒ 不抑制')
        self.assertFalse(unit.inhibited)
        gs.players['self'].hand.append(gs.new_instance('38th_independent', 'self'))
        result = layer.run(actions, 'self', _text('38th_independent'),
                           card_inst=unit)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['copy_count'], 4)
        self.assertTrue(result['inhibited'], '复制数 4 ≥ 阈值 4 ⇒ 抑制本单位')
        self.assertTrue(unit.inhibited)
        self.assertEqual(unit.attack_delta, 0, 'inhibit 走既有写点（重置修正）')

    def test_slot_loss_copies_then_inhibits(self):
        gs, actions, unit = self._state(copies=3)
        hand_before = len(gs.players['self'].hand)
        result = layer.copy_on_slot_loss(actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['copied']), 1, '有 1 个来源 ⇒ 复制 1 份')
        self.assertEqual(result['shortfall'], 0)
        self.assertEqual(result['copy_count'], 4, '3 份旧复制 + 本次 1 份')
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1)
        self.assertEqual(result['inhibited'], [unit.inst])
        self.assertTrue(unit.inhibited)
        self.assertTrue(any(row[0] == 'copy_family_round2_slot_loss' for row in gs.log))

    def test_slot_loss_without_source_is_refused(self):
        gs, actions = _actions({'self': {'cp': 20, 'support': ['102nd_rifles']},
                                'opp': {'cp': 20}})
        hand_before = len(gs.players['self'].hand)
        result = layer.copy_on_slot_loss(actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertIn('38th_independent', result['reason'])
        self.assertEqual(len(gs.players['self'].hand), hand_before)

    def test_run_without_the_unit_is_refused(self):
        gs, actions = _actions({'self': {'cp': 20, 'support': ['102nd_rifles']},
                                'opp': {'cp': 20}})
        result = layer.run(actions, 'self', _text('38th_independent'))
        self.assertFalse(result['ok'], result)


class ColossusTests(unittest.TestCase):
    def test_three_order_copies_shuffled_into_friendly_deck(self):
        orders = _orders(4)
        gs, actions = _actions({'self': {'cp': 20, 'hand': ['colossus']},
                                'opp': {'cp': 20, 'deck': orders + ['1_infantry_regiment']}})
        deck_before = list(gs.players['self'].deck)
        rng_before = actions.deck.rng.calls
        result = layer.run(actions, 'self', _text('colossus'))
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 3, '敌方卡组里 ≥3 张指令 ⇒ 复制 3 张')
        self.assertEqual(result['shortfall'], 0)
        player = gs.players['self']
        self.assertEqual(len(player.deck), len(deck_before) + 3)
        copies = [gs.find(inst) for inst in result['copies']]
        self.assertTrue(all(copy is not None for copy in copies))
        for copy in copies:
            self.assertEqual(FACTS.get(copy.card_id)['type'], 'order',
                             '复制的是**指令**')
            self.assertIn(copy.card_id, orders)
            self.assertEqual(copy.granted_ability_text, ['抽 1 张牌。'],
                             '「使其获得：“抽 1 张牌。”」写进既有授予字段')
        self.assertTrue(result['shuffled'], '洗入＝整副洗切（deck.rng）')
        self.assertGreater(actions.deck.rng.calls, rng_before)
        self.assertTrue(any(row[0] == 'copy_family_round2_colossus' for row in gs.log))

    def test_empty_enemy_deck_is_refused_with_zero_change(self):
        gs, actions = _actions({'self': {'cp': 20, 'hand': ['colossus']},
                                'opp': {'cp': 20}})
        result = layer.run(actions, 'self', _text('colossus'))
        self.assertFalse(result['ok'], result)
        self.assertIn('没有指令', result['reason'])
        self.assertEqual(gs.players['self'].deck, [])


class HellOnWheelsTests(unittest.TestCase):
    def test_sherman_copy_gets_cost_and_double_attack(self):
        printed = FACTS.get('m4_sherman')['attack']
        self.assertIsInstance(printed, int)
        gs, actions = _actions({'self': {'cp': 20, 'hand': ['hell_on_wheels'],
                                         'support': ['m4_sherman']},
                                'opp': {'cp': 20}})
        tank = gs.players['self'].units_on_board()[0]
        hand_before = len(gs.players['self'].hand)
        result = layer.run(actions, 'self', _text('hell_on_wheels'), target=tank)
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1, '落点＝手牌（假设）')
        copy = gs.find(result['copy'])
        self.assertIsNotNone(copy)
        self.assertEqual(copy.card_id, 'm4_sherman')
        self.assertEqual(copy.action_cost_delta, -2, '复制体获得 -2 行动花费')
        self.assertTrue(result['doubled'], '谢尔曼 ⇒ 攻击力翻倍')
        self.assertEqual(copy.current_stats(FACTS)['attack'], printed * 2)

    def test_non_sherman_tank_gets_no_double_attack(self):
        gs, actions = _actions({'self': {'cp': 20, 'hand': ['hell_on_wheels'],
                                         'support': ['panzer_35t']},
                                'opp': {'cp': 20}})
        tank = gs.players['self'].units_on_board()[0]
        result = layer.run(actions, 'self', _text('hell_on_wheels'), target=tank)
        self.assertTrue(result['ok'], result)
        self.assertFalse(result['doubled'])
        self.assertEqual(gs.find(result['copy']).action_cost_delta, -2)

    def test_non_tank_target_is_refused(self):
        gs, actions = _actions({'self': {'cp': 20, 'hand': ['hell_on_wheels'],
                                         'support': ['1_infantry_regiment']},
                                'opp': {'cp': 20}})
        infantry = gs.players['self'].units_on_board()[0]
        hand_before = len(gs.players['self'].hand)
        result = layer.run(actions, 'self', _text('hell_on_wheels'), target=infantry)
        self.assertFalse(result['ok'], result)
        self.assertIn('坦克', result['reason'])
        self.assertEqual(len(gs.players['self'].hand), hand_before)

    def test_full_hand_refuses_copy_with_zero_change(self):
        fillers = ['production_order'] * 9
        gs, actions = _actions({'self': {'cp': 20, 'hand': fillers,
                                         'support': ['m4_sherman']},
                                'opp': {'cp': 20}})
        tank = gs.players['self'].units_on_board()[0]
        result = layer.run(actions, 'self', _text('hell_on_wheels'), target=tank)
        self.assertFalse(result['ok'], result)
        self.assertIn('满', result['reason'])
        self.assertEqual(len(gs.players['self'].hand), 9, '拒绝时零改动')


class SecondFrontTests(unittest.TestCase):
    def test_remove_then_return_and_copy_at_next_enemy_turn_end(self):
        gs, actions = _actions({'self': {'cp': 20, 'hand': ['second_front'],
                                         'support': ['1_infantry_regiment']},
                                'opp': {'cp': 20}})
        victim = gs.players['self'].units_on_board()[0]
        result = layer.run(actions, 'self', _text('second_front'), target=victim)
        self.assertTrue(result['ok'], result)
        self.assertNotIn(victim, gs.players['self'].units_on_board(), '先移除目标')
        engine = layer.turn_engine(gs)
        pending = engine.pending()
        self.assertEqual(len(pending), 1, '有 1 条延迟结算')
        self.assertEqual(pending[0]['fire_turn'], gs.turn + 2,
                         '「下个敌方回合结束时」＝当前回合 +2（既有 TurnEngine 口径）')
        engine.advance('self')                 # 回合 +1：尚未到期
        fired = engine.advance('opp')          # 「下个敌方回合结束时」→ 到期结算
        self.assertEqual(len(fired), 1, fired)
        self.assertFalse(fired[0]['result']['deploy_triggered'],
                         '效果进场不触发部署类效果（所有者口径）')
        units = [u for u in gs.players['self'].units_on_board()
                 if u.card_id == '1_infantry_regiment']
        self.assertEqual(len(units), 2, '返回 1 ＋ 复制 1 ＝ 1→2')
        self.assertTrue(any(row[0] == 'copy_family_round2_second_front' for row in gs.log))

    def test_non_german_army_target_is_refused(self):
        gs, actions = _actions({'self': {'cp': 20, 'hand': ['second_front'],
                                         'support': ['1st_infantry_regiment']},
                                'opp': {'cp': 20}})
        target = gs.players['self'].units_on_board()[0]
        result = layer.run(actions, 'self', _text('second_front'), target=target)
        self.assertFalse(result['ok'], result)
        self.assertIn('德国', result['reason'])
        self.assertIn(target, gs.players['self'].units_on_board(), '拒绝时零改动')

    def test_air_unit_target_is_refused(self):
        gs, actions = _actions({'self': {'cp': 20, 'hand': ['second_front'],
                                         'support': ['bf_109e7_trop']},
                                'opp': {'cp': 20}})
        target = gs.players['self'].units_on_board()[0]
        result = layer.run(actions, 'self', _text('second_front'), target=target)
        self.assertFalse(result['ok'], result)
        self.assertIn('陆军', result['reason'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
