"""「攻击时对被攻击目标相邻的敌人造成伤害」回归（W-01 余量，轮 151）：75mm_field_artillery。

修复的半执行：此前该卡在 `event_hooks.on_unit_attacks` 被 `adjacent_damage` 以"无目标"调用
（`该效果需要指定目标`）⇒ 运行时零效果而 receipt 记「攻击时已接线」。现在由 `combat.attack` 的专用派发、
按**官方 EN 原文**结算：被攻击目标的同阵线左右相邻敌人各受 N（不是攻击者的相邻）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effects_attack_adjacent_to_target as aat  # noqa: E402
from actions import Actions  # noqa: E402
from combat import Combat  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

CARD = '75mm_field_artillery'


def build(opp_front=('102nd_rifles', 't34_1942', '101_infantry_regiment'),
          self_front=(CARD,)):
    facts = CardFacts()
    gs = build_state(facts, {
        'self': {'cp': 30, 'frontline': list(self_front), 'deck': ['production_order'] * 6},
        'opp': {'cp': 10, 'frontline': list(opp_front), 'deck': ['production_order'] * 6}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    return facts, gs, actions


class PlanTests(unittest.TestCase):
    def test_plan_and_source(self):
        facts = CardFacts()
        plan = aat.plan(facts.get(CARD)['effect'])
        self.assertIsNotNone(plan)
        self.assertEqual(plan['damage'], 1)
        self.assertIn('Enemies adjacent to target attacked', plan['source'].value)


class RuntimeTests(unittest.TestCase):
    def test_enemies_adjacent_to_target_take_damage(self):
        facts, gs, actions = build()
        attacker = gs.players['self'].frontline[0]
        left, target, right = gs.players['opp'].frontline[0:3]
        Combat(actions).attack('self', attacker, target)
        actions.drain_events()
        self.assertEqual(left.damage + right.damage, 2, '目标左右相邻各受 1')

    def test_attacker_neighbors_are_not_hit(self):
        facts, gs, actions = build(self_front=(CARD, '102nd_rifles'))
        attacker, friendly = gs.players['self'].frontline[0:2]
        target = gs.players['opp'].frontline[1]
        Combat(actions).attack('self', attacker, target)
        actions.drain_events()
        self.assertEqual(friendly.damage, 0, '只结算**被攻击目标**的相邻，不是攻击者相邻')

    def test_hq_attack_has_no_adjacent(self):
        facts, gs, actions = build()
        attacker = gs.players['self'].frontline[0]
        result = Combat(actions).attack('self', attacker, face=True)
        actions.drain_events()
        self.assertNotIn('attack_adjacent_to_target', result)

    def test_no_adjacent_enemies_is_zero_change(self):
        # 只有目标自己（5 防坦克，本次攻击不会打死）⇒ 无相邻可结算，零改动
        facts, gs, actions = build(opp_front=('t34_1942',))
        attacker = gs.players['self'].frontline[0]
        target = gs.players['opp'].frontline[0]
        result = Combat(actions).attack('self', attacker, target)
        actions.drain_events()
        row = result.get('attack_adjacent_to_target')
        self.assertIsNotNone(row)
        self.assertEqual(row['hits'], [])
        self.assertEqual(target.zone, 'frontline')
        self.assertEqual(len(gs.players['opp'].units_on_board()), 1)

    def test_generic_attack_hook_skipped(self):
        facts, gs, actions = build()
        attacker = gs.players['self'].frontline[0]
        target = gs.players['opp'].frontline[1]
        Combat(actions).attack('self', attacker, target)
        actions.drain_events()
        self.assertFalse(getattr(gs, 'attack_clause_triggers', None),
                         '专用派发已接管，通用攻击时执行器不得再记无目标拒绝')


if __name__ == '__main__':
    unittest.main(verbosity=2)
