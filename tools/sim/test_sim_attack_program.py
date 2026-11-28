# -*- coding: utf-8 -*-
"""`attack_program` 的回归测试：形状正例／拒绝反例／"任一句不可映射则整条 None"。

本文件**不接线**、不改任何共享文件；它只钉住规划器的判定，并把逐卡读数落到
`artifacts/sim/attack-heads-20261008/`（可用 KARDS_SIM_EVIDENCE_DIR 覆盖）。

要点：
  1. 10 个头形状各有正例（每种头 2~3 例；`self_attack_hq_on` 卡池无非真实牌，用合成句）。
  2. 每个正例的 `steps` 必须与直接调用 `event_program.plan_body(program.body)` **逐字一致**
     ——规划器不许自己对正文做近似。
  3. 拒绝反例：引号具名／条件句／随机目标／复合结果头／带前缀的头／只有头没正文／非本族。
  4. "任一句不可映射则整条 None"：首句可映射、次句不可映射 → 整条 None（**不得返回前缀**）。
  5. 守卫契约：`conditions` 每个名字要么是 event_program 既有守卫（用源码断言防漂移），
     要么在 `NEW_GUARD_DETAIL` 里说明语义。
  6. 真实卡读数：16 张"攻击头"缺模板卡的结构性读数（头认得／不产生半截计划），并在
     BODY_SHAPES 后续扩宽后仍然成立（不断言"永远拒绝"）。
"""
import json
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import event_program                                                   # noqa: E402
from attack_program import (AttackProgram, EXISTING_GUARDS, HEAD_IDS,   # noqa: E402
                            NEW_GUARD_DETAIL, SCOPE_HQ, TIMING_AFTER, TIMING_ON,
                            describe, match_head, plan_attack_event,
                            plan_attack_event_detailed)
from facts import CardFacts                                            # noqa: E402

EVIDENCE_DIR = pathlib.Path(
    os.environ.get('KARDS_SIM_EVIDENCE_DIR', 'artifacts/sim/attack-heads-20261008'))

# ── 正例：每个头 2~3 例（正文全部落在 plan_body 现有形状表内）────────
POSITIVES = (
    # (head_id, 牌文, event, who, timing, scope, also_events)
    ('self_attack_on', '本单位攻击时，抽 1 张牌。',
     'attacked_by_self', 'self_attacker', TIMING_ON, 'any', ()),
    ('self_attack_on', '本单位攻击时，对敌方总部造成 2 点伤害。',
     'attacked_by_self', 'self_attacker', TIMING_ON, 'any', ()),
    ('self_attack_after', '本单位攻击后，抽 1 张牌。',
     'attacked_by_self', 'self_attacker', TIMING_AFTER, 'any', ()),
    ('self_attack_after', '本单位攻击后，对敌方总部造成 1 点伤害。',
     'attacked_by_self', 'self_attacker', TIMING_AFTER, 'any', ()),
    ('self_attack_hq_on', '本单位攻击敌方总部时，抽 1 张牌。',
     'attacked_by_self', 'self_attacker', TIMING_ON, SCOPE_HQ, ()),
    ('self_attack_hq_on', '本单位攻击敌方总部时，对敌方总部造成 1 点伤害。',
     'attacked_by_self', 'self_attacker', TIMING_ON, SCOPE_HQ, ()),
    ('self_attack_hq_after', '本单位攻击敌方总部后，抽 1 张牌。',
     'attacked_by_self', 'self_attacker', TIMING_AFTER, SCOPE_HQ, ()),
    ('self_attack_hq_after', '本单位攻击敌方总部后，对敌方总部造成 1 点伤害。',
     'attacked_by_self', 'self_attacker', TIMING_AFTER, SCOPE_HQ, ()),
    ('self_attacked', '本单位被攻击时，抽 1 张牌。',
     'attacked', 'self_defender', TIMING_ON, 'any', ()),
    ('self_attacked', '本单位被攻击时，将其压制。',
     'attacked', 'self_defender', TIMING_ON, 'any', ()),
    ('self_targeted', '本单位被指向时，抽 1 张牌。',
     'attacked', 'self_defender', TIMING_ON, 'any', ()),
    ('self_targeted', '本单位被指向时，使友方总部获得 +2 防御力。',
     'attacked', 'self_defender', TIMING_ON, 'any', ()),
    ('self_targeted_or_attacked', '敌方指向或攻击本单位时，抽 1 张牌。',
     'attacked', 'self_defender', TIMING_ON, 'any', ('targeted',)),
    ('self_targeted_or_attacked', '敌方攻击或指向本单位时，消灭本单位。',
     'attacked', 'self_defender', TIMING_ON, 'any', ('targeted',)),
    ('self_attacked_by_other', '其他单位攻击本单位时，抽 1 张牌。',
     'attacked', 'self_defender', TIMING_ON, 'any', ()),
    ('self_attacked_by_other', '其他单位攻击本单位时，对敌方总部造成 1 点伤害。',
     'attacked', 'self_defender', TIMING_ON, 'any', ()),
    ('friendly_unit_attacked', '友方单位被攻击时，将其压制。',
     'attacked', 'observer_friendly_defender', TIMING_ON, 'any', ()),
    ('friendly_unit_attacked', '友方单位被攻击时，抽 1 张牌。',
     'attacked', 'observer_friendly_defender', TIMING_ON, 'any', ()),
    ('friendly_unit_attacks', '友方单位攻击时，抽 1 张牌。',
     'attacked_by_self', 'observer_friendly_attacker', TIMING_ON, 'any', ()),
    ('friendly_unit_attacks', '友方单位攻击时，对敌方总部造成 1 点伤害。',
     'attacked_by_self', 'observer_friendly_attacker', TIMING_ON, 'any', ()),
    ('enemy_unit_attacks', '敌方单位攻击时，抽 1 张牌。',
     'attacked_by_self', 'observer_enemy_attacker', TIMING_ON, 'any', ()),
    ('enemy_unit_attacks', '敌方单位攻击时，将其消灭。',
     'attacked_by_self', 'observer_enemy_attacker', TIMING_ON, 'any', ()),
)

