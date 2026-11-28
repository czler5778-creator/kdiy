"""总部部署触发能力（W-02 余量，轮 140）回归：feigned_retreat。

`feigned_retreat`「弃掉全部手牌。使友方总部获得：“友方单位部署时，抽 1 张牌。”」
  · 主句「弃掉全部手牌。」→ 新模板 `effects_discard_hand.discard_all_hand`（排除正在结算的本人）；
  · 总部能力 → `gs.hq_abilities`（trigger=friendly_deploy，draw=1），
    消费者＝`deploy_observers` 的部署规则（只对持有该能力一方的**友方**部署生效）。

`contest_doctrine` 的同类形状本轮**不接**：其主句「开发 1 张德国中型或重型坦克」的复合筛选
（阵营＋兵种＋重量）尚无原语 ⇒ 计划整体拒绝（fail-closed，零状态改动），登记为下一步。
"""
import pathlib
import sys
import unittest

import ruler_snapshot as _snapshot

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import grant_ability  # noqa: E402
import receipt_execution_coverage as rec  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402


def build(hand, extra_self=None):
    facts = CardFacts()
    self_spec = {'cp': 30, 'hand': list(hand), 'deck': ['production_order'] * 8}
    self_spec.update(extra_self or {})
    gs = build_state(facts, {'self': self_spec,
                             'opp': {'cp': 10, 'deck': ['production_order'] * 6}})
    return facts, gs, Actions(gs, RuleRegistry().as_actions_rules())


def deploy(gs, actions, side, card_id):
    inst = gs.new_instance(card_id, side, 'hand')
    gs.players[side].hand.append(inst)
    result = actions.deploy(side, inst)
    actions.drain_events(result['event'])
    return inst


class PlannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_feigned_retreat_plan(self):
        plan = grant_ability.plan_hq_deploy_grant(
            self.facts.get('feigned_retreat')['effect'])
        self.assertIsNotNone(plan)
        self.assertEqual(plan['kind'], 'hq_deploy_ability')
        self.assertEqual(plan['main'], '弃掉全部手牌')
        self.assertEqual(plan['entry']['trigger'], 'friendly_deploy')
        self.assertEqual(plan['entry']['draw'], 1)

    def test_contest_doctrine_now_accepted_via_owner_ruling_r31(self):
        # 轮 145（裁定 R31）：主句改由 develop_weight_filtered 编译（轻型 1-3／中重型 >=4），计划成立；
        # 完整行为见 test_sim_contest_doctrine.py。
        self.assertIsNotNone(grant_ability.plan_hq_deploy_grant(
            self.facts.get('contest_doctrine')['effect']))

    def test_yank_still_refused(self):
        self.assertIsNone(grant_ability.plan_hq_deploy_grant(
            self.facts.get('yank')['effect']))


class RuntimeTests(unittest.TestCase):
    def test_feigned_retreat_runs_main_and_stores_ability(self):
        facts, gs, actions = build(['feigned_retreat', 't34_1942'])
        order = gs.players['self'].hand[0]
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        self.assertEqual([c.card_id for c in gs.players['self'].hand], [],
                         '弃掉全部手牌（正在结算的指令本身不计）')
        self.assertEqual(result['granted_to'], 'self')
        entries = gs.hq_abilities['self']
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]['template'], 'hq_deploy_draw')

    def test_friendly_deploy_draws_one_enemy_does_not(self):
        facts, gs, actions = build(['feigned_retreat'])
        actions.play_order('self', gs.players['self'].hand[0])
        hand_before = len(gs.players['self'].hand)
        deploy(gs, actions, 'self', '102nd_rifles')
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1,
                         '部署消耗 1 张 ＋ 总部能力抽 1 张 ⇒ 净 +1')
        deploy(gs, actions, 'opp', '102nd_rifles')
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1, '敌方部署不触发')

    def test_contest_doctrine_refusal_changes_nothing(self):
        facts, gs, actions = build(['contest_doctrine'])
        order = gs.players['self'].hand[0]
        cp_before = gs.players['self'].command_points
        hand_before = len(gs.players['self'].hand)
        result = actions.play_order('self', order)
        self.assertFalse(result['ok'])
        self.assertEqual(gs.players['self'].command_points, cp_before, '拒绝不扣费')
        self.assertEqual(len(gs.players['self'].hand), hand_before, '拒绝不改手牌')
        self.assertFalse(getattr(gs, 'hq_abilities', None), '拒绝不写总部能力')

    def test_receipt_and_channel_count_it(self):
        facts = CardFacts()
        rows = {row['card_id']: row for row in rec.audit(facts)['rows']}
        self.assertEqual(rows['feigned_retreat']['state'], '总部部署能力已接线')
        # 轮 145（W-02 收官，裁定 R31）：contest_doctrine 已接线，见 test_sim_contest_doctrine.py
        coverage = effect_lang.coverage_multi(facts)
        # 轮 189：long_range_desert_group 的被动授予接通 ⇒ grant_ability 通道计数 19→20
        # 轮 190：授予通道计数收敛到快照单一读数（不再各自硬编码）
        self.assertEqual(coverage['channel_matched'].get('grant_ability'), 
                         _snapshot.expected('grant_channel'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
