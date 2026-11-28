"""轮 177 守卫：5 张简单指令/静态卡（supply_drop／scorched_earth／patriotic_firestorm／irregular_recruits／colonial_dreams）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, FRONTLINE, SUPPORT
from scenario import build_state
from effect_lang import compile_effect
from keywords import has_word

TANK = 'a34_comet'    # 任意坦克（卡池真实 id）
INFANTRY = '101_infantry_regiment'
PLAIN = '102nd_rifles'


class Batch177Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand=(), support_self=(), support_opp=(), self_hand_extra=(), opp_hand_extra=()):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12,
                                               'deck': ['102nd_rifles'] * 8,
                                               'hand': list(hand) + list(self_hand_extra),
                                               'support': list(support_self)},
                                      'opp': {'cp': 30, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 8,
                                              'hand': list(opp_hand_extra),
                                              'support': list(support_opp)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _order(self, gs, card_id):
        return next(i for i in gs.players['self'].hand if i.card_id == card_id)

    def test_bindings(self):
        expected = {'supply_drop': 'supply_drop_guard_tank_infantry',
                    'scorched_earth': 'scorched_earth_action_cost_four',
                    'patriotic_firestorm': 'temp_support_attack',
                    'irregular_recruits': 'random_two_named_tokens',
                    'colonial_dreams': 'chinese_draw_by_unit_count'}
        for card_id, template in expected.items():
            with self.subTest(card=card_id):
                card = self.facts.get(card_id)
                self.assertEqual(compile_effect((card.get('effect') or '').strip(),
                                                card.get('type'))['name'], template)

    def test_supply_drop_buffs_guard_and_drops_smokescreen(self):
        gs, actions = self._setup(hand=['supply_drop'], support_self=[INFANTRY])
        unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == INFANTRY)
        defense = unit.current_stats(self.facts, gs)['defense']
        result = actions.play_order('self', self._order(gs, 'supply_drop'), target=unit)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(unit.current_stats(self.facts, gs)['defense'], defense + 4)
        self.assertTrue(has_word(self.facts, unit, '守护'))

    def test_supply_drop_refuses_non_tank_infantry(self):
        gs, actions = self._setup(hand=['supply_drop'], support_self=['a34_comet'])
        # a34_comet 是坦克；改用空军（fighter）验证拒绝
        gs2, actions2 = self._setup(hand=['supply_drop'], support_self=['a36_apache'])
        fighter = next(i for i in gs2.players['self'].units_on_board())
        defense = fighter.current_stats(self.facts, gs2)['defense']
        result = actions2.play_order('self', self._order(gs2, 'supply_drop'), target=fighter)
        actions2.drain_events()
        self.assertFalse(result.get('ok'), result)
        self.assertEqual(fighter.current_stats(self.facts, gs2)['defense'], defense, '反例：零改动')

    def test_scorched_earth_sets_all_action_costs_to_four(self):
        gs, actions = self._setup(hand=['scorched_earth'], support_self=[INFANTRY, TANK],
                                  support_opp=[PLAIN])
        result = actions.play_order('self', self._order(gs, 'scorched_earth'))
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        for side in ('self', 'opp'):
            for inst in gs.players[side].units_on_board():
                printed = int(self.facts.get(inst.card_id).get('operation_cost') or 0)
                self.assertEqual(printed + inst.action_cost_delta, 4,
                                 '%s 的行动花费应为 4' % inst.card_id)

    def test_patriotic_firestorm_only_support_lane_and_expires(self):
        gs, actions = self._setup(hand=['patriotic_firestorm'],
                                  support_self=[INFANTRY])
        # 一个单位放前线
        front_unit = gs.new_instance(PLAIN, 'self', FRONTLINE)
        gs.players['self'].place(front_unit, FRONTLINE)
        support_unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == INFANTRY)
        base = support_unit.current_stats(self.facts, gs)['attack']
        front_base = front_unit.current_stats(self.facts, gs)['attack']
        result = actions.play_order('self', self._order(gs, 'patriotic_firestorm'))
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(support_unit.current_stats(self.facts, gs)['attack'], base + 2)
        self.assertEqual(front_unit.current_stats(self.facts, gs)['attack'], front_base,
                         '反例：前线单位不受影响')
        support_unit.expire_temporary_buffs(gs.turn)
        self.assertEqual(support_unit.current_stats(self.facts, gs)['attack'], base,
                         '回合结束回收')

    def test_irregular_recruits_adds_two_named_tokens(self):
        gs, actions = self._setup(hand=['irregular_recruits'])
        hand_before = len(gs.players['self'].hand)
        result = actions.play_order('self', self._order(gs, 'irregular_recruits'))
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        made = [row['card_id'] for row in result['made']]
        self.assertEqual(len(made), 2)
        self.assertTrue(all(card_id in ('light_infantry', 'blast') for card_id in made), made)
        self.assertEqual(len(gs.players['self'].hand), hand_before - 1 + 2)

    def test_colonial_dreams_draws_for_more_unit_cards(self):
        # 自己手牌多 2 张单位牌 ⇒ 自己抽 2
        gs, actions = self._setup(hand=['colonial_dreams'], self_hand_extra=[INFANTRY, TANK])
        deck_before = len(gs.players['self'].deck)
        result = actions.play_order('self', self._order(gs, 'colonial_dreams'))
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['winner'], 'self')
        self.assertEqual(len(gs.players['self'].deck), deck_before - 2)

    def test_colonial_dreams_tie_is_no_action(self):
        gs, actions = self._setup(hand=['colonial_dreams'])
        self_deck = len(gs.players['self'].deck)
        opp_deck = len(gs.players['opp'].deck)
        result = actions.play_order('self', self._order(gs, 'colonial_dreams'))
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertIsNone(result['draw'], '平局零动作（反例）')
        self.assertEqual(len(gs.players['self'].deck), self_deck)
        self.assertEqual(len(gs.players['opp'].deck), opp_deck)

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup(hand=['irregular_recruits'])
            result = actions.play_order('self', self._order(gs, 'irregular_recruits'))
            actions.drain_events()
            snaps.append((result['ok'], [row['card_id'] for row in result['made']]))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