# ── 拒绝反例：(牌文, 期望原因) ─────────────────────────────────
NEGATIVES = (
    ('', 'empty_text'),
    ('本单位攻击时，', 'empty_body'),
    # 引号具名／引号授予条款：先于头匹配拒绝（注意本句引号在头之前）
    ('使所有友方单位获得：“本单位攻击敌方总部后，抽 1 张牌。”', 'quoted_named'),
    ('本单位攻击时，将 1 张“攻击”加入手牌。', 'quoted_named'),
    # 条件句：正文子句条件 / 全句条件
    ('本单位攻击时，若有友方坦克，抽 1 张牌。', 'condition_clause'),
    ('本单位被攻击时，如果目标不在前线，消灭本单位。', 'condition_clause'),
    ('本单位攻击时，消灭本单位。否则抽 1 张牌。', 'condition_clause'),
    ('本单位攻击时，若友方单位攻击力不小于 4，抽 1 张牌。', 'condition_clause'),
    # 随机目标
    ('本单位攻击时，随机消灭 1 个敌方单位。', 'random_target'),
    ('本单位攻击后，敌方随机弃 1 张牌。', 'random_target'),
    # 复合结果头（需要"本次是否消灭"判定）
    ('本单位攻击并消灭 1 个单位后，溢出的伤害会转移到敌方总部。', 'kill_result_required'),
    ('本单位对战并消灭 1 个单位后，获得冲击。', 'kill_result_required'),
    # 带前缀的头（钳击：）
    ('钳击：敌方指向或攻击本单位时，+2 花费。', 'head_prefix_unmodeled'),
    # 只有头没正文之外的不可映射正文（形状表外）
    ('本单位攻击时，额外造成 0-1 点伤害。', 'unmapped_clause'),
    ('本单位攻击时，造成的伤害也会施加到敌方总部。', 'unmapped_clause'),
    # goal 第 12 批：该形状（攻击后获得 ±N 行动花费）由 `event_hooks.on_unit_attacked` 执行，
    # 本 IR 显式排除以免同一效果执行两次 ⇒ 拒绝原因改为 `handled_by_event_hook`。
    ('本单位攻击后，获得 +1 行动花费。', 'handled_by_event_hook'),
    ('我方部队攻击时，抽 1 张牌。', 'not_this_family'),
    ('本单位受到伤害时，抽 1 张牌。', 'not_this_family'),
    ('抑制被本单位攻击的单位。', 'not_this_family'),
)

