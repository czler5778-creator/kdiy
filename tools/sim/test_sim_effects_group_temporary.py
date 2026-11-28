"""群体临时修正层测试：真实牌文正例／反例、范围词单一来源、temporary_buffs 到期落账。

三条边界都要有据可查：

  1. **真实牌文正例**逐卡 pin（`PINNED_HITS`）：`4th_alabama`（"抽取："前缀）、`burning_sun`、
     `close_combat`、`rally`（群体增益那一句；"抽 1 张牌"由历史 `draw` 承担）。
  2. **范围词只有一个来源**：`SCOPE_WORDS` 必须与 `effects_aura.STATIC_AURA_HEAD_RE` 的范围组
     逐项一致；本文件**独立**再做一次 ast 扫描，证明 `effects_group_temporary` 源码里没有
     第二张范围词表（不依赖模块自带的断言）。
  3. **临时修正走既有 `temporary_buffs`**：应用后 `temporary_buffs` 落账 `(当前回合, 攻, 防)`，
     `expire_temporary_buffs(gs.turn)` 复原（与 `turn_flow.TurnFlow.end` 的调用同口径），
     而 `gs.turn - 1` 时不提前清除。
"""
import ast
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
import effects_aura  # noqa: E402
import effects_group_temporary  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402

MODULE_PATH = pathlib.Path(__file__).resolve().parent / 'effects_group_temporary.py'

NEW_TEMPLATES = tuple(effects_group_temporary.PRIORITY)

# 逐牌冻结清单：本层在真实卡池里的全部命中
PINNED_HITS = {
    'group_temporary_stat': ('4th_alabama', 'burning_sun', 'close_combat', 'rally'),
}

# 命中的牌上允许的**其它**模板（rally 的"抽 1 张牌"是历史 draw 的事）
ALLOWED_CO_OCCURRENCE = {'rally': {'draw'}}

# 相似但必须**不命中**的真实牌文
REFUSED = (
    ('heatwave', '同句并列两组范围且没有"友方"（"所有陆军…，空军…"）'),
    ('for_the_emperor', '同句还改行动花费，而 temporary_buffs 只有攻/防两个槽'),
    ('101st_bezhitsa', 'Lead 点名反例：用"获得"且**没有**"直到回合结束"，不是临时修正'),
    ('model_25', '单体写法"使 1 个友方步兵"'),
    ('old_hares', '单体写法"使 1 个步兵或坦克"'),
    ('burst_of_fire', '单体写法"使 1 个友方战斗机"，且尾随"和奋战"'),
    ('blitzkrieg', '用"获得"＋"前线所有友方单位"，且同句改行动花费'),
    ('katzmann_regiment', '改的是行动花费，不是攻防'),
    ('a20_havoc', '改的是行动花费'),
    ('3rd_kure_snlf', '改的是行动花费，且句首是触发从句'),
    ('35th_rifle_regiment', '改的是部署花费'),
    ('scatter_tactics', '敌方群体＋"获得"＋句首触发从句（归触发层）'),
    ('defiant_mk_i', '句首是条件从句，且是单体"具有 +2 攻击力"'),
    ('sd_kfz_2509', '句首是触发从句'),
    ('sd_kfz_10_pak_38', '句首是触发从句'),
    ('confusion', '是"控制 1 个…敌方单位"，不是面板修正'),
    ('hudson_mk_iii', '改的是词条（奋战），且句首是触发从句'),
    ('t19_howitzer', '改的是词条（守护）'),
    ('volunteer_corps', '是"移除 1 个单位"'),
    ('b4_203mm_howitzer', '对象是"受到本单位伤害的单位"，不在闭集里；且是"具有 -3 攻击力"'),
)

# 合成句（卡池里没有同形真实牌文）：覆盖"排除来源"档与防御力／负号分支
SYNTHETIC_OTHER = '使其他友方单位具有 +1 攻击力，直到回合结束。'
SYNTHETIC_DEFENSE = '使所有友方步兵具有 +2 防御力，直到回合结束。'
SYNTHETIC_NEGATIVE = '使所有友方步兵具有 -1 攻击力，直到回合结束。'


# goal round 63: these 12 cards are the INTENDED consequence of the first-sentence preference
# (winner required a target but the first sentence's template does not => the card was unplayable).
INTENDED_FIRST_SENTENCE_20261017 = ['audacity', 'gordon_highlanders', 'hull_down', 'ijn_akagi', 'imperial_weapon_no_2', 'iron_division', 'jet_prototype', 'kings_african_rifles', 'maus', 'mobile_defense', 'the_silent_seventh', 'the_white_death']


