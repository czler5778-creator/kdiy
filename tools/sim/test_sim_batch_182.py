"""轮 182 守卫：ferocious_assault／repel_the_attack／hel。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from effect_lang import compile_effect
import immunity

INFANTRY = '101_infantry_regiment'
PLAIN = '102nd_rifles'
LEGION = 'legions'


class Batch182Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand=(), support_self=(), support_opp=(), opp_hand=(), slots=12):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': slots,
                                               'deck': ['102nd_rifles'] * 8,
                                               'hand': list(hand), 'support': list(support_self)},
                                      'opp': {'cp': 30, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 8,
                                              'hand': list(opp_hand),
                                              'support': list(support_opp)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _order(self, gs, card_id):
        return next(i for i in gs.players['self'].hand if i.card_id == card_id)

    def test_bindings(self):
        cases = {'ferocious_assault': 'destroy_infantry_then_lose_slot',
                 'repel_the_attack': 'retreat_all_enemies_then_maybe_end_turn',
                 'hel': 'legion_defense_and_hq_immunity'}
        for card_id, template in cases.items():
            with self.subTest(card=card_id):
                card = self.facts.get(card_id)
                self.assertEqual(compile_effect((card.get('effect') or '').strip(),
                                                card.get('type'))['name'], template)

    def test_ferocious_assault_destroys_and_loses_slot_when_attack_exceeds(self):
        gs, actions = self._setup(hand=['ferocious_assault'], support_opp=[INFANTRY], slots=1)
        target = next(i for i in gs.players['opp'].units_on_board() if i.card_id == INFANTRY)
        attack = target.current_stats(self.facts, gs)['attack']
        result = actions.play_order('self', self._order(gs, 'ferocious_assault'), target=target)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertIn(target.inst, gs.dead_instances() if hasattr(gs, 'dead_instances') else
                      [i.inst for i in gs.players['opp'].discard])
        self.assertEqual(gs.players['self'].slots, 0, '攻击力 %d > 槽数 1 ⇒ 失 1 槽' % attack)

    def test_ferocious_assault_no_slot_loss_when_attack_not_greater(self):
        gs, actions = self._setup(hand=['ferocious_assault'], support_opp=[INFANTRY], slots=99)
        target = next(i for i in gs.players['opp'].units_on_board() if i.card_id == INFANTRY)
        result = actions.play_order('self', self._order(gs, 'ferocious_assault'), target=target)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(gs.players['self'].slots, 99, '反例：攻击力不大于槽数 ⇒ 不失槽')
        self.assertEqual(result['slots_lost'], 0)

    def test_repel_the_attack_retreats_all_and_ends_turn_unless_rightmost(self):
        gs, actions = self._setup(hand=['repel_the_attack', PLAIN], support_opp=[INFANTRY])
        enemy = next(i for i in gs.players['opp'].units_on_board())
        result = actions.play_order('self', self._order(gs, 'repel_the_attack'))
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['retreated'], 1)
        self.assertFalse(result['rightmost'], '不是最右手牌 ⇒ 应结束回合')
        self.assertTrue(result['turn_ended'])
        # 反例：把指令放到最右
        gs2, actions2 = self._setup(hand=[PLAIN, 'repel_the_attack'], support_opp=[INFANTRY])
        result2 = actions2.play_order('self', self._order(gs2, 'repel_the_attack'))
        actions2.drain_events()
        self.assertTrue(result2['ok'], result2)
        self.assertTrue(result2['rightmost'], '最右手牌 ⇒ 不结束回合')
        self.assertFalse(result2['turn_ended'])

    def test_hel_buffs_legion_and_grants_hq_immunity(self):
        gs, actions = self._setup(hand=['hel'], support_self=[LEGION])
        legion = next(i for i in gs.players['self'].units_on_board() if i.card_id == LEGION)
        defense = legion.current_stats(self.facts, gs)['defense']
        self.assertFalse(immunity.hq_immune(gs, 'self'), '反例前置：初始总部不免疫')
        result = actions.play_order('self', self._order(gs, 'hel'), target=legion)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(legion.current_stats(self.facts, gs)['defense'], defense + 6)
        self.assertTrue(immunity.hq_immune(gs, 'self'), '授予后总部免疫')

    def test_hel_refuses_non_legion_target(self):
        gs, actions = self._setup(hand=['hel'], support_self=[INFANTRY])
        other = next(i for i in gs.players['self'].units_on_board() if i.card_id == INFANTRY)
        result = actions.play_order('self', self._order(gs, 'hel'), target=other)
        actions.drain_events()
        self.assertFalse(result.get('ok'), result)


if __name__ == '__main__':
    unittest.main(verbosity=2)