# ── 真实卡读数：头-bearing 的 14 张（另 2 张是带前缀/复合结果头，见 NEGATIVES）──
# card_id -> 期望 head_id（结构性读数，不随 BODY_SHAPES 扩宽而失效）
REAL_HEAD_CARDS = {
    'pb4y2_privateer': 'self_targeted_or_attacked',
    'red_devils': 'self_targeted_or_attacked',
    'sturmi': 'self_targeted_or_attacked',
    'bf_110_c_zerstrer': 'self_attack_after',
    'panzer_ivj': 'self_attack_after',
    'katyusha': 'self_attack_on',
    'panther_d': 'self_attack_on',
    'kingfisher': 'self_attack_hq_after',
    'sniped': 'enemy_unit_attacks',
    'bm13n_us6': 'self_attacked',
    'beaufighter_tf_mk_x': 'self_attacked_by_other',
}
# card_id -> 期望先决拒绝原因（在头匹配之前就拒绝，稳定）
REAL_GATE_CARDS = {
    'tupolev_sb2': 'head_prefix_unmodeled',
    '756th_regiment': 'kill_result_required',
    'shturmovik_il2m': 'kill_result_required',
    'windhund_division': 'kill_result_required',
    '204th_guards': 'kill_result_required',
    'seek_and_destroy': 'quoted_named',
    'hudson_mk_iii': 'not_this_family',
    'h39_swg': 'not_this_family',
    't19_howitzer': 'not_this_family',
    'grim_day': 'not_this_family',
}
ALL_REAL_CANDIDATES = dict(REAL_HEAD_CARDS)
ALL_REAL_CANDIDATES.update(REAL_GATE_CARDS)


class AttackProgramShapeTests(unittest.TestCase):
    """头形状正例：字段、正文复用、守卫契约。"""

    def test_every_head_has_positives(self):
        covered = {head for head, *_ in POSITIVES}
        self.assertEqual(covered, set(HEAD_IDS), '每个头都必须有正例')

    def test_positives_fields_and_body_reuse(self):
        for head_id, text, event, who, timing, scope, also_events in POSITIVES:
            with self.subTest(text=text):
                program = plan_attack_event(text)
                self.assertIsInstance(program, AttackProgram)
                self.assertEqual(program.head, head_id)
                self.assertEqual(program.event, event)
                self.assertEqual(program.who, who)
                self.assertEqual(program.timing, timing)
                self.assertEqual(program.scope, scope)
                self.assertEqual(program.also_events, also_events)
                self.assertEqual(program.events, (event,) + also_events)
                self.assertEqual(program.head_text, text.split('，')[0].strip(),
                                 'head_text 必须是头原文（不含正文）')
                self.assertTrue(program.steps, 'steps 不得为空')
                # 正文必须**逐字复用** plan_body：规划器不许自己做近似
                expected = event_program.plan_body(program.body)
                self.assertIsNotNone(expected)
                self.assertEqual([(s.template, s.body, s.target) for s in program.steps],
                                 list(expected))
                for step in program.steps:
                    self.assertEqual(step.body, step.body.strip())

    def test_steps_are_event_program_step_instances(self):
        program = plan_attack_event('本单位攻击时，抽 1 张牌。')
        for step in program.steps:
            self.assertIsInstance(step, event_program.Step)

    def test_timing_distinguishes_on_and_after(self):
        on = plan_attack_event('本单位攻击时，抽 1 张牌。')
        after = plan_attack_event('本单位攻击后，抽 1 张牌。')
        self.assertEqual((on.timing, after.timing), (TIMING_ON, TIMING_AFTER))
        self.assertIn('timing_on_self_attack', on.conditions)
        self.assertIn('timing_after_self_attack', after.conditions)
        self.assertNotIn('timing_after_self_attack', on.conditions)

    def test_scope_hq_only_for_hq_heads(self):
        hq = plan_attack_event('本单位攻击敌方总部后，抽 1 张牌。')
        any_scope = plan_attack_event('本单位攻击后，抽 1 张牌。')
        self.assertEqual(hq.scope, SCOPE_HQ)
        self.assertIn('attack_scope_hq', hq.conditions)
        self.assertEqual(any_scope.scope, 'any')
        self.assertNotIn('attack_scope_hq', any_scope.conditions)

    def test_or_head_accepts_both_broadcast_kinds(self):
        program = plan_attack_event('敌方指向或攻击本单位时，抽 1 张牌。')
        self.assertEqual(program.event, 'attacked')
        self.assertEqual(program.also_events, ('targeted',))
        self.assertIn('attacked', program.events)
        self.assertIn('targeted', program.events)

    def test_targeted_only_head_requires_order_or_ability_via(self):
        targeted = plan_attack_event('本单位被指向时，抽 1 张牌。')
        attacked = plan_attack_event('本单位被攻击时，抽 1 张牌。')
        self.assertIn('targeting_via_order_or_ability', targeted.conditions)
        self.assertIn('attack_via_combat', attacked.conditions)
        self.assertNotIn('attack_via_combat', targeted.conditions)

    def test_other_unit_head_keeps_attacker_identity_guard(self):
        program = plan_attack_event('其他单位攻击本单位时，抽 1 张牌。')
        self.assertIn('source_actor', program.conditions)
        self.assertIn('attacker_is_other_than_source', program.conditions)

    def test_enemy_observer_must_not_claim_own_side(self):
        """敌方攻击者观察者：event.side 是敌方，**不能**带 source_owner（会把守卫判错）。"""
        program = plan_attack_event('敌方单位攻击时，抽 1 张牌。')
        self.assertNotIn('source_owner', program.conditions)
        self.assertIn('actor_enemy', program.conditions)
        friendly = plan_attack_event('友方单位攻击时，抽 1 张牌。')
        self.assertIn('source_owner', friendly.conditions)
        self.assertIn('actor_friendly', friendly.conditions)

    def test_friendly_defender_observer_allows_other_unit(self):
        program = plan_attack_event('友方单位被攻击时，抽 1 张牌。')
        self.assertIn('actor_friendly', program.conditions)
        self.assertIn('actor_on_board', program.conditions)
        # 观察者的受击单位**未必是自己** → 不能要求 source_actor（"target is source"）
        self.assertNotIn('source_actor', program.conditions)


