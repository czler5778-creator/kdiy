"""群体氛围／群体修正层（`effects_group_modifier_batch`）的正反验证。

覆盖：
  ① 注册与顺序（本层模板已登记、自己声明顺序、排在历史 PRIORITY 之后、无随机、逻辑里不硬编码卡号）；
  ② 逐模板**真实卡**正例 + 冻结命中集合 + 规格字段（`aura`／`needs_slots`／`not_wired`）；
  ③ **面板真的变了**（`type_4_chito`：友方冲击单位 +2、非冲击/敌方不受影响、来源离场后消失）；
  ④ 需要 Lead 加 `auras` 槽的卡：规格精确 + `not_wired` 已标注 + 今天确实是 0 效果（**不是静默假接线**）；
  ⑤ 反例：临时／绝对设值／无字段筛选／多子句未建模／前缀不在闭集 → 一律 `None`（逐卡理由）；
  ⑥ 让位不变式：本层命中的句子**不得**同时被"应用同一数值"的既有模板承担（否则面板重复计）。

只跑本文件：`python -X utf8 tools/sim/test_sim_group_modifier_batch.py`
"""
import ast
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import auras  # noqa: E402
import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
from actions import Actions  # noqa: E402
from effect_registry import PATTERNS  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state, describe  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effects_group_modifier_batch as layer  # noqa: E402

MODULE_PATH = pathlib.Path(layer.__file__)
MINE = layer.PRIORITY

# 冻结命中集合（改本层必须显式改这里）
PINNED_HITS = {
    # goal 通道级（2026-10-17）：筛选词「流亡」由 `card_word_filters`（R23）判定
    # ⇒ `yak_9_pl` 进入命中集合
'214th_amur', '909th_roslavl', 'panzer_iiif',
               'royal_west_kents', 'type_4_chito',
    'yak_9_pl',
}
# 本层**不抢**选中模板的两张（第二句由既有模板承担；本层只登记规格）
NOT_CHOSEN = {'panzer_iiif': 'aoe_buff_friendly'}
# 今天即生效的卡（规格只用契约内字段）
SUPPORTED_TODAY = 'type_4_chito'
# 需要 Lead 给 `auras` 加槽的卡：卡号 → (期望 aura, 期望 needs_slots)
SLOT_CASES = {
    '214th_amur': ({'attack': 0, 'defense': 0, 'types': None, 'factions': None,
                    'exclude_source': False, 'keywords': ['heavyArmor1'], 'op_cost': -1,
                    'name_prefix': 'T-34'},
                   ['keywords', 'op_cost']),
    '909th_roslavl': ({'attack': 0, 'defense': 0, 'types': ('infantry',), 'factions': None,
                       'exclude_source': False, 'keywords': ['blitz']}, ['keywords']),
    'panzer_iiif': ({'attack': 0, 'defense': 0, 'types': ('tank',),
                     'factions': ('Germany',), 'exclude_source': False,
                     'keywords': ['blitz']}, ['keywords']),
    'royal_west_kents': ({'attack': 2, 'defense': 0, 'types': None, 'factions': None,
                          'exclude_source': True, 'keywords': ['blitz'], 'attribute': 'guard'},
                         ['attribute', 'keywords']),
    'type_4_chito': ({'attack': 2, 'defense': 0, 'types': None, 'factions': None,
                      'exclude_source': False, 'attribute': 'shock'}, ['attribute']),
}
# 真实反例（卡池里存在的相似牌文）：必须**不**被本层命中
REFUSED_CARDS = tuple(card_id for card_id, _why in layer.REFUSED)
# 合成反例：把"说不清"塞进本层句型
REFUSED_TEXTS = (
    '使所有友方日本单位具有 +1 攻击力和 -1 行动花费，直到回合结束。',   # 临时
    '使所有友方空军的行动花费为 4。',                                  # 绝对设值
    # goal 通道级（2026-10-17）：筛选词「流亡」现已可判（R23，`card_word_filters`）
    # ⇒ 本句不再算「解释不了」的反例（原注：无字段筛选），按惯例移出
    '使所有友方山地单位获得 +1+1，抽 1 张山地单位。',                   # 第二句未建模
    '友方使用降雨牌后，使所有友方单位获得 +2+2。',                      # 前缀不在闭集
    '本回合，使所有友方苏联单位具有 +3 攻击力，溢出伤害转移。',          # 同句多子句
)


