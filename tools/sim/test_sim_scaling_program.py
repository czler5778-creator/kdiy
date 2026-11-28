# -*- coding: utf-8 -*-
"""`tools/sim/scaling_program.py`（缩放依据族规划器）的形状、拒绝、计数与清单回归。

口径（与项目治理一致）：
  · 规划器**不接线、不注册模板**：import 本模块不得改变 `effect_registry.PATTERNS`，
    也不得出现在 `effect_registry.discover()` 的层模块名单里（这里逐条断言）；
  · 正例全部来自**真实卡池**（经 task-6 的逐卡产物取 `first_failing_sentence`，不手抄牌文）；
  · 判不出来的依据必须 `plan() is None`，并且 `evaluate()` 给出非空的 kind／reason／needs；
  · 依据/形状/拒绝原因的取值必须落在模块声明的闭集里；
  · `UnitFilter.count` 必须走现场那两份校验实现（`effect_lang._filter_ok`／`_qualifier_ok`），
    取不到时**抛错**而不是把计数降级成 0；
  · 逐卡清单（24 张）的判定分布被 pin 死：可服务 21／拒绝 3，改规则必须同时改这里。

跑：python -X utf8 tools/sim/test_sim_scaling_program.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
import scaling_program as planner  # noqa: E402
from effect_registry import PATTERNS  # noqa: E402
from facts import CardFacts, FRONTLINE  # noqa: E402
from scenario import build_state  # noqa: E402

# ── 逐卡期望（＝本次实测；改规则必须同步改这里）─────────────────────────────
PINNED_PLANS = {
    '110_panzergrenadier': ('qualified_damage_bonus', 'none', True),
    '78th_steel_regiment': ('per_count_buff_self', 'filtered_unit_count', True),
    'by_the_sword': ('draw_scaled_by_count', 'filtered_unit_count', True),
    'cannone_da_47': ('count_compare_self_damage', 'count_compare', True),
    'counter_offensive': ('per_count_buff_chosen', 'filtered_unit_count', True),
    'field_recon': ('per_count_buff_chosen', 'filtered_unit_count', True),
    'infantry_regiment_13': ('per_count_buff_self', 'filtered_unit_count', True),
    'joint_operation': ('damage_scaled_by_count', 'distinct_unit_type_count', True),
    'm6': ('hq_damage_reduction_per_count', 'filtered_unit_count', True),
    'macchi_c_200': ('per_count_buff_self', 'filtered_unit_count', True),
    'mass_attack': ('damage_scaled_by_count', 'filtered_unit_count', True),
    'naval_support': ('target_attack_equal_defense', 'target_current_stat', False),
    'pound': ('damage_scaled_by_count', 'stat_sum_over_filter', True),
    'red_bull': ('self_attack_double_at_turn_start', 'self_current_stat', True),
    'ruffians': ('per_count_buff_self', 'filtered_unit_count', True),
    'rush_production': ('fixed_dual_stat_on_deploy', 'none', False),
    'sdf': ('aura_attack_scaled_by_count', 'filtered_unit_count', True),
    'shark_mk_iii': ('damage_scaled_by_count', 'filtered_unit_count', True),
    'stars_stripes': ('aoe_damage_by_target_set_size', 'target_set_size', True),
    'tiger_moth': ('defense_then_attack_equal_defense', 'target_current_stat', False),
    'unity_is_strength': ('per_count_buff_chosen', 'filtered_unit_count', True),
}
PINNED_REFUSALS = {
    '133rd_ironman': 'missing_ledger',
    'seagull': 'missing_ledger',
    'convoy_attack': 'missing_rng_range',
}
PINNED_RECLASSIFY = {'rush_production': 'EM'}
# 逐卡过滤/依据细节（只 pin 承重的几处，避免变成复制实现）
PINNED_FILTER_DETAILS = {
    '78th_steel_regiment': {'zone': FRONTLINE, 'sides': ['opp']},
    'infantry_regiment_13': {'sides': ['opp'], 'zone': None},
    'ruffians': {'sides': ['self'], 'types': ['infantry'], 'exclude_source': True},
    'macchi_c_200': {'sides': ['self'], 'types': ['fighter', 'bomber'], 'exclude_source': True},
    'counter_offensive': {'sides': ['self', 'opp'], 'qualifier': 'damaged'},
    'field_recon': {'sides': ['self'], 'attribute': 'covert'},
    'sdf': {'sides': ['self'], 'qualifier': 'guard'},
    'm6': {'sides': ['self'], 'qualifier': 'attack_min', 'qualifier_value': 4},
    '110_panzergrenadier': {'sides': ['self'], 'types': ['infantry', 'tank', 'artillery'],
                            'qualifier': 'attack_min', 'qualifier_value': 4},
    'by_the_sword': {'sides': ['opp']},
}
SYNTHETIC_REFUSALS = {
    # 第 25 轮：所有者裁定 R21「精英＝稀有度 Elite」⇒ 该句**已可规划**，从拒绝样本移出
    # （正向覆盖见 test_sim_field_filter_words 与 test_sim_scaling_program 的命中集合）
    '每有 1 个友方单位，获得一次 +1+1 攻击力': 'unmodelled_shape',   # 形状不匹配
    '对 1 个目标造成等同于敌方明牌数量的伤害': 'unmodelled_basis',    # 明牌数未建模
    '对 1 个目标造成 1-3 点伤害': 'missing_rng_range',              # Rng 无区间 API
    '每有 1 个敌方单位，获得一次 +1+1。抽 1 张牌。': 'multi_sentence',
    '造成 3 点伤害，随机分配至所有敌方目标': 'unmodelled_shape',
}
SYNTHETIC_ACCEPT = {
    '每有 1 个友方苏联空军，获得一次 +2+2': ('per_count_buff_self', 'filtered_unit_count'),
    '每有 1 个攻击力不小于 5 的敌方单位，获得一次 +1+1':
        ('per_count_buff_self', 'filtered_unit_count'),
    '每有 1 个未受伤的友方单位，使 1 个友方步兵获得一次 +1+1':
        ('per_count_buff_chosen', 'filtered_unit_count'),
    '对 1 个敌方单位造成等同于友方单位类型数 +2 的伤害':
        ('damage_scaled_by_count', 'distinct_unit_type_count'),
}


def _s1_records():
    """task-6 产物里的 S1 逐卡记录（真实数据，不手抄牌文）。"""
    records, _summary = planner.audit()
    return {record['card_id']: record for record in records}


def _unit_filter(plan_dict):
    """把计划里的 filter/asdict 还原成 `UnitFilter`（元组字段在 JSON 里是列表）。"""
    fields = dict(plan_dict['filter'])
    fields['sides'] = tuple(fields['sides'])
    fields['types'] = tuple(fields['types'])
    fields['factions'] = tuple(fields['factions'])
    return planner.UnitFilter(**fields)


class PlannerIsNotALayerTests(unittest.TestCase):
    """规划器不得成为第二条执行路径／不得写文件。"""

    def test_import_does_not_register_templates(self):
        names = [name for name, _ in PATTERNS]
        shape_names = [shape for shape, _ in planner.SHAPES]
        self.assertFalse(set(shape_names) & set(names),
                         '规划器的形状名不得是已注册模板：%s' % (set(shape_names) & set(names)))
        self.assertNotIn('scaling_program', effect_registry.state()['discovered_modules'],
                         'scaling_program 不是 effects_* 层模块，不得被注册表发现')

    def test_source_has_no_writes_outside_main(self):
        source = pathlib.Path(planner.__file__).read_text(encoding='utf-8')
        head = source.split('def main(', 1)[0]
        self.assertNotIn('write_text(', head, '规划器（main 之外）不得写文件')
        self.assertNotIn('mkdir(', head, '规划器（main 之外）不得建目录')

    def test_declared_closed_sets(self):
        self.assertEqual(planner.S1_EXPECTED, tuple(sorted(planner.S1_EXPECTED)),
                         'S1_EXPECTED 必须有序')
        self.assertEqual(len(set(planner.S1_EXPECTED)), len(planner.S1_EXPECTED))
        for kind in planner.BASIS_KINDS:
            self.assertTrue(kind)
        for kind in planner.REFUSAL_KINDS:
            self.assertTrue(kind)


class ShapeTests(unittest.TestCase):
    """真实牌文（task-6 的 S1 失败句）逐卡形状与依据。"""

    @classmethod
    def setUpClass(cls):
        cls.records = _s1_records()

    def test_every_s1_card_has_exactly_one_verdict(self):
        verdicts = {cid: record['verdict'] for cid, record in self.records.items()}
        self.assertEqual(len(verdicts), 24)
        for cid, record in self.records.items():
            self.assertIn(record['verdict'], (planner.VERDICT_SERVABLE, planner.VERDICT_REFUSED))
            if record['verdict'] == planner.VERDICT_SERVABLE:
                self.assertIsNone(record['refusal'], cid)
                self.assertIsNotNone(record['plan'], cid)
            else:
                self.assertIsNone(record['plan'], cid)
                self.assertIsNotNone(record['refusal'], cid)

    def test_pinned_plans(self):
        for cid, (shape, basis, needs_new_step) in PINNED_PLANS.items():
            record = self.records[cid]
            self.assertEqual(record['verdict'], planner.VERDICT_SERVABLE, cid)
            plan = record['plan']
            self.assertEqual(plan['shape'], shape, cid)
            self.assertEqual(plan['basis'], basis, cid)
            self.assertEqual(plan['needs_new_step'], needs_new_step, cid)
            self.assertIn(plan['basis'], planner.BASIS_KINDS, cid)
            self.assertTrue(plan['steps'], cid)
            self.assertTrue(plan['consumers'], cid)
            self.assertTrue(plan['expression'], cid)
            self.assertTrue(plan['basis_text'], cid)

    def test_pinned_refusals(self):
        for cid, kind in PINNED_REFUSALS.items():
            record = self.records[cid]
            self.assertEqual(record['verdict'], planner.VERDICT_REFUSED, cid)
            self.assertEqual(record['refusal']['kind'], kind, cid)
            self.assertIn(record['refusal']['kind'], planner.REFUSAL_KINDS, cid)
            self.assertTrue(record['refusal']['reason'].strip(), cid)
            self.assertTrue(record['refusal']['needs'].strip(), cid)

    def test_pinned_filter_details(self):
        for cid, expected in PINNED_FILTER_DETAILS.items():
            plan = self.records[cid]['plan']
            self.assertIsNotNone(plan, cid)
            for key, value in expected.items():
                self.assertEqual(plan['filter'][key], value, '%s.%s' % (cid, key))

    def test_reclassify_out_of_scaling_family(self):
        for cid, target in PINNED_RECLASSIFY.items():
            self.assertEqual(self.records[cid]['plan']['reclassify_to'], target, cid)

    def test_joint_operation_uses_the_defined_type_count_basis(self):
        """「友方单位类型数」的口径来自 effect_lang.damage_scaled.run（同一读法）且带 +1 修正。"""
        plan = self.records['joint_operation']['plan']
        self.assertEqual(plan['basis'], 'distinct_unit_type_count')
        self.assertEqual(plan['modifier'], 1)
        self.assertIn('damage_scaled.run', '；'.join(plan['consumers']))

    def test_sdf_aura_target_is_other_friendly(self):
        plan = self.records['sdf']['plan']
        self.assertEqual(plan['target'], 'aura_other_friendly')
        self.assertTrue(plan['target_filter']['exclude_source'])

    def test_synthetic_accept_shapes(self):
        for text, (shape, basis) in SYNTHETIC_ACCEPT.items():
            plan = planner.plan(text)
            self.assertIsNotNone(plan, text)
            self.assertEqual(plan.shape, shape, text)
            self.assertEqual(plan.basis, basis, text)


class RefusalTests(unittest.TestCase):
    """判不出来 → None＋原因；不得猜、不得半编译。"""

    def test_synthetic_refusals(self):
        for text, kind in SYNTHETIC_REFUSALS.items():
            self.assertIsNone(planner.plan(text), '必须拒绝：%s' % text)
            verdict = planner.evaluate(text)
            self.assertEqual(verdict.refusal.kind, kind, text)
            self.assertTrue(verdict.refusal.reason.strip(), text)
            self.assertTrue(verdict.refusal.needs.strip(), text)

    def test_plan_none_iff_refusal_present(self):
        samples = list(SYNTHETIC_REFUSALS) + list(SYNTHETIC_ACCEPT) + [
            '每有 1 个敌方单位，获得一次 +1+1', '友方回合开始时，攻击力翻倍']
        for text in samples:
            verdict = planner.evaluate(text)
            self.assertEqual(planner.plan(text) is None, verdict.refusal is not None, text)

    def test_unparseable_filter_is_refused_not_approximated(self):
        for text in ('每有 1 个“轻步兵”单位，获得一次 +1+1',      # 引号卡名
                     '每有 1 个非法国单位，获得一次 +1+1',        # 否定式
                     '每有 1 个海军牌，获得一次 +1+1'):           # 未登记词
            verdict = planner.evaluate(text)
            self.assertIsNone(planner.plan(text), text)
            self.assertEqual(verdict.refusal.kind, 'unmodelled_filter', text)

    def test_multi_sentence_is_never_half_compiled(self):
        verdict = planner.evaluate('对 1 个目标造成 0-2 点伤害')     # 单句 → 区间拒绝
        self.assertEqual(verdict.refusal.kind, 'missing_rng_range')
        verdict = planner.evaluate('每有 1 个敌方单位，获得一次 +1+1。抽 1 张牌。')
        self.assertEqual(verdict.refusal.kind, 'multi_sentence')
        self.assertIsNone(verdict.plan)


class CountingTests(unittest.TestCase):
    """`UnitFilter.count`：现场校验实现＋阵营/阵线/排除来源/限定词真的被消费。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.infantry_atk4 = '101st_airborne'        # infantry USA, atk 4
        cls.guard_infantry = '10th_guards_regiment'  # infantry Soviet, atk 2, guard
        cls.covert_infantry = '103rd_cavalry_recon'  # infantry USA, atk 3, covert
        cls.fighter = 'p38d_lightning'               # fighter USA
        cls.tank = 'maus'                            # tank Germany, atk 12
        cls.opp_guard_covert = '101st_bezhitsa'      # infantry Soviet, guard+covert
        cls.opp_bomber = 'a24_banshee'               # bomber
        cls.gs = build_state(cls.facts, {
            'self': {'cp': 10,
                     'support': [cls.infantry_atk4, cls.guard_infantry,
                                 cls.covert_infantry, cls.fighter],
                     'frontline': [cls.tank, None, None, None, None]},
            'opp': {'cp': 10, 'support': [cls.opp_guard_covert, None, None, None],
                    'frontline': [cls.opp_bomber, None, None, None, None]},
        })

    def test_opp_frontline_count(self):
        plan = _s1_records()['78th_steel_regiment']['plan']
        self.assertEqual(_unit_filter(plan).count(self.gs, 'self'), 1, '敌方前线只有 1 个单位')

    def test_opp_board_count_is_side_filtered(self):
        plan = _s1_records()['infantry_regiment_13']['plan']
        self.assertEqual(_unit_filter(plan).count(self.gs, 'self'), 2)

    def test_exclude_source_and_types(self):
        plan = _s1_records()['ruffians']['plan']
        unit_filter = _unit_filter(plan)
        self.assertEqual(unit_filter.count(self.gs, 'self'), 3, '本方步兵 3 个')
        source = self.gs.players['self'].support[0]
        self.assertEqual(unit_filter.count(self.gs, 'self', source=source), 2,
                         '"其他"必须排除来源自身')

    def test_air_filter_and_attribute_filter(self):
        air = _s1_records()['macchi_c_200']['plan']
        self.assertEqual(_unit_filter(air).count(self.gs, 'self'), 1, '本方战斗机 1 个')
        covert = _s1_records()['field_recon']['plan']
        self.assertEqual(_unit_filter(covert).count(self.gs, 'self'), 1, '本方隐蔽（covert）1 个')

    def test_qualifier_guard_and_attack_min(self):
        guard = _s1_records()['sdf']['plan']
        self.assertEqual(_unit_filter(guard).count(self.gs, 'self'), 1, '本方守护 1 个')
        attack_min = _s1_records()['m6']['plan']
        self.assertEqual(_unit_filter(attack_min).count(self.gs, 'self'), 2,
                         'atk≥4：airborne(4)＋maus(12)')

    def test_damaged_qualifier_counts_both_sides(self):
        plan = _s1_records()['counter_offensive']['plan']
        unit_filter = _unit_filter(plan)
        self.assertEqual(unit_filter.count(self.gs, 'self'), 0, '初始没有受伤单位')
        self.gs.players['self'].support[1].damage = 1
        self.gs.players['opp'].support[0].damage = 2
        self.assertEqual(unit_filter.count(self.gs, 'self'), 2, '双方受伤单位都计入')
        self.gs.players['self'].support[1].damage = 0
        self.gs.players['opp'].support[0].damage = 0

    def test_missing_checker_raises_instead_of_counting_zero(self):
        plan = _s1_records()['infantry_regiment_13']['plan']
        unit_filter = _unit_filter(plan)
        original = effect_lang._filter_ok
        effect_lang._filter_ok = None
        try:
            with self.assertRaises(planner._ParserUnavailable):
                unit_filter.count(self.gs, 'self')
        finally:
            effect_lang._filter_ok = original