class AttackProgramRefusalTests(unittest.TestCase):
    """拒绝反例：先决闸门与正文映射。"""

    def test_negatives_refused_with_expected_reason(self):
        for text, reason in NEGATIVES:
            with self.subTest(text=text):
                program, got = plan_attack_event_detailed(text)
                self.assertIsNone(program, '必须拒绝：%r' % (text,))
                self.assertEqual(got, reason)

    def test_any_unmapped_clause_rejects_whole_text_no_prefix(self):
        """首句可映射、次句不可映射 → 整条 None；不得返回只含首句的前缀计划。"""
        text = '本单位攻击时，抽 1 张牌，然后额外造成 0-1 点伤害。'
        self.assertIsNotNone(event_program.plan_body('抽 1 张牌'))
        self.assertIsNone(event_program.plan_body('抽 1 张牌，然后额外造成 0-1 点伤害'))
        self.assertIsNone(plan_attack_event(text))
        self.assertEqual(plan_attack_event_detailed(text)[1], 'unmapped_clause')

    def test_multi_clause_all_mapped_is_accepted(self):
        text = '本单位攻击时，抽 1 张牌，然后对敌方总部造成 1 点伤害。'
        program = plan_attack_event(text)
        self.assertIsNotNone(program)
        self.assertEqual([s.template for s in program.steps], ['draw', 'damage_hq'])

    def test_condition_gate_beats_head_matching(self):
        """条件句在**头匹配之前**拒绝：即使头完全成立也不得返回计划。"""
        text = '本单位攻击时，若友方单位攻击力不小于 4，抽 1 张牌。'
        self.assertIsNotNone(match_head(text), '头本身是成立的')
        self.assertIsNone(plan_attack_event(text))
        self.assertEqual(plan_attack_event_detailed(text)[1], 'condition_clause')

    def test_random_gate_beats_body_mapping(self):
        text = '本单位攻击后，敌方随机弃 1 张牌。'
        self.assertIsNotNone(match_head(text))
        self.assertIsNone(plan_attack_event(text))
        self.assertEqual(plan_attack_event_detailed(text)[1], 'random_target')

    def test_quoted_gate_beats_head_matching(self):
        text = '本单位攻击时，将 1 张“攻击”加入手牌。'
        self.assertIsNone(plan_attack_event(text))
        self.assertEqual(plan_attack_event_detailed(text)[1], 'quoted_named')

    def test_kill_head_names_the_real_blocker(self):
        text = '本单位攻击并消灭 1 个单位后，溢出的伤害会转移到敌方总部。'
        self.assertIsNone(plan_attack_event(text))
        self.assertEqual(plan_attack_event_detailed(text)[1], 'kill_result_required')

    def test_plan_attack_event_returns_program_or_none(self):
        for text, _ in NEGATIVES:
            self.assertIsNone(plan_attack_event(text))
        for _head, text, *_ in POSITIVES:
            self.assertIsNotNone(plan_attack_event(text))


