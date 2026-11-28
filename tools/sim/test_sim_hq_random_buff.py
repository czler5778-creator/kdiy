"""随机友方增益执行器（W-02 余量，轮 141）回归：island_hopping。

`island_hopping`「使敌方总部获得：“每回合，累计受到的伤害不小于 3 时，随机使 1 个友方单位获得 +2+2。”」
  · 阈值累计/触发：既有 `damage.damage_hq`（第三十五批通道）；
  · 内层随机选靶：本轮新增 `effects_random_friendly_buff`（从**持有方**场上随机 1 个友方，+2/+2）。

恢复依据：轮 121 把该卡降级的条件正是"随机友方增益执行器"（见 `receipt_effect_coverage.STRICTNESS_RECORDS`
新增的归还记录）。
"""
import pathlib
import sys
import unittest

import ruler_snapshot as _snapshot

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effects_random_friendly_buff  # noqa: E402
import grant_ability  # noqa: E402
import receipt_execution_coverage as rec  # noqa: E402
from actions import Actions  # noqa: E402
from damage import damage_hq  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

HOLDER = 'opp'   # 「使敌方总部获得」⇒ 能力挂在对方总部；由对方场上的友方单位获得增益


def build():
    facts = CardFacts()
    gs = build_state(facts, {
        'self': {'cp': 30, 'hand': ['island_hopping'], 'deck': ['production_order'] * 8},
        'opp': {'cp': 10, 'support': ['t34_1942'], 'deck': ['production_order'] * 6}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    return facts, gs, actions


class PlanTests(unittest.TestCase):
    def test_random_buff_inner_plan(self):
        plan = effects_random_friendly_buff.plan_inner('随机使 1 个友方单位获得 +2+2')
        self.assertIsNotNone(plan)
        self.assertEqual(plan['kind'], 'random_friendly_buff')
        self.assertEqual((plan['attack'], plan['defense']), (2, 2))
        self.assertIsNone(effects_random_friendly_buff.plan_inner('随机使 2 个友方单位获得 +2+2'))

    def test_hq_plan_carries_body_plan_instead_of_rejecting(self):
        facts = CardFacts()
        plan = grant_ability.plan_hq_grant(facts.get('island_hopping')['effect'])
        self.assertIsNotNone(plan)
        self.assertEqual(plan['kind'], 'hq_damage_threshold')
        self.assertEqual(plan['threshold'], 3)
        self.assertIsNotNone(plan.get('body_plan'))


class RuntimeTests(unittest.TestCase):
    def test_threshold_triggers_random_buff(self):
        facts, gs, actions = build()
        result = actions.play_order('self', gs.players['self'].hand[0])
        self.assertTrue(result['ok'], result)
        unit = gs.players[HOLDER].support[0]
        before = unit.current_stats(facts, gs)
        damage_hq(actions, HOLDER, 2)
        self.assertEqual(unit.current_stats(facts, gs)['attack'], before['attack'],
                         '未达阈值不触发')
        damage_hq(actions, HOLDER, 1)
        after = unit.current_stats(facts, gs)
        self.assertEqual(after['attack'], before['attack'] + 2)
        self.assertEqual(after['defense'], before['defense'] + 2)

    def test_empty_holder_board_is_zero_change(self):
        facts = CardFacts()
        gs = build_state(facts, {
            'self': {'cp': 30, 'hand': ['island_hopping'], 'deck': ['production_order'] * 8},
            'opp': {'cp': 10, 'deck': ['production_order'] * 6}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.play_order('self', gs.players['self'].hand[0])
        damage_hq(actions, HOLDER, 3)
        entries = [row for row in gs.log if row[0] == 'hq_random_friendly_buff_no_targets']
        self.assertTrue(entries, '空场必须如实记录零改动')
        self.assertEqual(gs.players[HOLDER].units_on_board(), [])

    def test_rulers_count_it_again(self):
        facts = CardFacts()
        rows = {row['card_id']: row for row in rec.audit(facts)['rows']}
        self.assertEqual(rows['island_hopping']['state'], '卡片规则已接线（授予）')
        coverage = effect_lang.coverage_multi(facts)
        # 轮 189：long_range_desert_group 的被动授予接通 ⇒ grant_ability 通道计数 19→20
        # 轮 190：授予通道计数收敛到快照单一读数（不再各自硬编码）
        self.assertEqual(coverage['channel_matched'].get('grant_ability'), 
                         _snapshot.expected('grant_channel'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
