"""行动链回归：第 30 步兵团的减费作用于**它自己**（牌文"本单位"）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions, Event  # noqa: E402
from facts import SUPPORT, CardFacts  # noqa: E402
from measure import run_action_loop  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

TIGER = 'king_tiger'
INF30 = '30_infantry_regiment'
BLUE = 'blue_legion'
GREN = '3_panzergrenadier'
TANKS = 'panzer_35t'


def setup():
    facts = CardFacts()
    gs = build_state(facts, {'self': {'slots': 12, 'cp': 30,
                                      'support': [TIGER, None, None, None]}})
    for cid in (INF30, INF30, BLUE, GREN):
        gs.players['self'].place(gs.new_instance(cid, 'self', SUPPORT), SUPPORT)
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    tiger = [i for i in gs.players['self'].units_on_board() if i.card_id == TIGER][0]
    return gs, actions, tiger


class ActionChainTests(unittest.TestCase):
    def test_discount_rule_matches_when_a_german_unit_acts(self):
        gs, actions, tiger = setup()
        matched = [type(r).__name__ for r in actions.rules['act']
                   if r.matches(gs, Event('act', side='self', inst=tiger, cost=4))]
        self.assertIn('GermanActedDiscount', matched)
        self.assertIn('ActionCpPayoff', matched)

    def test_discount_applies_to_the_discount_card_itself(self):
        """牌文"**本单位**获得 -1 行动花费"→ 减的是第 30 步兵团自己的行动费，不是虎王的。"""
        gs, actions, tiger = setup()
        inf30 = [i for i in gs.players['self'].units_on_board() if i.card_id == INF30]
        before = [i.action_cost_delta for i in inf30]
        actions.act('self', tiger)
        actions.drain_events(Event('act', side='self', inst=tiger, cost=4))
        after = [i.action_cost_delta for i in inf30]
        self.assertNotEqual(before, after, '第 30 步兵团应因德国单位行动而减自己的行动费')
        self.assertLess(after[0], before[0])
        self.assertEqual(tiger.action_cost_delta, 0, '虎王自身行动费不受该牌影响')

    def test_action_cost_floors_at_zero(self):
        gs, actions, tiger = setup()
        inf30 = [i for i in gs.players['self'].units_on_board() if i.card_id == INF30][0]
        inf30.action_cost_delta = -10
        op = gs.facts.get(INF30)['operation_cost'] or 0
        result = actions.act('self', inf30)
        self.assertTrue(result['ok'])
        self.assertEqual(result['cost'], 0, '行动费最低 0（所有者：「会减到0」）')

    def test_tiger_action_payoff_scales_with_army(self):
        gs, actions, tiger = setup()
        gs.players['self'].command_points = 40
        summary = run_action_loop(actions, 'self', tiger, max_iter=4)
        german = sum(1 for i in gs.players['self'].units_on_board()
                     if gs.facts.get(i.card_id)['faction'] == 'Germany')
        gains = [row['cp_gain'] for row in summary['iterations_detail']]
        self.assertTrue(gains)
        self.assertEqual(gains[0], 2 * german, '虎王自身行动：回蓝＝2×在场德国单位数')

    def test_two_tigers_alone_break_even(self):
        """所有者 2026-10-06 实地口径：**场上只有两张虎王时，行动后回 4** → 付 4 回 4，净 0，
        循环可以无限持续（靠回蓝，不是靠减费）。"""
        facts = CardFacts()
        gs = build_state(facts, {'self': {'slots': 12, 'cp': 20,
                                          'support': [TIGER, TIGER, None, None]}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        tiger = gs.players['self'].units_on_board()[0]
        summary = run_action_loop(actions, 'self', tiger, max_iter=4)
        row = summary['iterations_detail'][0]
        self.assertEqual(row['cp_gain'], 4, '两张虎王 → 2×2＝4')
        self.assertEqual(row['action_cost'], 4)
        self.assertEqual(row['net'], 0, '付 4 回 4 → 净 0')
        self.assertEqual(summary['stop_reason'], 'loop', '状态回到原样即为可无限持续')

    def test_35t_discount_applies_on_deploy_with_infantry(self):
        """35(t) 坦克：部署时若有友方步兵，获得 -1 行动花费。"""
        facts = CardFacts()
        gs = build_state(facts, {'self': {'slots': 12, 'cp': 20,
                                          'support': [INF30, None, None, None],
                                          'hand': [TANKS]}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        tank = gs.players['self'].hand[0]
        result = actions.deploy('self', tank)
        self.assertTrue(result['ok'])
        actions.drain_events(result['event'])
        self.assertEqual(tank.action_cost_delta, -1, '有友方步兵 → 减 1 行动花费')

    def test_blue_legion_and_grenadier_growth_recorded(self):
        gs, actions, tiger = setup()
        gs.players['self'].command_points = 40
        run_action_loop(actions, 'self', tiger, max_iter=2)
        kinds = {m.kind for m in actions.mutations}
        self.assertIn('growth', kinds, '蓝色军团／第 3 装甲掷弹兵团应按行动给 +1+1')


if __name__ == '__main__':
    unittest.main(verbosity=2)