class AttackProgramContractTests(unittest.TestCase):
    """守卫名契约与模块自述。"""

    def test_condition_names_are_existing_or_documented_new(self):
        for _head, text, *_ in POSITIVES:
            program = plan_attack_event(text)
            for name in program.conditions:
                with self.subTest(text=text, guard=name):
                    self.assertTrue(name in EXISTING_GUARDS or name in NEW_GUARD_DETAIL,
                                    '未登记的条件名：%s' % name)

    def test_new_guards_property_lists_only_unimplemented(self):
        program = plan_attack_event('本单位攻击时，抽 1 张牌。')
        for name in program.new_guards:
            self.assertNotIn(name, EXISTING_GUARDS)
            self.assertIn(name, NEW_GUARD_DETAIL)
        self.assertIn('timing_on_self_attack', program.new_guards)

    def test_existing_guards_match_event_program_source(self):
        """防漂移：EXISTING_GUARDS 的每个名字都必须在 execute_program 源码里真的被分支处理。"""
        import inspect
        source = inspect.getsource(event_program.execute_program)
        for guard in sorted(EXISTING_GUARDS):
            with self.subTest(guard=guard):
                self.assertTrue(("'%s'" % guard) in source or ('"%s"' % guard) in source,
                                'EXISTING_GUARDS 声明了 event_program 未处理的守卫：%s' % guard)

    def test_unimplemented_guard_is_refused_by_current_execute_program(self):
        """如实读数：本层新守卫今天**还没实现**，execute_program 会按"未支持"拒绝。

        这是接线前的预期状态——接线方加守卫前不得声称可执行。
        """
        from actions import Actions, Event
        from scenario import build_state
        facts = CardFacts()
        spec = {'self': {'support': ['33rd_recon'], 'deck': ['production_order'] * 2, 'hq': 20},
                'opp': {'support': [], 'deck': ['production_order'] * 2, 'hq': 20}}
        gs = build_state(facts, spec)
        actions = Actions(gs)
        unit = gs.players['self'].support[0]
        program = plan_attack_event('本单位攻击时，抽 1 张牌。')
        event = Event('attacked_by_self', side='self', inst=unit)
        result = event_program.execute_program(actions, event, program, source=unit)
        self.assertFalse(result['ok'])
        self.assertEqual(result['condition'], 'timing_on_self_attack')

    def test_existing_guards_alone_pass_then_stop_at_new_guard(self):
        """source 侧既有守卫先通过，才轮到新守卫拒绝——证明拒绝来自新守卫而不是身份判错。"""
        from actions import Actions, Event
        from scenario import build_state
        facts = CardFacts()
        spec = {'self': {'support': ['33rd_recon'], 'deck': ['production_order'] * 2, 'hq': 20},
                'opp': {'support': [], 'deck': ['production_order'] * 2, 'hq': 20}}
        gs = build_state(facts, spec)
        actions = Actions(gs)
        unit = gs.players['self'].support[0]
        program = plan_attack_event('本单位攻击时，抽 1 张牌。')
        stripped = event_program.Program(program.event, program.body, program.steps,
                                         ('source_on_board', 'source_owner'))
        result = event_program.execute_program(
            actions, Event('attacked_by_self', side='self', inst=unit), stripped, source=unit)
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(gs.players['self'].hand), 1)

    def test_describe_contract(self):
        info = describe()
        self.assertEqual(info['module'], 'attack_program')
        self.assertEqual(set(info['heads']), set(HEAD_IDS))
        self.assertEqual(set(info['refuses']),
                         {'quoted_named', 'condition_clause', 'random_target',
                          'kill_result_required', 'head_prefix_unmodeled', 'empty_body',
                          'unmapped_clause', 'not_this_family'})
        self.assertEqual(set(info['new_condition_names']), set(NEW_GUARD_DETAIL))
        self.assertEqual(set(info['existing_condition_names']), set(EXISTING_GUARDS))

    def test_deterministic(self):
        runs = []
        for _ in range(2):
            runs.append([(p.head, p.event, p.who, p.timing,
                          [(s.template, s.body, s.target) for s in p.steps], p.conditions)
                         for _h, text, *_ in POSITIVES
                         for p in (plan_attack_event(text),)])
        self.assertEqual(runs[0], runs[1])


