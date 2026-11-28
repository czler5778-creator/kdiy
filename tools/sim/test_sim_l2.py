"""L2 回归：移动合法性 ＋ 牌库与抽牌流程。

跑：python -X utf8 tools/sim/test_sim_l2.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from deck import DECK_SIZE, HAND_LIMIT, Deck  # noqa: E402
from facts import FRONTLINE, SUPPORT, CardFacts  # noqa: E402
from movement import Movement, has_blitz  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402


def id_where(facts, predicate, label):
    for i, c in facts.catalog.cards.items():
        if predicate(c):
            return i
    raise AssertionError('卡池里找不到%s' % label)


class MovementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.infantry = id_where(cls.facts, lambda c: c.get('type') == 'infantry'
                                and c.get('faction') == 'Germany', '德国步兵')
        cls.arty = id_where(cls.facts, lambda c: c.get('type') == 'artillery', '炮兵')
        cls.blitz = id_where(cls.facts, lambda c: c.get('type') == 'infantry'
                             and 'blitz' in (c.get('attributes') or []), '闪击步兵')
        cls.smoke = id_where(cls.facts, lambda c: 'smokescreen' in (c.get('attributes') or []),
                             '烟幕单位')

    def _setup(self, card_id):
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 30,
                                               'support': [card_id, None, None, None]}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        return gs, actions, Movement(actions), gs.players['self'].support[0]

    def test_infantry_can_move_to_frontline(self):
        gs, actions, move, inst = self._setup(self.infantry)
        result = move.move('self', inst, FRONTLINE, 0)
        self.assertTrue(result['ok'], result.get('reason'))
        self.assertEqual(inst.zone, FRONTLINE)

    def test_artillery_cannot_hold_frontline(self):
        gs, actions, move, inst = self._setup(self.arty)
        result = move.move('self', inst, FRONTLINE, 0)
        self.assertFalse(result['ok'])
        self.assertIn('步兵／坦克', result['reason'])

    def test_move_costs_action_and_marks_used(self):
        gs, actions, move, inst = self._setup(self.infantry)
        gs.players['self'].support[0].deployed_turn = 0     # 假设早在场
        before = gs.players['self'].command_points
        result = move.move('self', inst, FRONTLINE, 0)
        self.assertTrue(result['ok'])
        self.assertLess(gs.players['self'].command_points, before, '移动应消耗行动费')
        self.assertEqual(inst.action_used, 1, '移动后应记为已行动 1 次')

    def test_summoning_sickness_blocks_same_turn_action(self):
        """非闪击单位部署当回合不能行动。"""
        gs, actions, move, inst = self._setup(self.infantry)
        inst.deployed_turn = gs.turn
        if has_blitz(self.facts, inst):
            self.skipTest('这张卡带闪击')
        ok, reason = move.can_act(inst)
        self.assertFalse(ok)
        self.assertIn('部署当回合', reason)

    def test_blitz_can_act_the_turn_it_is_deployed(self):
        gs, actions, move, inst = self._setup(self.blitz)
        inst.deployed_turn = gs.turn
        ok, reason = move.can_act(inst)
        self.assertTrue(ok, '闪击单位当回合即可行动：%s' % reason)

    def test_smokescreen_is_lost_after_acting(self):
        gs, actions, move, inst = self._setup(self.smoke)
        self.assertTrue(move.is_protected_by_smokescreen(inst))
        inst.action_used = 0
        inst.deployed_turn = 0
        move.move('self', inst, SUPPORT, 1)
        self.assertFalse(move.is_protected_by_smokescreen(inst), '行动后应失去烟幕')

    def test_second_action_in_same_turn_is_refused(self):
        gs, actions, move, inst = self._setup(self.infantry)
        inst.deployed_turn = 0
        self.assertTrue(move.move('self', inst, FRONTLINE, 0)['ok'])
        second = move.move('self', inst, SUPPORT, 0)
        self.assertFalse(second['ok'])
        self.assertIn('上限', second['reason'])


class DeckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _deck(self, seed=0, cards=None, hand=None):
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 12, 'hand': hand or []},
                                      'opp': {'slots': 12, 'cp': 12}})
        deck = Deck(gs, None, seed=seed)
        # 洗牌测试必须用**不同**卡，否则看不出顺序差异
        cards = cards if cards is not None else [
            '101_infantry_regiment', '102_grenadier', '104_panzergrenadier',
            '108_panzergrenadier', '1097_volksgrenadier', 'king_tiger']
        deck.load('self', cards)
        return gs, deck

    def test_shuffle_is_deterministic_by_seed(self):
        gs1, d1 = self._deck(seed=5)
        gs2, d2 = self._deck(seed=5)
        self.assertEqual([i.card_id for i in gs1.players['self'].deck],
                         [i.card_id for i in gs2.players['self'].deck])
        gs3, d3 = self._deck(seed=6)
        self.assertNotEqual([i.card_id for i in gs1.players['self'].deck],
                            [i.card_id for i in gs3.players['self'].deck])

    def test_draw_moves_card_from_deck_to_hand(self):
        gs, deck = self._deck()
        before = len(gs.players['self'].deck)
        result = deck.draw('self')
        self.assertEqual(len(gs.players['self'].hand), 1)
        self.assertEqual(len(gs.players['self'].deck), before - 1)
        self.assertEqual(result['card_id'], gs.players['self'].hand[0].card_id)

    def test_starting_hand_size(self):
        gs, deck = self._deck()
        dealt = deck.deal_starting_hands()
        self.assertEqual(len(dealt['self']), 4, '起手 4 张')
        self.assertEqual(len(gs.players['self'].hand), 4)

    def test_hand_limit_discards_the_drawn_card(self):
        gs, deck = self._deck(hand=['101_infantry_regiment'] * HAND_LIMIT)
        result = deck.draw('self')
        self.assertEqual(result['overflow'], 1, '手牌已满 → 抽到的牌进弃牌')
        self.assertEqual(len(gs.players['self'].hand), HAND_LIMIT)

    def test_end_of_turn_discards_overflow(self):
        gs, deck = self._deck(hand=['101_infantry_regiment'] * (HAND_LIMIT + 2))
        discarded = deck.end_of_turn_discard('self')
        self.assertEqual(len(discarded), 2)
        self.assertEqual(len(gs.players['self'].hand), HAND_LIMIT)

    def test_fatigue_damage_increases_when_deck_is_empty(self):
        gs, deck = self._deck(cards=['101_infantry_regiment'])
        deck.draw('self')                     # 牌库空
        first = deck.draw('self')
        second = deck.draw('self')
        self.assertEqual(first['fatigue_damage'], 1, '第 1 次疲劳 1 点')
        self.assertEqual(second['fatigue_damage'], 2, '第 2 次疲劳 2 点')
        self.assertEqual(gs.players['self'].hq, 20 - 3)
        self.assertEqual(deck.fatigue_count('self'), 2)

    def test_fatigue_accumulates_when_deck_is_empty(self):
        gs, deck = self._deck(cards=[])
        total = 0
        for _ in range(3):
            total += deck.draw('self')['fatigue_damage']
        self.assertEqual(total, 1 + 2 + 3, '疲劳伤害递增：1、2、3')
        self.assertEqual(deck.fatigue_count('self'), 3)
        self.assertEqual(gs.players['self'].hq, 20 - total)

    def test_deck_state_is_serializable(self):
        gs, deck = self._deck()
        state = deck.state('self')
        self.assertEqual(set(state), {'deck', 'hand', 'discard', 'fatigue', 'drawn'})

    def test_official_deck_size_constant(self):
        self.assertEqual(DECK_SIZE, 39, '官方每副 39 张常规牌')


if __name__ == '__main__':
    unittest.main(verbosity=2)