class InventoryTests(unittest.TestCase):
    """逐卡清单（inventory.json 的数据源）分布被 pin 死。"""

    @classmethod
    def setUpClass(cls):
        cls.records, cls.summary = planner.audit()

    def test_summary_counts(self):
        self.assertEqual(self.summary['cards'], 24)
        self.assertEqual(self.summary['servable'], 21)
        self.assertEqual(self.summary['refused'], 3)
        self.assertEqual(self.summary['servable_existing_consumer_only'], 3)
        self.assertEqual(self.summary['servable_needs_new_step'], 18)
        self.assertEqual(self.summary['reclassify_out_of_s1'], ['rush_production'])
        self.assertEqual(self.summary['refusal_kind_counts'],
                         {'missing_ledger': 2, 'missing_rng_range': 1})

    def test_every_record_carries_measured_evidence(self):
        for record in self.records:
            self.assertIn('compile_effect_now', record['measured'])
            self.assertIn('plan_body_sentence', record['measured'])
            self.assertIn('plan_body_extracted_body', record['measured'])
            self.assertIsInstance(record['measured']['test_source_hits'], list)
            for hit in record['measured']['test_source_hits']:
                self.assertIn('loc', hit)
                self.assertIn('line', hit)
                self.assertNotIn('test_sim_scaling_program.py', hit['loc'],
                                 '本模块自己的测试不算"既有测试口径"')

    def test_basis_consumer_locations_are_real(self):
        """依据的"现有定义/消费点"必须定位到真实文件行（不是 `:?`）。"""
        for record in self.records:
            if not record['plan']:
                continue
            locations = record['plan']['basis_consumer_locations']
            self.assertTrue(locations, record['card_id'])
            for location in locations:
                self.assertNotIn(':?', location, '%s → %s' % (record['card_id'], location))

    def test_cross_layer_pins_are_reported(self):
        """跨层口径：既有层把这些卡 pin 成"拒绝/归 T8"，接线时必须同步读它们。"""
        hits = self.summary['test_source_hits']
        for cid in ('stars_stripes', 'mass_attack', 'by_the_sword', 'macchi_c_200',
                    'naval_support', 'm6', 'seagull', '133rd_ironman'):
            self.assertIn(cid, hits, cid)
            self.assertTrue(hits[cid], cid)
        # 明确核对两条读过的 pin 语义（拒绝清单/层边界），防止行号漂移后无声通过
        joined = {cid: ' '.join(hit['line'] for hit in value)
                  for cid, value in hits.items()}
        self.assertIn('不是群体伤害', joined['by_the_sword'])
        # 第 16 轮：`macchi_c_200` 的「过滤计数」已被建模（`self_buff_scaled`），
        # 它的 pin 来源从「拒绝清单」变成「正例清单」——这里断言新的 pin 语义。
        self.assertIn('self_buff_scaled', joined['macchi_c_200'])
        self.assertIn('T8', joined['seagull'])

    def test_input_is_the_task6_cluster_artifact(self):
        self.assertTrue(self.summary['input']['path'].endswith('cards.json'))
        self.assertEqual(len(self.summary['input']['sha256']), 64)


if __name__ == '__main__':
    unittest.main(verbosity=2)