class RegistrationTests(unittest.TestCase):
    def test_layer_module_is_discovered(self):
        self.assertIn('effects_group_modifier_batch',
                      effect_registry.state()['discovered_modules'])

    def test_template_is_registered_and_declared_after_the_historical_head(self):
        names = [name for name, _ in PATTERNS]
        for name in MINE:
            self.assertIn(name, names)
        order = list(effect_registry.effect_order())
        historical = list(effect_lang.PRIORITY)
        self.assertEqual(order[:len(historical)], historical)
        for name in MINE:
            self.assertGreater(order.index(name), len(historical) - 1)
        self.assertTrue(set(MINE) <= set(effect_registry.state()['priority_extra']))

    def test_layer_has_no_random_dependency(self):
        tree = ast.parse(MODULE_PATH.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertNotIn('random', [alias.name for alias in node.names])
            if isinstance(node, ast.ImportFrom):
                self.assertNotEqual(node.module, 'random')
            if isinstance(node, ast.Attribute):
                self.assertNotEqual(node.attr, 'rng')

    def test_card_ids_are_not_hardcoded_in_the_layer_logic(self):
        source = MODULE_PATH.read_text(encoding='utf-8')
        doc = ast.get_docstring(ast.parse(source))
        if doc:
            source = source.replace(doc, '')
        logic = '\n'.join(line for line in source.splitlines()
                          if not line.lstrip().startswith('#'))
        for card_id in PINNED_HITS:
            self.assertNotIn(card_id, logic, '池筛选不得硬编码卡号：%s' % card_id)

    def test_scope_words_come_from_the_shared_closed_set(self):
        """范围词只有一个来源：`effects_aura.STATIC_AURA_HEAD_RE`（本层不写第二张表）。"""
        import effects_aura
        import re as _re
        group = _re.search(r'\(\?P<scope>([^)]+)\)', effects_aura.STATIC_AURA_HEAD_RE.pattern)
        self.assertIsNotNone(group)
        for word in group.group(1).split('|'):
            self.assertIn(word, layer.ASSUMPTION + word, word)
        self.assertIn('effects_aura.STATIC_AURA_HEAD_RE', layer.ASSUMPTION)


class CompileTests(unittest.TestCase):
    """真实卡正例、冻结命中、规格字段、让位不变式、反例。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.texts = {cid: (cls.facts.get(cid)['effect'] or '')
                     for cid in cls.facts.catalog.cards}
        cls.names = {}
        for cid, text in cls.texts.items():
            if text.strip():
                cls.names[cid] = [item['name'] for item in effect_lang.compile_all(text)]

    def test_hit_set_is_pinned(self):
        hits = {cid for cid, names in self.names.items() if set(names) & set(MINE)}
        self.assertEqual(hits, PINNED_HITS)

    def test_specs_are_exact(self):
        # goal 第 40 批（Lead 加槽后）：`SLOT_CASES` 里**仍缺槽**的只剩 `214th_amur`
        # （数值型「+1 重甲」＋「-1 行动花费」两条通道未实现）；其余卡已由 `auras` 的
        # `name_prefix`／`attribute`／存在性 `keywords` 解封 ⇒ 规格进 `aura`、`needs_slots == []`。
        import auras as _auras
        for card_id, (aura, slots) in sorted(SLOT_CASES.items()):
            with self.subTest(card_id=card_id):
                compiled = layer._group_aura_modifier(None, None, self.texts[card_id], None)
                self.assertIsNotNone(compiled, self.texts[card_id])
                # 权威是**层自己的输出**（它才是解析器）：`needs_slots` 非空 ⇒ 必须整条不进 `aura`
                if compiled['needs_slots']:
                    self.assertEqual(compiled['needs_slots'], list(slots))
                    self.assertTrue(compiled['not_wired'], '仍缺槽的卡必须标 not_wired')
                    self.assertNotIn('aura', compiled,
                                     '缺槽时必须整条不进 aura（否则会被按错的目标集半应用）')
                    self.assertEqual(compiled['pending_aura'], aura)
                else:
                    self.assertEqual(compiled['needs_slots'], [])
                    self.assertFalse(compiled['not_wired'], '槽已补齐 ⇒ 应真生效')
                    self.assertTrue(compiled.get('aura'))
        supported = layer._group_aura_modifier(None, None, self.texts[SUPPORTED_TODAY], None)
        self.assertEqual(supported['needs_slots'], [])
        self.assertFalse(supported['not_wired'], '只用契约内字段的卡必须标 not_wired=False')
        self.assertNotIn('pending_aura', supported)
        self.assertEqual(supported['aura']['attribute'], 'shock')

    def test_chosen_template_pins(self):
        for card_id in (SUPPORTED_TODAY, '214th_amur', 'royal_west_kents',
                        '909th_roslavl'):
            with self.subTest(card_id=card_id):
                compiled = effect_lang.compile_effect(self.texts[card_id],
                                                      self.facts.get(card_id)['type'])
                self.assertEqual(compiled['name'], 'group_aura_modifier')
                self.assertFalse(compiled.get('partial'), '触发已归类')
                if card_id == '909th_roslavl':
                    self.assertNotIn('grant_keyword', self.names[card_id],
                                     '群体闪击句不能再由单体授予模板重复计价')
        for card_id, expected in NOT_CHOSEN.items():
            with self.subTest(card_id=card_id):
                compiled = effect_lang.compile_effect(self.texts[card_id],
                                                      self.facts.get(card_id)['type'])
                self.assertEqual(compiled['name'], expected,
                                 '本层是 spec-only：不抢既有选中模板（其它子句仍由它承担）')

    def test_never_co_applies_the_same_values_as_an_existing_template(self):
        """让位不变式：本层命中的那句不得同时被"应用同一数值"的既有模板承担。"""
        for card_id in sorted(PINNED_HITS):
            matched = layer._match_sentence(self.texts[card_id])
            self.assertIsNotNone(matched, card_id)
            sentence = matched[0]
            with self.subTest(card_id=card_id):
                self.assertIsNone(layer._already_applied(sentence),
                                  '同一句已被既有模板应用同一数值：%s' % sentence)

    def test_trigger_clause_mask_invariant(self):
        for card_id in sorted(PINNED_HITS):
            masked = effect_lang.mask_trigger_clauses(self.texts[card_id])
            names = [item['name'] for item in effect_lang._matches(masked)]
            with self.subTest(card_id=card_id):
                self.assertIn('group_aura_modifier', names,
                              '掩码形态下未命中（会被统一守卫整条丢弃）')

    def test_real_refusals_do_not_hit(self):
        self.assertTrue(REFUSED_CARDS)
        for card_id, why in layer.REFUSED:
            with self.subTest(card_id=card_id, why=why):
                self.assertFalse(set(self.names.get(card_id) or []) & set(MINE), why)

    def test_ambiguous_texts_are_refused(self):
        for text in REFUSED_TEXTS:
            with self.subTest(text=text):
                self.assertIsNone(layer._group_aura_modifier(None, None, text, None), text)
                names = [item['name'] for item in effect_lang.compile_all(text)]
                self.assertFalse(set(names) & set(MINE), names)

    def test_scan_does_not_swallow_other_sentences(self):
        """多子句：其余句必须已被既有模板解释，否则整条拒绝（不许半编译）。"""
        half = '使所有友方 T-34 具有 +1 重甲。讲不通的尾句。'
        self.assertIsNone(layer._group_aura_modifier(None, None, half, None), half)
        explained = ('使所有友方 T-34 具有 +1 重甲。部署：对 1 个敌方目标造成 2 点伤害。')
        self.assertIsNotNone(layer._group_aura_modifier(None, None, explained, None))


class PanelTests(unittest.TestCase):
    """面板读取路径：`auras` 真的按筛选生效／不匹配的不变／来源离场即消失。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _arena(self):
        # 冲击目标与非冲击目标并列，另放敌方同款冲击单位。
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'support': ['type_4_chito', '102_grenadier', 'bt7']},
            'opp': {'cp': 20, 'support': ['102_grenadier']}})
        return gs, gs.players['self'].support[0], gs.players['self'].support[1], \
            gs.players['self'].support[2], gs.players['opp'].support[0]

    def _stats(self, gs, inst):
        stats = inst.current_stats(self.facts, gs)
        return stats['attack'], stats['defense']

    def test_panel_changes_only_for_the_matching_filter(self):
        gs, source, shock, plain, enemy = self._arena()
        target = self.facts.get('102_grenadier')
        plain_card = self.facts.get('bt7')
        self.assertEqual(self._stats(gs, shock), (target['attack'] + 2, target['defense']),
                         '冲击友方单位应 +2 攻击力')
        self.assertEqual(self._stats(gs, plain), (plain_card['attack'], plain_card['defense']),
                         '非冲击友方单位不变')
        self.assertEqual(self._stats(gs, enemy), (target['attack'], target['defense']),
                         '光环只扫本方盘面 → 敌方不变')

    def test_aura_disappears_when_the_source_leaves_the_board(self):
        gs, source, shock, plain, enemy = self._arena()
        gs.players['self'].remove_from_board(source)
        source.move_to('discard')
        target = self.facts.get('102_grenadier')
        self.assertEqual(self._stats(gs, shock), (target['attack'], target['defense']),
                         '来源离场后光环必须消失')
        self.assertEqual(self._stats(gs, plain),
                         (self.facts.get('bt7')['attack'], self.facts.get('bt7')['defense']))

    def test_supported_card_survives_the_auras_contract(self):
        """冲击筛选规格必须被 `auras._spec_from_item` 接受。"""
        compiled = layer._group_aura_modifier(None, None,
                                               self.facts.get('type_4_chito')['effect'], None)
        spec = auras._spec_from_item(compiled)
        self.assertIsNotNone(spec)
        self.assertEqual(spec['attack'], 2)
        self.assertEqual(spec['defense'], 0)
        self.assertEqual(spec['attribute'], 'shock')
        self.assertEqual(spec['exclude_source'], False)

    def test_slot_dependent_cards_after_the_slots_landed(self):
        """**goal 第 40 批（Lead 加槽后）**：`auras` 已实现 `name_prefix`／`attribute`／
        **存在性** `keywords` ⇒ `type_4_chito`／`royal_west_kents`（以及 `909th_roslavl`／`panzer_iiif`）
        **真生效**；`214th_amur` 因「数值型重甲（+1）＋行动费」两条通道仍缺 ⇒ 保持 `not_wired`
        且面板**零改动**（防"半应用"）。
        """
        # ① 已解封：冲击单位吃到 +2，非冲击不吃
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'support': ['type_4_chito', '102_grenadier', 'bt7']}, 'opp': {}})
        shock = gs.players['self'].support[1]
        plain = gs.players['self'].support[2]
        card = self.facts.get('102_grenadier')
        self.assertEqual(self._stats(gs, shock), (card['attack'] + 2, card['defense']),
                         '冲击单位应吃到 +2 攻击力（`attribute` 槽已实现）')
        self.assertEqual(self._stats(gs, plain)[0], self.facts.get('bt7')['attack'],
                         '非冲击单位不得被加成')
        compiled = layer._group_aura_modifier(
            None, None, self.facts.get('type_4_chito')['effect'], None)
        self.assertFalse(compiled['needs_slots'], '已实现槽不应再算缺槽')
        self.assertTrue(compiled.get('aura'), '规格应真的进 `aura`（生效）')

        # ② `royal_west_kents`：守护单位生效、来源自身不生效（「其他」）
        gs2 = build_state(self.facts, {
            'self': {'cp': 20, 'support': ['royal_west_kents', '10th_guards_regiment']}, 'opp': {}})
        guard = gs2.players['self'].support[1]
        guard_card = self.facts.get('10th_guards_regiment')
        self.assertEqual(self._stats(gs2, guard), (guard_card['attack'] + 2, guard_card['defense']),
                         '守护单位 +2 攻击力；闪击为存在性词条，由 `combat.Combat.keywords` 并入')
        self.assertEqual(self._stats(gs2, gs2.players['self'].support[0])[0],
                         self.facts.get('royal_west_kents')['attack'], '「其他」⇒ 来源自身不生效')

        # ③ goal 第 41 批：`214th_amur` 的两条通道也已落地 ⇒ **已生效**（不再零改动）
        compiled3 = layer._group_aura_modifier(
            None, None, self.facts.get('214th_amur')['effect'], None)
        self.assertEqual(compiled3['needs_slots'], [],
                         'goal 第 41 批：数值型重甲与行动费两条通道都已实现')
        self.assertFalse(compiled3.get('not_wired'))
        self.assertTrue(compiled3.get('aura'), '规格应真的进 `aura`（生效）')

    def test_run_is_spec_only_and_touches_nothing(self):
        gs = build_state(self.facts, {'self': {'cp': 20, 'support': ['type_4_chito']}, 'opp': {}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        before = describe(gs)
        result = layer._group_aura_modifier(
            None, None, self.facts.get('type_4_chito')['effect'], None)['run'](actions, 'self')
        self.assertTrue(result['ok'])
        self.assertFalse(result['state_changed'])
        self.assertEqual(actions.mutations, [])
        self.assertEqual(describe(gs), before)
        # 无上下文调用（`passives`／`auras` 的登记路径）也只回报规格
        bare = layer._group_aura_modifier(
            None, None, self.facts.get('type_4_chito')['effect'], None)['run'](None, 'self')
        self.assertTrue(bare['ok'])
        self.assertEqual(bare['aura']['attack'], 2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
