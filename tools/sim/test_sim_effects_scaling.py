"""缩放层（effects_scaling.py）的编译、拒绝与执行回归。

口径（与项目治理规则一致）：
  · 每条模板都要有**真实牌文正例**（从卡池按卡号取，不手抄）与**真实牌文反例**；
    反例优先用**不含计数／缩放的静态光环**（T7 边界）与"同触发同依据但结算不同"的真实牌文；
  · 缩放依据只允许已建模的三种（行动花费／场上所有卡牌数／剩余指挥点）：其余句式必须留在
    "未命中"（拒绝清单逐卡可核对）；
  · 需要目标的模板：`run(target=None)` 必须返回 `{'ok': False}` 而不是抛异常；
  · 本层不得改变任何既有牌选中的模板（逐卡漂移守卫，且正向 pin 出**恰好**变化的 3 张牌）；
  · 本层不得用 Python 全局 random（三条模板都不涉及随机；随机必须走 actions.rng）；
  · 本层不得出现"只在触发从句里命中"的匹配（否则 receipt_effect_coverage.py 的
    `guard_only_drops_trigger_hits` 自检会失败——它的白名单只含历史模板）。
跑：python -X utf8 test_sim_effects_scaling.py
"""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effects_scaling as layer  # noqa: E402
from actions import Actions  # noqa: E402
from effect_lang import compile_all, compile_effect  # noqa: E402
from effect_registry import PATTERNS, effect_order, state  # noqa: E402
from facts import CardFacts, SUPPORT  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

MINE = layer.PRIORITY

# 逐模板真实牌文正例（卡号 → 文本从卡池取；命中集合在 test_hit_sets_are_pinned 里冻结）
POSITIVES = {
    'buff_self_by_deployed_action_cost': ('1st_cavalry_troop',),
    'damage_all_by_action_cost': ('rasputitsa',),
    'buff_self_by_spent_cp': ('12th_infantry_regiment',),
    # 第 16 轮新增：计数缩放（「每有 1 个<筛选>单位，获得一次 +N+M」）
    'self_buff_scaled': ('infantry_regiment_13', 'ruffians', 'macchi_c_200',
                         '78th_steel_regiment'),
}

# 反例 A：**不含计数／缩放的静态光环**（＝T7 的边界；本层连匹配都不匹配）
STATIC_AURAS = ('type_92_105mm_field_gun',   # 所有友方步兵具有 +1 攻击力。
                'p38d_lightning',            # 所有友方轰炸机具有 +2 攻击力。
                'close_combat')              # 使所有友方步兵具有 +3 攻击力，直到回合结束。

# 反例 B：含**计数**的静态光环（属本层范围但依据未建模 → 拒绝，不得近似成"场上卡牌数"）
COUNTED_AURAS = ('sdf',                       # 每有 1 个友方守护单位，其他友方单位具有 +1 攻击力。
                 '112th_infantry_regiment',   # 每有 1 个相邻单位，具有 +2 攻击力。
                 '220th_rifles')              # 每有 1 个受伤单位，具有 +2 攻击力。

# 逐模板反例：相似但结算不同的真实牌文，必须**不**被本层模板命中
NEGATIVES = {
    # 同触发同依据但结算在总部（历史 hq_defense_scaled）／缩放依据是剩余指挥点且结算是伤害
    'buff_self_by_deployed_action_cost': STATIC_AURAS + (
        '8e_marocains', 'a24_banshee', 'rasputitsa', '12th_infantry_regiment'),
    # 固定值群体伤害／单体伤害／自身固定 +A+B
    'damage_all_by_action_cost': STATIC_AURAS + (
        'bomber_mafia', 'a24_banshee', 'pontoon_bridge', '1st_cavalry_troop'),
    # 固定值自身 +A+B／静态光环／同触发但作用在总部
    'buff_self_by_spent_cp': STATIC_AURAS + (
        'pontoon_bridge', '1st_cavalry_troop', '8e_marocains'),
    # 计数缩放的逐模板反例：**静态**计数光环（sdf／112th／220th）与固定值自身 +A+B
    'self_buff_scaled': STATIC_AURAS + COUNTED_AURAS + (
        '12th_infantry_regiment', 'pontoon_bridge'),
}

