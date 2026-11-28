"""「<主句>，且：“<限制>”」授予尾句（goal 轮 47）。

真实卡：`maginot_line`「使 1 个陆军获得 +3+4，且：“无法撤退或被抑制。”」（单体）
        `on_the_horizon`「本回合，使所有友方单位具有免疫，且：“无法攻击敌方总部。”」（全体）
        `hel` 的尾句「友方总部具有免疫。」不是已核对的分句 ⇒ **如实不接**（下面有断言）。
判据：真实 `Actions.play_order` 结算后，限制**真的**在既有消费点生效
（`effects_restriction_conjunction.has_restriction` ∪ 真实 `Actions.retreat` 被拦）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import effects_restriction_conjunction as restrictions
import grant_ability

ONE = 'maginot_line'
BOARD = 'on_the_horizon'
NOT_WIRED = 'hel'


class GrantTailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand):
        gs = build_state(self.facts, {'self': {'cp': 30, 'hand': list(hand),
                                               'support': ['101_infantry_regiment',
                                                           '102nd_rifles']},
                                      'opp': {'cp': 30, 'support': ['irish_guards']}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_planner_reads_the_one_and_board_scopes(self):
        row = self.facts.get(ONE)
        main, plan = grant_ability.plan_grant_tail(row['effect'].strip())
        self.assertEqual(plan['scope'], 'one')
        self.assertEqual(sorted(plan['flags']), ['无法撤退', '无法被抑制'])
        self.assertIn('所有', self.facts.get(BOARD)['effect'])
        _, board_plan = grant_ability.plan_grant_tail(self.facts.get(BOARD)['effect'].strip())
        self.assertEqual(board_plan['scope'], 'board')
        self.assertEqual(board_plan['flags'], ['无法攻击敌方总部'])

    def test_hel_tail_is_refused_honestly(self):
        self.assertIsNone(grant_ability.plan_grant_tail(self.facts.get(NOT_WIRED)['effect'].strip()),
                          '「友方总部具有免疫。」不是已核对分句 ⇒ 不得挂载')

    def test_single_target_gets_the_restrictions_and_cannot_retreat(self):
        gs, actions = self._setup([ONE])
        order = next(i for i in gs.players['self'].hand if i.card_id == ONE)
        unit = next(i for i in gs.players['self'].units_on_board()
                    if i.card_id == '101_infantry_regiment')
        other = next(i for i in gs.players['self'].units_on_board()
                     if i.card_id == '102nd_rifles')
        result = actions.play_order('self', order, target=unit)
        self.assertTrue(result['ok'], result)
        self.assertEqual(sorted(result['granted_tail']['flags']),
                         ['无法撤退', '无法被抑制'])
        self.assertTrue(restrictions.has_restriction(gs, unit, '无法撤退'))
        self.assertTrue(restrictions.has_restriction(gs, unit, '无法被抑制'))
        self.assertFalse(restrictions.has_restriction(gs, other, '无法撤退'),
                         '单体尾句不得外溢到其他单位')
        retreat = actions.retreat(unit.owner, unit)
        self.assertFalse(retreat['ok'], '真实撤退入口必须被尾句拦下')
        self.assertIn('撤退', retreat['reason'])

    def test_board_scope_grants_to_every_friendly_unit(self):
        gs, actions = self._setup([BOARD])
        order = next(i for i in gs.players['self'].hand if i.card_id == BOARD)
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['granted_tail']['scope'], 'board')
        for unit in gs.players['self'].units_on_board():
            self.assertTrue(restrictions.has_restriction(gs, unit, '无法攻击敌方总部'),
                            '%s 应获得尾句限制' % unit.card_id)
        enemy = next(i for i in gs.players['opp'].units_on_board())
        self.assertFalse(restrictions.has_restriction(gs, enemy, '无法攻击敌方总部'),
                         '尾句只作用于友方')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup([BOARD])
            order = next(i for i in gs.players['self'].hand if i.card_id == BOARD)
            actions.play_order('self', order)
            snaps.append(tuple(sorted((u.card_id,
                                       restrictions.has_restriction(gs, u, '无法攻击敌方总部'))
                                      for u in gs.players['self'].units_on_board())))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
