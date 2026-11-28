"""剩余反制族统一通道认账＋运行时回归（W-05 第八批，轮 131）。

四族在引擎里早已逐张实现，此前两把尺的口径没有覆盖（或误标"有意拒绝（反制未建模）"）：
  · ORDER（指令反制 8 张）→ `actions.play_order` 反制链
  · TURN_END（2 张）→ `turn_flow.TurnFlow.end` 反制循环
  · FRIENDLY_DEATH（4 张）→ `actions.resolve_friendly_death_counters`
  · DRAW（1 张）→ `actions.resolve_extra_draw_counters`

判据：消费者证据串必须仍在源文件；真实入口运行时回归（ultra 反制并抽牌、dowding_system 花费门槛、
foiled_plans 按花费伤总部、rescue_mission 复制 2 张、first_responders 加第 5 步兵旅）；
`a_bridge_too_far` 带"否则"从句 ⇒ 执行尺仍按"多触发未接线"（诚实口径，不硬算已接线）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import card_rule_channels as channels  # noqa: E402
import effect_lang  # noqa: E402
import receipt_execution_coverage as rec  # noqa: E402
from actions import (Actions, DRAW_COUNTER_EVIDENCE, DRAW_COUNTER_TEXT,
                     FRIENDLY_DEATH_COUNTER_EVIDENCE, FRIENDLY_DEATH_COUNTER_TEXT,
                     ORDER_COUNTER_EVIDENCE, ORDER_COUNTER_TEXT)  # noqa: E402
from damage import destroy_unit  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402
from turn_flow import TURN_END_COUNTER_EVIDENCE, TURN_END_COUNTER_TEXT, TurnFlow  # noqa: E402

ACTIONS_SOURCE = (pathlib.Path(__file__).resolve().parent / 'actions.py').read_text(encoding='utf-8')
TURN_FLOW_SOURCE = (pathlib.Path(__file__).resolve().parent / 'turn_flow.py').read_text(encoding='utf-8')

EXPECTED_STATES = {
    'order_counter': '使用指令反制已接线',
    'turn_end_counter': '回合结束反制已接线',
    'friendly_death_counter': '友方死亡反制已接线',
    'draw_counter': '抽牌反制已接线',
}


def find_order(min_cost, max_cost=99):
    """找一张花费在区间内、**能无 choice 直接结算**的简单指令（用真实入口试跑，避免 develop/抉择卡）。"""
    facts = CardFacts()
    for card_id, card in facts.catalog.cards.items():
        if card.get('type') != 'order' or not (card.get('effect') or '').strip():
            continue
        compiled = effect_lang.compile_effect(card['effect'], card['type'])
        if compiled is None or compiled.get('requires_target'):
            continue
        cost = card.get('cost')
        if not (isinstance(cost, int) and min_cost <= cost <= max_cost):
            continue
        gs = build_state(facts, {'self': {'cp': 30, 'hand': [card_id],
                                          'deck': ['production_order'] * 6},
                                 'opp': {'cp': 10, 'deck': ['production_order'] * 6}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        if actions.play_order('self', gs.players['self'].hand[0]).get('ok'):
            return card_id
    raise AssertionError('找不到花费在 %s..%s 的简单指令卡' % (min_cost, max_cost))


def play_order_with_counter(counter_id, order_id, *, activate=True):
    facts = CardFacts()
    gs = build_state(facts, {'self': {'cp': 30, 'hand': [order_id],
                                      'deck': ['production_order'] * 6},
                             'opp': {'cp': 10, 'deck': ['production_order'] * 6}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    card = gs.new_instance(counter_id, 'opp', 'hand')
    gs.players['opp'].hand.append(card)
    card.counter_activated = activate
    order = gs.players['self'].hand[0]
    result = actions.play_order('self', order)
    return gs, actions, card, order, result


class ChannelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.report = rec.audit(cls.facts)
        cls.rows = {row['card_id']: row for row in cls.report['rows']}

    def test_consumer_evidence_strings_are_alive(self):
        for counter_id, evidence in ORDER_COUNTER_EVIDENCE.items():
            with self.subTest(counter=counter_id):
                self.assertIn(evidence, ACTIONS_SOURCE, counter_id)
        for counter_id, evidence in FRIENDLY_DEATH_COUNTER_EVIDENCE.items():
            with self.subTest(counter=counter_id):
                self.assertIn(evidence, ACTIONS_SOURCE, counter_id)
        for counter_id, evidence in DRAW_COUNTER_EVIDENCE.items():
            with self.subTest(counter=counter_id):
                self.assertIn(evidence, ACTIONS_SOURCE, counter_id)
        for counter_id, evidence in TURN_END_COUNTER_EVIDENCE.items():
            with self.subTest(counter=counter_id):
                self.assertIn(evidence, TURN_FLOW_SOURCE, counter_id)

    def test_all_recognised_with_family_state(self):
        groups = (
            ('order_counter', ORDER_COUNTER_TEXT),
            ('friendly_death_counter', FRIENDLY_DEATH_COUNTER_TEXT),
            ('draw_counter', DRAW_COUNTER_TEXT),
            ('turn_end_counter', TURN_END_COUNTER_TEXT),
        )
        for family, mapping in groups:
            for counter_id, text in mapping.items():
                with self.subTest(family=family, counter=counter_id):
                    recognised = channels.recognized(text)
                    self.assertIsNotNone(recognised, counter_id)
                    self.assertEqual(recognised['channel'], 'counter_family')
                    self.assertEqual(recognised['family'], family)
                    expected = EXPECTED_STATES[family]
                    if counter_id == 'a_bridge_too_far':
                        # 轮 207：否则段（消灭前线所有单位）已在 `TurnFlow.end` 实现并认账 ⇒
                        # 执行尺记为「回合结束反制已接线」（不再属于多触发未接线）。
                        self.assertEqual(self.rows[counter_id]['state'],
                                         '回合结束反制已接线')
                        continue
                    self.assertEqual(self.rows[counter_id]['state'], expected)

    def test_compiler_counts_only_the_two_newly_compilable(self):
        coverage = effect_lang.coverage_multi(self.facts)
        self.assertEqual(coverage['channel_matched'].get('counter_family'), 2)

    def test_unknown_text_not_recognised(self):
        self.assertIsNone(channels.recognized('敌方使用指令时，抽 1 张牌。'))


class RuntimeTests(unittest.TestCase):
    def test_ultra_counters_order_and_draws(self):
        gs, actions, card, order, result = play_order_with_counter('ultra', find_order(0, 1))
        self.assertTrue(result.get('ok'), result)
        self.assertTrue(result.get('countered'), result)
        self.assertEqual(card.zone, 'discard')
        self.assertEqual([c.card_id for c in gs.players['opp'].hand], ['production_order'])

    def test_dowding_system_cost_threshold(self):
        cheap = find_order(0, 3)
        gs, actions, card, order, result = play_order_with_counter('dowding_system', cheap)
        self.assertFalse(result.get('countered'), '花费 <4 的指令不应被反制')
        self.assertEqual(card.zone, 'hand')

        expensive = find_order(4)
        gs2, actions2, card2, order2, result2 = play_order_with_counter('dowding_system', expensive)
        self.assertTrue(result2.get('countered'), result2)
        self.assertEqual(card2.zone, 'discard')

    def test_foiled_plans_damages_enemy_hq_equal_to_cost(self):
        order_id = find_order(2, 6)
        gs, actions, card, order, result = play_order_with_counter('foiled_plans', order_id)
        cost = gs.facts.get(order_id)['cost']
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(gs.players['self'].hq, 20 - cost, order_id)

    def test_rescue_mission_copies_two_cards(self):
        facts = CardFacts()
        gs = build_state(facts, {'self': {'cp': 30, 'support': ['102nd_rifles'],
                                          'deck': ['production_order'] * 6},
                                 'opp': {'cp': 10, 'deck': ['production_order'] * 6}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        card = gs.new_instance('rescue_mission', 'self', 'hand')
        gs.players['self'].hand.append(card)
        card.counter_activated = True
        victim = gs.players['self'].support[0]
        hand_before = len(gs.players['self'].hand)
        destroy_unit(actions, victim, reason='probe')
        self.assertEqual(len(gs.players['self'].hand), hand_before + 2,
                         [c.card_id for c in gs.players['self'].hand])
        self.assertEqual([c.card_id for c in gs.players['self'].hand].count('102nd_rifles'), 2)

    def test_first_responders_adds_fifth_brigade_at_enemy_turn_end(self):
        facts = CardFacts()
        gs = build_state(facts, {'self': {'cp': 30, 'support': ['102nd_rifles'],
                                          'deck': ['production_order'] * 6},
                                 'opp': {'cp': 30, 'deck': ['production_order'] * 6}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        card = gs.new_instance('first_responders', 'self', 'hand')
        gs.players['self'].hand.append(card)
        card.counter_activated = True
        flow = TurnFlow(gs, actions)
        result = flow.end('opp')
        self.assertEqual([u.card_id for u in gs.players['self'].units_on_board()],
                         ['102nd_rifles', '5th_brigade'])
        self.assertEqual(result.get('counter_fired'), [card.inst])

    def test_inactive_counter_does_not_fire(self):
        gs, actions, card, order, result = play_order_with_counter('ultra', find_order(0, 1),
                                                                   activate=False)
        self.assertFalse(result.get('countered'))
        self.assertEqual(card.zone, 'hand')


if __name__ == '__main__':
    unittest.main(verbosity=2)
