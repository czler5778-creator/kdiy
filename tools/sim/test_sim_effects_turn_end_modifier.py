"""回合结束**群体**修正层测试：真实牌文正例／反例＋三条硬约束的机器证据。

跑：python -X utf8 test_sim_effects_turn_end_modifier.py

为什么正反都要测：本层会**直接改写面板**（`attack_delta`／`defense_delta`），误命中的代价是
凭空改动场面。反例优先取真实卡池里"看起来像但本层应当拒绝"的牌文（同族 18 张里 17 张），
只有"把 `±A±B` 拆开／塞进条件"这一类用合成句，因为卡池里没有同形写法。

冻结的四条不变式（都逐卡跑全池 1553 张）：
  1. 本层在真实卡池里的命中**清单**（`PINNED_HITS`，本形状只有 1 张）；
  2. 本层命中的牌**不得与其它模板共现**；
  3. 本层不得让任何既有牌改选模板（`_choice_without_this_layer` 逐卡比对）；
  4. 触发从句守卫不变式：原文命中 ⇒ **掩码文本**（`〇`）也命中，否则 `effect_lang._matches`
     会把本层判成"只在触发从句里命中"而整条丢弃。
"""
import ast
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
import effects_aura  # noqa: E402
import effects_turn_end_modifier as layer  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402

MODULE_PATH = pathlib.Path(__file__).resolve().parent / 'effects_turn_end_modifier.py'
TEMPLATE = layer.TEMPLATE

# 逐牌冻结：本形状在真实卡池里的**全部**命中。卡池一变就先红，逼迫显式确认口径。
PINNED_HITS = ('119_grenadier_vet',)

# 真实牌文反例：同为"回合结束从句 + 使…获得…"，但本层必须拒绝。
REFUSED_REAL = (
    ('507th_pir', '随机选择（不得在本层私自抽签）＋单目标，且带属性名'),
    ('2e_rima', '范围"相邻单位"不在既有闭集表，且授予的是关键字"动员"'),
    ('shadow_strike', '对象是"其"（单目标）＋授予关键字"烟幕"'),
    ('me_bf_110', '条件从句"若前线有友方单位"＋自身修正（非群体）'),
    ('18e_rgiment', '条件从句＋"使行动花费为 0"（不是±A±B）'),
    ('first_responders', '第二句是条件句"若敌方单位数不小于 3，使其获得 +3+3"'),
)

# Lead 粗扫得到的"该类 18 张"里**不是**本形状的 17 张（逐卡证明本层不命中）：
# 它们的"回合结束"出现在「直到回合结束」这条**时长语**里，或触发完全是另一回事。
NOT_THIS_SHAPE = (
    '4th_alabama', 'a20_havoc', 'b4_203mm_howitzer', 'blitzkrieg', 'breakthrough',
    'burning_sun', 'burst_of_fire', 'close_combat', 'committed_crew', 'for_the_emperor',
    'heatwave', 'model_25', 'old_hares', 'rally', 'scatter_tactics', 'timely_supplies',
    'a_bridge_too_far',
)

# 既有闭集表里**未建模**的范围词（本层不得自己补一张表）
UNMODELLED_RANGES = ('所有单位', '相邻单位', '前线所有友方单位', '其', '本单位', '友方总部')


# goal round 63: these 12 cards are the INTENDED consequence of the first-sentence preference
# (winner required a target but the first sentence's template does not => the card was unplayable).
INTENDED_FIRST_SENTENCE_20261017 = ['audacity', 'gordon_highlanders', 'hull_down', 'ijn_akagi', 'imperial_weapon_no_2', 'iron_division', 'jet_prototype', 'kings_african_rifles', 'maus', 'mobile_defense', 'the_silent_seventh', 'the_white_death']


def _logic_source():
    """模块**逻辑**源码：去掉模块 docstring 与整行注释（不变式只约束代码，不约束说明文字）。"""
    source = MODULE_PATH.read_text(encoding='utf-8')
    doc = ast.get_docstring(ast.parse(source))
    if doc:
        source = source.replace(doc, '')
    return '\n'.join(line for line in source.splitlines()
                     if not line.lstrip().startswith('#'))


