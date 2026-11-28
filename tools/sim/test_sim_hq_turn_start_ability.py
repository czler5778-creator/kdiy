"""总部回合开始能力（W-02 余量，轮 144）回归：front_formation。

`front_formation`「使友方总部获得：“友方回合开始时，受到 1 点伤害，将 1 个‘T-34 1942’加入支援阵线。
回合结束时，将其消灭。”」
  · 回合开始：持有方 HQ −1、支援阵线加入基础版 T-34 1942（空位不足则如实记录不生效）；
  · 回合结束：只消灭该能力本回合加入的那一张（不误伤同名其它实例）。
"""
import pathlib
import sys
import unittest

import ruler_snapshot as _snapshot

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import grant_ability  # noqa: E402
import grant_consumer_audit  # noqa: E402
import receipt_execution_coverage as rec  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402
from turn_flow import TurnFlow  # noqa: E402


def build():
    facts = CardFacts()
    gs = build_state(facts, {
        'self': {'cp': 30, 'hand': ['front_formation'], 'deck': ['production_order'] * 8},
        'opp': {'cp': 10, 'deck': ['production_order'] * 6}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    return facts, gs, actions


class PlannerTests(unittest.TestCase):
    def test_plan_and_audit(self):
        facts = CardFacts()
        plan = grant_ability.plan_hq_turn_start_grant(facts.get('front_formation')['effect'])
        self.assertIsNotNone(plan)
        self.assertEqual(plan['kind'], 'hq_turn_start_ability')
        self.assertEqual((plan['damage'], plan['card_name']), (1, 'T-34 1942'))
        checks = grant_consumer_audit.consumer_checks()
        self.assertTrue(checks['hq_turn_start_ability']['ok'])
        self.assertTrue(grant_consumer_audit.check_plan(plan, checks)['ok'])


class RuntimeTests(unittest.TestCase):
    def _play(self):
        facts, gs, actions = build()
        result = actions.play_order('self', gs.players['self'].hand[0])
        self.assertTrue(result['ok'], result)
        return facts, gs, actions

    def test_turn_start_damages_hq_and_adds_base_t34(self):
        facts, gs, actions = self._play()
        before = gs.players['self'].hq
        TurnFlow(gs, actions).begin('self', draw=False)
        self.assertEqual(gs.players['self'].hq, before - 1)
        units = [u.card_id for u in gs.players['self'].units_on_board()]
        self.assertEqual(units, ['t34_1942'], '同名多版本取基础 id')

    def test_turn_end_destroys_only_the_added_unit(self):
        facts, gs, actions = self._play()
        TurnFlow(gs, actions).begin('self', draw=False)
        other = gs.new_instance('102nd_rifles', 'self', 'frontline')
        gs.players['self'].place(other, 'frontline')
        TurnFlow(gs, actions).end('self')
        remaining = [u.card_id for u in gs.players['self'].units_on_board()]
        self.assertEqual(remaining, ['102nd_rifles'], '只消灭能力加入的那张')

    def test_next_turn_adds_again(self):
        facts, gs, actions = self._play()
        TurnFlow(gs, actions).begin('self', draw=False)
        TurnFlow(gs, actions).end('self')
        TurnFlow(gs, actions).begin('self', draw=False)
        self.assertEqual([u.card_id for u in gs.players['self'].units_on_board()],
                         ['t34_1942'])

    def test_rulers_count_it(self):
        facts = CardFacts()
        rows = {row['card_id']: row for row in rec.audit(facts)['rows']}
        self.assertEqual(rows['front_formation']['state'], '总部回合开始能力已接线')
        coverage = effect_lang.coverage_multi(facts)
        # 轮 189：long_range_desert_group 的被动授予接通 ⇒ grant_ability 通道计数 19→20
        # 轮 190：授予通道计数收敛到快照单一读数（不再各自硬编码）
        self.assertEqual(coverage['channel_matched'].get('grant_ability'), 
                         _snapshot.expected('grant_channel'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
