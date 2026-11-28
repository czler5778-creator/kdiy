"""轮 179 守卫：synthetic_rubber／u48／through_the_ice。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from effect_lang import compile_effect
import timed_restriction

PLAIN = '101_infantry_regiment'
UNIT = '102nd_rifles'


class Batch179Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand=(), support_self=(), support_opp=(), opp_hand=()):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12,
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
        cases = {'synthetic_rubber': 'synthetic_rubber_attack_equals_defense',
                 'u48': 'timed_no_deploy',
                 'through_the_ice': 'damage_target_and_same_name'}
        for card_id, template in cases.items():
            with self.subTest(card=card_id):
                card = self.facts.get(card_id)
                self.assertEqual(compile_effect((card.get('effect') or '').strip(),
                                                card.get('type'))['name'], template)

    def test_synthetic_rubber_attack_equals_defense(self):
        gs, actions = self._setup(hand=['synthetic_rubber'], support_self=[UNIT])
        unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == UNIT)
        defense_before = unit.current_stats(self.facts, gs)['defense']
        result = actions.play_order('self', self._order(gs, 'synthetic_rubber'), target=unit)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        stats = unit.current_stats(self.facts, gs)
        self.assertEqual(stats['defense'], defense_before + 4)
        self.assertEqual(stats['attack'], stats['defense'], '攻击力应等于当前防御力')

    def test_u48_blocks_deploy_for_target_side(self):
        gs, actions = self._setup(hand=['u48'], opp_hand=[PLAIN])
        result = actions.play_order('self', self._order(gs, 'u48'))
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        gs.turn += 1
        gs.active = 'opp'
        self.assertTrue(timed_restriction.active(gs, 'opp', 'no_deploy'))
        card = next(i for i in gs.players['opp'].hand if i.card_id == PLAIN)
        blocked = actions.deploy('opp', card)
        self.assertFalse(blocked.get('ok'), blocked)
        self.assertIn('限制部署', blocked.get('reason', ''))
        self.assertFalse(timed_restriction.active(gs, 'self', 'no_deploy'), '反例：自己不受限')

    def test_through_the_ice_hits_target_and_same_name_units(self):
        gs, actions = self._setup(hand=['through_the_ice'],
                                  support_self=[UNIT], support_opp=[UNIT, PLAIN])
        target = next(i for i in gs.players['opp'].units_on_board() if i.card_id == UNIT)
        result = actions.play_order('self', self._order(gs, 'through_the_ice'), target=target)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['hits']), 2, '目标＋同名 1 个 = 2 次命中')
        self.assertEqual(target.damage, 2)
        same_name = [inst for inst in gs.all_instances()
                     if inst.card_id == UNIT and inst is not target]
        self.assertTrue(same_name, '同名单位应存在（可能已因 2 点伤害进弃牌堆）')
        self.assertTrue(any(inst.damage == 2 or inst.zone == 'discard' for inst in same_name),
                        '同名的其它单位也应受到 2 点伤害（或因此被消灭）')
        plain = next(i for i in gs.players['opp'].units_on_board() if i.card_id == PLAIN)
        self.assertEqual(plain.damage, 0, '反例：不同名单位不受影响')


if __name__ == '__main__':
    unittest.main(verbosity=2)
