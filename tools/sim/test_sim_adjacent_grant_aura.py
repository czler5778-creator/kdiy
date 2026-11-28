"""被授予的相邻光环（W-02 余量，轮 142）回归：support_column。

`support_column`「使 1 个单位获得：“相邻陆军具有 +1 攻击力和 -1 行动花费。”」
  · 授予：`plan_grant` 识别相邻光环（`shape='adjacent_aura'`），写入目标 `granted_ability_text`；
  · 消费者：`auras.attack_delta`／`op_cost_delta` 读取时按"目标实例的相邻来源是否持有该授予"累加
    （`effects_adjacent_grant`）。

口径（assumption）：相邻＝同一阵线 index ±1；陆军＝tank/infantry/artillery；不作用于来源自身；双方均可作来源。
"""
import pathlib
import sys
import unittest

import ruler_snapshot as _snapshot

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import auras  # noqa: E402
import effect_lang  # noqa: E402
import effects_adjacent_grant  # noqa: E402
import grant_ability  # noqa: E402
import grant_consumer_audit  # noqa: E402
import receipt_execution_coverage as rec  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402


def build(support_cards, frontline_cards=()):
    facts = CardFacts()
    gs = build_state(facts, {
        'self': {'cp': 30, 'hand': ['support_column'],
                 'support': list(support_cards), 'frontline': list(frontline_cards),
                 'deck': ['production_order'] * 6},
        'opp': {'cp': 10, 'deck': ['production_order'] * 6}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    return facts, gs, actions


class PlanTests(unittest.TestCase):
    def test_plan_and_audit(self):
        facts = CardFacts()
        plan = grant_ability.plan_grant(facts.get('support_column')['effect'])
        self.assertIsNotNone(plan)
        self.assertEqual(plan['shape'], 'adjacent_aura')
        checks = grant_consumer_audit.consumer_checks()
        self.assertTrue(checks['unit_ability_adjacent_aura']['ok'], checks['unit_ability_adjacent_aura'])
        result = grant_consumer_audit.check_plan(plan, checks)
        self.assertTrue(result['ok'], result)

    def test_inner_regex(self):
        plan = effects_adjacent_grant.plan_inner('相邻陆军具有 +1 攻击力和 -1 行动花费')
        self.assertEqual((plan['attack'], plan['op_cost']), (1, -1))


class RuntimeTests(unittest.TestCase):
    def test_adjacent_units_get_attack_and_cost_bonus(self):
        facts, gs, actions = build(['102nd_rifles', 't34_1942'])
        source = gs.players['self'].support[0]
        neighbor = gs.players['self'].support[1]
        result = actions.play_order('self', gs.players['self'].hand[0], target=source)
        self.assertTrue(result['ok'], result)
        self.assertEqual(auras.attack_delta(gs, neighbor), 1)
        self.assertEqual(auras.attack_delta(gs, source), 0, '不作用于来源自身')
        total, sources = auras.op_cost_delta(gs, neighbor)
        self.assertEqual(total, -1)
        self.assertIn(source, sources)
        self.assertEqual(neighbor.current_stats(facts, gs)['attack'],
                         facts.get('t34_1942')['attack'] + 1)

    def test_non_adjacent_unit_unaffected(self):
        facts, gs, actions = build(['102nd_rifles', '101st_airborne', 't34_1942'])
        source = gs.players['self'].support[0]
        far = gs.players['self'].support[2]   # index 2，与 index 0 不相邻
        actions.play_order('self', gs.players['self'].hand[0], target=source)
        self.assertEqual(auras.attack_delta(gs, far), 0)

    def test_rulers_count_it(self):
        facts = CardFacts()
        rows = {row['card_id']: row for row in rec.audit(facts)['rows']}
        self.assertEqual(rows['support_column']['state'], '卡片规则已接线（授予）')
        coverage = effect_lang.coverage_multi(facts)
        # 轮 189：long_range_desert_group 的被动授予接通 ⇒ grant_ability 通道计数 19→20
        # 轮 190：授予通道计数收敛到快照单一读数（不再各自硬编码）
        self.assertEqual(coverage['channel_matched'].get('grant_ability'), 
                         _snapshot.expected('grant_channel'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
