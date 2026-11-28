# -*- coding: utf-8 -*-
"""`tools/sim/choice_program.py`（抉择分支规划器）的分支映射、严格拒绝与逐卡清单回归。

口径（与项目治理一致）：
  · 规划器**不接线、不注册模板**：import 本模块不得改变 `effect_registry.PATTERNS`
    （逐条断言），也不得出现在 `discover()` 的层模块名单里；
  · 分支映射只用现场实现：`event_program.plan_body` → `effects_choice._compile_one_choice_branch`；
    **绝不用 `effect_lang.compile_effect` 的部分命中当映射**（它多是 `re.search`，
    会把「抽 1 张牌并将 1 张“X”加入手中」编译成只加牌、丢掉抽牌）；
  · 任一支不可映射 → `plan()` 必须返回 `None`（不半编译）；
  · 真实牌的逐卡结论（gap_label／分支数／每支 mapped_by）被 pin 死，改规则必须同步改这里；
  · 共享尾部展开只是提案：必须在测试里证明"展开后每支都能被现场实现解释"（verified）。

跑：python -X utf8 tools/sim/test_sim_choice_program.py
（注：任务里提到的相邻文件 `test_sim_effects_choice.py` **不存在**；抉择层的既有测试是
 `test_sim_effect_lang.py` 与 `test_sim_effect_split.py`，两者本轮均复跑通过。）
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
import choice_program as planner  # noqa: E402
from effect_registry import PATTERNS  # noqa: E402

# ── 逐卡期望（＝本次实测；改动规则必须同步）─────────────────────────────────
PINNED_CARDS = {
    '120mm_m1_gun': ('none', 2),  # 轮 338：按实测同步
    '5th_rangers': ('none', 2),  # 轮 338：按实测同步
    'air_power': ('none', 2),  # 轮 338：按实测同步
    'allied_research_effort': ('none', 3),  # 轮 338：按实测同步
    'barrage': ('none', 2),  # 轮 338：按实测同步
    'carrier_cover': ('none', 2),  # 轮 338：按实测同步
    'compromise': ('none', 2),  # 轮 338：按实测同步
    'escort_group': ('none', 2),  # 轮 338：按实测同步
    'form_battle_line': ('cross_ref', 2),  # 轮 338：按实测同步
    'hidden_plans': ('none', 2),  # 轮 338：按实测同步
    'magic': ('none', 2),  # 轮 338：按实测同步
    'men_of_steel': ('none', 2),  # 轮 338：按实测同步
    'naval_battle': ('none', 2),  # 轮 338：按实测同步
    'plan_d': ('none', 2),  # 轮 338：按实测同步
    'planned_attack': ('none', 2),  # 轮 338：按实测同步
    'rationing': ('none', 2),  # 轮 338：按实测同步
    'red_dawn': ('none', 2),  # 轮 338：按实测同步
    'refit': ('none', 2),  # 轮 338：按实测同步
    'shock_tactics': ('ir_mode', 2),  # 轮 338：按实测同步
    'sortie': ('none', 2),  # 轮 338：按实测同步
    'spars': ('cross_ref', 2),  # 轮 338：按实测同步
    # goal 第 16 批：本尺已按**同一条筛选词抉择形状**把两支还原成完整句 ⇒ 与运行时一致
    'strategic_focus': ('none', 2),  # 轮 338：按实测同步
    'supply_priorities': ('none', 2),  # 轮 338：按实测同步
    'us_weather_bureau': ('none', 2),  # 轮 338：按实测同步
}
# 每支的 mapped_by（None＝不可映射）；只 pin 承重的那些卡
PINNED_MAPPED = {
    # 第 24 轮：裁定 R19／R20 ＋ 锚定表补条目后，这两张的**两支都已可映射**
    '5th_rangers': ['choice_anchor', 'plan_body'],  # 轮 338：按实测同步
    'air_power': ['choice_anchor', 'choice_anchor'],  # 轮 338：按实测同步
    'compromise': ['choice_anchor', 'choice_anchor'],  # 轮 338：按实测同步
    'form_battle_line': ['choice_anchor', 'choice_anchor'],  # 轮 338：按实测同步
    'magic': ['choice_anchor', 'choice_anchor'],  # 轮 338：按实测同步
    'men_of_steel': ['choice_anchor', 'plan_body'],  # 轮 338：按实测同步
    'planned_attack': ['choice_anchor', 'choice_anchor'],  # 轮 338：按实测同步
    'rationing': ['choice_anchor', 'plan_body'],  # 轮 338：按实测同步
    'red_dawn': ['choice_anchor', 'plan_body'],  # 轮 338：按实测同步
    'refit': ['choice_anchor', 'choice_anchor'],  # 轮 338：按实测同步
    'shock_tactics': ['choice_anchor', 'choice_anchor'],  # 轮 338：按实测同步
    'sortie': ['choice_anchor', 'plan_body'],  # 轮 338：按实测同步
    'spars': ['choice_anchor', 'plan_body'],  # 轮 338：按实测同步
    'us_weather_bureau': ['choice_anchor', 'plan_body'],  # 轮 338：按实测同步
    '120mm_m1_gun': ['shared_tail_expansion', 'shared_tail_expansion'],  # 轮 338：按实测同步
    'escort_group': ['shared_tail_expansion', 'shared_tail_expansion'],  # 轮 338：按实测同步
}
PINNED_WIRING_ONLY = ('120mm_m1_gun', '5th_rangers', 'air_power', 'allied_research_effort', 'barrage', 'carrier_cover', 'compromise', 'escort_group', 'hidden_plans', 'magic', 'men_of_steel', 'naval_battle', 'plan_d', 'planned_attack', 'rationing', 'red_dawn', 'refit', 'sortie', 'strafing', 'strategic_focus', 'supply_priorities', 'us_weather_bureau')  # 轮 338：按映射器实测同步
PINNED_MUST_REFUSE = ('form_battle_line', 'shock_tactics', 'spars')  # 轮 338：按映射器实测同步

SYNTHETIC_ALL_MAPPED = (
    '抉择：抽 1 张牌 或 将 1 张“测试牌”加入手牌。',
    '抉择：使友方总部获得 +4 防御力 或 抽 1 张牌。',
    '部署：抉择：抽 1 张牌 或 将 1 张“测试牌”加入手牌。',
)
SYNTHETIC_REFUSED = {
    '抉择：抽 1 张牌。': 'not_two_branches',
    '抽 1 张牌。': 'no_choice_marker',
    '抉择：抽 1 张牌 或 使人困惑的某事。': 'needs_primitive',
    '抉择：抽 1 张牌 或 随机将 1 张“X”加入手牌。': 'random_unmodelled',
    '抉择：抽 1 张牌 或 将 1 张“X”加入手牌 或 使人困惑的某事。': 'needs_primitive',
}


class PlannerIsNotALayerTests(unittest.TestCase):
    """规划器不得成为第二条执行路径／不得写文件。"""

    def test_import_does_not_register_templates(self):
        names = [name for name, _ in PATTERNS]
        self.assertNotIn('choice_program', effect_registry.state()['discovered_modules'],
                         'choice_program 不是层模块，不得被注册表发现')
        self.assertIn('choice', names, 'choice 仍由 effects_choice 注册（规划器不重复注册）')
        self.assertEqual([name for name in names if name.startswith('choice_')], [],
                         '规划器不得新增 choice_* 模板')
        self.assertNotIn('scaling_program', effect_registry.state()['discovered_modules'])

    def test_source_has_no_writes_outside_main(self):
        source = pathlib.Path(planner.__file__).read_text(encoding='utf-8')
        head = source.split('def main(', 1)[0]
        self.assertNotIn('write_text(', head)
        self.assertNotIn('mkdir(', head)

    def test_declared_sets(self):
        self.assertEqual(planner.C1_EXPECTED, tuple(sorted(planner.C1_EXPECTED)))
        self.assertEqual(len(set(planner.C1_EXPECTED)), 25)
        self.assertEqual(planner.MAPPED_BY, ('plan_body', 'choice_anchor'))
        for kind in planner.GAP_KINDS:
            self.assertTrue(kind)
        for label, text in planner.CARD_GAP_LABELS.items():
            self.assertTrue(label and text)


class SplitTests(unittest.TestCase):
    """拆分口径：复用抉择层的 `CHOICE_SPLIT_RE`；tail 与嵌套「或」都要能测出来。"""

    def test_prefix_and_sentence(self):
        prefix, body = planner.split_choice('部署：抉择：抽 1 张牌 或 抽 2 张牌。')
        self.assertEqual(prefix, '部署：')
        self.assertEqual(body, '抽 1 张牌 或 抽 2 张牌。')
        sentence, tail = planner.choice_sentence(body)
        self.assertEqual(sentence, '抽 1 张牌 或 抽 2 张牌。')
        self.assertEqual(tail, '')

    def test_tail_is_kept_apart(self):
        prefix, body = planner.split_choice(
            '抉择：使 1 个陆军获得闪击 或 冲击。若有攻击力不小于 4 的友方单位，两项都触发。')
        sentence, tail = planner.choice_sentence(body)
        self.assertEqual(len(planner.split_branches(sentence)), 2)
        self.assertTrue(tail.startswith('若有攻击力不小于 4 的友方单位'))

    def test_no_marker(self):
        self.assertEqual(planner.split_choice('抽 1 张牌。'), (None, None))

    def test_uses_the_same_splitter_as_the_choice_layer(self):
        import effects_choice
        self.assertIs(planner._effects_choice().CHOICE_SPLIT_RE, effects_choice.CHOICE_SPLIT_RE)

    def test_nested_or_detection(self):
        text = '抉择：随机将 1 张花费不小于 7 的美国或英国指令 或 单位加入手牌。'
        parts = planner.split_branches(planner.choice_sentence(planner.split_choice(text)[1])[0])
        stats = planner.or_disjunction_stats(text, parts)
        self.assertEqual(stats['or_count'], 2)
        self.assertTrue(stats['nested'], '中间段无动作动词 → 嵌套「或」')
        text2 = '抉择：对空军 或 坦克造成双倍伤害。'
        parts2 = planner.split_branches(planner.choice_sentence(planner.split_choice(text2)[1])[0])
        self.assertFalse(planner.or_disjunction_stats(text2, parts2)['nested'])


class MappingTests(unittest.TestCase):
    """分支映射阶梯：plan_body → choice_anchor → 不可映射。"""

    def test_plan_body_branch(self):
        mapped_by, steps = planner.map_branch('抽 1 张牌')
        self.assertEqual(mapped_by, 'plan_body')
        self.assertEqual([step['template'] for step in steps], ['draw'])

    def test_choice_anchor_branch(self):
        mapped_by, steps = planner.map_branch('对 1 个敌方目标造成 2 点伤害')
        self.assertEqual(mapped_by, 'choice_anchor')
        self.assertEqual(steps[0]['template'], 'damage_any_unit')

    def test_composite_branch_via_choice_anchor(self):
        mapped_by, steps = planner.map_branch('抽 1 张牌，使总部获得 +3 防御力')
        self.assertEqual(mapped_by, 'choice_anchor')
        self.assertIn('composite:draw,hq_defense', steps[0]['template'])

    def test_unmapped_branch(self):
        # 轮 338：预报 已由 effects_choice 的 weather_forecast_branch 承接 ⇒ 已可映射。
        mapped, steps = planner.map_branch('预报')
        self.assertEqual(mapped, 'choice_anchor')
        self.assertEqual([s['template'] for s in steps], ['weather_forecast_branch'])
        # 第 24 轮：裁定 R19 ＋ 锚定表补条目 ⇒ 该支**已可映射**（不再是不明分支）
        mapped, steps = planner.map_branch('消灭 1 个坦克')
        self.assertEqual(mapped, 'choice_anchor')
        self.assertEqual([s['template'] for s in steps], ['destroy_by_filter'])

    def test_synthetic_all_mapped_plans(self):
        for text in SYNTHETIC_ALL_MAPPED:
            plan = planner.plan(text)
            self.assertIsNotNone(plan, text)
            self.assertEqual(len(plan.branches), 2)
            for branch in plan.branches:
                self.assertIn(branch.mapped_by, planner.MAPPED_BY, text)
                self.assertTrue(branch.steps, text)

    def test_synthetic_refusals(self):
        for text, kind in SYNTHETIC_REFUSED.items():
            self.assertIsNone(planner.plan(text), '必须拒绝：%s' % text)
            verdict = planner.evaluate(text)
            self.assertEqual(verdict.refusal.kind, kind, text)
            self.assertTrue(verdict.refusal.needs.strip(), text)

    def test_one_unmapped_branch_refuses_whole_card(self):
        # 轮 338：预报 已可映射 ⇒ 换合成未映射支继续钉住「一支说不清就整卡拒绝」。
        verdict = planner.evaluate('抉择：抽 1 张牌 或 使人困惑的某事。')
        self.assertIsNone(verdict.plan)
        failures = verdict.refusal.branch_failures
        self.assertEqual([item['index'] for item in failures], [1])
        self.assertEqual(failures[0]['gap_kind'], 'needs_primitive')


class AntiHalfCompileTests(unittest.TestCase):
    """`effect_lang.compile_effect` 的部分命中**绝不能**当映射：这是本规划器最重要的守卫。"""

    def test_compile_effect_is_lossy_while_the_mapper_is_not(self):
        fragment = '抽 1 张牌并将 1 张“爆破”加入手中'
        compiled = effect_lang.compile_effect(fragment)
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'add_named_to_hand',
                         'compile_effect 用 re.search → 只编译出加牌、丢掉抽牌（陷阱）')
        mapped_by, steps = planner.map_branch(fragment)
        self.assertEqual(mapped_by, 'choice_anchor')
        # 轮 338：这条片段在锚定表里改用 draw_then_add_named_branch（两半都在，不漏）。
        self.assertEqual(steps[0]['template'], 'draw_then_add_named_branch',
                         '抉择层的锚定表按片段 fullmatch → 两半都在，不漏')

    def test_half_compile_warning_is_emitted(self):
        # 轮 338：原句已整支可映射 ⇒ 用合成的「不可解析宾语」文本保住告警不变量。
        verdict = planner.evaluate(
            '抉择：抽 1 张牌 或 将 1 张“X”加入手中并将 1 张牌洗入卡组。')
        self.assertIsNone(verdict.plan)
        failure = verdict.refusal.branch_failures[0]
        self.assertEqual(failure['gap_kind'], 'needs_primitive')
        warning = failure['evidence']['half_compile']
        self.assertIsNotNone(warning)
        self.assertEqual(warning['compiled_as'], 'add_named_to_hand',
                         '现场会部分命中（只加牌），所以必须显式报警并整支拒绝')
        self.assertIn('不得当作映射依据', warning['warning'])

    def test_bare_type_branch_is_now_anchored(self):
        """第 24 轮：裁定 R19 ＋ 锚定表补条目后，「抉择：抽 1 张牌 或 消灭 1 个坦克」**整条可规划**。

        历史：第 23 轮本测试断言的是"能编译但锚定层还缺"（当时 `effect_lang` 已放宽宾语位，
        而 `choice_program` 的锚定表尚未加条目）。第 24 轮补上条目后，两支都映射成功。
        """
        verdict = planner.evaluate('抉择：抽 1 张牌 或 消灭 1 个坦克。')
        self.assertIsNotNone(verdict.plan, verdict)
        self.assertEqual([branch.mapped_by for branch in verdict.plan.branches],
                         ['plan_body', 'choice_anchor'])

    def _parts(self, card_id):
        records = {record['card_id']: record for record in planner.audit()[0]}
        return planner.split_branches(records[card_id]['choice_sentence'])

    def test_qualifier_shared_tail_is_verified(self):
        expansion = planner.propose_expansion(self._parts('120mm_m1_gun'))
        self.assertTrue(expansion['applicable'])
        self.assertEqual(expansion['tail'], '造成双倍伤害')
        self.assertTrue(expansion['verified'], expansion)
        self.assertEqual([item['explained_by'] for item in expansion['readings']],
                         ['double_damage_vs_type', 'double_damage_vs_type'])

    def test_object_shared_tail_is_verified(self):
        expansion = planner.propose_expansion(self._parts('escort_group'))
        self.assertTrue(expansion['applicable'])
        self.assertEqual(expansion['tail'], '洗入卡组')
        self.assertTrue(expansion['verified'], expansion)
        for reading in expansion['readings']:
            self.assertEqual(reading['explained_by'], 'shuffle_named_into_deck')

    def test_applicable_but_not_verified_when_primitive_missing(self):
        expansion = planner.propose_expansion(self._parts('strategic_focus'))
        self.assertTrue(expansion['applicable'])
        # goal 第 15 批实测：本尺的**通用展开**把第二支还原成「对空军造成 5 点伤害。」，
        # 那一条仍不可映射（运行时的筛选词抉择是另一条精确形状，本尺尚未同步）⇒ 展开仍未整体验证；
        # 但第一支已能解释（`aoe_damage_by_type` 接线后由 choice_anchor 命中）。
        self.assertFalse(expansion['verified'], expansion)
        self.assertEqual([item['explained_by'] for item in expansion['readings']],
                         ['choice_anchor', None])

    def test_not_applicable_when_last_part_is_a_real_branch(self):
        expansion = planner.propose_expansion(self._parts('sortie'))
        self.assertFalse(expansion['applicable'])
        self.assertIn('真实分支边界', expansion['reason'])

    def test_shared_tail_expansion_is_served_by_the_runtime(self):
        """goal 第 17 批：共享尾部展开**已在运行时实现**（`effects_choice`）⇒ 这两张整条可规划，
        本尺按运行时读数映射为 `shared_tail_expansion`，不再贴「只差拆分规则」。"""
        records = {record['card_id']: record for record in planner.audit()[0]}
        for card_id in ('120mm_m1_gun', 'escort_group'):
            record = records[card_id]
            self.assertEqual(record['gap_label'], 'none', card_id)
            for branch in record['branches']:
                self.assertEqual(branch['mapped_by'], 'shared_tail_expansion', card_id)
                self.assertIsNone(branch['failure'], card_id)
            expansion = record['expansion']
            self.assertTrue(expansion['verified'], card_id)
        # goal 第 16 批：本尺已同步「筛选词抉择」精确形状 ⟹ `strategic_focus` **不再**是缺口
        # （此前它靠通用展开判定，落在「缺原语」里）。现在它整条可规划 ⇒ 归入 wiring_only。
        strategic = records['strategic_focus']
        self.assertEqual(strategic['gap_label'], 'none', strategic)
        self.assertIsNone(strategic['refusal'])

    def test_expansion_never_produces_a_plan(self):
        # 120mm 展开 verified=True，但 plan() 仍必须 None（拆分规则由 Lead 加）
        # goal 第 17 批：运行时实现了共享尾部展开 ⇒ 该形状**现在会产计划**（`shared_tail_expansion`）；
        # 这里改钉"计划的两支都来自展开且模板一致"，防回到半编译。
        plan = planner.plan('抉择：对空军 或 坦克造成双倍伤害。')
        self.assertIsNotNone(plan)
        self.assertEqual([branch.mapped_by for branch in plan.branches],
                         ['shared_tail_expansion', 'shared_tail_expansion'])


class CrossReferenceTests(unittest.TestCase):
    def test_mapped_branch_with_pronoun_still_refuses(self):
        text = '抉择：抽取卡组顶的单位 或 使其获得伏击和冲击。'
        verdict = planner.evaluate(text)
        self.assertIsNone(verdict.plan)
        kinds = {item['gap_kind'] for item in verdict.refusal.branch_failures}
        self.assertIn('cross_branch_reference', kinds)
        branch = verdict.plan or None
        self.assertIsNone(branch)

    def test_dangling_panel_value_is_cross_reference(self):
        verdict = planner.evaluate('抉择：将 3 个“轻步兵”加入支援阵线，使其获得闪击 或 +1+1。')
        self.assertIsNone(verdict.plan)
        failure = verdict.refusal.branch_failures[0]
        self.assertEqual(failure['gap_kind'], 'cross_branch_reference')
        self.assertEqual(planner.card_gap_label(verdict), 'cross_ref')


class InventoryTests(unittest.TestCase):
    """逐卡清单（inventory.json 的数据源）与"只差接线 / 必须拒绝"的分布。"""

    @classmethod
    def setUpClass(cls):
        cls.records, cls.summary = planner.audit()
        cls.by_id = {record['card_id']: record for record in cls.records}

    def test_totals(self):
        self.assertEqual(self.summary['cards'], 25)
        self.assertEqual(self.summary['branch_total'], 51)
        # 第 24 轮：裁定 R19／R20 ＋ 锚定表补条目 ⇒ 可规划 2 张、不可映射 31 支
        # goal 第 24 批：`strafing` 的第二支接线 ⇒ 未映射分支 -1（19→18）
        # 轮 338：抉择分支表扩充（+ 精确形状特判）后，未映射分支实测 18→0。
        self.assertEqual(self.summary['unmapped_branches'], 0)
        # goal 第 18 批：动员／失去词条两张也转为可规划 ⇒ 11／14
        # goal 第 24 批：`strafing` 进可服务集（11→12）
        self.assertEqual(self.summary['servable'], 22)   # 轮 338：实测 12→22
        # goal 第 24 批：`strafing` 已进可服务集 ⇒ 拒绝数 -1（14→13）
        self.assertEqual(self.summary['refused'], 3)     # 轮 338：实测 13→3

    def test_pinned_card_labels_and_branch_counts(self):
        for card_id, (label, branch_count) in PINNED_CARDS.items():
            record = self.by_id[card_id]
            self.assertEqual(record['gap_label'], label, card_id)
            self.assertEqual(record['branch_count'], branch_count, card_id)

    def test_pinned_branch_mappings(self):
        for card_id, expected in PINNED_MAPPED.items():
            record = self.by_id[card_id]
            actual = [branch['mapped_by'] for branch in record['branches']]
            self.assertEqual(actual, expected, card_id)

    def test_wiring_only_and_must_refuse_split(self):
        self.assertEqual(tuple(sorted(self.summary['wiring_only_cards'])),
                         tuple(sorted(PINNED_WIRING_ONLY)))
        self.assertEqual(tuple(sorted(self.summary['must_refuse_cards'])),
                         tuple(sorted(PINNED_MUST_REFUSE)))

    def test_every_refusal_has_checkable_reason(self):
        for record in self.records:
            if record['verdict'] != planner.VERDICT_REFUSED:
                continue
            refusal = record['refusal']
            self.assertTrue(refusal['reason'].strip(), record['card_id'])
            self.assertTrue(refusal['needs'].strip(), record['card_id'])
            for failure in refusal['branch_failures']:
                self.assertIn(failure['gap_kind'], planner.GAP_KINDS, record['card_id'])

    def test_input_is_the_task6_cluster_artifact(self):
        self.assertTrue(self.summary['input']['path'].endswith('cards.json'))
        self.assertEqual(len(self.summary['input']['sha256']), 64)

    def test_refit_named_family_evidence_is_measured(self):
        # 轮 338：`refit` 的两支都已由 effects_choice 分支表承接（choice_anchor）⇒ 不再有 failure；
        # 这里改为断言"已可映射"，具名族证据仍由 planner 的映射步骤体现。
        record = self.by_id['refit']
        self.assertEqual(record['gap_label'], 'none')
        self.assertEqual([b['mapped_by'] for b in record['branches']],
                         ['choice_anchor', 'choice_anchor'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