def _code_string_literals():
    """本模块源码里的**代码**字符串字面量（docstring 与注释天然不在其中）。"""
    source = MODULE_PATH.read_text(encoding='utf-8')
    tree = ast.parse(source)
    docstrings = set()
    for node in ast.walk(tree):
        body = getattr(node, 'body', None)
        if (isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                and body and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)):
            docstrings.add(id(body[0].value))
    return [node.value for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
            and id(node) not in docstrings]


def _item_of(card_id, texts, facts):
    """取该卡**本层模板**的编译结果（不用 `compile_effect`——历史模板可能选中别的）。"""
    for item in effect_lang.compile_all(texts[card_id]):
        if item['name'] == 'group_temporary_stat':
            return item
    raise AssertionError('group_temporary_stat 未命中 %s：%s' % (card_id, texts[card_id]))


class CompileTests(unittest.TestCase):
    """编译层：真实正例、逐卡 pin、反例、范围词单一来源、结构不变式。"""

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
        for template in NEW_TEMPLATES:
            card_ids = PINNED_HITS[template]
            self.assertTrue(card_ids, '%s 没有正例' % template)
            for card_id in card_ids:
                self.assertIn(template, self._names(card_id),
                              '%s 未命中 %s：%s' % (template, card_id, self.texts[card_id]))

    def test_hit_sets_are_pinned(self):
        for template, card_ids in PINNED_HITS.items():
            with self.subTest(template=template):
                self.assertEqual(self._hits(template), set(card_ids))

    def test_positives_carry_the_written_numbers(self):
        expected = {'4th_alabama': (1, 0, '所有'), 'burning_sun': (3, 0, '所有'),
                    'close_combat': (3, 0, '所有'), 'rally': (1, 0, '所有')}
        for card_id, (attack, defense, scope) in expected.items():
            with self.subTest(card_id=card_id):
                # 逐卡取**本层**的编译结果：rally 的"抽 1 张牌"由历史 draw 承担，
                # `compile_effect` 会选 draw（历史 PRIORITY 头恒先于本层），所以这里用 compile_all。
                compiled = _item_of(card_id, self.texts, self.facts)
                self.assertEqual(compiled['name'], 'group_temporary_stat')
                self.assertEqual((compiled['attack'], compiled['defense']), (attack, defense))
                self.assertEqual(compiled['scope'], scope)
                self.assertEqual(compiled['until'], '直到回合结束')
                self.assertFalse(compiled['requires_target'])
        self.assertEqual(effect_lang.compile_effect(self.texts['rally'])['name'], 'draw',
                         'rally 的选中模板仍是历史 draw（本层只补编译，不抢历史优先级）')

    def test_similar_real_texts_are_refused(self):
        for card_id, why in REFUSED:
            with self.subTest(card_id=card_id):
                self.assertNotIn('group_temporary_stat', self._names(card_id),
                                 '%s（%s）被误命中：%s' % (card_id, why, self.texts[card_id]))

    def test_lead_named_negative_has_no_until_end(self):
        """Lead 点名的反例：用"获得"且没有"直到回合结束" → 不是临时修正。"""
        text = self.texts['101st_bezhitsa']
        self.assertNotIn('直到回合结束', text)
        self.assertIn('获得', text)
        self.assertNotIn('group_temporary_stat', self._names('101st_bezhitsa'))

    # ── 范围词单一来源 ───────────────────────────────────────
    def test_scope_words_come_from_effects_aura(self):
        shared = effects_aura.STATIC_AURA_HEAD_RE
        group = re.search(r'\(\?P<scope>([^)]+)\)', shared.pattern)
        self.assertIsNotNone(group, 'effects_aura 的头段必须有 scope 组')
        self.assertEqual(tuple(group.group(1).split('|')), effects_group_temporary.SCOPE_WORDS)

    def test_no_second_scope_table_in_source(self):
        """独立复算：本模块源码里没有范围词表（不依赖模块自带的断言）。"""
        words = effects_group_temporary.SCOPE_WORDS
        self.assertTrue(words, '共享闭集必须可用')
        for literal in _code_string_literals():
            with self.subTest(literal=literal[:24]):
                self.assertNotIn(literal, words, '表元素不得是范围词字面量')
                self.assertLessEqual(len([w for w in words if w in literal]), 1,
                                     '字面量里不得拼出多个范围词：%r' % literal)

    def test_module_assertion_passes_and_is_callable(self):
        self.assertTrue(effects_group_temporary._assert_no_second_scope_table())
        self.assertEqual(effects_group_temporary.EXCLUDE_SOURCE_WORD,
                         effects_group_temporary.SCOPE_WORDS[1],
                         '排除来源那一档必须由共享实现推出')

    def test_missing_shared_head_refuses_compilation(self):
        """取不到共享闭集时**拒绝编译**（不自己写一份词表）。"""
        original = effects_group_temporary._SHARED
        effects_group_temporary._SHARED = None
        try:
            self.assertIsNone(effects_group_temporary._match_head(
                '使所有友方单位具有 +1 攻击力，直到回合结束。'))
            self.assertIsNone(effect_lang.compile_effect(
                '使所有友方单位具有 +1 攻击力，直到回合结束。'))
        finally:
            effects_group_temporary._SHARED = original

    # ── 结构不变式 ──────────────────────────────────────────
    def test_co_occurrence_is_limited_to_documented_historical_template(self):
        for card_id, text in self.texts.items():
            if not text.strip():
                continue
            names = [item['name'] for item in effect_lang.compile_all(text)]
            if not set(names) & set(NEW_TEMPLATES):
                continue
            others = set(names) - set(NEW_TEMPLATES)
            self.assertLessEqual(others, ALLOWED_CO_OCCURRENCE.get(card_id, set()),
                                 '%s 与本层共现了未登记的模板：%s' % (card_id, names))

    def test_no_existing_card_changes_its_chosen_template(self):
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
                continue          # 只有本层模板命中 → 本层新增覆盖
            after = effect_lang.compile_effect(text)['name']
            self.assertEqual(before, after, '%s：%s' % (card_id, text))

    def test_new_template_ranks_after_every_historical_template(self):
        order = list(effect_registry.effect_order())
        historical = list(effect_lang.PRIORITY)
        self.assertEqual(order[:len(historical)], historical)
        for name in NEW_TEMPLATES:
            self.assertGreater(order.index(name), len(historical) - 1, name)
            self.assertIn(name, effect_registry.state()['priority_extra'])

    def test_card_ids_are_not_hardcoded_in_the_layer(self):
        for card_ids in PINNED_HITS.values():
            for card_id in card_ids:
                for literal in _code_string_literals():
                    self.assertNotIn(card_id, literal, '不得硬编码卡号：%s' % card_id)

    def test_layer_has_no_random_dependency(self):
        tree = ast.parse(MODULE_PATH.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertNotIn('random', [alias.name for alias in node.names])
            if isinstance(node, ast.ImportFrom):
                self.assertNotEqual(node.module, 'random')
            if isinstance(node, ast.Attribute):
                self.assertNotEqual(node.attr, 'rng')


class ExecutionTests(unittest.TestCase):
    """执行层：真的写到攻击力／防御力，走 temporary_buffs 账，到期能复原。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.by_type = {}
        for card_id, raw in cls.facts.catalog.cards.items():
            cls.by_type.setdefault(raw.get('type'), card_id)

    def _actions(self, spec=None):
        gs = build_state(self.facts, spec or {'self': {'cp': 20}})
        return gs, Actions(gs, {})

    def _compile(self, text):
        compiled = effect_lang.compile_effect(text)
        self.assertIsNotNone(compiled, text)
        self.assertEqual(compiled['name'], 'group_temporary_stat', text)
        return compiled

    def test_all_scope_hits_every_friendly_unit_and_registers_the_ledger(self):
        compiled = self._compile(self.facts.get('4th_alabama')['effect'])
        spec = {'self': {'cp': 20, 'support': [self.by_type['infantry'], self.by_type['tank']]},
                'opp': {'cp': 20, 'support': [self.by_type['infantry']]}}
        gs, actions = self._actions(spec)
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['hits']), 2)
        for inst in gs.players['self'].units_on_board():
            self.assertEqual(inst.attack_delta, 1)
            self.assertEqual(inst.defense_delta, 0)
            self.assertEqual(inst.temporary_buffs, [(gs.turn, 1, 0)])
        self.assertEqual(gs.players['opp'].support[0].attack_delta, 0, '不得碰敌方')
        self.assertEqual([m.kind for m in actions.mutations],
                         ['group_temporary_buff', 'group_temporary_buff'])

    def test_type_filter_only_buffs_the_named_type(self):
        compiled = self._compile(self.facts.get('close_combat')['effect'])   # 所有友方步兵
        spec = {'self': {'cp': 20, 'support': [self.by_type['infantry'],
                                               self.by_type['tank'],
                                               self.by_type['artillery']]}}
        gs, actions = self._actions(spec)
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        support = gs.players['self'].support
        self.assertEqual(support[0].attack_delta, 3, '步兵 +3')
        self.assertEqual(support[1].attack_delta, 0, '坦克不吃"步兵"')
        self.assertEqual(support[2].attack_delta, 0, '炮兵不吃"步兵"')
        self.assertEqual(result['skipped'], [support[1].inst, support[2].inst])

    def test_air_filter_uses_the_shared_filter_parser(self):
        compiled = self._compile(self.facts.get('burning_sun')['effect'])    # 所有友方空军
        self.assertEqual(compiled['types'], ('fighter', 'bomber'))
        spec = {'self': {'cp': 20, 'support': [self.by_type['fighter'],
                                               self.by_type['infantry']]}}
        gs, actions = self._actions(spec)
        compiled['run'](actions, 'self')
        self.assertEqual(gs.players['self'].support[0].attack_delta, 3)
        self.assertEqual(gs.players['self'].support[1].attack_delta, 0)

    def test_expiry_restores_the_panel_at_turn_end(self):
        compiled = _item_of('rally', {cid: (self.facts.get(cid)['effect'] or '')
                                      for cid in self.facts.catalog.cards}, self.facts)
        spec = {'self': {'cp': 20, 'support': [self.by_type['infantry']]}}
        gs, actions = self._actions(spec)
        inst = gs.players['self'].support[0]
        compiled['run'](actions, 'self')
        self.assertEqual(inst.attack_delta, 1)
        self.assertFalse(inst.expire_temporary_buffs(gs.turn - 1), '未到回合结束不得提前清除')
        self.assertEqual(inst.attack_delta, 1)
        self.assertTrue(inst.expire_temporary_buffs(gs.turn), 'turn_flow.end 的同一调用')
        self.assertEqual(inst.attack_delta, 0)
        self.assertEqual(inst.temporary_buffs, [])

    def test_exclude_source_scope_skips_the_source_when_given(self):
        compiled = self._compile(SYNTHETIC_OTHER)
        self.assertTrue(compiled['exclude_source'])
        self.assertEqual(compiled['scope'], effects_group_temporary.EXCLUDE_SOURCE_WORD)
        spec = {'self': {'cp': 20, 'support': [self.by_type['infantry'],
                                               self.by_type['tank']]}}
        gs, actions = self._actions(spec)
        source, other = gs.players['self'].support[0], gs.players['self'].support[1]
        result = compiled['run'](actions, 'self', target=source)
        self.assertTrue(result['ok'], result)
        self.assertTrue(result['source_known'])
        self.assertEqual(source.attack_delta, 0, '"排除来源"那一档不含来源自身')
        self.assertEqual(other.attack_delta, 1)
        # 反例：不传 target 时按"不排除"处理并如实标注
        gs2, actions2 = self._actions(spec)
        result2 = compiled['run'](actions2, 'self')
        self.assertFalse(result2['source_known'])
        self.assertEqual(gs2.players['self'].support[0].attack_delta, 1)

    def test_defense_branch_lands_on_defense(self):
        compiled = self._compile(SYNTHETIC_DEFENSE)
        self.assertEqual((compiled['attack'], compiled['defense']), (0, 2))
        spec = {'self': {'cp': 20, 'support': [self.by_type['infantry']]}}
        gs, actions = self._actions(spec)
        compiled['run'](actions, 'self')
        inst = gs.players['self'].support[0]
        self.assertEqual((inst.attack_delta, inst.defense_delta), (0, 2))
        self.assertEqual(inst.temporary_buffs, [(gs.turn, 0, 2)])

    def test_negative_sign_lands_as_a_penalty(self):
        compiled = self._compile(SYNTHETIC_NEGATIVE)
        self.assertEqual(compiled['attack'], -1)
        spec = {'self': {'cp': 20, 'support': [self.by_type['infantry']]}}
        gs, actions = self._actions(spec)
        compiled['run'](actions, 'self')
        inst = gs.players['self'].support[0]
        self.assertEqual(inst.attack_delta, -1)
        self.assertEqual(inst.temporary_buffs, [(gs.turn, -1, 0)])
        inst.expire_temporary_buffs(gs.turn)
        self.assertEqual(inst.attack_delta, 0)

    def test_zero_and_unmodeled_tails_are_refused(self):
        for text in ('使所有友方单位具有 +0 攻击力，直到回合结束。',
                     '使所有友方单位具有 +1 攻击力和 -1 行动花费，直到回合结束。',
                     '使所有友方单位具有 +1 攻击力。',
                     '使所有陆军具有 +1 攻击力，直到回合结束。',
                     '使所有友方单位获得 +1 攻击力，直到回合结束。'):
            with self.subTest(text=text):
                names = [item['name'] for item in effect_lang.compile_all(text)]
                self.assertNotIn('group_temporary_stat', names, text)

    def test_empty_board_and_missing_context(self):
        compiled = self._compile(self.facts.get('close_combat')['effect'])
        gs, actions = self._actions({'self': {'cp': 20}})
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['hits'], [])
        self.assertEqual(actions.mutations, [])
        missing = compiled['run'](None, 'self')
        self.assertFalse(missing['ok'])
        self.assertIn('assumption', missing, '未核实口径必须在拒绝时也带着')

    def test_assumption_is_reported(self):
        compiled = self._compile(self.facts.get('burning_sun')['effect'])
        self.assertIn('temporary_buffs', compiled['assumption'])
        result = compiled['run'](None, 'self')
        self.assertIn('temporary_buffs', result['assumption'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
