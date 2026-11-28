"""部署观察者族回归（ITEM-0091 口径 A 第 3 轮）。

`DeployObserverProgramRule` 复用**已有的 `deploy` 事件**，把牌文交给
`event_program.plan_deploy`（整句匹配的有限 IR）得到「谁 → 筛选词 → 目标绑定」的显式计划。
本文件钉住三件事：

1. **形状表**：哪些牌文能被翻成计划、哪些必须整条拒绝（多子句／判不出的筛选词／条件前缀）；
2. **端到端行为**：7 张真实牌在真实 `deploy` 事件下真的结算，反例（筛选词不符／多方不符／
   多子句牌）**零状态变化**；
3. **不得虚增**：`text_pattern`（"部署时"）命中但本规则没实现句式的牌必须留在缺口里
   （`card_rule_layer` 的 `not_served_by_rule`），且不得被计为已接线。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import event_program  # noqa: E402
import receipt_execution_coverage as receipt  # noqa: E402

DEPLOYER = '102nd_rifles'

# 本族本轮接线的 8 张（必须在回执里计入「卡片规则已接线（逐卡）」）
WIRED = ('139_gebirgsjger', '13_gebirgsjger', '15_cm_autokanone', '186th_folgore',
         '96_infantry_regiment', 'from_the_deep', 'hit_the_drop_point', 'lost_convoy',
         # 第七批：语序放宽「部署或加入时」
         'argyllshire_highlanders', 'caproni_ca_133', 'oxford')
# pattern 命中但本规则没实现句式的代表卡（必须留在缺口里，不得被计为已接线）
# 注：第七批把候选前缀做精确（多语序候选）后，像 `12th_guards_mechanised`（「友方坦克部署时」）
# 这种**没有「单位」二字**的牌文不再是本规则的候选——它从来就不是本族的形状，属正常排除。
# 第 25 轮：`battle_mk_i_pl`（其他友方流亡单位部署时…）随裁定 R23 接线 ⇒ 从"未实现"清单移出
NOT_SERVED = ('392nd_rifles', 'hotchkiss_h35', 'infantry_regiment_61',
              '199th_rifle_regiment')


class PlanDeployShapeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def plan(self, text):
        return event_program.plan_deploy(text)

    def test_target_bindings_are_explicit(self):
        self.assertEqual(self.plan('敌方单位部署时，将其消灭。').steps[0].target, 'actor')
        self.assertEqual(self.plan('其他友方单位部署时，消灭本单位。').steps[0].target, 'source')
        self.assertEqual(self.plan('友方单位部署时，抽 1 张牌。').steps[0].target, 'none')
        self.assertEqual(self.plan('敌方单位部署时，使其获得 -2 攻击力。').steps[0].target, 'actor')
        self.assertEqual(self.plan('其他友方单位部署时，使其获得 +1+1。').steps[0].target, 'actor')

    def test_side_conditions_follow_the_prefix(self):
        self.assertIn('actor_friendly', self.plan('友方单位部署时，抽 1 张牌。').conditions)
        self.assertIn('actor_other_friendly',
                      self.plan('其他友方单位部署时，消灭本单位。').conditions)
        self.assertIn('actor_enemy', self.plan('敌方单位部署时，将其消灭。').conditions)

    def test_filter_words_are_kept_and_unsupported_ones_refuse(self):
        self.assertEqual(self.plan('友方山地单位部署时，使其获得闪击。').filter_word, '山地')
        self.assertIsNone(self.plan('友方非法国单位部署时，获得 +1 攻击力。'),
                          '否定式筛选词判不出来 → 必须整条拒绝（不得运行时静默不触发）')
        # 第 25 轮：裁定 R23「流亡＝卡池 exile 字段」⇒ 该句**已可规划**（此前判不出来）
        exiled = self.plan('其他友方流亡单位部署时，使其获得 +1+1。')
        self.assertIsNotNone(exiled)
        self.assertEqual(exiled.filter_word, '流亡')
        self.assertIsNone(self.plan('友方被收缴单位部署时，使其获得 +3+3。'))

    def test_multi_clause_and_condition_prefixes_refuse(self):
        """多子句**已支持**（第六批）；仍拒绝的是：条件前缀、未映射子句。"""
        self.assertIsNotNone(self.plan('敌方单位部署时，将其返回手牌。敌方随机弃 1 张牌。'))
        self.assertIsNotNone(self.plan('敌方单位部署时，将其抑制，然后将 1 个“游击队员”加入支援阵线。'))
        self.assertIsNone(self.plan('攻击力不小于 4 的友方坦克部署时，升为老兵。'))
        self.assertIsNone(self.plan('其他友方单位部署时，使其获得 +2 攻击力，对其造成 1 点伤害。'
                                    '本单位累计造成的伤害不小于 4 时，升为老兵。'))

    def test_clarification_sentence_is_stripped_not_treated_as_a_clause(self):
        plan = self.plan('敌方单位部署时，将其抑制。可影响隐蔽单位。')
        self.assertIsNotNone(plan, '纯规则澄清句不应把整条压成"多子句"')
        self.assertEqual(plan.steps[0].template, 'suppress_target')

    def test_existing_per_card_deploy_rules_are_not_matched(self):
        """别-4／35(t)／虎王的牌文不得被本规则抢走（否则会双倍结算）。"""
        self.assertIsNone(self.plan('友方部署单位时，本单位撤退。'))
        self.assertIsNone(self.plan('部署：若有友方步兵，获得 -1 行动花费。'))
        self.assertIsNone(self.plan('本单位部署或行动后，每有 1 个友方德国单位，获得 2 个指挥点。'))

    def test_serves_matches_plan(self):
        from deploy_observers import DeployObserverProgramRule
        rule = DeployObserverProgramRule()
        self.assertTrue(rule.serves('敌方单位部署时，将其消灭。'))
        self.assertTrue(rule.serves('敌方单位部署时，将其返回手牌。敌方随机弃 1 张牌。'),
                        '多子句在第六批已支持')
        # 第 13 轮：该牌文**已**成为本规则服务的形状（模板放宽「对其」＋形状表新增条目），
        # 故这条 pin 由「必须不服务」翻转为「必须服务」。
        self.assertTrue(rule.serves('敌方单位部署时，对其造成 3 点伤害。'))

    def test_deploy_or_join_wording_is_supported(self):
        """第七批：语序「单位部署**或加入**时」与「加入或部署时」等价（三张真实卡只差这个语序）。"""
        for text in ('友方守护单位部署或加入时，获得 +1+1。',
                     '友方单位部署或加入时，使友方总部获得 +2 防御力。',
                     '友方守护单位加入或部署时，使其获得 +1+3。'):
            plan = self.plan(text)
            self.assertIsNotNone(plan, text)
        self.assertEqual(self.plan('友方守护单位部署或加入时，获得 +1+1。').steps[0].target, 'source')
        self.assertEqual(self.plan('友方守护单位部署或加入时，使其获得 +1+3。').steps[0].target, 'actor')
        # 反例：放宽不得抢走别-4／虎王／位置语序的牌文
        for text in ('友方部署单位时，本单位撤退。',
                     '本单位部署或行动后，每有 1 个友方德国单位，获得 2 个指挥点。',
                     '友方单位从手中最左侧部署时，使其获得闪击，从最右侧时，获得冲击。',
                     '友方坦克部署时，升为老兵。'):
            self.assertIsNone(self.plan(text), text)

    def test_candidate_markers_cover_all_head_orders(self):
        """候选前缀必须覆盖三种语序（单一子串"单位部署时"覆盖不了"单位加入或部署时"）。"""
        from deploy_observers import DEPLOY_MARKERS
        for text in ('友方单位部署时，抽 1 张牌。',
                     '友方山地单位加入或部署时，获得 +1+1。',
                     '友方守护单位部署或加入时，获得 +1+1。'):
            self.assertTrue(any(marker in text for marker in DEPLOY_MARKERS), text)


class DeployObserverBehaviourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.mountain = next(cid for cid, card in cls.facts.catalog.cards.items()
                            if 'alpine' in (card.get('attributes') or [])
                            and not (card.get('effect') or '').strip())

    def deploy(self, observer, observer_side, deploy_card, deploy_side=None):
        deploy_side = deploy_side or observer_side
        other = 'opp' if observer_side == 'self' else 'self'
        spec = {observer_side: {'slots': 12, 'cp': 30, 'support': [observer]},
                other: {'slots': 12, 'cp': 30, 'hq': 20}}
        spec[deploy_side].setdefault('hand', []).append(deploy_card)
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        result = actions.deploy(deploy_side, gs.players[deploy_side].hand[0])
        if result.get('event'):
            actions.drain_events(result['event'])
        return gs, actions, result

    def triggers(self, gs):
        return getattr(gs, 'deploy_observer_triggers', None) or []

    def test_friendly_deploy_ping(self):
        gs, _, result = self.deploy('15_cm_autokanone', 'self', DEPLOYER)
        self.assertTrue(result['ok'])
        applied = [t for t in self.triggers(gs) if t['result'].get('ok')]
        self.assertEqual([t['template'] for t in applied], ['damage_hq'])
        self.assertEqual(gs.players['opp'].hq, 19)

    def test_mountain_filter_gates_the_trigger(self):
        gs, _, _ = self.deploy('13_gebirgsjger', 'self', self.mountain)
        holder = next(i for i in gs.players['self'].units_on_board()
                      if i.card_id == '13_gebirgsjger')
        self.assertEqual(holder.attack_delta, 1, '友方山地部署 → 本单位 +1+1')
        gs2, _, _ = self.deploy('13_gebirgsjger', 'self', DEPLOYER)
        holder2 = next(i for i in gs2.players['self'].units_on_board()
                       if i.card_id == '13_gebirgsjger')
        self.assertEqual(holder2.attack_delta, 0, '非山地友方部署 → 不触发（筛选词门控）')

    def test_enemy_deploy_observer_targets_the_deployed_unit(self):
        gs, _, _ = self.deploy('lost_convoy', 'self', DEPLOYER, deploy_side='opp')
        enemy = next(i for i in gs.players['opp'].units_on_board()
                     if i.card_id == DEPLOYER)
        self.assertEqual(enemy.attack_delta, -2, '目标绑定＝被部署单位')

    def test_enemy_deploy_observer_suppresses_and_clarification_does_not_block(self):
        gs, _, _ = self.deploy('hit_the_drop_point', 'self', DEPLOYER, deploy_side='opp')
        enemy = next(i for i in gs.players['opp'].units_on_board()
                     if i.card_id == DEPLOYER)
        self.assertTrue(enemy.inhibited)

    def test_other_friendly_deploy_observer_destroys_itself(self):
        gs, _, _ = self.deploy('96_infantry_regiment', 'self', DEPLOYER)
        self.assertTrue(all(i.card_id != '96_infantry_regiment'
                            for i in gs.players['self'].units_on_board()))

    def test_grant_keyword_targets_the_deployed_unit(self):
        gs, _, _ = self.deploy('186th_folgore', 'self', self.mountain)
        deployed = next(i for i in gs.players['self'].units_on_board()
                        if i.card_id == self.mountain)
        self.assertIn('blitz', deployed.granted_keywords)

    def test_multi_clause_card_executes_both_steps(self):
        """第六批：`airstrike` 的两个子句都执行（改前整条不执行）。"""
        gs, _, _ = self.deploy('airstrike', 'self', DEPLOYER, deploy_side='opp')
        applied = [t for t in self.triggers(gs) if t['result'].get('ok')]
        self.assertEqual(len(applied), 1)
        self.assertEqual([s.get('ok') for s in applied[0]['result']['steps']], [True, True])

    def test_conditional_multi_clause_card_does_nothing(self):
        """仍拒绝的一类：条件前缀＋累计条件（`392nd_rifles`）→ 整条不执行。"""
        gs, _, _ = self.deploy('392nd_rifles', 'self', DEPLOYER)
        applied = [t for t in self.triggers(gs) if t['result'].get('ok')]
        self.assertEqual(applied, [], '条件子句不可映射 → 不得执行任何一半')

    def test_wrong_side_does_not_trigger(self):
        """敌方观察者在**己方**部署时不该触发。"""
        gs, _, _ = self.deploy('from_the_deep', 'self', DEPLOYER, deploy_side='self')
        applied = [t for t in self.triggers(gs) if t['result'].get('ok')]
        self.assertEqual(applied, [])
        self.assertTrue(any(i.card_id == DEPLOYER
                            for i in gs.players['self'].units_on_board()))


class DeployObserverReceiptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.report = receipt.audit(cls.facts)
        cls.state = {row['card_id']: row['state'] for row in cls.report['rows']}
        cls.claims, _, cls.unserved, _ = receipt._card_rule_layer(cls.facts)

    def test_wired_cards_are_counted_as_wired(self):
        # 轮 130（W-05）：部署反制 11 张改由 `deploy_counter` 通道统一认账 ⇒ 标签为「部署反制已接线」；
        # 本断言只要求"被计入已接线"，两种已接线标签都合法（更具体标签优先，计数不变）。
        for card_id in WIRED:
            # 轮 263：族 E（部署筛选头）合并后，部分卡改由「触发派发已接线」认账（同一已接线口径）。
            self.assertIn(self.state.get(card_id),
                          ('卡片规则已接线（逐卡）', '部署反制已接线', '触发派发已接线'), card_id)

    def test_pattern_matched_but_unimplemented_cards_stay_gaps(self):
        _, _, _, evidence = receipt._card_rule_layer(self.facts)
        wide = set(evidence['deploy']['wide_candidates'])
        for card_id in NOT_SERVED:
            self.assertNotIn(card_id, self.claims, '%s 不得被计为已接线' % card_id)
            self.assertNotEqual(self.state.get(card_id), '卡片规则已接线（逐卡）')
            self.assertTrue(card_id in self.unserved or card_id in wide,
                            '%s 必须出现在"未实现"清单或粗筛待办清单里' % card_id)
        self.assertGreaterEqual(len(wide), 20, '部署族还有一批未覆盖句式应进待办清单')

    def test_deploy_dispatch_evidence_is_registered(self):
        _, _, _, evidence = receipt._card_rule_layer(self.facts)
        self.assertTrue(evidence['deploy']['registered'])
        self.assertEqual(evidence['deploy']['missing'], [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