class AttackProgramRealCardTests(unittest.TestCase):
    """真实卡读数（结构性，不随 BODY_SHAPES 扩宽失效），并把读数落盘为证据。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_head_bearing_real_cards_recognise_head_no_partial_plan(self):
        for card_id, head_id in REAL_HEAD_CARDS.items():
            with self.subTest(card_id=card_id):
                text = self.facts.get(card_id)['effect']
                matched = match_head(text)
                self.assertIsNotNone(matched, '头必须认得：%s' % card_id)
                self.assertEqual(matched[0], head_id)
                program, reason = plan_attack_event_detailed(text)
                if program is None:
                    # 头认得但正文不在形状表 → 只能是 unmapped_clause，不得是头/条件误判。
                    # goal 第 12 批：`action_cost_delta`（「获得 ±N 行动花费」）由 `event_hooks.on_unit_attacked`
                    # 执行、本 IR 显式排除 ⇒ 对这两张允许 `handled_by_event_hook`（语义更准，不是头误判）。
                    self.assertIn(reason, ('unmapped_clause', 'handled_by_event_hook'), card_id)
                else:
                    # 若将来 BODY_SHAPES 扩宽到能映射，计划必须逐字复用 plan_body
                    self.assertEqual([(s.template, s.body, s.target) for s in program.steps],
                                     list(event_program.plan_body(program.body)))

    def test_gate_real_cards_refuse_before_head_matching(self):
        for card_id, reason in REAL_GATE_CARDS.items():
            with self.subTest(card_id=card_id):
                text = self.facts.get(card_id)['effect']
                program, got = plan_attack_event_detailed(text)
                self.assertIsNone(program)
                self.assertEqual(got, reason)

    def test_real_card_reading_written_to_evidence(self):
        rows = []
        for card_id in sorted(ALL_REAL_CANDIDATES):
            text = self.facts.get(card_id)['effect']
            program, reason = plan_attack_event_detailed(text)
            matched = match_head(text)
            rows.append({
                'card_id': card_id,
                'name': self.facts.get(card_id)['name'],
                'type': self.facts.get(card_id)['type'],
                'text': text,
                'head_id': matched[0] if matched else None,
                'body_status': ('mapped' if program else
                                ('unmapped' if matched else 'not_attempted')),
                'verdict': 'servable' if program else 'refused',
                'refusal': reason,
                'plan': None if program is None else {
                    'event': program.event, 'who': program.who, 'timing': program.timing,
                    'scope': program.scope, 'also_events': list(program.also_events),
                    'steps': [{'template': s.template, 'body': s.body, 'target': s.target}
                              for s in program.steps],
                    'conditions': list(program.conditions),
                    'new_guards': list(program.new_guards),
                },
            })
        EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
        (EVIDENCE_DIR / 'test-attack-program-traces.json').write_text(
            json.dumps({'source': 'tools/sim/test_sim_attack_program.py',
                        'real_candidate_count': len(rows), 'rows': rows},
                       ensure_ascii=False, indent=2), encoding='utf-8')
        self.assertEqual(len(rows), len(ALL_REAL_CANDIDATES))
        # 结构性读数：servable 的数量必须与逐卡 verdict 自洽（不是写死的数字）
        servable = [r for r in rows if r['verdict'] == 'servable']
        self.assertEqual(sum(1 for r in rows if r['refusal'] is None), len(servable))
        print('\n[attack-heads] 攻击相关真实卡 %d 张（本族焦点 16 张＝E2 4＋E3 6＋D1 2＋E4 1＋B1 3；'
              '另有 5 张是"攻击措辞/被动/授予"相关卡，一并读数）：可服务 %d 张，拒绝 %d 张'
              % (len(rows), len(servable), len(rows) - len(servable)))


if __name__ == '__main__':
    unittest.main(verbosity=2)
