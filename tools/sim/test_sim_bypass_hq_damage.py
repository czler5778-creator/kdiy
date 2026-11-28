"""`bypass`（goal 轮 156）：EN「Deal damage to an HQ equal to the sum of the costs of all your
German tanks in the frontline.」中「对 1 个总部造成等同于前线所有友方德国坦克花费之和的伤害。」

此前整卡 unmatched。本层整句锚定：目标＝总部（`HQ` 哨兵）；伤害＝**前线**里 faction=Germany 且 type=tank
的友方单位**印刷费用**之和；走 `damage_hq`（自动经既有总部伤害守卫）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from effect_lang import compile_effect

CARD = 'bypass'


class BypassHqDamageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.german_tanks = [(cid, cls.facts.get(cid).get('cost'))
                            for cid in sorted(cls.facts.catalog.cards)
                            if cls.facts.get(cid).get('type') == 'tank'
                            and cls.facts.get(cid).get('faction') == 'Germany']
        cls.other_tank = next(
            cid for cid in sorted(cls.facts.catalog.cards)
            if cls.facts.get(cid).get('type') == 'tank'
            and cls.facts.get(cid).get('faction') != 'Germany')

    def _setup(self, frontline=(), support=(), hq=20, opp_support=()):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 10,
                                               'deck': ['102nd_rifles'] * 6,
                                               'hand': [CARD],
                                               'frontline': list(frontline),
                                               'support': list(support)},
                                      'opp': {'cp': 30, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 6, 'hq': hq,
                                              'support': list(opp_support)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_card_binds_to_the_dedicated_template(self):
        text = (self.facts.get(CARD).get('effect') or '').strip()
        compiled = compile_effect(text, 'order')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'hq_damage_by_frontline_faction_tank_cost')
        self.assertTrue(compiled['requires_target'])

    def test_damage_equals_frontline_german_tank_costs(self):
        (t1, c1), (t2, c2) = self.german_tanks[0], self.german_tanks[1]
        gs, actions = self._setup(frontline=(t1, t2))
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        hq_before = gs.players['opp'].hq
        result = actions.play_order('self', order, target='HQ')
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        expected = int(c1 or 0) + int(c2 or 0)
        self.assertEqual(result['damage'], expected)
        self.assertEqual(gs.players['opp'].hq, hq_before - expected)

    def test_support_line_and_other_faction_are_excluded(self):
        """反例：支援阵线的德国坦克、非德国坦克都不计入。"""
        t1, c1 = self.german_tanks[0]
        t2, _c2 = self.german_tanks[1]
        gs, actions = self._setup(frontline=(t1,), support=(t2, self.other_tank))
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        result = actions.play_order('self', order, target='HQ')
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['damage'], int(c1 or 0),
                         '只算前线的德国坦克')
        self.assertEqual([row['cost'] for row in result['sources']], [int(c1 or 0)])

    def test_zero_damage_when_no_frontline_german_tanks(self):
        gs, actions = self._setup(frontline=(), support=(self.german_tanks[0][0],))
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        hq_before = gs.players['opp'].hq
        result = actions.play_order('self', order, target='HQ')
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['damage'], 0)
        self.assertEqual(gs.players['opp'].hq, hq_before)

    def test_unit_target_is_refused(self):
        t1, _ = self.german_tanks[0]
        gs, actions = self._setup(frontline=(t1,), opp_support=('102nd_rifles',))
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        unit = next(i for i in gs.players['opp'].units_on_board())
        hq_before = gs.players['opp'].hq
        result = actions.play_order('self', order, target=unit)
        actions.drain_events()
        self.assertFalse(result.get('ok'), result)
        self.assertIn('总部', result.get('reason', ''))
        self.assertEqual(gs.players['opp'].hq, hq_before, '拒绝路径零状态改动')

    def test_same_seed_replay_is_identical(self):
        t1, _ = self.german_tanks[0]
        snaps = []
        for _ in range(2):
            gs, actions = self._setup(frontline=(t1,))
            order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
            result = actions.play_order('self', order, target='HQ')
            actions.drain_events()
            snaps.append((result.get('ok'), result.get('damage'), gs.players['opp'].hq))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
