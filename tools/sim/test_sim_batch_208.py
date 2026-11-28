"""轮 208 守卫：162nd_regiment（友方步兵对战伤害上限 2 ＋ 降雨⇒完全修复所有友方步兵）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, FRONTLINE
from scenario import build_state
from combat import Combat
import static_rule_faces as srf

OBSERVER = '162nd_regiment'


class Batch208Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

        def first_of(kind, attack=None):
            for cid in sorted(cls.facts.catalog.cards):
                row = cls.facts.get(cid)
                if row.get('type') != kind:
                    continue
                if attack is not None and int(row.get('attack') or 0) != attack:
                    continue
                return cid
            return None
        cls.infantry = first_of('infantry', attack=None)
        cls.tank = first_of('tank')
        cls.attacker = first_of('infantry', attack=3)
        cls.rain_card = next(cid for cid in sorted(cls.facts.catalog.cards)
                             if (cls.facts.get(cid).get('effect') or '').strip() == '即将降雨。')

    def _setup(self, support_self=(), support_opp=(), hand_self=()):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                               'hand': list(hand_self), 'support': list(support_self)},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                              'support': list(support_opp)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _place_attacker(self, gs, actions, card_id):
        inst = gs.new_instance(card_id, 'opp', FRONTLINE)
        gs.players['opp'].place(inst, FRONTLINE)
        inst.deployed_turn = -1
        return inst

    def test_cap_limits_combat_damage_to_infantry(self):
        self.assertTrue(self.attacker and self.infantry)
        gs, actions = self._setup(support_self=[OBSERVER, self.infantry])
        victim = next(u for u in gs.players['self'].units_on_board() if u.card_id == self.infantry)
        attacker = self._place_attacker(gs, actions, self.attacker)
        result = Combat(actions).attack('opp', attacker, target=victim)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(victim.damage, 2, '友方步兵受到的对战伤害至多为 2')

    def test_cap_does_not_apply_to_non_infantry(self):
        self.assertTrue(self.tank)
        gs, actions = self._setup(support_self=[OBSERVER, self.tank])
        victim = next(u for u in gs.players['self'].units_on_board() if u.card_id == self.tank)
        attacker = self._place_attacker(gs, actions, self.attacker)
        result = Combat(actions).attack('opp', attacker, target=victim)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(victim.damage, 3, '反例：坦克不受该上限约束')

    def test_rain_heals_all_friendly_infantry(self):
        gs, actions = self._setup(support_self=[OBSERVER, self.infantry],
                                  hand_self=[self.rain_card])
        unit = next(u for u in gs.players['self'].units_on_board() if u.card_id == self.infantry)
        unit.damage = 3
        inst = gs.players['self'].hand[0]
        result = actions.play_order('self', inst)
        actions.drain_events(result.get('event'))
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(unit.damage, 0, '降雨牌 ⇒ 完全修复所有友方步兵')

    def test_face_recognized(self):
        text = (self.facts.get(OBSERVER).get('effect') or '').strip()
        self.assertIn('friendly_infantry_combat_cap', srf.recognized(text))


if __name__ == '__main__':
    unittest.main(verbosity=2)
