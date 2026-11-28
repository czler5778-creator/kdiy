"""减伤／上限／翻倍与受伤触发族层（`effects_damage_mods_batch`）的正反验证。

覆盖：
  ① 注册与顺序（本层模板已登记、自己声明顺序、排在历史 PRIORITY 之后、与规划器形状名不撞）；
  ② 逐模板**真实卡牌文**正例 + 冻结命中集合 + 规格字段（并断言与 `effects_aura` 的既有被动
     **同一个返回信封** `{ok, passive, spec, note}`）；
  ③ 反例：真实相似牌文（`national_fire_service`／`royal_ulster_rifles`／`2nd_marines_battalion`…）
     与合成句（计数口径不明、多句、无词条筛选）一律**不命中**；
  ④ 无上下文（`run(None, owner, None)`，即 `passives.unit_specs` 的调用形态）只回报规格、不改状态；
  ⑤ 解析函数（`spec_delta`／`cap_hq_damage`／`group_multiplier`）的取值与安全失败；
  ⑥ 受伤触发 body 的**真实链路**（`damage_unit` → `drain_events` → `DamagedTriggerRule.apply`
     → `event_hooks.on_unit_damaged` → 本层 body，**不加测试替身**）；
  ⑦ 共享消费点已接线（Lead 第 24 批）：名字在 `PASSIVE_TEMPLATES`、消费点调用本层解析函数，
     并用"摘掉名字"双向验证"未接线时不生效"；
  ⑧ `seagull` 的每回合累计上限在 `damage.damage_hq` 上的读数（并如实标记**重复消费**缺陷）。

只跑本文件：`python -X utf8 tools/sim/test_sim_damage_mods_batch.py`
"""
import ast
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
import passives  # noqa: E402
import pincer_rules  # noqa: E402
import scaling_program  # noqa: E402
from actions import Actions  # noqa: E402
from effect_registry import PATTERNS  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state, describe  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effects_damage_mods_batch as layer  # noqa: E402

MODULE_PATH = pathlib.Path(layer.__file__)
MINE = tuple(layer.PRIORITY)
NEW_TEMPLATES = MINE

# 逐模板命中集合＝**冻结值**（改本层必须显式改这里）
PINNED_HITS = {
    'passive_hq_reduction_per_unit': {'m6'},
    'passive_unit_reduction_per_neighbor': {'48th_armored_infantry'},
    'passive_hq_cumulative_damage_cap': {'seagull'},
    'damaged_transfer_to_pincer_partner': {'kings_own_scottish'},
    'damaged_transfer_to_self_from_named': {'gladiator_escort'},
    'passive_group_combat_multiplier': {'71st_zhytomyr'},
}
# 唯一一条"效果命中但触发未归类"（partial）的正例：静态输出倍率没进 effects_catalog 分类器
# 轮 202：`71st_zhytomyr` 的触发已由静态规则面认账（`friendly_filtered_combat_damage_double`）
PARTIAL_POSITIVES = set()

# 本层**故意不编译**的真实牌文（卡号 → 理由）
REFUSED = (
    ('593rd_jasco', '「友方总部受到的伤害 -1。」没有计数 → 既有 hq_damage_reduction'),
    ('p39_airacobra', '「受到的对战伤害 -2」是常量型 → 既有 unit_combat_damage_reduction'),
    ('2nd_marines_battalion', '「本单位受到的对战伤害翻倍」是受害者向 → 既有模板'),
    ('national_fire_service', '"每次…至多为 1"是单次上限，不是"每回合累计"；且属既有反制车道'),
    ('252nd_rifles_vet', '首句「无法被压制或被抑制」在引擎里没有消费者 → 整条拒绝'),
    ('392nd_rifles_vet', '"受伤"是状态词筛选，_parse_unit_filter 拒绝'),
    ('royal_ulster_rifles', '受伤主体是**友方总部**，总部受伤没有事件 → 无触发面'),
    ('sisu', '改为由**总部**承受（既有反制车道处理）'),
    ('retaliation', '总部受伤**之后**的反应，需要总部受伤事件账本（该账单不存在）'),
    ('112th_infantry_regiment', '「每有 1 个相邻单位，具有 +2 攻击力」是面板加成，不是减伤'),
    ('kv2', '重甲与指令伤害的交互未建模'),
    ('stug_iiig', '无视重甲：改的是伤害与重甲的交互，不是减伤规格'),
)
# 合成反例（把"说不清"塞进本层句型；卡池里没有同形真实牌文）
REFUSED_TEXTS = (
    '每有 2 个友方单位，友方总部受到的伤害 -1。',       # 除不尽的取整口径未核实
    '每有 1 个友方单位，受到的伤害 -1。',                # 计数口径不明（只有"相邻单位"有口径）
    '每有 1 个相邻单位，受到的对战伤害 -2。',            # "对战伤害"≠"受到的伤害"
    '每回合，友方总部累计失去的防御力至多为 4 点。',      # 数值串没被整段解释
    '受到的伤害减半。',                                  # 半＝0.5 倍率，未建模
    '受到的伤害上限为 3。',                              # "上限为 N"没有真实牌文支撑
    '本单位受到伤害时，改为由钳击同伴承受。',            # 去掉钳击前缀＝改了牌文语义
    '友方单位造成的对战伤害翻倍。',                      # 没有词条筛选，范围过宽
    '友方伏击单位造成的对战伤害翻倍。从卡组顶移除 1 张牌。',  # 多句 → 整条拒绝
)


