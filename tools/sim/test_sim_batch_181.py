"""轮 181 守卫：momentum／line_of_engagement／raaf_walrus_vet（位置型行动费光环）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, FRONTLINE, SUPPORT
from scenario import build_state
from effect_lang import compile_effect
import auras

SOURCE = 'raaf_walrus_vet'
PLAIN = '101_infantry_regiment'
OTHER = '102nd_rifles'


class Batch181Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand=(), support_self=(), support_opp=()):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12,
                                               'deck': ['102nd_rifles'] * 8,
                                               'hand': list(hand), 'support': list(support_self)},
                                      'opp': {'cp': 30, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 8,
                                              'support': list(support_opp)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _order(self, gs, card_id):
        return next(i for i in gs.players['self'].hand if i.card_id == card_id)

    def test_bindings(self):
        cases = {'momentum': 'momentum_add_named_to_frontline',
                 'line_of_engagement': 'add_two_named_one_frontline',
                 'raaf_walrus_vet': 'aura_left_op_cost_minus_one'}
        for card_id, template in cases.items():
            with self.subTest(card=card_id):
                card = self.facts.get(card_id)
                self.assertEqual(compile_effect((card.get('effect') or '').strip(),
                                                card.get('type'))['name'], template)

    def test_momentum_adds_two_to_frontline_when_enemy_absent(self):
        gs, actions = self._setup(hand=['momentum'])
        result = actions.play_order('self', self._order(gs, 'momentum'))
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['placed']), 2)
        cards = [i.card_id for i in gs.players['self'].lane(FRONTLINE) if i is not None]
        self.assertEqual(cards, ['panzer_ib'] * 2)

    def test_momentum_no_action_when_enemy_frontline_occupied(self):
        gs, actions = self._setup(hand=['momentum'], support_opp=[PLAIN])
        enemy_unit = next(i for i in gs.players['opp'].units_on_board())
        gs.players['opp'].support.remove(enemy_unit)
        gs.players['opp'].place(enemy_unit, FRONTLINE)
        result = actions.play_order('self', self._order(gs, 'momentum'))
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['placed'], [], '敌方前线有单位 ⇒ 零动作（反例）')

    def test_line_of_engagement_splits_frontline_and_support(self):
        gs, actions = self._setup(hand=['line_of_engagement'])
        result = actions.play_order('self', self._order(gs, 'line_of_engagement'))
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['placed']['frontline']), 1, '1 张进前线')
        self.assertEqual(len(result['placed']['support']), 1, '另 1 张进支援阵线')
        self.assertEqual([i.card_id for i in gs.players['self'].lane(FRONTLINE) if i is not None],
                         ['light_infantry'])
        self.assertEqual([i.card_id for i in gs.players['self'].lane(SUPPORT) if i is not None],
                         ['light_infantry'])

    def test_raaf_walrus_left_units_get_op_cost_aura(self):
        gs, actions = self._setup()
        player = gs.players['self']
        source = gs.new_instance(SOURCE, 'self', SUPPORT)
        player.place(source, SUPPORT, 2)
        left = gs.new_instance(PLAIN, 'self', SUPPORT)
        player.place(left, SUPPORT, 1)
        right = gs.new_instance(OTHER, 'self', SUPPORT)
        player.place(right, SUPPORT, 3)
        delta_left, _sources = auras.op_cost_delta(gs, left)
        delta_right, _ = auras.op_cost_delta(gs, right)
        self.assertEqual(delta_left, -1, '来源左侧单位获得 -1 行动花费')
        self.assertEqual(delta_right, 0, '反例：右侧不获得')


if __name__ == '__main__':
    unittest.main(verbosity=2)
