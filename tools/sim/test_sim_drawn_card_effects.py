"""“抽取：”四张官方对象的全集、逐卡差异、正反行为与回放测试。"""
import copy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from deck import Deck, HAND_LIMIT
import drawn_card_effects
from facts import CardFacts
import receipt_execution_coverage as execution_coverage
from scenario import build_state
from triggers import RuleRegistry


class DrawnCardEffectsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _draw(self, card_id, spec=None):
        gs = build_state(self.facts, spec or {'self': {'cp': 20}, 'opp': {'cp': 20}})
        deck = Deck(gs, None, seed=7)
        deck.load('self', [card_id])
        deck.load('opp', ['102nd_rifles'])
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        result = deck.draw('self', 1, actions)
        return gs, actions, result

    def test_official_family_is_complete_and_exactly_adjudicated(self):
        expected = ('4th_alabama', 'pb2y_coronado', 'resistance_b', 'strike_group')
        self.assertEqual(drawn_card_effects.official_family(self.facts), expected)
        self.assertEqual(tuple(sorted(drawn_card_effects.FAMILY)), expected)
        self.assertEqual(drawn_card_effects.executable_card_ids(self.facts),
                         ('4th_alabama', 'pb2y_coronado', 'strike_group'))
        decision = drawn_card_effects.adjudicate(self.facts, 'resistance_b')
        self.assertEqual(decision['state'], 'blocked')
        self.assertTrue(decision['reason'])

    def test_4th_alabama_resolves_after_entering_hand(self):
        spec = {'self': {'cp': 20, 'support': ['102nd_rifles']}, 'opp': {'cp': 20}}
        gs, _, result = self._draw('4th_alabama', spec)
        self.assertEqual(len(result['drawn']), 1)
        self.assertEqual(gs.players['self'].support[0].attack_delta, 1)
        receipt = gs.drawn_card_triggers[0]
        self.assertEqual((receipt['card_id'], receipt['template'], receipt['state']),
                         ('4th_alabama', 'group_temporary_stat', 'resolved'))

    def test_pb2y_runs_only_its_drawn_clause(self):
        gs, _, _ = self._draw('pb2y_coronado')
        self.assertEqual([inst.card_id for inst in gs.players['self'].support if inst is not None],
                         ['brewster_f2a'])
        receipt = gs.drawn_card_triggers[0]
        self.assertEqual(receipt['template'], 'add_named_to_support')
        # PB2Y 本体仍在手中；第二行常驻光环没有被当作抽到效果提前执行。
        self.assertEqual([inst.card_id for inst in gs.players['self'].hand], ['pb2y_coronado'])
        self.assertEqual(gs.players['self'].support[0].attack_delta, 0)

    def test_unresolved_cards_are_structured_fail_closed(self):
        gs, actions, _ = self._draw('resistance_b')
        receipt = gs.drawn_card_triggers[0]
        self.assertEqual(receipt['state'], 'blocked')
        self.assertFalse(receipt['ok'])
        self.assertEqual(actions.mutations, [])
        self.assertEqual(gs.players['self'].command_points, 20)
        self.assertEqual(gs.players['self'].hq, 20)

    def test_strike_group_draws_an_air_unit_but_does_not_play_its_buff(self):
        gs = build_state(self.facts, {'self': {'cp': 20}, 'opp': {'cp': 20}})
        deck = Deck(gs, None, seed=7)
        deck.load('self', ['strike_group', 'pb2y_coronado'])
        # 固定初抽为航母打击群；其抽取子句随后从剩余牌库检索空军 PB2Y。
        gs.players['self'].deck.sort(key=lambda inst: 0 if inst.card_id == 'strike_group' else 1)
        deck.load('opp', ['102nd_rifles'])
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        deck.draw('self', 1, actions)
        self.assertEqual([inst.card_id for inst in gs.players['self'].hand],
                         ['strike_group', 'pb2y_coronado'])
        # 嵌套抽到 PB2Y 后，它自己的抽取子句继续进入同一事件队列。
        self.assertEqual([inst.card_id for inst in gs.players['self'].support if inst],
                         ['brewster_f2a'])
        receipts = gs.drawn_card_triggers
        self.assertEqual([row['card_id'] for row in receipts],
                         ['strike_group', 'pb2y_coronado'])
        self.assertEqual(receipts[0]['template'], 'draw_filtered')

    def test_overflow_discard_does_not_fire_drawn_card_effect(self):
        hand = ['102nd_rifles'] * HAND_LIMIT
        gs, _, result = self._draw('4th_alabama',
                                   {'self': {'cp': 20, 'hand': hand,
                                             'support': ['102nd_rifles']},
                                    'opp': {'cp': 20}})
        self.assertEqual(result['overflow'], 1)
        self.assertEqual(gs.players['self'].support[0].attack_delta, 0)
        self.assertFalse(getattr(gs, 'drawn_card_triggers', None))

    def test_non_family_draw_is_a_negative(self):
        gs, _, _ = self._draw('102nd_rifles')
        self.assertFalse(getattr(gs, 'drawn_card_triggers', None))

    def test_two_fresh_runs_have_identical_structured_receipts(self):
        first = self._draw('pb2y_coronado')[0]
        second = self._draw('pb2y_coronado')[0]
        self.assertEqual(copy.deepcopy(first.drawn_card_triggers),
                         copy.deepcopy(second.drawn_card_triggers))

    def test_execution_audit_moves_only_the_executable_cards(self):
        rows = {row['card_id']: row for row in execution_coverage.audit(self.facts)['rows']}
        for card_id in ('4th_alabama', 'pb2y_coronado', 'strike_group'):
            self.assertEqual(rows[card_id]['state'], '抽取卡自身触发已接线')
        # 轮 266：`resistance_b` 已由 order_lab 真实 play_order 认账（抽到即结算、己方总部 -1）
        self.assertEqual(rows['resistance_b']['state'], '打出即结算')


if __name__ == '__main__':
    unittest.main(verbosity=2)
