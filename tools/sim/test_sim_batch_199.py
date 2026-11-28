"""轮 199 守卫：中段部署句（panzer_iiif／p1y_ginga）＋位置授予（27th_mg_battalion）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import combat_keywords

TANKS = 'panzer_iiif'
BOMBER = 'p1y_ginga'
OBSERVER = '27th_mg_battalion'
FILLER = '101_infantry_regiment'


def _tank(facts):
    for card_id in sorted(facts.catalog.cards):
        if facts.get(card_id).get('type') == 'tank':
            return card_id
    return None


class Batch199Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.other_tank = _tank(cls.facts)

    def _setup(self, hand=(), support_self=(), support_opp=(), hq_opp=None):
        state = {'self': {'cp': 40, 'slots': 6, 'deck': ['102nd_rifles'] * 12,
                          'hand': list(hand), 'support': list(support_self)},
                 'opp': {'cp': 40, 'slots': 6, 'deck': ['102nd_rifles'] * 12,
                         'support': list(support_opp)}}
        if hq_opp is not None:
            state['opp']['hq'] = hq_opp
        gs = build_state(self.facts, state)
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _deploy_index(self, actions, gs, index=0):
        inst = gs.players['self'].hand[index]
        result = actions.deploy('self', inst)
        actions.drain_events(result.get('event'))
        return inst, result

    def test_panzer_iiif_buffs_other_tanks(self):
        self.assertTrue(self.other_tank)
        gs, actions = self._setup(hand=[TANKS], support_self=[self.other_tank])
        other = next(u for u in gs.players['self'].units_on_board() if u.card_id == self.other_tank)
        base = other.current_stats(self.facts, gs)['attack']
        inst, result = self._deploy_index(actions, gs)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(other.current_stats(self.facts, gs)['attack'], base + 1,
                         '部署：使其他友方坦克获得 +1+1')
        self.assertEqual(inst.deck_top_naval if hasattr(inst, 'deck_top_naval') else None, None)

    def test_p1y_ginga_hits_all_enemy_targets(self):
        gs, actions = self._setup(hand=[BOMBER], support_opp=[FILLER], hq_opp=20)
        enemy_unit = next(u for u in gs.players['opp'].units_on_board() if u.card_id == FILLER)
        damage_before = enemy_unit.damage
        hq_before = gs.players['opp'].hq
        inst, result = self._deploy_index(actions, gs)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(enemy_unit.damage, damage_before + 1,
                         '部署：对所有敌方目标造成 1 点伤害（单位）')
        self.assertEqual(gs.players['opp'].hq, hq_before - 1,
                         '部署：对所有敌方目标造成 1 点伤害（总部）')

    def test_positional_observer_leftmost_blitz(self):
        gs, actions = self._setup(hand=[FILLER, FILLER], support_self=[OBSERVER])
        inst, result = self._deploy_index(actions, gs, 0)
        self.assertTrue(result.get('ok'), result)
        self.assertTrue(combat_keywords.has_keyword(self.facts, inst, 'blitz'),
                        '最左侧部署 ⇒ 获得闪击')

    def test_positional_observer_rightmost_impact(self):
        gs, actions = self._setup(hand=[FILLER, FILLER], support_self=[OBSERVER])
        inst, result = self._deploy_index(actions, gs, 1)
        self.assertTrue(result.get('ok'), result)
        self.assertTrue(combat_keywords.has_keyword(self.facts, inst, 'impact'),
                        '最右侧部署 ⇒ 获得冲击')

    def test_positional_observer_middle_no_keyword(self):
        gs, actions = self._setup(hand=[FILLER, FILLER, FILLER], support_self=[OBSERVER])
        inst, result = self._deploy_index(actions, gs, 1)
        self.assertTrue(result.get('ok'), result)
        self.assertFalse(combat_keywords.has_keyword(self.facts, inst, 'blitz'))
        self.assertFalse(combat_keywords.has_keyword(self.facts, inst, 'impact'),
                         '反例：中间位置 ⇒ 两个关键字都不给')

    def test_positional_observer_absent_no_keyword(self):
        gs, actions = self._setup(hand=[FILLER, FILLER])
        inst, result = self._deploy_index(actions, gs, 0)
        self.assertTrue(result.get('ok'), result)
        self.assertFalse(combat_keywords.has_keyword(self.facts, inst, 'blitz'),
                         '反例：场上无 27th ⇒ 不授予')


if __name__ == '__main__':
    unittest.main(verbosity=2)
