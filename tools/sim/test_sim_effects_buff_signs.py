"""带符号双属性修正层测试：真实牌文正例／反例 ＋ Lead 裁决的"触发句不归本层"边界。

三条边界，都要有据可查：

  1. **真实牌文正例**逐卡 pin（`PINNED_HITS`）：本层在卡池里的全部命中＝1 张
     （`root_out_the_enemy`「使所有单位获得 -1-2。」）。**不放宽锚定去凑数量**。
  2. **句首带触发／条件从句或时序前缀的句子一律不命中**（Lead 第二十五批裁决：
     那些句子归触发层）：`119_grenadier_vet`（"友方回合结束时，"）与
     `rush_production`（"本回合，…部署时，"）必须**不出现**本层模板。
  3. **T8 边界**：把"每有／等同于"塞进本层句型必须全部不命中；真实计数牌也不命中。

另外冻结两条结构不变式（全池逐卡）：本层命中**不与任何其它模板同卡共现**；剔除本层后
**没有任何既有牌改选模板**。
"""
import ast
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
import effects_buff_signs  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402

MODULE_PATH = pathlib.Path(__file__).resolve().parent / 'effects_buff_signs.py'

NEW_TEMPLATES = tuple(effects_buff_signs.PRIORITY)

# 逐牌冻结清单：本层在真实卡池里的全部命中（卡池一变就先红，逼迫显式确认口径）
PINNED_HITS = {
    'signed_dual_stat': ('root_out_the_enemy',),
}

# 相似但必须**不命中**的真实牌文（拒绝也要有据可查）
REFUSED = (
    # —— Lead 裁决：句首带触发／条件从句／时序前缀的句子归触发层 ——
    ('signed_dual_stat', '119_grenadier_vet',
     '句首是触发从句"友方回合结束时，" → 归触发层（task-18）'),
    ('signed_dual_stat', 'rush_production',
     '句首是"本回合，"＋触发从句"友方德国单位部署时，" → 归触发层'),
    ('signed_dual_stat', 'committed_crew',
     '句首是"直到回合结束，"（时长前缀，属 temporary_buff 语义）'),
    # —— 正号写法留给历史模板，本层不重复实现 ——
    ('signed_dual_stat', '5th_regiment', '「获得 +2+1」是正号写法，由 self_buff 承担'),
    ('signed_dual_stat', 'case_yellow', '「获得 +1+0」正号且含 0（只改一项）'),
    ('signed_dual_stat', 'hasty_reinforcements', '「获得 +1+1、闪击或伏击」数值串没被整段解释'),
    ('signed_dual_stat', 'blood_red_sky', '「使所有友方苏联空军获得 +2+2」正号，aoe_buff_friendly 承担'),
    # —— 筛选词解析不了（能力词／否定式／引号卡名） ——
    ('signed_dual_stat', '2e_rmt', '筛选词"非法国"是否定式 → _parse_unit_filter 拒绝'),
    ('signed_dual_stat', 'the_alliance', '筛选词"非美国"是否定式'),
    ('signed_dual_stat', '503rd_motors', '筛选词是引号卡名"轻步兵"'),
    ('signed_dual_stat', '5_panzergrenadier', '筛选词"钳击"是能力词'),
    ('signed_dual_stat', 'counterattack', '筛选词"老兵"是能力词，且整张牌有两句效果'),
    ('signed_dual_stat', 'your_courage', '筛选词"协力"是能力词，且范围含手牌/卡组'),
    # —— 单属性／"具有"／带时长：不是本层的形状 ——
    ('signed_dual_stat', 'scatter_tactics', '单属性负向（-2 攻击力）＋"直到回合结束"'),
    ('signed_dual_stat', 'b4_203mm_howitzer', '用的是"具有"而不是"获得"，且带"直到回合结束"'),
    ('signed_dual_stat', 'lost_convoy', '单属性负向（-2 攻击力）：今天由 attack_delta 命中（符号另有问题）'),
    ('signed_dual_stat', '33rd_livorno_regiment', '单属性负向（-1 攻击力）＋句首触发从句'),
    # —— 整句锚定：后面还有未建模子句 ——
    ('signed_dual_stat', 'eastern_front_bound', '尾句"抽 1 张山地单位"未建模'),
    ('signed_dual_stat', 'jungle_fever', '句首"本回合"＋第二句"压制未攻击的友方单位"'),
)

# Lead 裁决的核心边界：这些真实句子的句首是触发从句 —— 本层必须整条拒绝
TRIGGER_HEAD_CARDS = (
    ('119_grenadier_vet', '友方回合结束时，'),
    ('rush_production', '本回合，'),
)