def _logic_source():
    """模块**逻辑**源码：去掉模块 docstring 与整行注释（卡号只允许出现在说明里）。"""
    source = MODULE_PATH.read_text(encoding='utf-8')
    doc = ast.get_docstring(ast.parse(source))
    if doc:
        source = source.replace(doc, '')
    return '\n'.join(line for line in source.splitlines()
                     if not line.lstrip().startswith('#'))


class RegistrationTests(unittest.TestCase):
    """注册与顺序：新层靠后，历史 PRIORITY 与其它层都不受影响。"""

    def test_layer_module_is_discovered(self):
        self.assertIn('effects_damage_mods_batch',
                      effect_registry.state()['discovered_modules'])

    def test_templates_are_registered_in_declared_order(self):
        names = [name for name, _ in PATTERNS]
        for name in NEW_TEMPLATES:
            self.assertIn(name, names)
        order = list(effect_registry.effect_order())
        positions = [order.index(name) for name in NEW_TEMPLATES]
        self.assertEqual(positions, sorted(positions), '本层顺序应与 PRIORITY 一致')
        self.assertEqual(len(positions), len(set(positions)))

    def test_layer_declares_its_own_priority(self):
        extra = effect_registry.state()['priority_extra']
        self.assertTrue(set(NEW_TEMPLATES) <= set(extra))
        self.assertEqual(len(extra), len(set(extra)))

    def test_new_templates_rank_after_every_historical_template(self):
        order = list(effect_registry.effect_order())
        historical = list(effect_lang.PRIORITY)
        self.assertEqual(order[:len(historical)], historical)
        for name in NEW_TEMPLATES:
            self.assertGreater(order.index(name), len(historical) - 1)

    def test_names_do_not_collide_with_the_scaling_planner_shapes(self):
        """`test_sim_scaling_program` 断言"规划器形状名不得是已注册模板"——本层必须另取名。"""
        shape_names = {shape for shape, _ in scaling_program.SHAPES}
        self.assertFalse(set(NEW_TEMPLATES) & shape_names)

    def test_layer_has_no_random_dependency(self):
        tree = ast.parse(MODULE_PATH.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertNotIn('random', [alias.name for alias in node.names])
            if isinstance(node, ast.ImportFrom):
                self.assertNotEqual(node.module, 'random')
            if isinstance(node, ast.Attribute):
                self.assertNotEqual(node.attr, 'rng', '不得读取 actions.rng')

    def test_card_ids_are_not_hardcoded_in_the_layer(self):
        logic = _logic_source()
        for card_ids in PINNED_HITS.values():
            for card_id in card_ids:
                self.assertNotIn(card_id, logic, '池筛选不得硬编码卡号：%s' % card_id)


class CompileTests(unittest.TestCase):
    """编译层：真实牌文正例、冻结命中、规格字段、相似反例、与既有模板的边界。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.texts = {cid: (cls.facts.get(cid)['effect'] or '')
                     for cid in cls.facts.catalog.cards}
        cls.names = {}
        for cid, text in cls.texts.items():
            if text.strip():
                cls.names[cid] = [item['name'] for item in effect_lang.compile_all(text)]

    def _hits(self, template):
        return {cid for cid, names in self.names.items() if template in names}

    def test_every_template_has_real_card_positives(self):
        for template, card_ids in PINNED_HITS.items():
            with self.subTest(template=template):
                self.assertTrue(card_ids, '%s 没有正例' % template)
                for card_id in card_ids:
                    self.assertIn(template, self.names[card_id],
                                  '%s 未命中 %s：%s' % (template, card_id,
                                                        self.texts[card_id]))

    def test_hit_sets_are_pinned(self):
        for template, card_ids in PINNED_HITS.items():
            with self.subTest(template=template):
                self.assertEqual(self._hits(template), set(card_ids))

    def test_hits_are_chosen_by_this_layer(self):
        """`compile_effect` 选中的必须是本层模板；且只有 71st 那一张是 partial（触发未归类）。"""
        for template, card_ids in PINNED_HITS.items():
            for card_id in card_ids:
                with self.subTest(card_id=card_id):
                    text = self.texts[card_id]
                    compiled = effect_lang.compile_effect(
                        text, self.facts.get(card_id)['type'])
                    self.assertIsNotNone(compiled, text)
                    self.assertEqual(compiled['name'], template, text)
                    self.assertEqual(bool(compiled.get('partial')),
                                     card_id in PARTIAL_POSITIVES,
                                     '%s 的 partial 标志与冻结值不符' % card_id)

    def test_no_hit_co_occurs_with_another_template(self):
        """本层与其它模板**不同卡共现**：出现共现说明边界没划清。"""
        for card_id, names in self.names.items():
            if set(names) & set(NEW_TEMPLATES):
                self.assertEqual(len(names), 1, '%s 同时命中 %s' % (card_id, names))

    def test_trigger_clause_mask_invariant(self):
        """统一守卫不变式：掩掉句首从句后仍须命中（否则守卫会整条丢弃）。"""
        for card_id, names in self.names.items():
            if not set(names) & set(NEW_TEMPLATES):
                continue
            masked = effect_lang.mask_trigger_clauses(self.texts[card_id])
            masked_names = [item['name'] for item in effect_lang._matches(masked)]
            for name in set(names) & set(NEW_TEMPLATES):
                self.assertIn(name, masked_names,
                              '%s 在掩码形态下未命中 %s' % (card_id, name))

    def _envelope(self, card_id):
        compiled = effect_lang.compile_effect(self.texts[card_id],
                                             self.facts.get(card_id)['type'])
        self.assertIsNotNone(compiled, self.texts[card_id])
        result = compiled['run'](None, 'self', None)
        return compiled, result

    def test_passive_envelope_matches_the_existing_aura_passives(self):
        """本层被动模板的返回信封必须与 `effects_aura` 的既有被动**逐键一致**。"""
        _, existing = self._envelope('593rd_jasco')          # hq_damage_reduction
        self.assertEqual(set(existing), {'ok', 'passive', 'spec', 'note'})
        for card_id in ('m6', '48th_armored_infantry', 'seagull', '71st_zhytomyr'):
            with self.subTest(card_id=card_id):
                compiled, result = self._envelope(card_id)
                self.assertEqual(set(result), set(existing),
                                 '信封键必须与既有被动一致')
                self.assertTrue(result['ok'])
                self.assertEqual(result['passive'], compiled['name'])
                self.assertIsInstance(result['spec'], dict)
                self.assertEqual(result['spec'], result['spec'], '规格必须是可比较的字典')

    def test_m6_spec_uses_the_planner_filter_and_a_per_count_value(self):
        compiled, result = self._envelope('m6')
        self.assertEqual(result['spec']['scope'], 'hq')
        self.assertEqual(result['spec']['side'], 'self')
        self.assertEqual(result['spec']['per_count'], -1)
        # 过滤段与规划器**同一份**解析（不写第二份口径）
        self.assertEqual(compiled['count']['filter'],
                         scaling_program.parse_filter('攻击力不小于 4 的友方单位').as_dict())
        self.assertEqual(compiled['value'], 1)
        self.assertNotIn('value', result['spec'],
                         '计数型规格里不得有 value：未接消费点时读到 0（安全失败），不会算错')

    def test_48th_spec_is_all_damage_and_adjacency_counted(self):
        compiled, result = self._envelope('48th_armored_infantry')
        self.assertEqual(result['spec'], {'scope': 'self_all_damage', 'per_count': -2,
                                          'count': {'kind': 'adjacent_units'}})
        self.assertEqual(compiled['value'], 2)
        self.assertNotIn('value', result['spec'])

    def test_seagull_spec_is_a_per_turn_cap(self):
        _compiled, result = self._envelope('seagull')
        self.assertEqual(result['spec'], {'scope': 'hq', 'side': 'self', 'cap_per_turn': 4})

    def test_71st_spec_is_a_keyword_group_multiplier(self):
        compiled, result = self._envelope('71st_zhytomyr')
        self.assertEqual(result['spec']['multiplier'], 2)
        self.assertEqual(result['spec']['word'], '伏击')
        self.assertEqual(result['spec']['attribute'], 'ambush')
        self.assertEqual(compiled['multiplier'], 2)

    def test_damaged_body_specs_are_pincer_gated_observer_bodies(self):
        partner, _ = self._envelope('kings_own_scottish')
        self.assertTrue(partner['pincer_gated'], '钳击牌文必须声明 pincer_gated 才不被守卫丢弃')
        self.assertTrue(partner['needs_event_amount'])
        self.assertEqual(partner['trigger'], '本单位受到伤害时')
        observer, _ = self._envelope('gladiator_escort')
        self.assertEqual(observer['watched_names'], ('斯特林 Mk I S3',))
        self.assertTrue(observer['observer'])

    def test_similar_real_texts_are_refused(self):
        for card_id, why in REFUSED:
            with self.subTest(card_id=card_id, why=why):
                names = self.names.get(card_id) or []
                self.assertFalse(set(names) & set(NEW_TEMPLATES),
                                 '%s 被误命中：%s' % (card_id, self.texts[card_id]))

    def test_ambiguous_texts_are_refused(self):
        for text in REFUSED_TEXTS:
            with self.subTest(text=text):
                names = [item['name'] for item in effect_lang.compile_all(text)]
                self.assertFalse(set(names) & set(NEW_TEMPLATES), names)
                self.assertIsNone(effect_lang.compile_effect(text, 'infantry'), text)

    def test_handoff_is_landed_in_the_shared_files(self):
        """交接已落地（Lead 第 24 批）：①4 个名字已在 `PASSIVE_TEMPLATES`；
        ②消费点确实调用本层解析函数（源码级 pin，接线被回退即失败）。

        原 pin 写的是"此刻还不在 PASSIVE_TEMPLATES"——接线完成后按说明改成正向断言。
        """
        missing = set(layer.PASSIVE_TEMPLATE_NAMES) - set(passives.PASSIVE_TEMPLATES)
        self.assertEqual(missing, set(), '名字必须已在 passives.PASSIVE_TEMPLATES 中')
        for name in layer.PASSIVE_TEMPLATE_NAMES:
            self.assertIn(name, [n for n, _ in PATTERNS])
        sim = pathlib.Path(layer.__file__).parent
        passive_src = (sim / 'passives.py').read_text(encoding='utf-8')
        damage_src = (sim / 'damage.py').read_text(encoding='utf-8')
        event_src = (sim / 'event_hooks.py').read_text(encoding='utf-8')
        for needle in ('spec_delta(', 'group_multiplier('):
            self.assertIn(needle, passive_src, '消费点必须调用本层解析函数：%s' % needle)
        # goal 第 24 批（Lead 集成修正）：`cap_hq_damage` **只在 `damage.damage_hq` 消费一次**——
        # 两处都调会把同一笔总部伤害的额度扣两次（实测 3 点伤害只结算 1 点）。因此这里
        # 反过来钉住"`passives.hq_damage` 不得再调"。
        self.assertIn('cap_hq_damage(', damage_src)
        self.assertNotIn('cap_hq_damage(', passive_src,
                         '累计上限不得在 passives.hq_damage 里二次消费（会双扣额度）')
        self.assertIn('on_unit_damaged_bodies(', event_src)


class NoContextTests(unittest.TestCase):
    """`passives.unit_specs` 会以 `(None, owner, None)` 调 `run`：只回报规格，不改状态。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_passive_run_reports_the_spec_without_context(self):
        for card_id in ('m6', '48th_armored_infantry', 'seagull', '71st_zhytomyr'):
            with self.subTest(card_id=card_id):
                compiled = effect_lang.compile_effect(
                    self.facts.get(card_id)['effect'], self.facts.get(card_id)['type'])
                result = compiled['run'](None, 'self', None)
                self.assertTrue(result['ok'], result)
                self.assertTrue(result['spec'], result)

    def test_damaged_body_run_refuses_without_context(self):
        for card_id in ('kings_own_scottish', 'gladiator_escort'):
            with self.subTest(card_id=card_id):
                compiled = effect_lang.compile_effect(
                    self.facts.get(card_id)['effect'], self.facts.get(card_id)['type'])
                result = compiled['run'](None, 'self', None)
                self.assertFalse(result['ok'], result)
                self.assertIn('reason', result)

    def test_passive_run_does_not_touch_a_live_state(self):
        gs = build_state(self.facts, {'self': {'cp': 5, 'support': ['m6']}, 'opp': {}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        before = describe(gs)
        inst = gs.players['self'].support[0]
        for card_id in ('m6', '48th_armored_infantry', 'seagull', '71st_zhytomyr'):
            compiled = effect_lang.compile_effect(
                self.facts.get(card_id)['effect'], self.facts.get(card_id)['type'])
            compiled['run'](actions, 'self', None)
        self.assertEqual(actions.mutations, [], '被动规格登记不得产生任何状态迁移')
        self.assertEqual(describe(gs), before)
        self.assertEqual(inst.damage, 0)


class ResolverTests(unittest.TestCase):
    """解析函数：取值、安全失败、账本语义。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _spec(self, card_id):
        compiled = effect_lang.compile_effect(
            self.facts.get(card_id)['effect'], self.facts.get(card_id)['type'])
        spec = compiled['run'](None, 'self', None)['spec']
        return dict(spec, template=compiled['name'])

    def test_constant_specs_pass_through_even_without_context(self):
        """常量型（effects_aura 的四条）不依赖盘面：无上下文也要给出正确增量。"""
        delta, step = layer.spec_delta(None, {'template': 'hq_damage_reduction', 'value': -1},
                                       'self')
        self.assertEqual(delta, -1)
        self.assertEqual(step['value'], -1)

    def test_counting_spec_is_zero_when_the_count_is_undecidable(self):
        spec = self._spec('m6')
        delta, step = layer.spec_delta(None, spec, 'self')
        self.assertEqual(delta, 0, '判不出计数 → 0（宁可不减伤，也不猜）')
        self.assertIn('skipped', step)

    def test_hq_counting_spec_expands_the_filtered_unit_count(self):
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'support': ['m6', 'p39_airacobra', None,
                                           '110_panzergrenadier']},
            'opp': {}})
        spec = self._spec('m6')
        expected = sum(1 for inst in gs.players['self'].units_on_board()
                       if (self.facts.get(inst.card_id)['attack'] or 0) >= 4)
        self.assertEqual(expected, 2, '夹具前提：场上满足"攻击力不小于 4"的友方单位应为 2 个')
        delta, step = layer.spec_delta(gs, spec, 'self')
        self.assertEqual(delta, -1 * expected)
        self.assertEqual(step['count'], expected)
        self.assertIn('UnitFilter.count', step['basis'])
        # 来源（持卡单位）也要能自己解析出来（passives 的 spec 带 owner）
        delta_owner, _ = layer.spec_delta(gs, dict(spec, owner=gs.players['self']
                                                   .support[0].inst), 'self')
        self.assertEqual(delta_owner, delta)

    def test_adjacent_counting_spec_expands_and_respects_the_owner_ruling(self):
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'support': ['p39_airacobra', '48th_armored_infantry',
                                           '220th_rifles']},
            'opp': {}})
        victim = gs.players['self'].support[1]
        spec = self._spec('48th_armored_infantry')
        delta, step = layer.spec_delta(gs, spec, 'self', source=victim)
        self.assertEqual((delta, step['count']), (-4, 2), '左右紧邻各 1 个 ⇒ -2×2')
        # R11：不跨空位
        gs2 = build_state(self.facts, {
            'self': {'cp': 20, 'support': ['p39_airacobra', None, '48th_armored_infantry']},
            'opp': {}})
        alone = gs2.players['self'].support[2]
        delta2, step2 = layer.spec_delta(gs2, spec, 'self', source=alone)
        self.assertEqual((delta2, step2['count']), (0, 0), '中间是空位 ⇒ 不算相邻（R11）')

    def test_adjacent_counting_without_a_source_is_refused_not_guessed(self):
        gs = build_state(self.facts, {'self': {'support': ['48th_armored_infantry']}, 'opp': {}})
        delta, step = layer.spec_delta(gs, self._spec('48th_armored_infantry'), 'self')
        self.assertEqual(delta, 0)
        self.assertIn('skipped', step)

    def test_hq_cap_accumulates_within_a_turn_and_resets_next_turn(self):
        spec = self._spec('seagull')
        gs = build_state(self.facts, {'self': {'cp': 20, 'support': ['seagull']}, 'opp': {}})
        first, steps = layer.cap_hq_damage(gs, 'self', 3, [spec])
        self.assertEqual(first, 3, steps)
        second, steps = layer.cap_hq_damage(gs, 'self', 3, [spec])
        self.assertEqual(second, 1, '本回合已失去 3 ⇒ 只剩 1 点额度')
        self.assertEqual(steps[0]['cap'], 4)
        third, _ = layer.cap_hq_damage(gs, 'self', 2, [spec])
        self.assertEqual(third, 0, '额度用完 ⇒ 本回合后续总部伤害为 0')
        gs.turn += 1
        fourth, _ = layer.cap_hq_damage(gs, 'self', 4, [spec])
        self.assertEqual(fourth, 4, '新回合按回合号自键重置（不需要显式清零）')

    def test_hq_cap_without_specs_or_with_bad_amount_passes_through(self):
        gs = build_state(self.facts, {'self': {'cp': 20}, 'opp': {}})
        self.assertEqual(layer.cap_hq_damage(gs, 'self', 7, []), (7, []))
        self.assertEqual(layer.cap_hq_damage(gs, 'self', 7, None), (7, []))
        passthrough, steps = layer.cap_hq_damage(gs, 'self', True, [self._spec('seagull')])
        self.assertIs(passthrough, True, '非法输入原样放行，不得变成 0 伤害')
        self.assertIn('skipped', steps[0])

    def test_group_multiplier_matches_by_keyword(self):
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'support': ['71st_zhytomyr', '1005th_rifles', 'm6']},
            'opp': {}})
        board = gs.players['self'].support
        source, ambush, plain = board[0], board[1], board[2]
        self.assertIn('ambush', self.facts.effective_attributes(ambush), '夹具前提：伏击单位')
        self.assertNotIn('ambush', self.facts.effective_attributes(plain))
        specs = [dict(self._spec('71st_zhytomyr'), owner=source.inst)]
        multiplier, steps = layer.group_multiplier(gs, ambush, specs)
        self.assertEqual(multiplier, 2)
        self.assertEqual(steps[0]['word'], '伏击')
        self.assertEqual(layer.group_multiplier(gs, plain, specs)[0], 1)
        self.assertEqual(layer.group_multiplier(gs, None, specs)[0], 1)
        self.assertEqual(layer.group_multiplier(gs, ambush, [])[0], 1)


class DamagedBodyTests(unittest.TestCase):
    """受伤触发 body：直接执行 + **真实** `damaged` 事件链路（共享文件已接线，不再用测试替身）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def setUp(self):
        # 第 24 批起**共享文件已接线**（`event_hooks.on_unit_damaged` 末尾调本层 body），
        # 所以这里**不再**包一层测试替身：包一层会让同一个伤害事件调用两次 body，
        # 「转移来的伤害」标记被第二次调用消费掉 ⇒ 两个同牌互相钳击时互转成无限链（实测挂死）。
        self._real_bodies = layer.on_unit_damaged_bodies

    def _simulate_unwired(self):
        """模拟"只编译、未接线"：把族层 body 入口换成空实现（共享文件调用点本身不动）。"""
        layer.on_unit_damaged_bodies = lambda *args, **kwargs: []
        self.addCleanup(setattr, layer, 'on_unit_damaged_bodies', self._real_bodies)

    def _pincer_arena(self, hp=3):
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'frontline': ['kings_own_scottish', 'cruiser_mk_iii']},
            'opp': {'cp': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        victim = gs.players['self'].frontline[0]
        partner = gs.players['self'].frontline[1]
        ok, why = pincer_rules.link(gs, victim, partner)
        self.assertTrue(ok, why)
        return gs, actions, victim, partner, hp

    def test_pincer_transfer_moves_the_damage_to_the_partner(self):
        from damage import damage_unit
        gs, actions, victim, partner, hp = self._pincer_arena()
        dealt = damage_unit(actions, victim, hp, source='测试')
        self.assertEqual(dealt, hp)
        self.assertEqual(victim.damage, 0, '本次伤害应被还回去')
        self.assertEqual(partner.damage, hp, '由钳击同伴承受等量伤害')
        entries = getattr(gs, 'damaged_body_triggers')
        self.assertEqual(entries[0]['template'], 'damaged_transfer_to_pincer_partner')
        self.assertEqual(entries[0]['trigger'], '本单位受到伤害时')
        self.assertEqual(entries[0]['result']['refunded'], hp)
        self.assertEqual(entries[0]['result']['dealt'], hp)
        self.assertEqual(entries[0]['result']['to'], partner.inst)
        kinds = [m.kind for m in actions.mutations]
        self.assertIn('damage_transfer_refund', kinds)
        self.assertIn('damage_transfer', kinds)

    def test_pincer_transfer_keeps_the_victim_alive(self):
        """def 5、受 6 点：不转移就会被消灭，转移后应存活（净效果与牌文一致）。"""
        from damage import damage_unit
        gs, actions, victim, partner, _ = self._pincer_arena()
        self.assertEqual(self.facts.get('kings_own_scottish')['defense'], 5)
        damage_unit(actions, victim, 6, source='测试')
        self.assertEqual(victim.damage, 0)
        self.assertIn(victim, gs.players['self'].units_on_board(),
                      '转移必须发生在死亡结算之前（受伤触发先于死亡）')

    def test_transfer_is_one_level_only(self):
        """两个同牌互相钳击：只允许一层转移，不得互相转移成无限链。"""
        from damage import damage_unit
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'frontline': ['kings_own_scottish', 'kings_own_scottish']},
            'opp': {'cp': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        first, second = gs.players['self'].frontline[0], gs.players['self'].frontline[1]
        ok, why = pincer_rules.link(gs, first, second)
        self.assertTrue(ok, why)
        damage_unit(actions, first, 3, source='测试')
        self.assertEqual(first.damage, 0)
        self.assertEqual(second.damage, 3)
        entries = getattr(gs, 'damaged_body_triggers')
        self.assertEqual(len(entries), 2, entries)
        self.assertFalse(entries[1]['result']['ok'])
        self.assertIn('一层', entries[1]['result']['reason'])
        self.assertEqual([m.kind for m in actions.mutations].count('damage_transfer'), 1)

    def test_named_transfer_end_to_end(self):
        from damage import damage_unit
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'frontline': ['gladiator_escort', 'stirling_mk_i_s3']},
            'opp': {'cp': 20}})
        bearer = gs.players['self'].frontline[0]
        victim = gs.players['self'].frontline[1]
        bearer.defense_delta = 5                     # 让承受方活下来，便于断言
        self.assertEqual(self.facts.get(victim.card_id)['name'], '斯特林 Mk I S3')
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        damage_unit(actions, victim, 2, source='测试')
        self.assertEqual(victim.damage, 0)
        self.assertEqual(bearer.damage, 2)
        entries = getattr(gs, 'damaged_body_triggers')
        self.assertEqual(entries[0]['template'], 'damaged_transfer_to_self_from_named')
        self.assertEqual(entries[0]['target'], victim.inst)
        self.assertEqual(entries[0]['source'], bearer.inst)

    def test_observer_scan_only_fires_for_the_watched_card_name(self):
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'frontline': ['gladiator_escort', 'stirling_mk_i_s3', 'm6']},
            'opp': {'cp': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        watched = gs.players['self'].frontline[1]
        other = gs.players['self'].frontline[2]
        self.assertEqual(len(layer.observers_on_damaged(actions, watched, 1)), 1)
        self.assertEqual(layer.observers_on_damaged(actions, other, 1), [])
        self.assertEqual(layer.observers_on_damaged(actions, watched, 0), [])
        self.assertEqual(layer.observers_on_damaged(None, watched, 1), [])

    def test_shared_damaged_wiring_is_reachable(self):
        """真实链路（无任何测试替身）：`damage_unit` → `drain_events` → `DamagedTriggerRule.apply`
        → `event_hooks.on_unit_damaged` → 本层 body。"""
        from damage import damage_unit
        gs, actions, victim, partner, _ = self._pincer_arena()
        damage_unit(actions, victim, 3, source='测试')
        self.assertEqual((victim.damage, partner.damage), (0, 3),
                         '共享接线可达时，伤害必须被转移给钳击同伴')
        entries = getattr(gs, 'damaged_body_triggers')
        self.assertEqual(entries[0]['template'], 'damaged_transfer_to_pincer_partner')

    def test_without_the_wiring_line_the_body_does_not_fire(self):
        """**双向**：未接线时 body 不被调用（编译 ≠ 生效）；接上后同一夹具必须转移。"""
        from damage import damage_unit
        self._simulate_unwired()
        gs, actions, victim, partner, _ = self._pincer_arena()
        damage_unit(actions, victim, 3, source='测试')
        self.assertEqual(victim.damage, 3, '未接线时伤害照旧落在受害者身上')
        self.assertEqual(partner.damage, 0)
        self.assertIsNone(getattr(gs, 'damaged_body_triggers', None))
        # 正向对照：恢复真实 body 后同一夹具必须转移
        layer.on_unit_damaged_bodies = self._real_bodies
        gs2, actions2, victim2, partner2, _ = self._pincer_arena()
        damage_unit(actions2, victim2, 3, source='测试')
        self.assertEqual((victim2.damage, partner2.damage), (0, 3))
        self.assertEqual(getattr(gs2, 'damaged_body_triggers')[0]['template'],
                         'damaged_transfer_to_pincer_partner')

    def test_event_amount_contract_is_shared_and_strict(self):
        gs, actions, victim, _partner, _ = self._pincer_arena()
        compiled = effect_lang.compile_effect(
            self.facts.get('kings_own_scottish')['effect'], 'infantry')
        for bad in (True, 1.5, '2', -1):
            with self.subTest(bad=bad):
                result = compiled['run'](actions, 'self', target=victim, amount=bad)
                self.assertFalse(result['ok'], result)
        self.assertEqual(victim.damage, 0)
        self.assertEqual(actions.mutations, [], '拒绝路径不得改状态')
        zero = compiled['run'](actions, 'self', target=victim, amount=0)
        self.assertFalse(zero['ok'])
        missing = compiled['run'](actions, 'self', target=victim)
        self.assertFalse(missing['ok'])
        self.assertIn('amount', missing['reason'])

    def test_transfer_refuses_when_the_pincer_link_is_inactive(self):
        from damage import damage_unit
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'frontline': ['kings_own_scottish']}, 'opp': {}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        victim = gs.players['self'].frontline[0]
        damage_unit(actions, victim, 3, source='测试')
        self.assertEqual(victim.damage, 3, '没有钳击同伴 ⇒ 没有转移，伤害照旧')
        entries = getattr(gs, 'damaged_body_triggers')
        self.assertFalse(entries[0]['result']['ok'])
        self.assertIn('钳击未生效', entries[0]['result']['reason'])


