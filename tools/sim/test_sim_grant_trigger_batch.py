"""触发型授予（W-02 余量，轮 134）回归：两条"授予触发句"真正派发。

此前 `plan_grant` 对触发型内层**如实拒绝**（消费者未逐片化）。本轮把消费者改成**逐片派发**：
  · `defeat_in_detail`「使所有友方单位获得：“本单位对敌方总部造成伤害时，获得 +1+1。”」
    → `event_hooks._dispatch_hq_damage_clause`（按授予片段编译）
  · `seek_and_destroy`「使所有友方单位获得：“本单位攻击敌方总部后，抽 1 张牌。”」
    → `event_hooks.on_unit_attacked`（按授予片段编译）

判据：真实入口 `Actions.play_order` 写入 `granted_ability_text`；真实战斗入口触发可观测效果；
只打单位（非总部）不触发 HQ 限定触发；消费者审计（AST）确认两条逐片入口都读授予状态；
未逐片化的触发头（回合开始/结束等）继续 fail-closed。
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
from combat import Combat  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

HQ_DAMAGE_GRANT = 'defeat_in_detail'
ATTACK_AFTER_GRANT = 'seek_and_destroy'
# 轮 142（W-02 余量）：support_column 的相邻光环已接 ⇒ 从拒绝样本移出
REFUSED = ('contest_doctrine', 'yank', 'front_formation')


def setup(order_card, units=('t34_1942',)):
    facts = CardFacts()
    gs = build_state(facts, {
        'self': {'cp': 30, 'hand': [order_card],
                 'frontline': list(units), 'deck': ['production_order'] * 6},
        'opp': {'cp': 10, 'support': ['102nd_rifles'],
                'deck': ['production_order'] * 6}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    order = gs.players['self'].hand[0]
    result = actions.play_order('self', order)
    return gs, actions, result


class PlannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_two_trigger_grants_are_accepted(self):
        for card_id, head in ((HQ_DAMAGE_GRANT, '本单位对敌方总部造成伤害时'),
                              (ATTACK_AFTER_GRANT, '本单位攻击敌方总部后')):
            with self.subTest(card=card_id):
                plan = grant_ability.plan_grant(self.facts.get(card_id)['effect'])
                self.assertIsNotNone(plan)
                self.assertEqual(plan['kind'], 'unit_ability')
                self.assertEqual(plan['shape'], 'trigger')
                self.assertEqual(plan['trigger_head'], head)

    def test_unfragmented_trigger_heads_stay_refused(self):
        for card_id in REFUSED:
            with self.subTest(card=card_id):
                self.assertIsNone(grant_ability.plan_grant(self.facts.get(card_id)['effect']))

    def test_consumer_audit_covers_both_fragment_dispatchers(self):
        checks = grant_consumer_audit.consumer_checks()
        for key in ('unit_ability_hq_damage', 'unit_ability_attack_after'):
            self.assertTrue(checks[key]['ok'], checks[key])
        plan = grant_ability.plan_grant(self.facts.get(HQ_DAMAGE_GRANT)['effect'])
        result = grant_consumer_audit.check_plan(plan, checks)
        self.assertTrue(result['ok'], result)


class RulerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.rows = {row['card_id']: row for row in rec.audit(cls.facts)['rows']}

    def test_both_cards_are_counted_as_grant_wired(self):
        for card_id in (HQ_DAMAGE_GRANT, ATTACK_AFTER_GRANT):
            self.assertEqual(self.rows[card_id]['state'], '卡片规则已接线（授予）', card_id)

    def test_compiler_channel_counts_them(self):
        coverage = effect_lang.coverage_multi(self.facts)
        # 轮 135（W-02 余量）：11→13（frontal_defense／stealth_mission 回合时序授予也走通道）
        # 轮 140（W-02 余量）：13→14（feigned_retreat 总部部署能力进入授予通道）
        # 轮 189：long_range_desert_group 的被动授予接通 ⇒ grant_ability 通道计数 19→20
        # 轮 190：授予通道计数收敛到快照单一读数（不再各自硬编码）
        self.assertEqual(coverage['channel_matched'].get('grant_ability'), 
                         _snapshot.expected('grant_channel'))


class RuntimeTests(unittest.TestCase):
    def test_defeat_in_detail_buffs_unit_after_hq_damage(self):
        gs, actions, result = setup(HQ_DAMAGE_GRANT)
        self.assertTrue(result['ok'], result)
        t34 = gs.players['self'].frontline[0]
        self.assertTrue(any(frag.startswith('本单位对敌方总部造成伤害时，获得 +1+1')
                            for frag in t34.granted_ability_text),
                        t34.granted_ability_text)
        before = t34.current_stats(gs.facts, gs)
        attack = Combat(actions).attack('self', t34, face=True)
        self.assertTrue(attack['ok'], attack)
        after = t34.current_stats(gs.facts, gs)
        self.assertEqual((after['attack'], after['defense']),
                         (before['attack'] + 1, before['defense'] + 1))

    def test_seek_and_destroy_draws_after_hq_attack(self):
        gs, actions, result = setup(ATTACK_AFTER_GRANT)
        self.assertTrue(result['ok'], result)
        t34 = gs.players['self'].frontline[0]
        hand_before = len(gs.players['self'].hand)
        attack = Combat(actions).attack('self', t34, face=True)
        self.assertTrue(attack['ok'], attack)
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1)

    def test_seek_and_destroy_does_not_fire_on_unit_attack(self):
        gs, actions, result = setup(ATTACK_AFTER_GRANT)
        t34 = gs.players['self'].frontline[0]
        enemy = gs.players['opp'].support[0]
        hand_before = len(gs.players['self'].hand)
        attack = Combat(actions).attack('self', t34, target=enemy)
        self.assertTrue(attack['ok'], attack)
        self.assertEqual(len(gs.players['self'].hand), hand_before,
                         '「攻击敌方总部后」只在打总部时触发')

    def test_unfragmented_grant_proceeds_fail_closed(self):
        # 轮 135：frontal_defense／stealth_mission 的回合时序授予已接 ⇒ 改用仍未接线的 yank。
        facts = CardFacts()
        gs = build_state(facts, {'self': {'cp': 30, 'hand': ['contest_doctrine'],
                                          'frontline': ['t34_1942'],
                                          'deck': ['production_order'] * 6},
                                 'opp': {'cp': 10, 'deck': ['production_order'] * 6}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        target = gs.players['self'].frontline[0]
        result = actions.play_order('self', gs.players['self'].hand[0], target=target)
        self.assertFalse(result['ok'])
        self.assertEqual(gs.players['self'].command_points, 30, '拒绝路径不扣费')


if __name__ == '__main__':
    unittest.main(verbosity=2)
