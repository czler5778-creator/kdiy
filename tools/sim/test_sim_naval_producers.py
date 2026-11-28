"""「算作海军」的生产端（goal 轮 87，所有者口径第 2 条）。

  · `lovat_scouts`（单位，**常驻**）：「友方卡组顶的牌算作是海军。」——在场即生效、离场即失效（无账本）；
  · `rm_roma`（指令，**限时**）：「对 1 个敌方目标造成 4 点伤害。使卡组顶的牌算作是海军，
    直到下个友方回合结束。」——主句结算后授予，`TurnFlow.end` 到期清理；
  · `betasom`：主句「开发 1 张海军牌」未建模 ⇒ 整卡编译为 `None`、无法打出 ⇒ 只记承接（不在本批）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from turn_flow import TurnFlow
import naval_rules
import naval_grant_clause

STATIC = 'lovat_scouts'
TIMED_ORDER = 'rm_roma'


class NavalProducerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand, support, opp_support=None):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10, 'deck': ['102nd_rifles'] * 8,
                                               'hand': list(hand), 'support': list(support)},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 8,
                                              'support': list(opp_support or [])}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_planner_reads_timed_and_permanent(self):
        self.assertEqual(naval_grant_clause.plan('使卡组顶的牌算作是海军，直到下个友方回合结束。'),
                         {'timed': True})
        self.assertEqual(naval_grant_clause.plan('友方卡组顶的牌算作是海军。'), None)
        self.assertIsNone(naval_grant_clause.plan('抽 1 张牌。'))

    def test_static_source_grants_while_on_board(self):
        gs, _actions = self._setup([], [STATIC])
        active, basis = naval_rules.deck_top_is_naval(gs, 'self')
        self.assertTrue(active, '`lovat_scouts` 在场 ⇒ 友方卡组顶算作海军')
        self.assertIn('static', basis)
        # 离场 ⇒ 失效（删掉该单位模拟）
        unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == STATIC)
        gs.players['self'].remove_from_board(unit)
        active2, _ = naval_rules.deck_top_is_naval(gs, 'self')
        self.assertFalse(active2, '离场后不再算作海军（反例）')

    def test_timed_order_grants_then_expires(self):
        gs, actions = self._setup([TIMED_ORDER], [], opp_support=['101_infantry_regiment'])
        gs.turn = 3
        order = next(i for i in gs.players['self'].hand if i.card_id == TIMED_ORDER)
        victim = next(i for i in gs.players['opp'].units_on_board())
        res = actions.play_order('self', order, target=victim)
        self.assertTrue(res['ok'], res)
        grant = res.get('naval_grant') or {}
        self.assertTrue(grant.get('active'), '主句结算后应授予"卡组顶算作海军"')
        self.assertTrue(grant.get('timed'))
        self.assertEqual(grant.get('until_turn'), 4, '直到下个友方回合结束')
        self.assertTrue(naval_rules.deck_top_is_naval(gs, 'self')[0])
        actions.drain_events()
        # 同一回合结束：还没到期
        TurnFlow(gs, actions).end('self')
        self.assertTrue(naval_rules.deck_top_is_naval(gs, 'self')[0], '当回合结束不得提前失效')
        # 下个友方回合结束后到期
        gs.turn = 4
        TurnFlow(gs, actions).end('self')
        self.assertFalse(naval_rules.deck_top_is_naval(gs, 'self')[0], '到回合后应清理')

    def test_no_grant_without_the_clause(self):
        """反例：不含该从句的指令不授予。"""
        gs, actions = self._setup(['sincerely_yours'], [])
        order = next(i for i in gs.players['self'].hand if i.card_id == 'sincerely_yours')
        res = actions.play_order('self', order)
        self.assertTrue(res['ok'], res)
        self.assertNotIn('naval_grant', res)
        self.assertFalse(naval_rules.deck_top_is_naval(gs, 'self')[0])

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup([TIMED_ORDER], [], opp_support=['101_infantry_regiment'])
            gs.turn = 3
            order = next(i for i in gs.players['self'].hand if i.card_id == TIMED_ORDER)
            victim = next(i for i in gs.players['opp'].units_on_board())
            res = actions.play_order('self', order, target=victim)
            snaps.append(((res.get('naval_grant') or {}).get('until_turn'),
                          naval_rules.deck_top_is_naval(gs, 'self')[0]))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