# T8 边界（合成句：把计数写法塞进本层句型；卡池里没有同形真实牌文）
T8_COUNTING = (
    '每有 1 个友方单位，使所有单位获得 -1-2。',
    '使所有单位获得等同于友方单位数的攻击力。',
    '每有 1 个相邻单位，使其获得 -1-2。',
)

# 本层语法接受的合成句（用于覆盖 self／target／enemy 三条范围分支的执行）
# `both` 分支由真实牌 root_out_the_enemy 覆盖。
SYNTHETIC_ENEMY = '使所有敌方单位获得 -1-2。'
SYNTHETIC_TARGET = '使其获得 +1-2。'
SYNTHETIC_SELF = '获得 -2+1。'


# goal round 63: these 12 cards are the INTENDED consequence of the first-sentence preference
# (winner required a target but the first sentence's template does not => the card was unplayable).
INTENDED_FIRST_SENTENCE_20261017 = ['audacity', 'gordon_highlanders', 'hull_down', 'ijn_akagi', 'imperial_weapon_no_2', 'iron_division', 'jet_prototype', 'kings_african_rifles', 'maus', 'mobile_defense', 'the_silent_seventh', 'the_white_death']


def _logic_source():
    """模块**逻辑**源码：去掉模块 docstring 与整行注释（docstring 会列真实卡号供复核）。

    按 `ast` 给出的**行号区间**整段删 docstring，而不是字符串替换——docstring 里有 `\\+`
    这类转义，`ast.get_docstring` 返回的是解释后的文本，原文里搜不到。
    """
    source = MODULE_PATH.read_text(encoding='utf-8')
    tree = ast.parse(source)
    lines = source.splitlines()
    head = tree.body[0] if tree.body else None
    if (isinstance(head, ast.Expr) and isinstance(head.value, ast.Constant)
            and isinstance(head.value.value, str)):
        del lines[head.lineno - 1:head.end_lineno]
    return '\n'.join(line for line in lines if not line.lstrip().startswith('#'))


