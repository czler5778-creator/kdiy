"""移除族**牌文模板**的行为回归（依据所有者裁定 R27／R28／R30）。

覆盖编译面与执行面：
  · 「移除 1 个[敌方]单位。」→ 永久离场（不进弃牌堆、不在场上）；
  · 「移除 1 个[限定词]单位。下个友方回合开始时，将其返回战场／手牌。」→ 时机来自牌文，
    位置与状态沿用 R27／R28（最右侧支援阵线；新建同名实例、未行动）；
  · 反例：「移除 2 个单位。」（多目标未建模）与「移除所有单位。」（群体）**必须拒绝**；
    限定词（攻击力不大于 3）在运行时真的拦住不满足的目标。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import removal_rules as RR  # noqa: E402
from actions import Actions, SUPPORT  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402


class RemovalTemplateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def state(self, opp=('102_grenadier', 'kv2')):
        gs = build_state(self.facts, {'self': {'slots': 5, 'cp': 30,
                                               'support': ['5th_rangers']},
                                      'opp': {'slots': 5, 'cp': 30, 'support': list(opp)}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def compile(self, text):
        return effect_lang.compile_effect(text, 'order')

    # ── 编译面 ───────────────────────────────────────────────────
    def test_four_shapes_compile_to_expected_templates(self):
        cases = (('移除 1 个敌方单位。', 'remove_unit', None),
                 ('移除 1 个单位。', 'remove_unit', None),
                 ('移除 1 个单位。下个友方回合开始时，将其返回战场。',
                  'remove_then_return', 'support'),
                 ('移除 1 个单位。下个友方回合开始时，将其返回手牌。',
                  'remove_then_return', 'hand'),
                 ('移除 1 个攻击力不大于 3 的单位。下个友方回合开始时，将其返回战场。',
                  'remove_then_return', 'support'))
        for text, name, destination in cases:
            with self.subTest(text=text):
                compiled = self.compile(text)
                self.assertIsNotNone(compiled, text)
                self.assertEqual(compiled['name'], name)
                if destination:
                    self.assertEqual(compiled['destination'], destination)

    def test_multi_and_group_removal_still_refused(self):
        for text in ('移除 2 个单位。', '移除所有单位。',
                     '移除 1 个与 2 单位相邻的敌方单位。'):
            with self.subTest(text=text):
                self.assertIsNone(self.compile(text), text)

    def test_basis_names_the_owner_ruling(self):
        compiled = self.compile('移除 1 个敌方单位。')
        self.assertIn('R27', compiled.get('basis', ''))

    # ── 执行面 ───────────────────────────────────────────────────
    def test_permanent_removal_leaves_no_discard(self):
        gs, actions = self.state()
        victim = gs.players['opp'].units_on_board()[0]
        compiled = self.compile('移除 1 个敌方单位。')
        result = compiled['run'](actions, 'self', target=victim)
        self.assertTrue(result['ok'], result)
        self.assertNotIn(victim, gs.players['opp'].units_on_board())
        self.assertNotIn(victim, gs.players['opp'].discard, '移除≠消灭：不进弃牌堆')
        self.assertTrue(RR.is_removed(victim))

    def test_return_to_battlefield_happens_at_next_friendly_turn(self):
        gs, actions = self.state()
        victim = gs.players['opp'].units_on_board()[0]
        compiled = self.compile('移除 1 个单位。下个友方回合开始时，将其返回战场。')
        self.assertTrue(compiled['run'](actions, 'self', target=victim)['ok'])
        self.assertNotIn(victim, gs.players['opp'].units_on_board())
        gs.start_turn('opp')
        lane = gs.players['opp'].lane(SUPPORT)
        self.assertIsNotNone(lane[-1], 'R27：回支援阵线最右侧')
        self.assertEqual(lane[-1].card_id, victim.card_id)
        self.assertEqual(lane[-1].deployed_turn, gs.turn, 'R28：未行动')

    def test_return_to_hand(self):
        gs, actions = self.state()
        victim = gs.players['opp'].units_on_board()[0]
        compiled = self.compile('移除 1 个单位。下个友方回合开始时，将其返回手牌。')
        self.assertTrue(compiled['run'](actions, 'self', target=victim)['ok'])
        before = len(gs.players['opp'].hand)
        gs.start_turn('opp')
        self.assertEqual(len(gs.players['opp'].hand), before + 1)
        self.assertEqual(gs.players['opp'].hand[-1].card_id, victim.card_id)

    def test_qualifier_is_enforced_at_runtime(self):
        gs, actions = self.state()
        strong = next(u for u in gs.players['opp'].units_on_board()
                      if u.card_id == 'kv2')          # 攻击力高，不满足"不大于 3"
        compiled = self.compile(
            '移除 1 个攻击力不大于 3 的单位。下个友方回合开始时，将其返回战场。')
        result = compiled['run'](actions, 'self', target=strong)
        self.assertFalse(result['ok'], result)
        self.assertIn('限定', result['reason'])
        self.assertIn(strong, gs.players['opp'].units_on_board(), '拒绝时不得移除')

    def test_side_word_is_enforced(self):
        gs, actions = self.state()
        own = gs.players['self'].units_on_board()[0]
        compiled = self.compile('移除 1 个敌方单位。')
        result = compiled['run'](actions, 'self', target=own)
        self.assertFalse(result['ok'])
        self.assertIn('阵营', result['reason'])



class DeploySideRemovalTests(unittest.TestCase):
    """部署侧「移除…直到本单位离开战场」（R27 第 2 条）＋会话动作面（第 29 轮）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def state(self):
        gs = build_state(self.facts, {'self': {'slots': 5, 'cp': 30,
                                               'hand': ['sendai_regiment']},
                                      'opp': {'slots': 5, 'cp': 30,
                                              'support': ['102_grenadier', 'kv2']}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_template_compiles_with_target_and_source_flags(self):
        compiled = effect_lang.compile_effect(
            self.facts.get('sendai_regiment')['effect'], 'infantry')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'remove_until_source_lost')
        self.assertTrue(compiled['requires_target'])
        self.assertTrue(compiled['requires_source'])
        self.assertEqual(compiled['return_rule'], 'source_lost')

    def test_deploy_with_target_removes_enemy_and_returns_on_source_loss(self):
        from damage import destroy_unit
        gs, actions = self.state()
        card = gs.players['self'].hand[0]
        victim = next(u for u in gs.players['opp'].units_on_board()
                      if u.card_id == '102_grenadier')
        result = actions.deploy('self', card, target=victim)
        self.assertTrue(result['ok'], result)
        actions.drain_events(result['event'])
        record = next(r for r in gs.deploy_triggers
                      if r['card_id'] == 'sendai_regiment')
        self.assertTrue(record['result']['ok'], record['result'])
        self.assertNotIn(victim, gs.players['opp'].units_on_board())
        self.assertTrue(RR.is_removed(victim))
        # 来源离开战场 ⇒ 立即返回**其所有者**的支援阵线最右侧
        deployed = next(u for u in gs.players['self'].units_on_board()
                        if u.card_id == 'sendai_regiment')
        destroy_unit(actions, deployed, reason='test')
        lane = gs.players['opp'].lane(SUPPORT)
        self.assertIsNotNone(lane[-1], 'R27：回支援阵线最右侧')
        self.assertEqual(lane[-1].card_id, victim.card_id)
        self.assertEqual(lane[-1].deployed_turn, gs.turn, 'R28：未行动')

    def test_deploy_without_target_changes_nothing(self):
        gs, actions = self.state()
        card = gs.players['self'].hand[0]
        result = actions.deploy('self', card)
        self.assertTrue(result['ok'], '部署本身成功，但效果必须如实拒绝')
        actions.drain_events(result['event'])
        record = next(r for r in gs.deploy_triggers
                      if r['card_id'] == 'sendai_regiment')
        self.assertFalse(record['result']['ok'], record['result'])
        self.assertIn('目标', record['result']['reason'])
        self.assertEqual(RR.removals(gs), [], '缺目标不得产生移除记录')
        self.assertEqual(len(gs.players['opp'].units_on_board()), 2, '零状态改动')

    def test_session_exposes_deploy_with_target(self):
        from match_session import SimulationSession
        session = SimulationSession({'self': {'cp': 30, 'hand': ['sendai_regiment']},
                                     'opp': {'cp': 30, 'support': ['102_grenadier',
                                                                   'kv2']}},
                                    facts=self.facts, seed=1, shuffle_deck=True)
        requests = session.legal_actions('self')
        with_target = [r for r in requests if r['kind'] == 'deploy' and 'target' in r]
        self.assertTrue(with_target, '会话必须暴露"带目标部署"（否则 AI 打不出这张卡）')
        outcome = session.execute('self', with_target[0])
        self.assertTrue(outcome.get('ok'), outcome)
        self.assertEqual(len(RR.removals(session.gs)), 1)

    def test_session_rejects_unknown_target(self):
        from match_session import SimulationSession
        session = SimulationSession({'self': {'cp': 30, 'hand': ['sendai_regiment']},
                                     'opp': {'cp': 30, 'support': ['102_grenadier']}},
                                    facts=self.facts, seed=1, shuffle_deck=True)
        hand = session.gs.players['self'].hand[0]
        outcome = session.execute('self', {'kind': 'deploy', 'inst': hand.inst,
                                           'zone': 'support',
                                           'target': '不存在#99'})
        self.assertFalse(outcome.get('ok'), outcome)

if __name__ == '__main__':
    unittest.main(verbosity=2)
