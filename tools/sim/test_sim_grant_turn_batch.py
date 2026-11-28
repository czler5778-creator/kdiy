"""回合时序授予（W-02 余量第二批，轮 135）回归：frontal_defense／stealth_mission。

  · `frontal_defense`「使 1 个友方单位获得：“友方回合结束时，对所有单位造成 1 点伤害。”」
    → `TurnFlow.end` ④-b 段（本轮新增：授予片段逐片派发）
  · `stealth_mission`「使 1 个友方单位获得：“友方回合开始时，移除本单位，获得 6 个指挥点并抽 3 张牌。”」
    → `TurnFlow.begin` ⑤ 段（既有逐片）＋本层整句模板 `turn_start_remove_self_gain_cp_draw`
      （单独编译内层只会命中 `grant_cp`，会静默丢失"移除本单位／抽 3 张"）

判据：真实入口 `Actions.play_order(target=...)` 写入授予片段；真实 `TurnFlow.begin/end` 触发可观测效果；
消费者 AST 契约按**触发头**逐条校验；未逐片化的授予头继续 fail-closed。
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

FRONTAL = 'frontal_defense'
STEALTH = 'stealth_mission'
# 轮 142（W-02 余量）：support_column 的相邻光环已接 ⇒ 从拒绝样本移出
REFUSED = ('contest_doctrine', 'yank', 'front_formation')
TANK = 't34_1942'


def grant_and_get(order_card, target_card):
    facts = CardFacts()
    gs = build_state(facts, {
        'self': {'cp': 30, 'hand': [order_card],
                 'frontline': [target_card], 'deck': ['production_order'] * 8},
        'opp': {'cp': 10, 'support': [target_card], 'deck': ['production_order'] * 6}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    order = gs.players['self'].hand[0]
    target = gs.players['self'].frontline[0]
    result = actions.play_order('self', order, target=target)
    return gs, actions, target, result


class PlannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_two_turn_grants_are_accepted_with_trigger_heads(self):
        for card_id, head in ((FRONTAL, '友方回合结束时'), (STEALTH, '友方回合开始时')):
            with self.subTest(card=card_id):
                plan = grant_ability.plan_grant(self.facts.get(card_id)['effect'])
                self.assertIsNotNone(plan)
                self.assertEqual(plan['shape'], 'trigger')
                self.assertEqual(plan['trigger_head'], head)

    def test_other_trigger_heads_stay_refused(self):
        for card_id in REFUSED:
            with self.subTest(card=card_id):
                self.assertIsNone(grant_ability.plan_grant(self.facts.get(card_id)['effect']))

    def test_consumer_contracts_per_trigger_head(self):
        checks = grant_consumer_audit.consumer_checks()
        for key in ('unit_ability_turn_start', 'unit_ability_turn_end'):
            self.assertTrue(checks[key]['ok'], checks[key])
        for card_id in (FRONTAL, STEALTH):
            plan = grant_ability.plan_grant(self.facts.get(card_id)['effect'])
            result = grant_consumer_audit.check_plan(plan, checks)
            self.assertTrue(result['ok'], (card_id, result))


class RulerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.rows = {row['card_id']: row for row in rec.audit(cls.facts)['rows']}

    def test_both_counted_as_grant_wired(self):
        for card_id in (FRONTAL, STEALTH):
            self.assertEqual(self.rows[card_id]['state'], '卡片规则已接线（授予）', card_id)

    def test_compiler_channel_counts_fourteen_grants(self):
        coverage = effect_lang.coverage_multi(self.facts)
        # 轮 140（W-02 余量）：13→14（feigned_retreat 总部部署能力进入授予通道）
        # 轮 189：long_range_desert_group 的被动授予接通 ⇒ grant_ability 通道计数 19→20
        # 轮 190：授予通道计数收敛到快照单一读数（不再各自硬编码）
        self.assertEqual(coverage['channel_matched'].get('grant_ability'), 
                         _snapshot.expected('grant_channel'))


class RuntimeTests(unittest.TestCase):
    def test_frontal_defense_damages_all_units_at_turn_end(self):
        gs, actions, target, result = grant_and_get(FRONTAL, TANK)
        self.assertTrue(result['ok'], result)
        self.assertTrue(any(frag.startswith('友方回合结束时，对所有单位造成 1 点伤害')
                            for frag in target.granted_ability_text))
        enemy = gs.players['opp'].support[0]
        end = TurnFlow(gs, actions).end('self')
        rows = [row for row in end['turn_end_board_triggers'] if row.get('granted')]
        self.assertEqual(len(rows), 1, end['turn_end_board_triggers'])
        self.assertEqual(rows[0]['template'], 'aoe_damage_all')
        self.assertEqual(target.damage, 1, '友方单位受到 1 点')
        self.assertEqual(enemy.damage, 1, '敌方单位同样受到 1 点（"所有单位"）')

    def test_stealth_mission_removes_unit_gains_cp_and_draws(self):
        gs, actions, target, result = grant_and_get(STEALTH, TANK)
        self.assertTrue(result['ok'], result)
        hand_before = len(gs.players['self'].hand)
        begin = TurnFlow(gs, actions).begin('self', draw=True)
        self.assertEqual(target.zone, 'removed', '本单位被移除')
        # 回合开始的槽位增长/补满先发生（① ②），随后 ⑤ 段执行授予的 +6 指挥点
        self.assertEqual(gs.players['self'].command_points, gs.players['self'].slots + 6)
        self.assertEqual(len(gs.players['self'].hand), hand_before + 4,
                         '回合正常抽 1 ＋ 授予效果抽 3')
        templates = [row['template'] for row in begin.get('turn_start_board_triggers', [])]
        self.assertIn('turn_start_remove_self_gain_cp_draw', templates, templates)
        self.assertIn('turn_start_gain_cp_draw', [row[0] for row in gs.log])

    def test_unfragmented_grant_proceeds_fail_closed(self):
        facts = CardFacts()
        gs = build_state(facts, {'self': {'cp': 30, 'hand': ['contest_doctrine'],
                                          'frontline': [TANK],
                                          'deck': ['production_order'] * 6},
                                 'opp': {'cp': 10, 'deck': ['production_order'] * 6}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        target = gs.players['self'].frontline[0]
        result = actions.play_order('self', gs.players['self'].hand[0], target=target)
        self.assertFalse(result['ok'])
        self.assertEqual(gs.players['self'].command_points, 30, '拒绝路径不扣费')


if __name__ == '__main__':
    unittest.main(verbosity=2)