# 本层**故意不编译**的真实牌文（卡号 → 理由）；拒绝同样要可核对
REFUSED = (
    ('132nd_omsk', '依据＝"对战词条数不小于 2 的友方单位数"：卡池无"对战词条"字段／计数语义'),
    ('48th_armored_infantry', '"相邻单位数"是位置计数；"受到的伤害 -2"是被动减伤（战斗层）'),
    ('158th_bushmasters', '依据＝"修复数值"（修复事件量）未建模，且需事件携带修复量＋随机分配'),
    ('sustained_pressure', '依据＝"本回合单位行动花费的指挥点数"（回合累计量）≠ 剩余指挥点'),
    ('women_at_work', '"选择手中 1 张美国单位"需要手牌输入通道＋手牌范围／阵营过滤（均未建模）'),
    ('182_landwehr_vet', '同一依据"行动花费"，但需行动事件携带行动费＋指挥点获取的合并口径（留待下批）'),
    ('sdf', '含计数的静态光环：过滤计数口径未建模'),
    ('112th_infantry_regiment', '相邻位置计数未建模'),
    ('220th_rifles', '"受伤单位"过滤计数未建模'),
    ('26th_infantry_regiment', '相邻位置计数未建模'),
)

# 与既有模板重叠的牌：必须仍归既有模板，不得被本层抢走
CONTROLS = {
    '8e_marocains': 'hq_defense_scaled',       # 其他友方单位部署时，使友方总部获得等同于其行动花费的防御力。
    'long_range_recon': 'hq_defense_scaled',   # 使友方总部获得等同于场上所有卡牌数的防御力。
    'a24_banshee': 'damage_scaled_unit',       # 部署：对 1 个敌方单位造成等同于友方剩余指挥点数的伤害。
}


# goal round 63: these 12 cards are the INTENDED consequence of the first-sentence preference
# (winner required a target but the first sentence's template does not => the card was unplayable).
INTENDED_FIRST_SENTENCE_20261017 = ['audacity', 'gordon_highlanders', 'hull_down', 'ijn_akagi', 'imperial_weapon_no_2', 'iron_division', 'jet_prototype', 'kings_african_rifles', 'maus', 'mobile_defense', 'the_silent_seventh', 'the_white_death']


class _OpCostNone:
    """测试替身：把某张卡的 operation_cost 伪造成"未记录"，其余委托真实 facts。

    卡池里所有单位的 operation_cost 都是 int（已核对），所以"没有官方行动费记录"这条
    拒绝分支只能用替身覆盖，不能靠真实卡 —— 如实标注。
    """

    def __init__(self, real, card_id):
        self._real = real
        self._card_id = card_id

    def get(self, card_id):
        row = dict(self._real.get(card_id))
        if card_id == self._card_id:
            row['operation_cost'] = None
        return row

    def is_unit(self, card_id):
        return self._real.is_unit(card_id)

    def __getattr__(self, name):
        return getattr(self._real, name)


