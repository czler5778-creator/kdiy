"""第十八批：亡计子句分发层与"友方亡计触发两次"的正反用例。

断言口径：每条**真实牌文**要么给出可执行步骤并按步骤改状态，要么**明确拒绝**
且状态一字不改；拒绝原因必须可解释。不接入的牌不得静默当"无效果"。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from actions import Actions
from death_clause import (DEATH_TEMPLATES, compile_death_body, death_fragments,
                          death_plan, self_death_body, summary, support_report)
from deck import game_deck
from effect_lang import compile_effect
from facts import DISCARD, CardFacts, SUPPORT
from randomness import Rng
from scenario import build_state

# 逐牌冻结清单：新增/减少支持都必须改这里（防止悄悄扩面）。
# 第十九批（task-1 亡计族）由 31 → 37：新增 13th_rifle_regiment、ki27_nate、ki49_storm_dragon、
# l640、takasaki_regiment、yak_9。证据＝artifacts/sim/death-family-2026-10-08/{inventory,summary}.json
# ＋ tools/sim/test_sim_death_clause_family.py 的逐张正例（状态真的变了）与反例（零状态变化）。
# goal 第 5 批（2026-10-16）：句首若是**已建模的回合归属条件**（若是敌方/友方回合）不再整条拒绝，
# 因此新增两张自身亡计可执行：442nd_infantry_regiment（复制入手）、aichi_d3a1（具名入场）。
SUPPORTED_DEATH_CARDS = {
    '442nd_infantry_regiment',
    'aichi_d3a1',
    '641st_rifles_vet',
    # goal 第 28 批：区位修饰进白名单后，该卡的亡计正文（手牌/卡组花费修正）可执行
    '175th_motorized',
    # goal 第 38 批：亡计白名单 +1（随机友方增益；自指模板已在死亡路径放行）
    '1st_florida',
    # goal 通道级（2026-10-17）：友方具名消灭进亡计白名单（`wakamatsu_regiment`）
    'wakamatsu_regiment',
    '102nd_rifles', '121st_infantry_regiment', '13th_rifle_regiment', '178th_guard_rifles',
    '1st_rifles', '1st_taipei_regiment', '24th_cavalry_regiment', '272nd_guards',
    '321st_rifle_regiment', '414th_rifles', '56th_recon', '573rd_rifles', '5th_bersaglieri',
    '61st_infantry_regiment', '866th_rifles', '97th_rifles', '9th_bersaglieri',
    '9th_guards_regiment', 'corsair_f4u1d', 'fukuoka_regiment', 'i15_chaika', 'kfu_regiment',
    'ki27_nate', 'ki43_hayabusa', 'ki49_storm_dragon', 'ki61itei', 'kikka', 'l640',
    'mito_regiment', 'p51_b', 'polikarpov_po2ii', 'shoge_detachment', 't60', 't80',
    '388th_independent',
    'takasaki_regiment', 'type_96_aa_gun', 'yak_9',
    # 轮 169：`7th_recon`「亡计：若敌方手中有明牌，抽 1 张牌。」——条件种类
    # `enemy_hand_has_revealed`（R44 明牌账本）已建模并放行 ⇒ 转为可执行
    '7th_recon',
    # 轮 212：`bryansk_irregulars`（伤害来源账本 `gs.damaged_by_turn`）／
    # `ilyushin_il10`（死亡账本 `gs.destroyed_log`）亡计正文模板已进白名单 ⇒ 转为可执行
    'bryansk_irregulars',
    'ilyushin_il10',
    # 轮 217：`kurume_regiment`「亡计：结束回合」→ 可执行
    'kurume_regiment',
    # 轮 221：`tsu_regiment`（目标存储族）⇒ 可执行
    'tsu_regiment',
    # 轮 350（W-01）：14 张逐卡死亡计划接入
    '144th_infantry_regiment', '152mm_howitzer_gun', '164th_infantry_regiment',
    '179th_tomahawks', '289th_gatchina', '55th_rifles', '5th_sasebo_snlf',
    'akita_regiment', 'is_ii_1944_early', 'kokuras_sword', 'p38h_lightning',
    't3476d', 'the_professionals', 'tsuruga_regiment',
}


def find_condition(plan):
    """从死亡计划里取出**已建模条件**（当前只有 `side_is_active`）；没有则 None。"""
    for step in plan.get('steps') or []:
        condition = step.get('condition') if isinstance(step, dict) else None
        if condition is not None:
            return condition
    return None

class DeathClauseReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.rows = {row['card_id']: row for row in support_report(cls.facts)}

    def test_supported_card_set_is_pinned(self):
        got = {cid for cid, row in self.rows.items() if row['supported']}
        self.assertEqual(got, SUPPORTED_DEATH_CARDS)

    def test_every_mentioning_card_has_a_verdict(self):
        self.assertEqual(len(self.rows), 85, '提及亡计的牌数变化必须显式确认')
        for cid, row in self.rows.items():
            with self.subTest(cid=cid):
                self.assertTrue(row['supported'] or row['refusal'],
                                '每张牌必须有可执行步骤或明确拒绝原因')

    def test_grant_and_observer_cards_have_no_self_clause(self):
        for cid in ['greater_purpose', 'ijn_yamato', 'victory_garden', 'special_attack',
                    'duty_is_a_mountain', 'ita_regiment', 'matsumoto_regiment',
                    '114th_infantry_regiment']:
            with self.subTest(cid=cid):
                row = self.rows[cid]
                self.assertFalse(row['supported'])
                self.assertTrue(row['no_self_clause'],
                                '授予/观察者型牌文不得被当成自身亡计')

    def test_conditional_deathrattles_refusals_are_pinned_per_card(self):
        """goal 第 5 批：**已建模**的回合归属条件被接受（442nd／aichi_d3a1 转为可执行），

        其余卡片仍拒绝——但"首个拦路原因"随之前移，故按逐卡钉住（比原来的一揽子断言更强）。
        """
        expected = {
            # 轮 350（W-01）：55th／kokuras 已有逐卡精确计划 ⇒ 移出；其余首个拦路原因如旧。
            '40_royal_marine': 'conditional_or_delayed_clause',
            '106th_infantry_regiment': 'no_template',
            '36th_cavalry': 'no_template',
            '40th_cavalry_regiment': 'no_template',
        }
        for cid, reason in expected.items():
            with self.subTest(cid=cid):
                self.assertFalse(self.rows[cid]['supported'])
                self.assertEqual(self.rows[cid]['refusal']['reason'], reason)
        for cid in ('442nd_infantry_regiment', 'aichi_d3a1', '641st_rifles_vet'):
            with self.subTest(cid=cid):
                self.assertTrue(self.rows[cid]['supported'])

    def test_external_antecedent_is_refused(self):
        # 轮 350（W-01）：289th／akita 已有逐卡精确计划 ⇒ 只剩 m20_scout_car。
        for cid in ['m20_scout_car']:
            with self.subTest(cid=cid):
                self.assertEqual(self.rows[cid]['refusal']['reason'], 'external_antecedent')

    def test_enemy_draw_is_not_compiled_as_own_draw(self):
        """敌方抽牌有独立模板，绝不能由本方 draw 模板执行。"""
        from effect_lang import compile_effect as compile_only
        self.assertEqual(compile_only('亡计：敌方抽 1 张牌。')['name'], 'draw_opponent')
        self.assertEqual(compile_only('敌方抽 2 张牌。')['name'], 'draw_opponent')
        self.assertEqual(compile_only('抽 1 张牌。')['name'], 'draw')
        self.assertTrue(self.rows['388th_independent']['supported'])

    def test_death_guard_table_rejects_enemy_subject_draw(self):
        from death_clause import DEATH_TEMPLATE_GUARDS
        self.assertFalse(DEATH_TEMPLATE_GUARDS['draw']('敌方抽 1 张牌。'))
        self.assertTrue(DEATH_TEMPLATE_GUARDS['draw']('抽 1 张牌。'))

    def test_undecidable_templates_are_not_allowed_in_death(self):
        # 第十九批后仍**判不出来**的形状：tsuruga_regiment 与
        # 144th_infantry_regiment（damage_scaled，缩放依据未建模）／164th_infantry_regiment 与
        # the_professionals（self_buff，requires_target）／p38h_lightning（attack_delta，requires_target）。
        # 原列表里的 l640／ki49_storm_dragon／takasaki_regiment 已由 task-1 实测接线，移出本列表。
        # 轮 217：kurume_regiment「亡计：结束回合」已接线（批次内排队）⇒ 移出本列表
        # 轮 350（W-01）：这 5 张已由 effects_deathrattle_batch 的逐卡精确计划接入 ⇒ 移出本列表。
        # 仍判不出的形状（外部先行词）保留 m20_scout_car。
        for cid in ['m20_scout_car']:
            with self.subTest(cid=cid):
                self.assertFalse(self.rows[cid]['supported'])

    def test_multi_effect_body_splits_into_ordered_steps(self):
        steps, why = compile_death_body('对敌方总部造成 2 点伤害，使友方总部获得 +2 防御力。')
        self.assertIsNone(why)
        self.assertEqual([s['template'] for s in steps], ['damage_hq', 'hq_defense'])

    def test_any_bad_fragment_refuses_the_whole_body(self):
        steps, why = compile_death_body('抽 1 张牌。使友方总部获得等同于其花费的防御力。')
        self.assertIsNone(steps)
        self.assertEqual(why['reason'], 'external_antecedent')

    def test_fragment_split_covers_sentences_and_commas(self):
        self.assertEqual(death_fragments('抽 1 张牌。对敌方总部造成 2 点伤害，使友方总部获得 +1 防御力。'),
                         ['抽 1 张牌。', '对敌方总部造成 2 点伤害', '使友方总部获得 +1 防御力。'])

    def test_death_templates_are_all_real_templates(self):
        # 语义不放宽：仍要求每个名字都是**真实模板**（effect_lang／effects_generate 注册的），
        # 只是名单由 12 → 17 同步第十九批（task-1）新增的 5 个。证据见
        # artifacts/sim/death-family-2026-10-08/ 与 test_sim_death_clause_family.py。
        for name in DEATH_TEMPLATES:
            self.assertIn(name, ['draw', 'draw_opponent', 'draw_named', 'damage_hq', 'damage_own_hq',
                                 'hq_defense', 'aoe_damage_all', 'aoe_buff_friendly',
                                 'random_destroy', 'add_named_to_support',
                                 'add_named_to_hand', 'shuffle_named_into_deck',
                                 'grant_cp_slot',
                                 # 第十九批（task-1 亡计族）新增
                                 'random_add_to_hand', 'draw_filtered', 'enemy_discard',
                                 'destroy_all_filtered', 'retreat_target', 'copy_self_to_hand',
                                 # goal 第 28 批：区位修饰进亡计白名单（`175th_motorized`）
                                 'zone_modifier_batch',
                                 # goal 第 33 批：被授予的亡计内层（`retribution_j`）
                                 'copy_self_to_owner_hand',
                                 # goal 第 38 批：亡计随机友方增益（`1st_florida`；自指模板已放行）
                                 'deathrattle_random_friendly_scaled_buff',
                                 # goal 通道级（2026-10-17）：友方具名消灭（`wakamatsu_regiment`）
                                 'destroy_all_friendly_named',
                                 # 轮 212：bryansk／ilyushin 两条亡计正文模板
                                 'death_damage_this_turn_damagers',
                                 'death_add_last_destroyed_friendly_ground',
                                 # 轮 217：`kurume_regiment`「亡计：结束回合」（批次内排队）
                                 'deathrattle_end_turn',
                                 # 轮 221：`tsu_regiment`「亡计：消灭目标单位」（目标存于 gs.stored_targets）
                                 'death_destroy_stored_target'], name)

    def test_summary_matches_rows(self):
        got = summary(self.facts)
        self.assertEqual(got['cards_mentioning_death_keyword'], len(self.rows))
        self.assertEqual(got['self_death_body_executable'], len(SUPPORTED_DEATH_CARDS))
        self.assertEqual(got['no_self_death_clause'] + got['self_death_body_refused'],
                         len(self.rows) - len(SUPPORTED_DEATH_CARDS))

    def test_quoted_grant_is_stripped_before_body_lookup(self):
        body, reason = self_death_body('使所有友方单位获得：“亡计：抽 1 张牌。”')
        self.assertIsNone(body)
        self.assertEqual(reason, 'no_self_death_clause')

    def test_changed_text_is_recompiled_not_remembered(self):
        """牌文版本一变就按新文本重新编译；编译不出来就拒绝（不靠卡名记忆）。"""
        plan = death_plan('9th_guards_regiment',
                          '亡计：对敌方总部造成 3 点伤害，使友方总部获得 +2 防御力。')
        self.assertEqual([s['template'] for s in plan['steps']], ['damage_hq', 'hq_defense'])
        broken = death_plan('9th_guards_regiment', '亡计：对敌方总部造成 X 点伤害。')
        self.assertFalse(broken['supported'])
        self.assertEqual(broken['refusal']['reason'], 'no_template')


class DeathClauseExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def arena(self, support, side='self', hand=None, deck=None, extra=None):
        scenario = {side: {'cp': 20, 'support': list(support), 'hand': hand or [],
                           'deck': deck or []}}
        for other, block in (extra or {}).items():
            scenario[other] = block
        gs = build_state(self.facts, scenario)
        actions = Actions(gs, {})
        return gs, actions, gs.players[side].support[0]

    def kill(self, actions, inst, side='self'):
        return compile_effect('消灭 1 个单位')['run'](actions, side, inst)

    def test_composite_damage_and_hq_defense(self):
        gs, actions, inst = self.arena(['9th_guards_regiment'])
        self.kill(actions, inst)
        self.assertEqual(gs.players['opp'].hq, 18)
        self.assertEqual(gs.players['self'].hq, 22)
        self.assertEqual(inst.zone, DISCARD)

    def test_composite_shuffle_draw_and_self_damage_in_order(self):
        gs, actions, inst = self.arena(['414th_rifles'], deck=['mito_regiment'] * 5)
        self.kill(actions, inst)
        self.assertEqual(gs.players['self'].hq, 17)          # 对友方总部造成 3 点
        self.assertEqual(len(gs.players['self'].hand), 3)    # 抽 3 张
        # 洗入的那张可能已被随后 3 张抽牌抽走（洗切后位置随机、但同 seed 可复现）
        everywhere = [c.card_id for c in gs.players['self'].deck] + \
                     [c.card_id for c in gs.players['self'].hand]
        self.assertIn('97th_rifles', everywhere)

    def test_add_named_to_support_creates_real_instance(self):
        gs, actions, inst = self.arena(['272nd_guards'])
        self.kill(actions, inst)
        placed = [c for c in gs.players['self'].support if c is not None]
        self.assertIn('IS-2', [self.facts.get(c.card_id)['name'] for c in placed])

    def test_grant_cp_slot_deathrattle_targets_enemy(self):
        gs, actions, inst = self.arena(['fukuoka_regiment'])
        before_self, before_opp = gs.players['self'].slots, gs.players['opp'].slots
        self.kill(actions, inst)
        self.assertEqual(gs.players['opp'].slots, before_opp + 1)
        self.assertEqual(gs.players['self'].slots, before_self)

    def test_random_destroy_uses_injected_rng(self):
        gs, actions, inst = self.arena(['corsair_f4u1d'],
                                       extra={'opp': {'support': ['mito_regiment', 't80']}})
        actions.rng = Rng(7)
        self.kill(actions, inst)
        self.assertEqual(len(gs.players['opp'].units_on_board()), 1)
        self.assertEqual(actions.rng.calls, 1)

    def test_draw_named_searches_own_deck(self):
        gs, actions, inst = self.arena(['24th_cavalry_regiment'],
                                       deck=['mito_regiment', '24th_cavalry_regiment'])
        self.kill(actions, inst)
        self.assertEqual([c.card_id for c in gs.players['self'].hand],
                         ['24th_cavalry_regiment'])
        self.assertEqual([c.card_id for c in gs.players['self'].deck], ['mito_regiment'])

    def test_enemy_draw_deathrattle_draws_only_for_opponent(self):
        gs, actions, inst = self.arena(['388th_independent'],
                                       deck=['mito_regiment'],
                                       extra={'opp': {'deck': ['t80']}})
        self.kill(actions, inst)
        self.assertEqual([c.card_id for c in gs.players['opp'].hand], ['t80'])
        self.assertEqual(gs.players['self'].hand, [])
        self.assertEqual([c.card_id for c in gs.players['self'].deck], ['mito_regiment'])
        self.assertTrue(any(row[0] == 'death_effect' and row[3] == 'draw_opponent'
                            and row[4]['ok'] for row in gs.log))

    def test_draw_named_missing_card_is_reported_not_invented(self):
        gs, actions, inst = self.arena(['24th_cavalry_regiment'], deck=['mito_regiment'])
        self.kill(actions, inst)
        self.assertEqual(gs.players['self'].hand, [])
        receipt = [row for row in gs.log if row[0] == 'death_effect']
        self.assertFalse(receipt[0][4]['ok'])
        self.assertIn('牌库里没有', receipt[0][4]['reason'])

    def test_aoe_deathrattle_hits_enemy_units(self):
        gs, actions, inst = self.arena(['56th_recon'],
                                       extra={'opp': {'support': ['mito_regiment', 't80']}})
        self.kill(actions, inst)
        self.assertEqual(sorted(c.damage for c in gs.players['opp'].units_on_board()), [1, 1])

    def test_multiplier_unit_doubles_friendly_deathrattle(self):
        gs, actions, inst = self.arena(['mito_regiment', '114th_infantry_regiment'])
        self.kill(actions, inst)
        self.assertEqual(gs.players['opp'].hq, 16, '友方亡计触发两次 → 2 点伤害结算两次')

    def test_multipliers_stack_and_do_not_apply_to_enemy(self):
        gs, actions, inst = self.arena(['mito_regiment', '114th_infantry_regiment',
                                        '114th_infantry_regiment'])
        self.kill(actions, inst)
        self.assertEqual(gs.players['opp'].hq, 14)
        # 同一张 multiplier 不作用于敌方亡计
        gs2, actions2, enemy = self.arena(['mito_regiment'],
                                          side='opp',
                                          extra={'self': {'support': ['114th_infantry_regiment']}})
        self.kill(actions2, enemy, side='opp')
        self.assertEqual(gs2.players['self'].hq, 18)

    def test_dying_unit_does_not_count_as_its_own_multiplier(self):
        gs, actions, inst = self.arena(['mito_regiment'])
        self.assertEqual(gs.players['opp'].hq, 20)
        self.kill(actions, inst)
        self.assertEqual(gs.players['opp'].hq, 18, '死亡单位已离场，不得计入自身额外触发')

    def test_death_trigger_events_emitted_once_per_trigger(self):
        gs, actions, inst = self.arena(['mito_regiment', '114th_infantry_regiment'])
        self.kill(actions, inst)
        rows = [row for row in gs.log if row[0] == 'event' and row[1] == 'death_trigger']
        self.assertEqual([row[4]['trigger_index'] for row in rows], [1, 2])
        self.assertEqual([row[4]['trigger_total'] for row in rows], [2, 2])
        self.assertEqual(rows[0][2], 'self')

    def test_refused_deathrattle_changes_nothing_and_logs_reason(self):
        # goal 第 7 批：641st 已转入"条件为假零改动"；轮 350（W-01）后 55th 已接，
        # 改用仍被拒绝的 40_royal_marine（条件/延迟从句）。
        gs, actions, inst = self.arena(['40_royal_marine'], deck=['mito_regiment'])
        self.kill(actions, inst)
        self.assertEqual(gs.players['self'].hand, [])
        self.assertEqual(len(gs.players['self'].deck), 1)
        self.assertEqual(gs.players['self'].hq, 20)
        self.assertEqual(gs.players['opp'].hq, 20)
        rows = [row for row in gs.log if row[0] == 'unwired_death_ability']
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][3], 'conditional_or_delayed_clause')

    def test_modeled_condition_false_changes_nothing_and_is_logged(self):
        """goal 第 7 批：已建模条件（本回合消灭过敌方单位）为假 ⇒ 整条零改动＋留记录。"""
        gs, actions, inst = self.arena(['641st_rifles_vet'], deck=['mito_regiment'])
        self.kill(actions, inst)
        self.assertEqual(gs.players['self'].hand, [])
        self.assertEqual(len(gs.players['self'].deck), 1)
        rows = [row for row in gs.log if row[0] == 'death_clause_condition_false']
        self.assertEqual(len(rows), 1)
        self.assertIn('本单位消灭过', rows[0][2])

    def test_suppressed_card_is_not_executed_and_not_logged_as_unwired(self):
        gs, actions, inst = self.arena(['9th_guards_regiment'])
        inst.inhibit()
        self.kill(actions, inst)
        self.assertEqual(gs.players['opp'].hq, 20)
        self.assertEqual(gs.players['self'].hq, 20)
        self.assertFalse(any(row[0] == 'unwired_death_ability' for row in gs.log))

    def test_death_effect_uses_destroy_time_snapshot(self):
        from damage import destroy_unit
        gs, actions, inst = self.arena(['9th_guards_regiment'],
                                       extra={'opp': {'support': ['mito_regiment']}})
        destroy_unit(actions, inst, dispatch=False)
        inst.inhibit()                      # 快照之后被抑制，不得改变已发生的死亡触发
        actions.drain_events()
        self.assertEqual(gs.players['opp'].hq, 18)
        self.assertEqual(gs.players['self'].hq, 22)

    def test_repeat_destroy_does_not_repeat_death_effect(self):
        gs, actions, inst = self.arena(['9th_guards_regiment'])
        self.kill(actions, inst)
        again = self.kill(actions, inst)
        self.assertFalse(again['ok'])
        self.assertEqual(gs.players['opp'].hq, 18)
        self.assertEqual(gs.players['self'].hq, 22)

    def test_lane_full_placement_is_reported_without_crash(self):
        gs, actions, inst = self.arena(['573rd_rifles', 'mito_regiment', 't80', 'ki43_hayabusa'])
        self.kill(actions, inst)
        receipt = [row for row in gs.log if row[0] == 'death_effect'][-1]
        self.assertTrue(receipt[4]['ok'])
        self.assertEqual(receipt[4]['not_added'], 1)
        self.assertEqual(len(receipt[4]['placed']), 1, '两格只放得下 1 个，如实回报部分结果')

    def test_bare_actions_share_one_deck_for_death_draw(self):
        gs, actions, inst = self.arena(['61st_infantry_regiment'], deck=['mito_regiment'])
        self.kill(actions, inst)
        self.assertIs(actions.deck, game_deck(gs))
        self.assertEqual(len(gs.players['self'].hand), 1)

    def test_every_supported_card_executes_and_logs_a_death_effect(self):
        """31 张"可执行"的牌必须**真的跑一遍**：不得有异常，且必须有死亡效果记录。"""
        deck = ['mito_regiment', 't80', '24th_cavalry_regiment', '61st_infantry_regiment'] * 2
        for cid in sorted(SUPPORTED_DEATH_CARDS):
            with self.subTest(cid=cid):
                scenario = {'self': {'cp': 20, 'support': [cid], 'deck': list(deck)},
                            'opp': {'support': ['mito_regiment', 't80']}}
                gs = build_state(self.facts, scenario)
                actions = Actions(gs, {})
                inst = gs.players['self'].support[0]
                # goal 第 5 批：亡计里的**已建模条件**（当前仅回合归属）要在夹具里满足——
                # 「若是敌方回合」的卡必须让行动方＝对手，否则条件为假、整条零改动（那是正确行为，
                # 但本用例断言的是"可执行 ⇒ 必须留下记录"，故先把条件满足）。
                from death_clause import death_plan
                conditioned = find_condition(death_plan(cid, self.facts.get(cid)['effect']))
                if conditioned is not None:
                    gs.active = 'opp' if conditioned.relative == '敌方' else 'self'
                    if getattr(conditioned, 'kind', None) == 'self_killed_this_turn':
                        gs.kills_by_turn = {gs.turn: [{'killer': inst.inst, 'killer_card': cid,
                                                       'killer_owner': 'self', 'victim': 'fixture#1',
                                                       'victim_card': 'mito_regiment',
                                                       'victim_owner': 'opp', 'reason': 'fixture'}]}
                    if getattr(conditioned, 'kind', None) == 'enemy_hand_has_revealed':
                        # 轮 169（R44）：条件「敌方手中有明牌」⇒ 夹具先揭示 1 张敌方手牌
                        import revealed_state
                        if not gs.players['opp'].hand:
                            from facts import HAND
                            gs.players['opp'].hand.append(
                                gs.new_instance('mito_regiment', 'opp', HAND))
                        revealed_state.reveal(gs, gs.players['opp'].hand[0])
                self.kill(actions, inst)
                rows = [row[0] for row in gs.log]
                self.assertTrue(
                    {'death_payoff', 'death_draw', 'death_effect'} & set(rows),
                    '可执行的亡计必须留下 death_payoff／death_draw／death_effect 记录')
                self.assertEqual(inst.zone, DISCARD)
                self.assertFalse(any(row[0] == 'unwired_death_ability' for row in gs.log))

    def test_every_unsupported_card_changes_nothing_and_is_logged(self):
        """不可执行的牌必须**一字不改**，且把拒绝原因留在日志里（不静默）。

        快照覆盖双方的全部可见量（HQ／指挥点／槽／手牌／牌库／弃牌／场上单位的伤害），
        不只比长度——独立审查 P3-5 指出旧快照测不出敌方弃牌、单位受伤这类泄漏。
        """
        rows = [row for row in support_report(self.facts) if not row['supported']]
        self.assertTrue(rows)

        def snapshot(gs):
            out = {}
            for side, player in gs.players.items():
                out[side] = {
                    'hq': player.hq, 'cp': player.command_points, 'slots': player.slots,
                    'hand': sorted(c.card_id for c in player.hand),
                    'deck': sorted(c.card_id for c in player.deck),
                    'discard': sorted(c.card_id for c in player.discard),
                    'support': [None if c is None else (c.card_id, c.damage)
                                for c in player.support],
                    'frontline': [None if c is None else (c.card_id, c.damage)
                                  for c in player.frontline],
                    'flags': sorted(player.protect_flags),
                }
            out['turn'], out['active'] = gs.turn, gs.active
            return out

        for row in rows:
            with self.subTest(cid=row['card_id']):
                scenario = {'self': {'cp': 20, 'support': [row['card_id']],
                                     'hand': ['mito_regiment'], 'deck': ['mito_regiment']},
                            'opp': {'cp': 20, 'support': ['mito_regiment'],
                                    'hand': ['t80'], 'deck': ['t80']}}
                gs = build_state(self.facts, scenario)
                actions = Actions(gs, {})
                before = snapshot(gs)
                inst = gs.players['self'].support[0]
                self.kill(actions, inst)
                after = snapshot(gs)
                # 只有"被消灭的那张牌从自己场上进弃牌"允许变化
                self.assertEqual(before['opp'], after['opp'], '未接入的亡计不得改动对手任何状态')
                self.assertEqual(before['self']['hq'], after['self']['hq'])
                self.assertEqual(before['self']['hand'], after['self']['hand'])
                self.assertEqual(before['self']['deck'], after['self']['deck'])
                self.assertEqual(before['self']['slots'], after['self']['slots'])
                # 唯一允许的变化：被消灭的那张牌离开自己场上（这个夹具里它占 0 号格）
                self.assertEqual(after['self']['support'],
                                 [None] * len(after['self']['support']))
                self.assertEqual(before['self']['discard'] + [inst.card_id],
                                 after['self']['discard'])
                logged = [row_ for row_ in gs.log if row_[0] == 'unwired_death_ability']
                self.assertEqual(len(logged), 1, '未接入必须留日志，不能静默当无效果')


if __name__ == '__main__':
    unittest.main(verbosity=2)
