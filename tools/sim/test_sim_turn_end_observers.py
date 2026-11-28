"""回合结束文本触发头 ＋ 多子句 IR 回归（ITEM-0091 口径 A 第 4 轮）。

三件事：
 1. **形状表**：`plan_turn_end`／多子句 `plan_body` 能翻出哪些形状、哪些必须整条拒绝；
 2. **端到端**：真实 `TurnFlow.end` 下 6 张回合结束牌真的结算，且**阵营/回合门控正确**
    （友方头只在己方回合结束触发）；
 3. **不得双倍结算**：`needs_turn_end_hook` 执行器已经接手的卡（`119_grenadier_vet`）
    由本规则显式跳过——同一效果只结算一次。
另含部署族**多子句**（`airstrike`／`night_hunters`／`potez_63_11`）的完整性与"任一句不成立就不执行"。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402
from turn_flow import TurnFlow  # noqa: E402

import event_program  # noqa: E402
import receipt_execution_coverage as receipt  # noqa: E402

TURN_END_WIRED = ('35_grenadier_vet', 't34_1942_b', 'komet', 'pzl_23_karas', 'tigercat', 't35')
DEPLOY_MULTI = ('airstrike', 'night_hunters', 'potez_63_11')


class PlanShapeTests(unittest.TestCase):
    def test_turn_end_shapes_and_bindings(self):
        plan = event_program.plan_turn_end('友方回合结束时，对敌方总部造成 4 点伤害。')
        self.assertEqual(plan.steps[0].template, 'damage_hq')
        self.assertIn('source_own_turn_end', plan.conditions)
        self.assertEqual(event_program.plan_turn_end('敌方回合结束时，抽 1 张牌。').conditions[1],
                         'source_enemy_turn_end')
        self.assertEqual(event_program.plan_turn_end('回合结束时，消灭本单位。').conditions[1],
                         'turn_end_any')
        self.assertEqual(event_program.plan_turn_end('友方回合结束时，将本单位返回手牌。')
                         .steps[0].target, 'source')

    def test_turn_end_refuses_conditions_random_branches_and_unmapped_clauses(self):
        for text in ('友方回合结束时，若没有敌方单位，抽 1 张牌。',
                     '友方回合结束时，随机使 1 个友方步兵获得 +2 攻击力。',
                     '敌方回合结束时，若可能，将 1 个“三号坦克 J 型”加入前线。否则，消灭前线所有单位。',
                     '友方回合结束时，抽 1 张牌，将其弃掉。'):
            self.assertIsNone(event_program.plan_turn_end(text), text)

    def test_multi_clause_requires_every_clause_to_map(self):
        plan = event_program.plan_turn_end('友方回合结束时，对敌方总部造成 1 点伤害，抽 1 张牌。')
        self.assertEqual([s.template for s in plan.steps], ['damage_hq', 'draw'])
        plan = event_program.plan_deploy('敌方单位部署时，将其返回手牌。敌方随机弃 1 张牌。')
        self.assertEqual([s.template for s in plan.steps], ['bounce_to_hand', 'enemy_discard'])
        plan = event_program.plan_deploy('敌方单位部署时，将其消灭。抽 1 张牌。')
        self.assertEqual([s.template for s in plan.steps], ['destroy_target', 'draw'])
        # 任一句不可映射 → 整条 None（不许半执行）
        self.assertIsNone(event_program.plan_deploy(
            '其他友方单位部署时，使其获得 +2 攻击力，对其造成 1 点伤害。'
            '本单位累计造成的伤害不小于 4 时，升为老兵。'))
        # 第 13 轮：原例「敌方单位部署时，对其造成 3 点伤害。」**已可映射**（措辞放宽），
        # 故换一个仍然不可映射的例子来保持本条意图：含「若…」条件从句 ⇒ 整条 None（不许半执行）。
        self.assertIsNone(event_program.plan_deploy(
            '敌方单位部署时，对其造成 3 点伤害，若其被消灭，抽 1 张牌。'))

    def test_serves_follows_the_plan(self):
        from turn_end_observers import TurnEndObserverProgramRule
        from deploy_observers import DeployObserverProgramRule
        turn_end = TurnEndObserverProgramRule()
        deploy = DeployObserverProgramRule()
        self.assertTrue(turn_end.serves('友方回合结束时，抽 1 张牌。'))
        # 轮 251：「若没有敌方单位，抽 1 张牌。」已由**专用计划**（plan_special）建模 ⇒ 规则应服务它；
        # 保持原意改钉一个仍无计划的条件句（含「若」且非本层七形状之一）。
        self.assertTrue(turn_end.serves('友方回合结束时，若没有敌方单位，抽 1 张牌。'))
        self.assertFalse(turn_end.serves('友方回合结束时，若敌方单位不小于 3 个，消灭本单位。'))
        self.assertTrue(deploy.serves('敌方单位部署时，将其消灭。抽 1 张牌。'))
        # 第 13 轮：该牌文**已**成为部署观察者规则服务的形状（模板放宽「对其」＋形状表新增条目），
        # 故这条 pin 由「必须不服务」翻转为「必须服务」。
        self.assertTrue(deploy.serves('敌方单位部署时，对其造成 3 点伤害。'))


class TurnEndBehaviourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def state(self, unit, owner='self'):
        other = 'opp' if owner == 'self' else 'self'
        gs = build_state(self.facts, {owner: {'slots': 12, 'cp': 20, 'support': [unit]},
                                      other: {'slots': 12, 'cp': 20, 'hq': 20}})
        gs.players[owner].hq = 20
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def end_turn(self, gs, actions, side):
        return TurnFlow(gs, actions).end(side)

    def test_friendly_head_fires_only_on_own_turn_end(self):
        gs, actions = self.state('35_grenadier_vet')
        self.end_turn(gs, actions, 'opp')
        self.assertEqual(gs.players['opp'].hq, 20, '敌方回合结束不该触发「友方回合结束时」')
        self.end_turn(gs, actions, 'self')
        self.assertEqual(gs.players['opp'].hq, 16, '己方回合结束 → 敌方总部 -4')

    def test_no_prefix_head_fires_on_any_turn_end(self):
        gs, actions = self.state('t34_1942_b')
        self.end_turn(gs, actions, 'opp')
        self.assertTrue(all(i.card_id != 't34_1942_b'
                            for i in gs.players['self'].units_on_board()),
                        '无前缀头在任一方回合结束都触发')

    def test_bounce_self_and_named_additions(self):
        gs, actions = self.state('komet')
        self.end_turn(gs, actions, 'self')
        self.assertTrue(any(i.card_id == 'komet' for i in gs.players['self'].hand),
                        '「将本单位返回手牌」应回手')
        gs, actions = self.state('pzl_23_karas')
        before = len(gs.players['self'].hand)
        self.end_turn(gs, actions, 'self')
        self.assertGreater(len(gs.players['self'].hand), before, '「将 1 张…加入手牌」应加牌')
        gs, actions = self.state('tigercat')
        self.end_turn(gs, actions, 'self')
        self.assertGreater(len(gs.players['self'].units_on_board()), 1,
                           '「将 1 个…加入支援阵线」应加单位')

    def test_both_hq_damage(self):
        gs, actions = self.state('t35')
        self.end_turn(gs, actions, 'self')
        self.assertEqual(gs.players['self'].hq, 19)
        self.assertEqual(gs.players['opp'].hq, 19)

    def test_hook_owned_card_is_not_double_executed(self):
        """`119_grenadier_vet` 由 ④ 段（needs_turn_end_hook）执行；本规则必须跳过它。"""
        import effect_lang
        gs, actions = self.state('119_grenadier_vet')
        compiled = effect_lang.compile_effect(self.facts.get('119_grenadier_vet')['effect'], 'infantry')
        self.assertTrue(compiled.get('needs_turn_end_hook'), '前提：该卡由 hook 执行器管')
        enemy = gs.new_instance('102nd_rifles', 'opp', 'support')
        gs.players['opp'].place(enemy, 'support')
        before = enemy.attack_delta
        result = self.end_turn(gs, actions, 'self')
        self.assertLess(enemy.attack_delta, before, '回合结束应降低敌方攻击力')
        applied = [t for t in getattr(gs, 'turn_end_observer_triggers', []) or []
                   if t['result'].get('ok')]
        self.assertEqual(applied, [], '本规则不得重复执行 hook 执行器已接手的卡')

    def test_receipt_counts_the_new_cards(self):
        report = receipt.audit(self.facts)
        state = {row['card_id']: row['state'] for row in report['rows']}
        for card_id in TURN_END_WIRED:
            self.assertEqual(state.get(card_id), '卡片规则已接线（逐卡）', card_id)
        # 轮 130（W-05）：部署反制改由 deploy_counter 通道认账 ⇒ 标签变化、计数不变（两种已接线标签都合法）
        for card_id in DEPLOY_MULTI:
            self.assertIn(state.get(card_id),
                          ('卡片规则已接线（逐卡）', '部署反制已接线'), card_id)


class DeployMultiClauseBehaviourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.mobilize = next(cid for cid, card in cls.facts.catalog.cards.items()
                            if 'mobilize' in (card.get('attributes') or [])
                            and not (card.get('effect') or '').strip())

    def deploy(self, observer, deploy_card, deploy_side, deck=None):
        spec = {'self': {'slots': 12, 'cp': 30, 'support': [observer], 'hq': 20},
                'opp': {'slots': 12, 'cp': 30, 'hq': 20}}
        spec[deploy_side].setdefault('hand', []).append(deploy_card)
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        if deck:
            actions.deck = Deck(gs, None, seed=7)
            actions.deck.load(deploy_side, deck)
        result = actions.deploy(deploy_side, gs.players[deploy_side].hand[0])
        if result.get('event'):
            actions.drain_events(result['event'])
        return gs, actions

    @staticmethod
    def applied(gs):
        return [t for t in getattr(gs, 'deploy_observer_triggers', []) or []
                if t['result'].get('ok')]

    def test_airstrike_bounces_then_enemy_discards(self):
        gs, _ = self.deploy('airstrike', '102nd_rifles', 'opp')
        self.assertTrue(all(i.card_id != '102nd_rifles'
                            for i in gs.players['opp'].units_on_board()), '第一子句：返回手牌')
        applied = self.applied(gs)
        self.assertEqual(len(applied), 1)
        steps = applied[0]['result'].get('steps')
        self.assertIsNotNone(steps, '多子句应逐子句返回结果')
        self.assertEqual([s.get('ok') for s in steps], [True, True])

    def test_night_hunters_destroys_then_draws(self):
        gs, _ = self.deploy('night_hunters', '102nd_rifles', 'opp',
                            deck=['mito_regiment'] * 5)
        self.assertTrue(all(i.card_id != '102nd_rifles'
                            for i in gs.players['opp'].units_on_board()))
        applied = self.applied(gs)
        self.assertEqual(len(applied), 1)
        self.assertEqual([s.get('ok') for s in applied[0]['result']['steps']], [True, True])

    def test_potez_draws_and_gains_hq_defense(self):
        gs, _ = self.deploy('potez_63_11', self.mobilize, 'self',
                            deck=['mito_regiment'] * 5)
        applied = self.applied(gs)
        self.assertEqual(len(applied), 1, '动员筛选词命中应触发')
        self.assertEqual([s.get('ok') for s in applied[0]['result']['steps']], [True, True])
        self.assertEqual(gs.players['self'].hq, 22, '第二子句：友方总部 +2 防御力')

    def test_filter_mismatch_blocks_the_whole_card(self):
        """`potez_63_11` 的筛选词是「动员」：部署非动员单位时整条不结算。"""
        gs, _ = self.deploy('potez_63_11', '102nd_rifles', 'self',
                            deck=['mito_regiment'] * 5)
        self.assertEqual(self.applied(gs), [])
        self.assertEqual(gs.players['self'].hq, 20)

    def test_conditional_multi_clause_does_nothing(self):
        gs, _ = self.deploy('392nd_rifles', '102nd_rifles', 'self',
                            deck=['mito_regiment'] * 5)
        self.assertEqual(self.applied(gs), [], '条件子句不可映射 → 整条不执行')


if __name__ == '__main__':
    unittest.main(verbosity=2)
