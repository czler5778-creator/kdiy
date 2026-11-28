# -*- coding: utf-8 -*-
"""task-5：把「使用**时**」与「结算**后**」的口径差异钉成测试。

必跑：`python -X utf8 tools/sim/test_sim_played_card_timing.py`  → exit=0

被测结论（全部有实测读数支撑，读数由 `played_card_timing_probe.build_report()` 现跑产生）：
  1. `Actions.play_order` 的 `order_played` 广播点在**结算之后**
     （`actions.py` 源码行号由探针现场读出并断言）；
  2. 差异场景：广播点读到的 `inst.zone` 是 discard（打出前是 hand），
     有花费的指令在广播点读到的是**已扣费**后的 CP；
  3. 无差异场景：花费 0 且结算零持久效果时，"打出这张牌之前"与"广播点"在
     `command_points/slots/hq/hand_count/discard_count` 上一致——此时口径差异不产生可观测差异；
  4. 真实已接线观察者（`1st_gurkha_rifles`）确实在广播里执行其模板；
  5. 4 张可服务卡（crusader_mk_ii／london_irish_rifles／the_bleeders／the_biscuit_boys）
     的头部**都不被**现有 `event_hooks.FRIENDLY_ORDER_RE` 匹配（它们带筛选词），
     所以接线必须自带筛选词守卫；筛选词守卫的正/反例本文件逐一断言。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts                                          # noqa: E402
from played_card_program import plan_played_card                     # noqa: E402
from played_card_timing_probe import (DIFFERENCE_ASSERTIONS,         # noqa: E402
                                      PROBE_CARD,
                                      build_report,
                                      filter_guard_matrix,
                                      played_instance_satisfies_filter,
                                      scenario_by_id,
                                      wiring_checklist)
from scenario import build_state                                     # noqa: E402

# 4 张可服务卡（task-2 规划器结论）
SERVICEABLE = ('crusader_mk_ii', 'london_irish_rifles',
               'the_bleeders', 'the_biscuit_boys')


class _ReportMixin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = build_report()
        cls.facts = CardFacts()


class BroadcastSiteTests(_ReportMixin):
    """广播点位置：读源码行号，断言它排在扣费/弃牌/记账之后。"""

    def test_broadcast_line_is_after_cost_discard_and_bookkeeping(self):
        source = {row['line']: row['text'] for row in self.report['play_order_source']}
        broadcast = self.report['broadcast_line']
        self.assertIsNotNone(broadcast, '必须能定位 order_played 广播行')
        joined = '\n'.join('%d:%s' % (ln, source[ln]) for ln in sorted(source))
        # 广播之前必须已经出现：扣费、remove、move_to(DISCARD)、append、Mutation、log
        before = '\n'.join(source[ln] for ln in sorted(source) if ln < broadcast)
        for needle in ('player.command_points -= cost',
                       'player.hand.remove(inst)',
                       'inst.move_to(DISCARD)',
                       'player.discard.append(inst)',
                       "Mutation('play_order'",
                       "gs.log.append(('play_order'"):
            self.assertIn(needle, before,
                          '广播（第 %d 行）之前必须已发生：%s\n源码：\n%s'
                          % (broadcast, needle, joined))

    def test_hook_head_regex_is_the_current_matcher(self):
        hook = self.report['observer_hook_source']
        self.assertIn('使用', hook['FRIENDLY_ORDER_RE'])
        self.assertIn('指令', hook['FRIENDLY_ORDER_RE'])
        self.assertTrue(hook['reads_effective_text_lines'],
                        '钩子必须读观察者牌文（否则无法确认它认哪些头）')


class TimingDifferenceTests(_ReportMixin):
    """差异场景：广播点读数与"这张牌还没被使用"的读数必须**不同**。"""

    def _check_scenario(self, sid):
        row = scenario_by_id(self.report, sid)
        expected = DIFFERENCE_ASSERTIONS[sid]
        self.assertEqual(row['played_card_id'], expected['played_card_id'])
        self.assertTrue(row['play_result']['ok'],
                        '%s 打出指令必须成功：%s' % (sid, row['play_result'].get('reason')))
        self.assertTrue(row['observed_at_broadcast'],
                        '%s 必须有合成探针在广播里录到读数' % sid)
        self.assertEqual(sorted(row['timing_difference_fields']),
                         sorted(expected['expected_timing_difference']),
                         '%s 落点差异字段与声明不一致' % sid)
        self.assertEqual(sorted(row['timing_same_fields']),
                         sorted(expected['expected_same']),
                         '%s 未变化字段与声明不一致' % sid)
        return row

    def test_a1_zone_flips_hand_to_discard(self):
        row = self._check_scenario('A1')
        observed = row['observed_at_broadcast'][0]
        self.assertEqual(row['before_play']['played_zone'], 'hand')
        self.assertEqual(observed['played_zone'], 'discard',
                         '广播点必须已经看到牌离开手牌进弃牌堆')
        self.assertTrue(observed['played_in_discard'])
        self.assertFalse(observed['played_in_hand'])
        # 广播之前 play_order 记账已落账（`inst.inst` 由运行时计数器生成，不写死编号）
        self.assertIn('play_order', observed['mutation_kinds'])
        self.assertIn(['play_order', 'self', row['played_card_id'] + '#1',
                       row['played_card_id'], 0], observed['log_tail'])
        # 差异必须真实存在（否则本场景证明不了任何东西）
        self.assertIn('played_zone', row['timing_difference_fields'])
        self.assertNotIn('played_zone', row['timing_same_fields'])

    def test_a2_command_points_already_deducted_at_broadcast(self):
        row = self._check_scenario('A2')
        observed = row['observed_at_broadcast'][0]
        self.assertEqual(row['played_cost'], 2)
        self.assertEqual(row['before_play']['command_points'], 6)
        self.assertEqual(observed['command_points'], 4,
                         '广播点读到的是**已扣费**后的 CP（6 - 2）')
        # 结算内容本身（抽 2 张）也在广播点之前完成
        self.assertEqual(observed['hand_count'], 2,
                         '抽 2 张牌已在广播前完成（手牌 1 → 2）')
        self.assertIn('draw', [entry[0] for entry in row['log_from_play']])
        play_order_index = [i for i, e in enumerate(row['log_from_play'])
                            if e[0] == 'play_order'][0]
        event_index = [i for i, e in enumerate(row['log_from_play'])
                       if e[0] == 'event' and e[1] == 'order_played'][0]
        self.assertLess(play_order_index, event_index,
                        '同一日志里 play_order 必须早于 order_played 广播')

    def test_a2_resolution_effect_is_visible_in_log(self):
        row = scenario_by_id(self.report, 'A2')
        self.assertIn('log_length', row['resolution_effect_fields'],
                      '抽牌在广播前完成 → 比"必经动作"预期多出日志条目')

    def test_d1_real_wired_observer_executes_inside_broadcast(self):
        row = scenario_by_id(self.report, 'D1')
        self.assertEqual(row['observer_card_id'], '1st_gurkha_rifles')
        self.assertFalse(row['observer_is_probe'])
        self.assertEqual([t['template'] for t in row['trigger_result']],
                         [DIFFERENCE_ASSERTIONS['D1']['expect_trigger_template']])
        self.assertTrue(row['trigger_result'][0]['result']['ok'])
        self.assertEqual(row['trigger_result'][0]['result']['attack'], 1)
        # 观察者确实改了状态（不是空触发）
        self.assertEqual(row['after_play']['mutation_kinds'], ['play_order'])


class NoDifferenceTests(_ReportMixin):
    """无差异场景：花费 0 且结算零持久效果时，口径差异不产生可观测差异。"""

    def test_c1_no_resolution_effect(self):
        row = scenario_by_id(self.report, 'C1')
        cfg = DIFFERENCE_ASSERTIONS['C1']
        self.assertTrue(cfg['expect_no_resolution_effect'])
        self.assertEqual(row['played_cost'], 0, '无差异场景必须是花费 0')
        self.assertEqual(row['resolution_effect_fields'], [],
                         '结算内容不得改变任何持久字段：%s' % row['resolution_effect_detail'])
        # 持久状态在"打出前"与"广播点"一致（只有牌自身离开手牌）：
        observed = row['observed_at_broadcast'][0]
        for key in ('command_points', 'slots', 'hq'):
            self.assertEqual(row['before_play'][key], observed[key],
                             '花费 0 且无结算效果时 %s 不得变化' % key)
        self.assertEqual(row['before_play']['command_points'], 4)
        self.assertEqual(observed['command_points'], 4)
        # 差异只剩"牌离手进弃牌"这一必经动作
        self.assertEqual(sorted(row['timing_difference_fields']),
                         sorted(DIFFERENCE_ASSERTIONS['C1']['expected_timing_difference']))

    def test_c1_only_expected_fields_differ_and_it_is_the_same_as_a1_shape(self):
        c1 = scenario_by_id(self.report, 'C1')
        a1 = scenario_by_id(self.report, 'A1')
        self.assertEqual(c1['timing_difference_fields'], a1['timing_difference_fields'],
                         'C1 与 A1 是同形（差异只在落点，不在结算）')
        self.assertEqual(c1['resolution_effect_fields'], [])
        # "无差异"必须被显式记录理由，不能只是一个空断言
        self.assertIn('no_difference_reason', DIFFERENCE_ASSERTIONS['C1'])


class GuardTests(_ReportMixin):
    """4 张可服务卡的接线前置条件：筛选词守卫 + 当前头部不匹配。"""

    def test_serviceable_cards_have_filters_and_are_not_matched_by_current_hook(self):
        checklist = {row['card_id']: row for row in wiring_checklist()}
        self.assertEqual(set(checklist), set(SERVICEABLE))
        for card_id in SERVICEABLE:
            row = checklist[card_id]
            self.assertTrue(row['filter'], '%s 必须有筛选词' % card_id)
            self.assertTrue(row['needs_filter_guard'], card_id)
            self.assertTrue(row['needs_played_inst_payload'],
                            '%s 需要"被使用牌实例"载荷才能判筛选词' % card_id)
            self.assertFalse(row['current_hook_match'],
                             '%s 的头部带筛选词，现有 FRIENDLY_ORDER_RE 匹配不到 '
                             '→ 不接线就不会触发' % card_id)

    def test_planner_conditions_and_steps_are_pinned(self):
        expected = {
            'crusader_mk_ii': ('英国', ['draw']),
            'london_irish_rifles': ('协力', ['damage_hq']),
            'the_bleeders': ('协力', ['self_buff']),
            'the_biscuit_boys': ('中立', ['hq_defense']),
        }
        for card_id, (word, steps) in expected.items():
            program = plan_played_card(self.facts.get(card_id).get('effect'))
            self.assertIsNotNone(program, card_id)
            self.assertEqual(program.filter, word, card_id)
            self.assertEqual([s.template for s in program.steps], steps, card_id)
            self.assertEqual(program.timing, '时', card_id)
            for name in ('source_on_board', 'actor_owner_is_played_side',
                         'timing_on_play', 'actor_matches_played_filter'):
                self.assertIn(name, program.conditions, (card_id, name))

    def test_filter_guard_positive_and_negative(self):
        facts = CardFacts()
        gs = build_state(facts, {'self': {'cp': 4,
                                          'hand': ['the_land_girls',       # Britain、指令
                                                   'production',           # Neutral、指令
                                                   '18_infantry_regiment'],  # Germany、bond
                                          'deck': ['radar'] * 2},
                                 'opp': {'cp': 0}})
        played = {inst.card_id: inst for inst in gs.players['self'].hand}
        cases = (('英国', 'the_land_girls', True),
                 ('英国', 'production', False),
                 ('中立', 'production', True),
                 ('中立', 'the_land_girls', False),
                 ('协力', '18_infantry_regiment', True),
                 ('协力', 'the_land_girls', False))
        for word, card_id, expected in cases:
            with self.subTest(filter=word, played=card_id):
                ok, basis = played_instance_satisfies_filter(gs, played[card_id], word)
                self.assertEqual(ok, expected, '%s / %s：%s' % (word, card_id, basis))

    def test_guard_failures_are_explicit_not_silent(self):
        """筛选词判不出来时必须返回 False 并给出依据（不得静默当成"满足"）。"""
        facts = CardFacts()
        gs = build_state(facts, {'self': {'cp': 4, 'hand': ['the_land_girls']},
                                 'opp': {'cp': 0}})
        inst = gs.players['self'].hand[0]
        # 第 25 轮：裁定 R22 后「海军」已可判定 —— 读数从"判不出来"变为**按卡名求值**
        ok, basis = played_instance_satisfies_filter(gs, inst, '海军')
        self.assertFalse(ok, '英国指令不是海军名卡')
        # 第 25 轮：读数改为**按卡名求值**（含 spec=…），不再出现"判不出来"
        self.assertIn('spec=', basis)

    def test_wiring_checklist_has_expected_change_and_counterexample(self):
        for row in wiring_checklist():
            self.assertTrue(row['expected_state_change'], row['card_id'])
            self.assertTrue(row['counterexample'], row['card_id'])


class ProbeDisciplineTests(_ReportMixin):
    """探针自身的纪律：合成观察者零状态改动、不污染卡池、不写既有文件。"""

    def test_probe_observer_changes_nothing(self):
        for sid in ('A1', 'A2', 'C1'):
            row = scenario_by_id(self.report, sid)
            self.assertTrue(row['observer_is_probe'], sid)
            # 探针模板不得产生 mutation（mutation 只来自 play_order 记账）
            self.assertEqual(row['mutations_all'], ['play_order'],
                             '%s 探针必须零状态改动' % sid)
            self.assertEqual([t['template'] for t in row['trigger_result']],
                             ['played_timing_probe'], sid)
            self.assertEqual(row['trigger_result'][0]['result']['ok'], True)

    def test_probe_card_is_synthetic_and_not_in_pool(self):
        self.assertTrue(PROBE_CARD.startswith('__'))
        self.assertNotIn(PROBE_CARD, CardFacts().catalog.cards,
                         '合成观察者不得出现在卡池里（不写盘、不改卡池文件）')

    def test_filter_guard_matrix_matches_planner(self):
        matrix = {row['card_id']: row for row in filter_guard_matrix(CardFacts())}
        for card_id in SERVICEABLE:
            program = plan_played_card(CardFacts().get(card_id).get('effect'))
            self.assertEqual(matrix[card_id]['filter'], program.filter, card_id)
            self.assertEqual(matrix[card_id]['conditions'], list(program.conditions), card_id)


if __name__ == '__main__':
    unittest.main(verbosity=2)