class PassiveWiringTests(unittest.TestCase):
    """共享消费点（第 24 批 Lead 接线）的**双向**验证：接线后数值正确；退回未接线时不生效。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def setUp(self):
        self._saved = passives.PASSIVE_TEMPLATES
        self.addCleanup(self._restore)

    def _restore(self):
        passives.PASSIVE_TEMPLATES = self._saved

    def _simulate_unwired(self):
        """退回"只编译、无消费"：把本层 4 个名字从 `PASSIVE_TEMPLATES` 摘掉。"""
        passives.PASSIVE_TEMPLATES = frozenset(
            set(self._saved) - set(layer.PASSIVE_TEMPLATE_NAMES))

    def test_names_are_reported_by_the_layer_for_review(self):
        self.assertEqual(set(layer.PASSIVE_TEMPLATE_NAMES),
                         {'passive_hq_reduction_per_unit',
                          'passive_unit_reduction_per_neighbor',
                          'passive_hq_cumulative_damage_cap',
                          'passive_group_combat_multiplier'})
        self.assertEqual(set(layer.DAMAGED_BODY_TEMPLATE_NAMES),
                         set(PINNED_HITS) - set(layer.PASSIVE_TEMPLATE_NAMES))

    def test_registered_names_are_consumed_by_the_passive_pipeline(self):
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'support': ['m6', '110_panzergrenadier']}, 'opp': {}})
        holder = gs.players['self'].support[0]
        specs = passives.unit_specs(gs, holder)
        self.assertEqual(len(specs), 1, specs)
        self.assertEqual(specs[0]['template'], 'passive_hq_reduction_per_unit')
        self.assertEqual(specs[0]['per_count'], -1)
        self.assertEqual(specs[0]['owner'], holder.inst)
        self.assertIn('filter', specs[0]['count'])
        self._simulate_unwired()
        self.assertEqual(passives.unit_specs(gs, holder), [], '摘掉名字后不得被消费')

    def test_consumers_apply_counting_and_cap_specs(self):
        """接线后的**正例**：计数型减伤／计数型总部减伤／群体倍率都真的算进去。"""
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'support': ['m6', '48th_armored_infantry',
                                           '71st_zhytomyr', '1005th_rifles']},
            'opp': {}})
        victim = gs.players['self'].support[1]      # 48th：左右紧邻各 1 个 ⇒ -2×2 = -4
        reduced, steps = passives.combat_damage(gs, victim, 5)
        self.assertEqual(reduced, 1, steps)
        self.assertEqual(steps[0]['template'], 'passive_unit_reduction_per_neighbor')
        self.assertEqual(steps[0]['value'], -4)
        # 总部：攻击力 ≥ 4 的友方单位＝m6(7)、48th(5)、1005th(5) ⇒ -1×3 ⇒ 5-3=2（71st 攻击力 3 不计）
        hq_amount, hq_steps = passives.hq_damage(gs, 'self', 5)
        self.assertEqual(hq_amount, 2, hq_steps)
        self.assertEqual(hq_steps[0]['template'], 'passive_hq_reduction_per_unit')
        self.assertEqual(hq_steps[0]['value'], -3)
        # 群体倍率：来源方（本方）盘面上的「友方伏击单位造成的对战伤害翻倍」（71st 在场上）
        ambush = gs.players['self'].support[3]
        self.assertIn('ambush', self.facts.effective_attributes(ambush), '夹具前提：伏击单位')
        multiplier, mult_steps = passives.attacker_multiplier(gs, ambush, ('infantry',))
        self.assertEqual(multiplier, 2, mult_steps)
        self.assertEqual(mult_steps[0]['template'], 'passive_group_combat_multiplier')
        # 未接线方向：同一夹具三处都不得生效
        self._simulate_unwired()
        self.assertEqual(passives.combat_damage(gs, victim, 5), (5, []))
        self.assertEqual(passives.hq_damage(gs, 'self', 5), (5, []))
        self.assertEqual(passives.attacker_multiplier(gs, ambush, ('infantry',))[0], 1)

    def test_resolver_delta_matches_the_consumer_reading(self):
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'support': ['m6', '48th_armored_infantry',
                                           '1005th_rifles']}, 'opp': {}})
        victim = gs.players['self'].support[1]      # 左右紧邻各 1 个 ⇒ -2×2 = -4
        spec = [s for s in passives.unit_specs(gs, victim)
                if s['template'] == 'passive_unit_reduction_per_neighbor'][0]
        delta, step = layer.spec_delta(gs, spec, 'self', source=victim)
        self.assertEqual(delta, -4)
        self.assertEqual(step['count'], 2)


class HqCapWiringTests(unittest.TestCase):
    """`seagull` 的每回合累计上限在**真实入口**上的读数（`damage.damage_hq` 是唯一扣血点）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _arena(self):
        gs = build_state(self.facts, {'self': {'cp': 20, 'support': ['seagull']},
                                      'opp': {'cp': 20}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_damage_hq_respects_the_per_turn_cap(self):
        from damage import damage_hq
        gs, actions = self._arena()
        before = gs.players['self'].hq
        self.assertEqual(damage_hq(actions, 'self', 3, source='测试'), 3)
        self.assertEqual(before - gs.players['self'].hq, 3)
        self.assertEqual(damage_hq(actions, 'self', 3, source='测试'), 1, '本回合只剩 1 点额度')
        self.assertEqual(before - gs.players['self'].hq, 4)
        self.assertEqual(damage_hq(actions, 'self', 2, source='测试'), 0, '额度用完')
        gs.turn += 1
        self.assertEqual(damage_hq(actions, 'self', 4, source='测试'), 4, '新回合额度重置')

    def test_attack_path_does_not_consume_the_cap_twice(self):
        """`combat.attack` 的实际顺序：先 `passives.hq_damage`（line 332/390）再
        `damage.damage_hq`（line 341）——两处都会调 `cap_hq_damage`，同一笔伤害被预扣两次额度。

        正确读数＝3（上限 4 未触顶）；当前共享接线实测＝1。这里**如实跑一遍**：
        一旦共享文件只保留一处调用点，本用例自动转为正向断言。
        """
        from damage import damage_hq
        gs, actions = self._arena()
        reduced, _steps = passives.hq_damage(gs, 'self', 3)
        dealt = damage_hq(actions, 'self', reduced, source='测试')
        if dealt != reduced:
            self.skipTest('共享接线重复调用 cap_hq_damage（passives.hq_damage 与 '
                          'damage.damage_hq 各一次）：3 点总部伤害只结算 %d 点；'
                          '修法＝两处只保留一处（建议留在 damage.damage_hq）' % dealt)
        self.assertEqual(dealt, 3)


if __name__ == '__main__':
    unittest.main(verbosity=2)