def _names_without_this_layer(text):
    """本层缺席时的命中集合（`compile_all` 命中里去掉本层模板）。"""
    return [item['name'] for item in effect_lang.compile_all(text) if item['name'] != TEMPLATE]


def _choice(names, order):
    """按给定择优顺序在给定命中集合里选模板（与 effect_registry 的规则同形）。"""
    if not names:
        return None
    for name in order:
        if name in names:
            return name
    return names[0]


class CompileTests(unittest.TestCase):
    """编译层：真实正例、逐牌冻结、形状边界、真实反例。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.texts = {cid: (cls.facts.get(cid)['effect'] or '')
                     for cid in cls.facts.catalog.cards}

    def text(self, card_id):
        return self.facts.get(card_id)['effect']

    def names(self, card_id):
        return [item['name'] for item in effect_lang.compile_all(self.texts[card_id])]

    def test_real_card_positive_is_compiled_with_both_attributes(self):
        """正例：卡池唯一一张「友方回合结束时，使所有敌方单位获得 -1-2。」"""
        card_id = PINNED_HITS[0]
        compiled = effect_lang.compile_effect(self.texts[card_id])
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], TEMPLATE, self.texts[card_id])
        self.assertEqual(compiled['attack'], -1)
        self.assertEqual(compiled['defense'], -2)
        self.assertEqual(compiled['subject'], '所有敌方单位')
        self.assertFalse(compiled['requires_target'])
        self.assertTrue(compiled['needs_turn_end_hook'], '接线需求必须如实标出')
        self.assertIn('未核实', compiled['assumption'])

    def test_pinned_hits_freeze_the_whole_pool(self):
        """逐牌冻结：本形状在真实卡池里的命中清单必须正好是这 1 张。"""
        hits = tuple(cid for cid, text in self.texts.items()
                     if text.strip() and TEMPLATE in
                     [item['name'] for item in effect_lang.compile_all(text)])
        self.assertEqual(hits, PINNED_HITS,
                         '本层命中清单变了：卡池变更或规则放宽，都必须显式确认')

    def test_layer_never_co_occurs_with_another_template(self):
        """命中牌上不得同时出现别的模板（否则择优顺序一变语义就换人）。"""
        for card_id in PINNED_HITS:
            self.assertEqual(self.names(card_id), [TEMPLATE], card_id)

    def test_trigger_clause_guard_invariant(self):
        """原文命中 ⇒ 掩码文本也命中；否则统一触发从句守卫会把本层整条丢弃。"""
        for card_id in PINNED_HITS:
            text = self.texts[card_id]
            masked = effect_lang.mask_trigger_clauses(text)
            self.assertNotEqual(masked, text, '该句应有可掩码的句首从句')
            self.assertIsNotNone(layer._turn_end_range_modifier(None, None, text, None))
            self.assertIsNotNone(layer._turn_end_range_modifier(None, None, masked, None))

    def test_guard_invariant_holds_for_every_hit_in_the_pool(self):
        for card_id, text in self.texts.items():
            if not text.strip() or TEMPLATE not in self.names(card_id):
                continue
            masked = effect_lang.mask_trigger_clauses(text)
            with self.subTest(card=card_id):
                self.assertIsNotNone(layer._turn_end_range_modifier(None, None, masked, None))

    def test_real_card_refusals_are_refused(self):
        """真实反例：同族句式必须整条拒绝（不是"编译出别的模板"，而是本层不命中）。"""
        for card_id, why in REFUSED_REAL:
            with self.subTest(card=card_id, why=why):
                self.assertIsNone(layer._turn_end_range_modifier(None, None,
                                                                 self.texts[card_id], None),
                                  '%s 不该命中：%s' % (card_id, why))
                self.assertNotIn(TEMPLATE, self.names(card_id))

    def test_the_other_17_of_the_lead_scan_are_not_this_shape(self):
        """Lead 粗扫的"18 张"里其余 17 张逐卡证明不是本形状（时长语／另一种触发）。"""
        self.assertEqual(len(NOT_THIS_SHAPE) + len(PINNED_HITS), 18)
        for card_id in NOT_THIS_SHAPE:
            with self.subTest(card=card_id):
                self.assertIsNone(layer._turn_end_range_modifier(None, None,
                                                                 self.texts[card_id], None))
                self.assertNotIn(TEMPLATE, self.names(card_id))

    def test_bonus_variants_are_parsed_with_signs(self):
        """本层对 `±A±B`／`±N <属性>` 的解析：符号落到正确的属性上。"""
        cases = {
            '友方回合结束时，使所有敌方单位获得 -1-2。': (-1, -2),
            '友方回合结束时，使所有敌方单位获得 +2+3。': (2, 3),
            '友方回合结束时，使所有友方单位获得 +1+1。': (1, 1),
            '友方回合结束时，使所有敌方单位获得 -3 攻击力。': (-3, 0),
            '友方回合结束时，使所有友方单位获得 +2 防御力。': (0, 2),
            '友方回合结束时，使所有敌方目标获得 -1-1。': (-1, -1),
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                compiled = layer._turn_end_range_modifier(None, None, text, None)
                self.assertIsNotNone(compiled, text)
                self.assertEqual((compiled['attack'], compiled['defense']), expected, text)
                self.assertTrue(compiled['needs_turn_end_hook'], text)

    def test_chosen_template_for_forms_no_earlier_template_owns(self):
        """历史模板恒在 `PRIORITY_HEAD`，所以只有它不认的形状才轮到本层选中。"""
        cases = {
            '友方回合结束时，使所有敌方单位获得 -1-2。': (-1, -2),
            '友方回合结束时，使所有敌方单位获得 -3 攻击力。': (-3, 0),
            '友方回合结束时，使所有敌方目标获得 -1-1。': (-1, -1),
            '部署：友方回合结束时，使所有敌方单位获得 -1-2。': (-1, -2),
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                compiled = effect_lang.compile_effect(text)
                self.assertIsNotNone(compiled, text)
                self.assertEqual(compiled['name'], TEMPLATE, text)
                self.assertEqual((compiled['attack'], compiled['defense']), expected, text)
                self.assertTrue(compiled['needs_turn_end_hook'])
                self.assertIn('未核实', compiled['assumption'])

    def test_positive_only_forms_are_owned_by_historical_templates(self):
        """正号写法的**择优权**在历史模板（`self_buff`／`aoe_buff_friendly`／…）手里。

        本层仍会解析它们（上一用例已证），但 `PRIORITY_HEAD` 恒先，所以选中的是历史模板——
        这是既有分工，不是本层的缺口；把它测出来是为了防止"本层悄悄抢走正号写法"。
        """
        owned = {
            '友方回合结束时，使所有友方单位获得 +1+1。': 'aoe_buff_friendly',
            '友方回合结束时，使所有友方单位获得 +2 防御力。': 'aoe_defense_friendly',
        }
        for text, winner in owned.items():
            with self.subTest(text=text):
                self.assertEqual(effect_lang.compile_effect(text)['name'], winner, text)
                self.assertIn(TEMPLATE,
                              [item['name'] for item in effect_lang.compile_all(text)],
                              '本层应能匹配该句，只是历史模板在择优顺序里恒先')

    def test_group_form_is_not_taken_by_a_single_target_template(self):
        """第五十六批修正：**群体句不得被单体模板承接**。

        本用例原先断言「使所有敌方单位获得 +2+3」由 `self_buff` 胜出——但 `self_buff` 是
        **单体**模板，给"所有敌方单位"加成会被执行成"给单个目标"（结算对象错）。
        加群体作用域守卫（`effect_lang.SINGLE_TARGET_TEMPLATES` × `GROUP_SCOPE_TEXT_RE`）后，
        该句**不再被任何单体模板承接**；本层仍能匹配它（只是不参与择优）。
        """
        text = '友方回合结束时，使所有敌方单位获得 +2+3。'
        compiled = effect_lang.compile_effect(text)
        self.assertIsNotNone(compiled, '该句仍应被**群体**模板承接')
        self.assertNotIn(compiled['name'], effect_lang.SINGLE_TARGET_TEMPLATES,
                         '群体句不得落到单体模板上（宁可拒绝也不近似）')
        self.assertEqual(compiled['name'], TEMPLATE,
                         '单体模板被挡回后，本层（群体修正）接管该句')

    def test_bare_number_without_attribute_is_refused(self):
        """裸 `±N` 没写属性名，不知道改哪一项 —— 拒绝（不猜）。"""
        for text in ('友方回合结束时，使所有敌方单位获得 -2。',
                     '友方回合结束时，使所有敌方单位获得 +3。'):
            with self.subTest(text=text):
                self.assertIsNone(layer._turn_end_range_modifier(None, None, text, None))
                self.assertIsNone(effect_lang.compile_effect(text))

    def test_mixed_trailing_tokens_are_refused(self):
        """数值串必须被**整段**解释：多一个"和 -1 行动花费"就拒绝，不做半编译。"""
        for text in ('友方回合结束时，使所有敌方单位获得 +3 攻击力和 -1 行动花费。',
                     '友方回合结束时，使所有敌方单位获得 +3 攻击力和闪击。',
                     '友方回合结束时，使其获得 +1+1。'):
            with self.subTest(text=text):
                self.assertIsNone(layer._turn_end_range_modifier(None, None, text, None))

    def test_conditional_clause_is_refused(self):
        """硬约束：条件从句（若／如果／否则）整条拒绝——条件槽由 Lead 统一做。"""
        for text in ('友方回合结束时，若前线有友方单位，使所有敌方单位获得 -1-2。',
                     '友方回合结束时，如果敌方单位数不小于 3，使所有敌方单位获得 -1-2。',
                     '友方回合结束时，使所有敌方单位获得 -1-2，否则抽 1 张牌。'):
            with self.subTest(text=text):
                self.assertIsNone(layer._turn_end_range_modifier(None, None, text, None))

    def test_duration_and_delay_wording_is_refused(self):
        """时长／延迟写法（直到回合结束／下个回合）不是"回合结束触发"这一形状。"""
        for text in ('友方回合结束时，使所有敌方单位获得 -1-2，直到回合结束。',
                     '下个友方回合结束时，使所有敌方单位获得 -1-2。',
                     '本回合，友方回合结束时，使所有敌方单位获得 -1-2。'):
            with self.subTest(text=text):
                self.assertIsNone(layer._turn_end_range_modifier(None, None, text, None))

    def test_without_the_turn_end_clause_it_is_not_this_layer(self):
        """没有"回合结束时"从句就不是本层（`获得 ±A±B` 形状归 task-16 的形状层）。"""
        for text in ('使所有敌方单位获得 -1-2。', '使所有敌方单位获得 +2+2。'):
            with self.subTest(text=text):
                self.assertIsNone(layer._turn_end_range_modifier(None, None, text, None))

    def test_multi_sentence_card_is_refused(self):
        """同牌还有本层没建模的句子 → 整条拒绝（只编译一句会把部分语义当完整）。"""
        for text in ('友方回合结束时，使所有敌方单位获得 -1-2。抽 1 张牌。',
                     '友方回合结束时，使所有敌方单位获得 -1-2。\n亡计：抽 2 张牌。'):
            with self.subTest(text=text):
                self.assertIsNone(layer._turn_end_range_modifier(None, None, text, None))

    def test_deploy_prefix_is_still_this_layer(self):
        """结算前缀（部署：）不是效果本身，允许出现在句首。"""
        compiled = effect_lang.compile_effect('部署：友方回合结束时，使所有敌方单位获得 -1-2。')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], TEMPLATE)


class RangeTableReuseTests(unittest.TestCase):
    """范围词必须复用既有闭集表（`effects_aura`），本层不另写第二张。"""

    def test_parser_delegates_to_the_existing_table(self):
        for who in ('所有敌方单位', '所有友方单位', '全部友方单位', '所有敌方目标'):
            with self.subTest(who=who):
                self.assertEqual(layer.parse_range(who),
                                 effects_aura._parse_subject(who, False))

    def test_source_has_no_second_range_table(self):
        source = _logic_source()
        self.assertNotIn('UNIT_SUBJECTS', source, '不得复制第二张范围词表')
        self.assertIn('effects_aura', source, '范围词必须来自既有表的所有者')

    def test_unmodelled_ranges_are_refused(self):
        for who in UNMODELLED_RANGES:
            with self.subTest(who=who):
                self.assertIsNone(layer.parse_range(who),
                                  '"%s" 不在既有闭集表的已建模群体范围里' % who)

    def test_single_target_range_is_refused(self):
        """单目标在回合结束触发里没有玩家选择输入 → 拒绝。"""
        self.assertIsNone(layer.parse_range('1 个友方单位'))
        text = '友方回合结束时，使 1 个友方单位获得 +2+2。'
        self.assertIsNone(layer._turn_end_range_modifier(None, None, text, None))


class ExecutionTests(unittest.TestCase):
    """执行层：只改范围内的单位、拒绝时零状态改动、needs_turn_end_hook 如实标出。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.infantry = next(cid for cid, c in cls.facts.catalog.cards.items()
                            if c.get('type') == 'infantry')
        cls.tank = next(cid for cid, c in cls.facts.catalog.cards.items()
                        if c.get('type') == 'tank')

    def _fixture(self, opp_units=2, self_units=1):
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'support': [self.infantry] * self_units},
            'opp': {'slots': 12, 'support': [self.infantry, self.tank][:opp_units]}})
        return gs, Actions(gs, {})

    def _compiled(self):
        return effect_lang.compile_effect('友方回合结束时，使所有敌方单位获得 -1-2。')

    def test_run_modifies_only_the_enemy_units(self):
        gs, actions = self._fixture()
        friendly = list(gs.players['self'].units_on_board())
        enemy = list(gs.players['opp'].units_on_board())
        self.assertTrue(enemy)
        result = self._compiled()['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['hits'], [i.inst for i in enemy])
        for inst in enemy:
            self.assertEqual(inst.attack_delta, -1)
            self.assertEqual(inst.defense_delta, -2)
        for inst in friendly:
            self.assertEqual((inst.attack_delta, inst.defense_delta), (0, 0),
                             '友方单位不得被改动')
        self.assertEqual(len(actions.mutations), len(enemy))

    def test_run_reports_the_hook_and_the_unverified_scope(self):
        gs, actions = self._fixture()
        result = self._compiled()['run'](actions, 'self')
        self.assertTrue(result['needs_turn_end_hook'])
        self.assertIn('turn_flow', result['hook'])
        self.assertIn('未核实', result['assumption'])

    def test_run_refuses_without_context_and_changes_nothing(self):
        """预检优先：上下文缺失时拒绝且**零状态改动**。"""
        gs, actions = self._fixture()
        inst = gs.players['opp'].support[0]
        before = (inst.attack_delta, inst.defense_delta)
        for context in (None, object()):
            result = self._compiled()['run'](context, 'self')
            self.assertFalse(result['ok'])
            self.assertIn('对局上下文', result['reason'])
        self.assertEqual((inst.attack_delta, inst.defense_delta), before)

    def test_run_refuses_on_unknown_side_and_changes_nothing(self):
        gs, actions = self._fixture()
        inst = gs.players['opp'].support[0]
        before = (inst.attack_delta, inst.defense_delta)
        result = self._compiled()['run'](actions, None)
        self.assertFalse(result['ok'])
        self.assertIn('阵营未知', result['reason'])
        self.assertEqual((inst.attack_delta, inst.defense_delta), before)
        self.assertEqual(actions.mutations, [])

    def test_run_on_an_empty_board_is_honest(self):
        gs = build_state(self.facts, {'self': {'slots': 12}, 'opp': {'slots': 12}})
        actions = Actions(gs, {})
        result = self._compiled()['run'](actions, 'self')
        self.assertTrue(result['ok'])
        self.assertEqual(result['hits'], [])

    def test_execution_entry_is_the_turn_end_hook(self):
        """接线未完成：本层只交付效果体，调用时机由 turn_flow／triggers 决定。"""
        compiled = self._compiled()
        self.assertTrue(compiled['needs_turn_end_hook'])
        self.assertIn('turn_flow', compiled['hook'])
        source = _logic_source()
        for forbidden in ('turn_flow', 'triggers', 'card_rules'):
            self.assertNotIn('import %s' % forbidden, source,
                             '本层不得 import %s（接线由 Lead 做）' % forbidden)


class RegistrationTests(unittest.TestCase):
    """注册与顺序：普通 declare_priority、历史头不动、不改注册表私有表。"""

    @classmethod
    def setUpClass(cls):
        cls.order = list(effect_registry.effect_order())
        cls.state = effect_registry.state()

    def test_module_is_discovered_by_filename(self):
        self.assertIn('effects_turn_end_modifier', self.state['discovered_modules'])

    def test_template_is_registered_and_declared(self):
        names = [name for name, _ in effect_lang.PATTERNS]
        self.assertIn(TEMPLATE, names)
        self.assertIn(TEMPLATE, self.state['priority_extra'])
        self.assertEqual(len(self.state['priority_extra']),
                         len(set(self.state['priority_extra'])), 'priority_extra 不得重复')

    def test_uses_plain_declare_priority_only(self):
        """不得用 `declare_priority_head` 抢序（那会把别人的卡从更上位层手里拿走）。"""
        source = _logic_source()
        self.assertIn('declare_priority(', source)
        self.assertNotIn('declare_priority_head', source)
        self.assertNotIn(TEMPLATE, self.state.get('priority_head_declared', []),
                         '本层不得出现在头部声明里')

    def test_no_registry_private_tables_are_touched(self):
        source = _logic_source()
        self.assertNotIn('_PRIORITY_EXTRA', source)
        self.assertNotIn('_PRIORITY_HEAD', source)
        self.assertNotIn('PATTERNS', source)
        self.assertIn('from effect_registry import', source)
        self.assertIn('pattern', source)

    def test_historical_head_is_untouched(self):
        head = self.state['priority_head']
        self.assertEqual(head, list(effect_lang.PRIORITY))
        self.assertEqual(tuple(self.order[:len(head)]), tuple(head))

    def test_no_other_card_changes_its_chosen_template(self):
        """逐卡证明：本层缺席后，除冻结正例**没有任何牌**改选模板。"""
        order_without = [name for name in self.order if name != TEMPLATE]
        facts = CardFacts()
        changes = []
        for card_id in facts.catalog.cards:
            text = facts.get(card_id)['effect'] or ''
            if not text.strip() or card_id in PINNED_HITS:
                continue
            compiled = effect_lang.compile_effect(text)
            now = compiled['name'] if compiled else None
            without = effect_lang.prefer_first_name(
            text, _choice(_names_without_this_layer(text), order_without))
            if now != without:
                changes.append({'card_id': card_id, 'without': without, 'now': now})
        self.assertEqual(changes, [], '本层让别的牌改选了模板')

    def test_pinned_positive_falls_back_to_no_template_without_this_layer(self):
        """本层缺席时该牌回落"无模板命中"（＝本层确实补上了这个缺口）。"""
        facts = CardFacts()
        text = facts.get(PINNED_HITS[0])['effect']
        self.assertEqual(_names_without_this_layer(text), [],
                         '该牌在本层之外不应再被任何模板命中')

    def test_no_randomness_dependency(self):
        """本层不改数值以外的任何状态，也不抽签（随机必须走注入的 rng，本层不需要）。"""
        source = _logic_source()
        self.assertNotIn('import random', source)
        self.assertNotIn('rng', source)


if __name__ == '__main__':
    unittest.main(verbosity=2)