class CompileTests(unittest.TestCase):
    """编译层：真实正例、逐卡 pin、触发句边界、T8 边界、结构不变式。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.texts = {cid: (cls.facts.get(cid)['effect'] or '')
                     for cid in cls.facts.catalog.cards}

    def _names(self, card_id):
        return [item['name'] for item in effect_lang.compile_all(self.texts[card_id])]

    def _hits(self, template):
        return {cid for cid, text in self.texts.items()
                if text.strip() and template in
                [item['name'] for item in effect_lang.compile_all(text)]}

    def test_template_has_real_card_positives(self):
        """每条模板的正例都必须是**真实牌文**（从卡池按卡号取原文）。"""
        for template in NEW_TEMPLATES:
            card_ids = PINNED_HITS[template]
            self.assertTrue(card_ids, '%s 没有正例' % template)
            for card_id in card_ids:
                self.assertIn(template, self._names(card_id),
                              '%s 未命中 %s：%s' % (template, card_id, self.texts[card_id]))

    def test_hit_sets_are_pinned(self):
        """逐牌命中清单＝冻结值（本层在卡池里只有 1 张，不得悄悄扩面）。"""
        for template, card_ids in PINNED_HITS.items():
            with self.subTest(template=template):
                self.assertEqual(self._hits(template), set(card_ids))

    def test_positive_card_lands_on_the_written_numbers(self):
        """正例的两个数字按牌文顺序落到攻击力／防御力（-1-2 → 攻 -1、防 -2）。"""
        compiled = effect_lang.compile_effect(self.texts['root_out_the_enemy'])
        self.assertEqual(compiled['name'], 'signed_dual_stat')
        self.assertEqual((compiled['attack'], compiled['defense']), (-1, -2))
        self.assertEqual(compiled['scope'], 'both')
        self.assertFalse(compiled['requires_target'])

    def test_similar_real_texts_are_refused(self):
        for template, card_id, why in REFUSED:
            with self.subTest(card_id=card_id):
                self.assertNotIn(template, self._names(card_id),
                                 '%s（%s）被误命中：%s' % (card_id, why, self.texts[card_id]))

    def test_trigger_prefixed_sentences_are_left_to_the_trigger_layers(self):
        """Lead 裁决：句首是触发从句／时序前缀的句子，本层整条拒绝（不抢触发层的正例）。"""
        for card_id, head in TRIGGER_HEAD_CARDS:
            with self.subTest(card_id=card_id):
                text = self.texts[card_id]
                self.assertTrue(text.startswith(head) or head in text,
                                '%s 的句首前缀不见了：%s' % (card_id, text))
                self.assertTrue(effects_buff_signs._starts_triggered(text.strip())
                                or effects_buff_signs._starts_triggered(
                                    effects_buff_signs._sentences(text)[0]),
                                text)
                self.assertNotIn('signed_dual_stat', self._names(card_id), text)
        # 反向对照：纯效果句（无任何前缀）必须照常命中
        self.assertTrue(effects_buff_signs._starts_triggered('部署：使所有单位获得 -1-2。'))
        self.assertFalse(effects_buff_signs._starts_triggered('使所有单位获得 -1-2。'))

    def test_t8_counting_sentences_are_refused(self):
        for text in T8_COUNTING:
            with self.subTest(text=text):
                names = [item['name'] for item in effect_lang.compile_all(text)]
                self.assertFalse(set(names) & set(NEW_TEMPLATES), names)

    def test_zero_and_positive_only_forms_are_refused(self):
        for text in ('使所有单位获得 -1+0。', '使所有单位获得 +0-2。',
                     '使所有单位获得 +1+2。', '使所有单位获得 -1-2，然后抽 1 张牌。',
                     '使所有单位获得 -1-2 和闪击。'):
            with self.subTest(text=text):
                names = [item['name'] for item in effect_lang.compile_all(text)]
                self.assertNotIn('signed_dual_stat', names, text)

    def test_synthetic_scope_forms_compile(self):
        """范围分支：敌方群体／指定目标／自身（真实牌只覆盖 both 分支）。"""
        cases = ((SYNTHETIC_ENEMY, 'enemy', False),
                 (SYNTHETIC_TARGET, 'target', True),
                 (SYNTHETIC_SELF, 'self', True))
        for text, scope, needs_target in cases:
            with self.subTest(text=text):
                compiled = effect_lang.compile_effect(text)
                self.assertIsNotNone(compiled, text)
                self.assertEqual(compiled['name'], 'signed_dual_stat', text)
                self.assertEqual(compiled['scope'], scope, text)
                self.assertEqual(compiled['requires_target'], needs_target, text)

    def test_object_vocabulary_is_closed(self):
        for raw, scope in (('所有单位', 'both'), ('其', 'target'), ('本单位', 'self'),
                           ('所有敌方单位', 'enemy'), ('所有敌方坦克', 'enemy')):
            with self.subTest(raw=raw):
                spec = effects_buff_signs._parse_object(raw)
                self.assertIsNotNone(spec, raw)
                self.assertEqual(spec['scope'], scope, raw)
        for raw in ('所有友方单位', '其他友方单位', '双方单位', '所有单位中的目标',
                    '所有敌方非苏联单位', '所有敌方“近卫军”'):
            with self.subTest(raw=raw):
                self.assertIsNone(effects_buff_signs._parse_object(raw), raw)

    def test_layer_never_co_occurs_with_another_template(self):
        for card_id, text in self.texts.items():
            if not text.strip():
                continue
            names = [item['name'] for item in effect_lang.compile_all(text)]
            if set(names) & set(NEW_TEMPLATES):
                self.assertEqual(len(names), 1, '%s 同时命中 %s' % (card_id, names))

    def test_no_existing_card_changes_its_chosen_template(self):
        """把本层从择优顺序里去掉，逐卡重算：既有牌选中的模板必须一模一样。"""
        order_without = [name for name in effect_registry.effect_order()
                         if name not in NEW_TEMPLATES]
        for card_id, text in self.texts.items():
            if not text.strip():
                continue
            by_name = {item['name']: item for item in effect_lang.compile_all(text)}
            if not by_name:
                continue
            before = next((name for name in order_without if name in by_name), None)
            before = effect_lang.prefer_first_name(text, before)
            if before is None:
                continue          # 只有本层模板命中 → 属本层新增覆盖
            after = effect_lang.compile_effect(text)['name']
            self.assertEqual(before, after, '%s：%s' % (card_id, text))

    def test_new_templates_rank_after_every_historical_template(self):
        order = list(effect_registry.effect_order())
        historical = list(effect_lang.PRIORITY)
        self.assertEqual(order[:len(historical)], historical)
        last_historical = len(historical) - 1
        for name in NEW_TEMPLATES:
            self.assertIn(name, order)
            self.assertGreater(order.index(name), last_historical, name)
        extra = effect_registry.state()['priority_extra']
        for name in NEW_TEMPLATES:
            self.assertIn(name, extra)

    def test_card_ids_are_not_hardcoded_in_the_layer(self):
        logic = _logic_source()
        for card_ids in PINNED_HITS.values():
            for card_id in card_ids:
                self.assertNotIn(card_id, logic, '不得硬编码卡号：%s' % card_id)

    def test_layer_has_no_random_dependency(self):
        tree = ast.parse(MODULE_PATH.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertNotIn('random', [alias.name for alias in node.names])
            if isinstance(node, ast.ImportFrom):
                self.assertNotEqual(node.module, 'random')
            if isinstance(node, ast.Attribute):
                self.assertNotEqual(node.attr, 'rng', '不得读取 actions.rng')

    def test_assumption_is_reported(self):
        """未核实口径（数字顺序／"所有单位"的范围）必须写在返回值里。"""
        compiled = effect_lang.compile_effect(self.texts['root_out_the_enemy'])
        self.assertIn('攻击力', compiled['assumption'])
        result = compiled['run'](None, 'self')
        self.assertIn('assumption', result)


class ExecutionTests(unittest.TestCase):
    """执行层：加成真的落到攻击力／防御力，范围正确，缺目标/缺上下文如实拒绝。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.infantry = next(cid for cid, raw in cls.facts.catalog.cards.items()
                            if raw.get('type') == 'infantry')
        cls.tank = next(cid for cid, raw in cls.facts.catalog.cards.items()
                        if raw.get('type') == 'tank')

    def _actions(self, spec=None):
        gs = build_state(self.facts, spec or {'self': {'cp': 20}})
        return gs, Actions(gs, {})

    def _compile(self, text):
        compiled = effect_lang.compile_effect(text)
        self.assertIsNotNone(compiled, text)
        self.assertEqual(compiled['name'], 'signed_dual_stat', text)
        return compiled

    def test_both_sides_are_hit_by_the_real_card(self):
        compiled = self._compile(self.facts.get('root_out_the_enemy')['effect'])
        spec = {'self': {'cp': 20, 'support': [self.infantry, None, None, None]},
                'opp': {'cp': 20, 'frontline': [self.tank, None, None, None]}}
        gs, actions = self._actions(spec)
        mine = gs.players['self'].support[0]
        theirs = gs.players['opp'].frontline[0]
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(sorted(result['hits']), sorted([mine.inst, theirs.inst]))
        for inst in (mine, theirs):
            self.assertEqual(inst.attack_delta, -1, '第一个数字落攻击力')
            self.assertEqual(inst.defense_delta, -2, '第二个数字落防御力')
        self.assertEqual([m.kind for m in actions.mutations],
                         ['signed_stat_buff', 'signed_stat_buff'])

    def test_enemy_scope_touches_only_the_opponent(self):
        compiled = self._compile(SYNTHETIC_ENEMY)
        spec = {'self': {'cp': 20, 'support': [self.infantry, None, None, None]},
                'opp': {'cp': 20, 'support': [self.tank, None, None, None]}}
        gs, actions = self._actions(spec)
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(gs.players['opp'].support[0].attack_delta, -1)
        self.assertEqual(gs.players['opp'].support[0].defense_delta, -2)
        self.assertEqual(gs.players['self'].support[0].attack_delta, 0, '不得碰本方单位')

    def test_target_scope_needs_a_target(self):
        compiled = self._compile(SYNTHETIC_TARGET)
        self.assertTrue(compiled['requires_target'])
        spec = {'self': {'cp': 20, 'support': [self.infantry, None, None, None]}}
        gs, actions = self._actions(spec)
        missing = compiled['run'](actions, 'self')
        self.assertFalse(missing['ok'])
        self.assertIn('指定目标', missing['reason'])
        self.assertEqual(gs.players['self'].support[0].attack_delta, 0, '拒绝时零状态改动')
        target = gs.players['self'].support[0]
        ok = compiled['run'](actions, 'self', target=target)
        self.assertTrue(ok['ok'], ok)
        self.assertEqual((target.attack_delta, target.defense_delta), (1, -2))

    def test_self_scope_needs_the_source_instance(self):
        compiled = self._compile(SYNTHETIC_SELF)
        self.assertEqual((compiled['attack'], compiled['defense']), (-2, 1))
        gs, actions = self._actions({'self': {'cp': 20}})
        missing = compiled['run'](actions, 'self')
        self.assertFalse(missing['ok'])
        self.assertIn('自身实例', missing['reason'])
        inst = gs.new_instance(self.tank, 'self', 'support')
        gs.players['self'].place(inst, 'support', 0)
        ok = compiled['run'](actions, 'self', target=inst)
        self.assertTrue(ok['ok'], ok)
        self.assertEqual((inst.attack_delta, inst.defense_delta), (-2, 1))

    def test_empty_board_is_reported_not_invented(self):
        compiled = self._compile(self.facts.get('root_out_the_enemy')['effect'])
        gs, actions = self._actions({'self': {'cp': 20}, 'opp': {'cp': 20}})
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['hits'], [])
        self.assertEqual(actions.mutations, [])

    def test_missing_context_is_refused_not_raised(self):
        compiled = self._compile(self.facts.get('root_out_the_enemy')['effect'])
        result = compiled['run'](None, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('reason', result)


if __name__ == '__main__':
    unittest.main(verbosity=2)