class RegistrationTests(unittest.TestCase):
    """注册与顺序：新层靠后，且不改动拆分守卫的 priority_extra（只补自己的三条）。"""

    def test_layer_module_is_discovered(self):
        self.assertIn('effects_scaling', state()['discovered_modules'])

    def test_templates_are_registered_in_declared_order(self):
        names = [name for name, _ in PATTERNS]
        for name in MINE:
            self.assertIn(name, names)
        order = list(effect_order())
        positions = [order.index(name) for name in MINE]
        self.assertEqual(positions, sorted(positions),
                         '本层模板的择优顺序应与 PRIORITY 一致：%s' % (MINE,))
        self.assertEqual(len(positions), len(set(positions)))

    def test_layer_declares_its_own_priority(self):
        extra = state()['priority_extra']
        self.assertTrue(set(MINE) <= set(extra), '本层顺序必须交给注册表声明')
        self.assertEqual(len(extra), len(set(extra)))
        self.assertTrue(set(extra) <= set(state()['names']))
        order = list(effect_order())
        head_last = max(order.index(name) for name in effect_lang.PRIORITY)
        for name in MINE:
            self.assertGreater(order.index(name), head_last,
                               '新模板必须排在历史 PRIORITY 之后')

    def test_layer_source_has_no_global_randomness(self):
        source = pathlib.Path(layer.__file__).read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'^\s*(?:import random|from random import)', source, re.M))
        self.assertNotIn('random.', source,
                         '本层不得用 Python 全局 random（本层三条模板都不涉及随机）')


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def text(self, card_id):
        text = self.facts.get(card_id)['effect'] or ''
        self.assertTrue(text.strip(), '%s 牌文为空（卡池版本变了？）' % card_id)
        return text

    def names(self, text):
        return [item['name'] for item in compile_all(text)]

    def test_positives_are_real_cards_and_choose_our_template(self):
        for template, card_ids in POSITIVES.items():
            for card_id in card_ids:
                with self.subTest(template=template, card=card_id):
                    text = self.text(card_id)
                    self.assertIn(template, self.names(text), text)
                    self.assertEqual(compile_effect(text)['name'], template, text)

    def test_positive_cards_are_single_effect_after_this_layer(self):
        for card_id in [cid for ids in POSITIVES.values() for cid in ids]:
            with self.subTest(card=card_id):
                self.assertEqual(len(self.names(self.text(card_id))), 1)

    def test_hit_sets_are_pinned_to_real_cards(self):
        got = {name: set() for name in MINE}
        for card_id in self.facts.catalog.cards:
            for item in self.names(self.facts.get(card_id)['effect'] or ''):
                if item in got:
                    got[item].add(card_id)
        self.assertEqual(got, {name: set(ids) for name, ids in POSITIVES.items()},
                         '本层命中集合变化必须显式确认（牌文或模板变了）')

    def test_requires_target_flags(self):
        for card_id in [cid for ids in POSITIVES.values() for cid in ids]:
            with self.subTest(card=card_id):
                self.assertFalse(compile_effect(self.text(card_id))['requires_target'])

    def test_event_driven_template_declares_its_event_subject(self):
        """事件位缩放（"其行动花费"里的"其"）必须显式声明，不能靠调用方猜。"""
        compiled = compile_effect(self.text('1st_cavalry_troop'))
        self.assertEqual(compiled['requires_event_subject'], 'deployed')
        self.assertIn('友方单位部署时', compiled['trigger_clause'])

    def test_event_driven_template_refuses_when_trigger_parser_is_missing(self):
        """触发从句解析器不可用时拒绝编译（不得退化成"看不见触发就当没有触发"）。"""
        builder = dict(PATTERNS)['buff_self_by_deployed_action_cost']
        text = self.text('1st_cavalry_troop')
        real = effect_lang.extract_trigger_clause
        effect_lang.extract_trigger_clause = None
        try:
            self.assertIsNone(builder(None, None, text, None))
        finally:
            effect_lang.extract_trigger_clause = real
        self.assertIsNotNone(builder(None, None, text, None))

    def test_negative_real_texts_are_not_matched_by_this_layer(self):
        for template, card_ids in NEGATIVES.items():
            for card_id in card_ids:
                with self.subTest(template=template, card=card_id):
                    text = self.text(card_id)
                    self.assertNotIn(template, self.names(text), text)

    def test_counterexamples_are_static_auras_without_counts(self):
        """反例优先取**不含计数／缩放**的静态光环：证明与 T7 的边界。"""
        for card_id in STATIC_AURAS:
            text = self.text(card_id)
            with self.subTest(card=card_id):
                for key in ('每有', '等同于', '剩余指挥点', '行动花费'):
                    self.assertNotIn(key, text, '反例必须是不含计数／缩放的静态句子：%s' % text)

    def test_refused_real_texts_stay_unmatched_by_this_layer(self):
        for card_id, reason in REFUSED:
            with self.subTest(card=card_id, reason=reason):
                names = self.names(self.text(card_id))
                self.assertEqual([name for name in names if name in MINE], [],
                                 '%s：%s' % (card_id, reason))

    def test_existing_templates_are_not_taken_over(self):
        for card_id, expected in CONTROLS.items():
            with self.subTest(card=card_id):
                compiled = compile_effect(self.text(card_id))
                self.assertIsNotNone(compiled)
                self.assertEqual(compiled['name'], expected, card_id)

    def test_only_the_three_pinned_cards_change_their_chosen_template(self):
        """漂移守卫（正向版）：本层只允许这 3 张牌从"未命中"变成"本层模板"。"""
        def without_layer(text):
            cleaned = effect_lang.strip_granted_abilities(text)
            if not cleaned.strip():
                return None
            by_name = {item['name']: item for item in effect_lang._matches(cleaned)}
            for name in effect_order():
                if name in MINE:
                    continue
                if name in by_name:
                    return effect_lang.prefer_first_name(text, name)
            return None

        changed = []
        for card_id in self.facts.catalog.cards:
            text = self.facts.get(card_id)['effect'] or ''
            if not text.strip():
                continue
            compiled = compile_effect(text)
            now = compiled['name'] if compiled else None
            if now in MINE:
                changed.append(card_id)
                continue
            before = without_layer(text)
            self.assertEqual(now, before, '%s 的选中模板被本层改动' % card_id)
        self.assertEqual(sorted(changed),
                         sorted(cid for ids in POSITIVES.values() for cid in ids),
                         '变化的牌必须恰好是正例清单')

    def test_layer_never_matches_only_inside_a_trigger_clause(self):
        """守卫不变式：本层命中必须在**掩掉触发从句**后仍然命中。

        否则 receipt_effect_coverage.py 的 `guard_only_drops_trigger_hits` 自检会失败
        （白名单只含历史模板），也说明命中的其实是触发条件而不是效果。
        """
        from effect_lang import mask_trigger_clauses, strip_granted_abilities
        builders = dict(PATTERNS)
        for card_id in self.facts.catalog.cards:
            text = strip_granted_abilities(self.facts.get(card_id)['effect'] or '')
            masked = mask_trigger_clauses(text)
            if masked == text:
                continue
            for name in MINE:
                with self.subTest(card=card_id, template=name):
                    self.assertFalse(
                        builders[name](None, None, text, None)
                        and builders[name](None, None, masked, None) is None,
                        '%s 的 %s 只在触发从句里命中' % (card_id, name))


class ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        # 部署位（事件主体）：行动费 3，便于核对缩放值
        cls.deployed = '8e_marocains'
        cls.deployed_op = cls.facts.get(cls.deployed)['operation_cost']
        # 群体伤害用例：双方各一个高防御单位，op 值 1，避免被伤害消灭影响读状态
        cls.tanky = ('101st_bezhitsa', '102nd_rifles_vet')
        cls.infantry = next(cid for cid, card in cls.facts.catalog.cards.items()
                            if card.get('type') == 'infantry'
                            and (cls.facts.get(cid)['defense'] or 0) >= 3)
        cls.order = next(cid for cid, card in cls.facts.catalog.cards.items()
                         if card.get('type') == 'order')

    def _fixture(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _compiled(self, card_id):
        return compile_effect(self.facts.get(card_id)['effect'])

    # ── buff_self_by_deployed_action_cost ────────────────────
    def test_deployed_cost_buffs_the_source_unit(self):
        gs, actions = self._fixture({'self': {'cp': 30,
                                              'support': ['1st_cavalry_troop', None, None, None]}})
        source = gs.players['self'].support[0]
        deployed = gs.new_instance(self.deployed, 'self', SUPPORT)
        gs.players['self'].place(deployed, SUPPORT, 1)
        result = self._compiled('1st_cavalry_troop')['run'](
            actions, 'self', target=source, deployed=deployed)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['attack'], self.deployed_op)
        self.assertEqual(source.attack_delta, self.deployed_op)
        self.assertEqual(deployed.attack_delta, 0, '被部署的单位不应被加攻击力')
        self.assertIn('buff_scaled', [m.kind for m in actions.mutations])

    def test_deployed_cost_needs_the_self_instance(self):
        gs, actions = self._fixture({'self': {'cp': 30}})
        deployed = gs.new_instance(self.deployed, 'self', SUPPORT)
        result = self._compiled('1st_cavalry_troop')['run'](actions, 'self', deployed=deployed)
        self.assertFalse(result['ok'])
        self.assertIn('自身实例', result['reason'])

    def test_deployed_cost_needs_the_event_subject(self):
        """"其"的先行词＝被部署单位；调用方不给就拒绝，不猜。"""
        gs, actions = self._fixture({'self': {'cp': 30,
                                              'support': ['1st_cavalry_troop', None, None, None]}})
        source = gs.players['self'].support[0]
        result = self._compiled('1st_cavalry_troop')['run'](actions, 'self', target=source)
        self.assertFalse(result['ok'])
        self.assertIn('被部署', result['reason'])
        self.assertEqual(source.attack_delta, 0, '拒绝时不得改状态')

    def test_deployed_cost_refuses_enemy_unit_as_event_subject(self):
        gs, actions = self._fixture({'self': {'cp': 30,
                                              'support': ['1st_cavalry_troop', None, None, None]}})
        source = gs.players['self'].support[0]
        enemy = gs.new_instance(self.deployed, 'opp', SUPPORT)
        result = self._compiled('1st_cavalry_troop')['run'](
            actions, 'self', target=source, deployed=enemy)
        self.assertFalse(result['ok'])
        self.assertIn('友方', result['reason'])
        self.assertEqual(source.attack_delta, 0)

    def test_deployed_cost_refuses_non_unit_event_subject(self):
        gs, actions = self._fixture({'self': {'cp': 30,
                                              'support': ['1st_cavalry_troop', None, None, None]}})
        source = gs.players['self'].support[0]
        not_a_unit = gs.new_instance(self.order, 'self', SUPPORT)
        result = self._compiled('1st_cavalry_troop')['run'](
            actions, 'self', target=source, deployed=not_a_unit)
        self.assertFalse(result['ok'])
        self.assertIn('不是单位', result['reason'])

    def test_deployed_cost_refuses_unit_without_official_action_cost(self):
        gs, actions = self._fixture({'self': {'cp': 30,
                                              'support': ['1st_cavalry_troop', None, None, None]}})
        source = gs.players['self'].support[0]
        deployed = gs.new_instance(self.deployed, 'self', SUPPORT)
        real = gs.facts
        gs.facts = _OpCostNone(real, self.deployed)
        try:
            result = self._compiled('1st_cavalry_troop')['run'](
                actions, 'self', target=source, deployed=deployed)
        finally:
            gs.facts = real
        self.assertFalse(result['ok'])
        self.assertIn('行动费记录', result['reason'])
        self.assertEqual(source.attack_delta, 0)

    # ── damage_all_by_action_cost ────────────────────────────
    def test_damage_all_hits_both_sides_by_their_own_action_cost(self):
        """牌文没有阵营词 → 双方（与 destroy_all_filtered 同口径）；每个单位按**各自**行动费。"""
        gs, actions = self._fixture({
            'self': {'cp': 30, 'support': [self.tanky[0], None, None, None]},
            'opp': {'support': [self.tanky[1], None, None, None]}})
        own = gs.players['self'].support[0]
        enemy = gs.players['opp'].support[0]
        own_op = self.facts.get(own.card_id)['operation_cost']
        enemy_op = self.facts.get(enemy.card_id)['operation_cost']
        result = self._compiled('rasputitsa')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['actual_damage'][own.inst], own_op)
        self.assertEqual(result['actual_damage'][enemy.inst], enemy_op)
        self.assertEqual(own.damage, own_op, '己方单位也在"所有单位"范围内')
        self.assertEqual(enemy.damage, enemy_op)
        self.assertEqual(result['skipped'], [])

    def test_damage_all_skips_units_without_official_action_cost(self):
        gs, actions = self._fixture({
            'self': {'cp': 30, 'support': [self.tanky[0], None, None, None]},
            'opp': {'support': [self.tanky[1], None, None, None]}})
        own = gs.players['self'].support[0]
        real = gs.facts
        gs.facts = _OpCostNone(real, self.tanky[0])
        try:
            result = self._compiled('rasputitsa')['run'](actions, 'self')
        finally:
            gs.facts = real
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['skipped']), 1)
        self.assertEqual(result['skipped'][0]['inst'], own.inst)
        self.assertEqual(own.damage, 0, '没有行动费记录的单位不得被瞎算伤害')

    def test_damage_all_does_not_need_a_target(self):
        gs, actions = self._fixture({'self': {'cp': 30}})
        compiled = self._compiled('rasputitsa')
        self.assertFalse(compiled['requires_target'])
        self.assertTrue(compiled['run'](actions, 'self', target=None)['ok'])

    # ── buff_self_by_spent_cp ────────────────────────────────
    def test_spent_cp_buffs_by_the_amount_spent(self):
        gs, actions = self._fixture({'self': {'cp': 7,
                                              'support': ['12th_infantry_regiment', None, None, None]}})
        unit = gs.players['self'].support[0]
        result = self._compiled('12th_infantry_regiment')['run'](actions, 'self', target=unit)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['spent'], 7)
        self.assertEqual(gs.players['self'].command_points, 0)
        self.assertEqual(unit.attack_delta, 7)
        self.assertEqual(unit.defense_delta, 7)

    def test_spent_cp_with_zero_points_is_still_ok(self):
        gs, actions = self._fixture({'self': {'cp': 0,
                                              'support': ['12th_infantry_regiment', None, None, None]}})
        unit = gs.players['self'].support[0]
        result = self._compiled('12th_infantry_regiment')['run'](actions, 'self', target=unit)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['spent'], 0)
        self.assertEqual(unit.attack_delta, 0)

    def test_spent_cp_refusal_does_not_spend_points(self):
        """失败不得改状态：target=None 时必须先拒绝，不能先把指挥点花掉。"""
        gs, actions = self._fixture({'self': {'cp': 9}})
        result = self._compiled('12th_infantry_regiment')['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('自身实例', result['reason'])
        self.assertEqual(gs.players['self'].command_points, 9)


class RefusalIntegrityTests(unittest.TestCase):
    """拒绝／反例／对照清单本身也要可核对：卡号必须真实存在且有牌文。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_refused_card_ids_exist_with_text(self):
        for card_id, reason in REFUSED:
            with self.subTest(card=card_id, reason=reason):
                self.assertIn(card_id, self.facts.catalog.cards)
                self.assertTrue((self.facts.get(card_id)['effect'] or '').strip())

    def test_negative_and_control_card_ids_exist_with_text(self):
        ids = set(STATIC_AURAS) | set(COUNTED_AURAS) | set(CONTROLS)
        for card_ids in NEGATIVES.values():
            ids |= set(card_ids)
        for card_id in ids:
            with self.subTest(card=card_id):
                self.assertIn(card_id, self.facts.catalog.cards)
                self.assertTrue((self.facts.get(card_id)['effect'] or '').strip())

    def test_positive_card_ids_exist_with_text(self):
        for card_id in [cid for ids in POSITIVES.values() for cid in ids]:
            with self.subTest(card=card_id):
                self.assertIn(card_id, self.facts.catalog.cards)
                self.assertTrue((self.facts.get(card_id)['effect'] or '').strip())


if __name__ == '__main__':
    unittest.main(verbosity=2)
