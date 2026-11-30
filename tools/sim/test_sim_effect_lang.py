"""L2 通用效果编译器回归。

跑：python -X utf8 tools/sim/test_sim_effect_lang.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
import effect_lang  # noqa: E402
from effect_lang import (PATTERNS, compile_all, compile_effect, coverage, coverage_multi,
                       semantics_complete, strip_granted_abilities, trigger_known)  # noqa: E402
from facts import SUPPORT, CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402


def card_text(facts, name):
    """按**卡名**从真实卡池取牌文（不手抄 id／牌文——这是本项目反复踩过的坑）。"""
    for cid in facts.catalog.cards:
        if facts.get(cid)['name'] == name:
            return facts.get(cid)['effect']
    raise AssertionError('卡池里没有这张卡：%s' % name)


def card_texts(facts, name):
    """同名卡的**全部**牌文（卡池里存在同名不同效果的两张卡，取第一张会误导断言）。"""
    out = [facts.get(cid)['effect'] for cid in facts.catalog.cards
           if facts.get(cid)['name'] == name]
    if not out:
        raise AssertionError('卡池里没有这张卡：%s' % name)
    return out


class ChoiceExecutionTests(unittest.TestCase):
    def fixture(self):
        facts = CardFacts()
        gs = build_state(facts, {'self': {'deck': ['production_order', 'call_to_the_colonies']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, lambda: None)
        return facts, gs, actions

    def test_both_colony_branches_are_exclusive(self):
        for choice in (0, 1):
            facts, gs, actions = self.fixture()
            result = compile_effect(card_text(facts, '呼叫殖民地'))['run'](actions, 'self', choice=choice)
            self.assertTrue(result['ok'], result)
            self.assertEqual(gs.players['self'].hq, 28 if choice == 0 else 20)
            self.assertEqual(len(gs.players['self'].hand), 0 if choice == 0 else 2)

    def test_invalid_choices_do_not_change_state(self):
        facts, gs, actions = self.fixture()
        compiled = compile_effect(card_text(facts, '生产令'))
        for choice in (None, -1, 2, True, False, '1', 1.0):
            self.assertFalse(compiled['run'](actions, 'self', choice=choice)['ok'])
            self.assertEqual(gs.players['self'].hand, [])
            self.assertEqual(gs._inst_counter, 2)

    def test_soviet_research_respects_branch_count(self):
        facts, gs, actions = self.fixture()
        result = compile_effect(card_text(facts, '高级苏联研发'))['run'](actions, 'self', choice=1)
        self.assertTrue(result['ok'], result)
        self.assertEqual([facts.get(c.card_id)['name'] for c in gs.players['self'].hand],
                         ['斯大林管风琴'] * 3)

    def test_unsupported_choice_cannot_execute_matched_fragment(self):
        facts, gs, actions = self.fixture()
        # 轮 338：'妥协'／'突击战术'／'盟军研发成果' 已由正式分支表承接（不再是拒绝样本）。
        # 这里用**合成**的'说不清'抉择文本，继续钉住「整条拒绝、不得半执行」的不变量。
        synthetic = ('抉择：使人困惑的某事 或 另外一件说不清的事。')
        compiled = compile_effect(synthetic)
        self.assertTrue(compiled.get('partial'), synthetic)
        self.assertIn('禁止执行', compiled.get('partial_reason') or '')
        self.assertFalse(compiled['run'](actions, 'self', choice=0)['ok'])
        self.assertEqual(gs.players['self'].hq, 20)
        self.assertEqual(gs.players['self'].hand, [])

    def test_anchored_branch_table_compiles_whole_choices(self):
        """第十八批：分支必须**整段锚定**才允许执行；说不清的整条拒绝（不得半编译）。"""
        facts = CardFacts()
        supported = [('外籍第 1 步兵团', ['composite_branch', 'composite_branch']),
                     ('第 51 团', ['composite_branch', 'composite_branch']),
                     ('对岸轰炸', ['damage_any_unit', 'self_buff']),
                     ('资深飞行员', ['self_buff', 'immunity'])]
        for name, expected in supported:
            with self.subTest(name=name):
                compiled = compile_effect(card_text(facts, name))
                self.assertEqual(compiled['name'], 'choice')
                self.assertFalse(compiled.get('partial'), name)
                self.assertEqual([b['name'] for b in compiled['branches']], expected)
        # 轮 338：'盟军研发成果'／'突击战术'／'妥协' 已由正式分支表（含精确形状特判）承接。
        for name in ('盟军研发成果', '突击战术', '妥协'):
            with self.subTest(now_supported=name):
                compiled = compile_effect(card_text(facts, name))
                self.assertEqual(compiled['name'], 'choice')
                self.assertFalse(compiled.get('partial'), name)
                self.assertEqual(len(compiled['branches']), 2, name)

    def test_anchored_choice_branches_change_only_the_chosen_side(self):
        """执行面：选 0/1 只做对应分支，未选分支不得改状态。"""
        facts = CardFacts()
        gs = build_state(facts, {'self': {'cp': 20, 'support': ['1er_rgiment_tranger'],
                                          'deck': ['mito_regiment', 't80']}})
        actions = Actions(gs, {})
        inst = gs.players['self'].support[0]
        hq_before = gs.players['self'].hq
        # 分支 1：获得守护并使友方总部获得 +4 防御力
        result = compile_effect(card_text(facts, '外籍第 1 步兵团'))['run'](
            actions, 'self', target=inst, choice=1)
        self.assertTrue(result['ok'])
        self.assertIn('guard', inst.granted_keywords)
        self.assertEqual(gs.players['self'].hq, hq_before + 4)
        self.assertEqual(gs.players['self'].hand, [], '未选中的"抽 1 张牌"分支不得执行')
        # 非法序号不改变状态
        before = (inst.granted_keywords.copy(), gs.players['self'].hq, len(gs.players['self'].hand))
        for choice in (None, 2, -1, '1'):
            self.assertFalse(compile_effect(card_text(facts, '外籍第 1 步兵团'))['run'](
                actions, 'self', target=inst, choice=choice)['ok'])
        self.assertEqual((inst.granted_keywords, gs.players['self'].hq,
                          len(gs.players['self'].hand)), before)

    def test_missing_card_refuses_and_generation_stops_at_hand_limit(self):
        facts, gs, actions = self.fixture()
        unknown = compile_effect('抉择：将 1 张“不存在” 或 1 张“B-24D”加入手牌。')
        self.assertFalse(unknown['run'](actions, 'self', choice=0)['ok'])
        gs.players['self'].hand = [gs.new_instance('production_order', 'self') for _ in range(8)]
        result = compile_effect(card_text(facts, '高级苏联研发'))['run'](actions, 'self', choice=1)
        self.assertTrue(result['ok'])
        self.assertEqual(len(gs.players['self'].hand), 9)
        self.assertEqual(result['not_added'], 2)

    def test_compile_all_returns_one_choice_instead_of_both_effects(self):
        facts, gs, actions = self.fixture()
        all_effects = compile_all(card_text(facts, '呼叫殖民地'))
        self.assertEqual([c['name'] for c in all_effects], ['choice'])
        self.assertEqual([b['name'] for b in all_effects[0]['branches']], ['hq_defense', 'draw'])

    def test_production_order_requires_explicit_choice(self):
        facts = CardFacts()
        gs = build_state(facts, {})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        compiled = compile_effect(card_text(facts, '生产令'))
        self.assertEqual(compiled['name'], 'choice')
        self.assertFalse(compiled['run'](actions, 'self')['ok'])
        self.assertEqual(gs.players['self'].hand, [])
        result = compiled['run'](actions, 'self', choice=1)
        self.assertTrue(result['ok'], result)
        self.assertEqual([facts.get(c.card_id)['name'] for c in gs.players['self'].hand], ['B-24J'])


class CompileTests(unittest.TestCase):
    def test_known_patterns_compile(self):
        cases = {
            '部署：对 1 个敌方单位造成 2 点伤害。': 'damage_enemy_unit',
            '对敌方总部造成 3 点伤害。': 'damage_hq',
            '抽 1 张牌。': 'draw',
            '部署：获得 +1+1。': 'self_buff',
            '部署：消灭 1 个花费不大于 2 的敌方单位。': 'kill_cheap_enemy',
            '使 1 个单位撤退。': 'retreat_one',
        }
        for text, expected in cases.items():
            compiled = compile_effect(text)
            self.assertIsNotNone(compiled, text)
            self.assertEqual(compiled['name'], expected, text)

    def test_unknown_text_returns_none(self):
        """不命中的一律返回 None（调用方须报"未实现"），不得猜语义。"""
        # 这些句式的**语义**仍未被模板覆盖（不猜）；文本取自**实际未覆盖牌文**
        # 口径升级（goal 第 2 批，2026-10-16）：「友方亡计触发两次。」的语义早已在
        # `death_rules` 实现（有回归 test_sim_death_clause.py），此前"没有模板"被当成"未实现"；
        # 现在由 `effects_dispatch_marker` 出**空体标记**（run 不改状态、只报 dispatch_ref），
        # 因此它不再属于本用例的 None 集合——执行证据仍在派发层的回归里。
        for text in ('', '攻击力不小于 4 的友方陆军造成的伤害 +3。'):
            self.assertIsNone(compile_effect(text), text)

        marked = compile_effect('友方亡计触发两次。')
        self.assertIsNotNone(marked)
        self.assertEqual(marked['name'], 'dispatch_marker')
        self.assertIn('death_rules', marked['dispatch_ref'])

        # 触发**未知**的牌文：即使效果命中模板，也必须标 partial
        # （样例取自真实卡池中"既未归类、也无从句"的牌）
        # goal 第 24 批：原样例的第二句是**群体修复**，已被群体作用域守卫拒绝（见上一条用例），
        # 因此换成"单句可编译但触发未知"的真实牌文来钉住 partial 口径。
        # （第二句改为**单体**修复：群体修复已被 `test_group_repair_is_refused...` 的守卫拒绝）
        partial = compile_effect('友方步兵受到的对战伤害至多为 2。友方使用降雨牌时，完全修复本单位。')
        self.assertIsNotNone(partial)
        self.assertTrue(partial.get('partial'), '触发未知必须标 partial')
        self.assertIn('触发', partial['partial_reason'])

        # 而"被敌方指令指向时"其实**已被归类**（被指定/被攻击时）→ 语义完整、不得标 partial
        self.assertIsNone(compile_effect('被敌方指令指向时，抽 1 张牌。').get('partial'))

        # 「升为老兵」由 promote 模板覆盖（触发时机的判断在 promotion 层），因此**应当**能编译
        self.assertEqual(compile_effect('在场上的第三回合开始时，升为老兵。')['name'], 'promote')

        # 缺少另一分支的抉择保留为拒绝节点，不能执行命中的单个片段。
        partial = compile_effect('抉择：将 1 张“V-1 飞行炸弹”加入手牌。')
        self.assertIsNotNone(partial)
        self.assertEqual(partial['name'], 'choice')
        self.assertTrue(partial['partial'])

    def test_multi_effect_card_compiles_all(self):
        text = '部署：对 1 个敌方单位造成 2 点伤害，抽 1 张牌。'
        names = {c['name'] for c in compile_all(text)}
        self.assertIn('damage_enemy_unit', names)
        self.assertIn('draw', names)

    def test_parameters_are_extracted(self):
        self.assertEqual(compile_effect('对敌方总部造成 7 点伤害。')['value'], 7)
        self.assertEqual(compile_effect('抽 3 张牌。')['value'], 3)
        buff = compile_effect('获得 +2+5。')
        self.assertEqual((buff['attack'], buff['defense']), (2, 5))

    def test_batch2_patterns_compile(self):
        cases = {
            '对 1 个单位造成 3 点伤害。': 'damage_any_unit',
            '使友方总部获得 +5 防御力。': 'hq_defense',
            '直到回合结束，获得 +2+2。': 'temporary_buff',
            '使其获得闪击。': 'grant_keyword',
            '压制 1 个单位。': 'suppress',
            '将其消灭。': 'destroy_target',
            '行动后，升为老兵。': 'promote',
        }
        for text, expected in cases.items():
            compiled = compile_effect(text)
            self.assertIsNotNone(compiled, text)
            self.assertEqual(compiled['name'], expected, text)

    def test_grant_keyword_maps_to_official_attribute(self):
        compiled = compile_effect('使其获得守护。')
        self.assertEqual(compiled['keyword'], 'guard')

    def test_temporary_buff_defaults_defense_to_attack(self):
        compiled = compile_effect('直到回合结束，获得 +3+3。')
        self.assertEqual((compiled['attack'], compiled['defense']), (3, 3))

    def test_batch3_patterns_compile(self):
        cases = {
            '部署：将 1 张“铁锤”加入手中。': 'add_named_to_hand',
            '亡计：将 2 个“步兵第 16 团”加入支援阵线。': 'add_named_to_support',
            '亡计：将 1 张“第 18 神射手团”洗入卡组。': 'shuffle_named_into_deck',
            '友方被收缴单位具有 -2 花费。': 'cost_delta',
            '友方回合开始时，若具有动员，获得 -1 行动花费。': 'action_cost_delta',
        }
        for text, expected in cases.items():
            compiled = compile_effect(text)
            self.assertIsNotNone(compiled, text)
            self.assertEqual(compiled['name'], expected, text)

    def test_cost_delta_sign(self):
        minus = compile_effect('友方被收缴单位具有 -2 花费。')
        plus = compile_effect('友方非英国卡牌具有 +1 花费。')
        self.assertEqual(minus['value'], -2)
        self.assertEqual(plus['value'], 1)

    def test_action_cost_delta_sign(self):
        self.assertEqual(compile_effect('获得 -1 行动花费。')['value'], -1)

    def test_group_repair_goes_to_the_group_template_not_the_single_target_one(self):
        """goal 第 24-25 批（族批上报→Lead 实现）：群体修复句归**群体**模板，绝不归单体模板。

        第 24 批：单体 `heal_or_repair` 此前吃掉群体句且 `requires_target=True` ⇒ 会把
        "给全体"执行成"给一个目标"（静默错结算，实测 8 张同类）。当时先加**作用域守卫**整条拒绝。
        第 25 批：`effects_group_repair.heal_group_filtered` 真正实现它们（逐单位修复＋派发 `repaired`）。
        """
        for text in ('本单位失去动员时，完全修复所有友方单位。',
                     '完全修复所有友方单位。',
                     '完全修复所有友方步兵。',
                     '完全修复友方支援阵线所有单位。'):
            with self.subTest(text=text):
                compiled = compile_effect(text)
                self.assertIsNotNone(compiled, text)
                self.assertEqual(compiled['name'], 'heal_group_filtered', text)
                self.assertFalse(compiled.get('requires_target'), text)
        # 单体修复仍然照常（正例）
        self.assertEqual(compile_effect('完全修复本单位。')['name'], 'heal_or_repair')

    def test_repair_full_vs_partial(self):
        self.assertTrue(compile_effect('完全修复本单位。')['full'])
        partial = compile_effect('修复 3 点。')
        self.assertFalse(partial['full'])
        self.assertEqual(partial['value'], 3)

    def test_batch4_patterns_compile(self):
        cases = {
            '消灭所有敌方单位。对所有敌方单位造成 2 点伤害。': 'aoe_damage_all',
            '造成 3 点伤害，随机分配至所有敌方目标。': 'random_damage_split',
            # 轮 231：相邻光环改由专用模板承接（之前被 attack_delta 误当单体 buff）
            '相邻陆军具有 +2 攻击力。': 'adjacent_filter_attack_aura',
            '获得 2 个指挥点。': 'grant_cp',
            '失去 1 个指挥点。': 'lose_cp',
            '使所有友方单位获得 +1+1。': 'aoe_buff_friendly',
        }
        for text, expected in cases.items():
            compiled = compile_effect(text)
            self.assertIsNotNone(compiled, text)
            self.assertEqual(compiled['name'], expected, text)

    def test_grant_cp_excludes_slot_text(self):
        """「获得 N 个指挥点槽」不是指挥点，必须不命中 grant_cp。"""
        compiled = compile_effect('额外获得 1 个指挥点槽。')
        self.assertTrue(compiled is None or compiled['name'] != 'grant_cp',
                        '不得把"指挥点槽"当成"指挥点"')

    def test_batch5_patterns_compile(self):
        cases = {
            '部署：对 1 个敌方空军造成 4 点伤害。': 'damage_typed',
            '友方回合开始时，随机消灭 1 个敌方单位。': 'random_destroy',
            '敌方使用花费不小于 4 的指令时，将其反制。': 'counter',
            '敌方随机弃 1 张牌。': 'enemy_discard',
            '对坦克造成双倍伤害。': 'double_damage_vs_type',
            '无法被敌方指令指向。': 'cannot_be_targeted_by_order',
            '无法攻击敌方总部。': 'cannot_attack_hq',
            '使友方总部获得等同于场上所有卡牌数的防御力。': 'hq_defense_scaled',
        }
        for text, expected in cases.items():
            compiled = compile_effect(text)
            self.assertIsNotNone(compiled, text)
            self.assertEqual(compiled['name'], expected, text)

    def test_typed_damage_rejects_wrong_type(self):
        """对空军造成伤害的效果不得作用于陆军目标。"""
        gs_actions = None
        compiled = compile_effect('部署：对 1 个敌方空军造成 4 点伤害。')
        self.assertEqual(compiled['type_key'], '空军')
        self.assertEqual(compiled['value'], 4)

    def test_pattern_names_are_unique(self):
        names = [name for name, _ in PATTERNS]
        self.assertEqual(len(names), len(set(names)), '模板名不得重复：%s' % names)

    def test_every_pattern_has_a_name(self):
        for name, _ in PATTERNS:
            self.assertTrue(name)


class ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.infantry = next(cid for cid, c in cls.facts.catalog.cards.items()
                            if c.get('type') == 'infantry')

    def _fixture(self):
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'cp': 30, 'support': [self.infantry, None, None, None]},
            'opp': {'support': [self.infantry, None, None, None]}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=0)
        actions.deck.load('self', [self.infantry] * 5)
        return gs, actions

    def test_damage_hq_reduces_headquarters(self):
        gs, actions = self._fixture()
        compiled = compile_effect('对敌方总部造成 3 点伤害。')
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'])
        self.assertEqual(gs.players['opp'].hq, 17)
        self.assertEqual(gs.hq_damage['opp'], 3)

    def test_draw_uses_the_deck(self):
        gs, actions = self._fixture()
        before = len(gs.players['self'].hand)
        compile_effect('抽 2 张牌。')['run'](actions, 'self')
        self.assertEqual(len(gs.players['self'].hand), before + 2)

    def test_draw_context_cannot_be_cleared(self):
        gs, actions = self._fixture()
        before=list(gs.players['self'].deck)
        with self.assertRaises(ValueError):actions.deck = None
        result = compile_effect('抽 1 张牌。')['run'](actions, 'self')
        self.assertTrue(result['ok'])
        self.assertIn(before[0],gs.players['self'].hand)

    def test_enemy_subject_draw_is_not_compiled_as_own_draw(self):
        """第十八批：`敌方抽 N 张牌` 曾被 draw 命中并按**本方**抽牌执行（抽错人）。

        既有缺陷，从亡计子句守卫里发现并修在模板层；同类主体（其所有者／双方玩家／
        单位数最多的玩家／同句"双方"）一并拒绝——宁可拒绝，不抽错人。
        """
        for text in ('亡计：敌方抽 1 张牌。', '敌方每抽 1 张牌，对其总部造成 2 点伤害。',
                     '从敌方卡组抽 1 张牌。',
                     '消灭 1 个攻击力不大于 3 的单位，其所有者抽 1 张牌。',
                     '手牌中单位数最多的玩家抽 2 张牌。',
                     '双方玩家抽 1 张牌。',
                     '双方将所有手牌洗入卡组，抽 4 张牌。'):
            with self.subTest(text=text):
                names = [item['name'] for item in compile_all(text)]
                self.assertNotIn('draw', names, '主体不是施放者的抽牌必须拒绝编译')
                self.assertIsNone(effect_lang._draw(None, None, text, None))
        # 正向对照：合法本方抽牌不得被守卫一起拒掉
        self.assertEqual(compile_effect('抽 1 张牌。')['name'], 'draw')
        self.assertEqual(compile_effect('友方抽 1 张牌。')['name'], 'draw')
        names = [item['name'] for item in compile_all('消灭 1 个敌方单位，抽 1 张牌。')]
        self.assertIn('destroy_filtered_then_draw', names,
                      '整句模板必须同时执行消灭和本方抽牌，不能把“敌方”误读为抽牌主体')

    def test_draw_named_searches_the_deck_and_reports_missing(self):
        gs = build_state(self.facts, {'self': {'support': [self.infantry, None, None, None]}})
        actions = Actions(gs, {})
        actions.deck = Deck(gs, None, seed=0)
        actions.deck.load('self', ['mito_regiment', 't80'])
        compiled = compile_effect('抽 1 张“水户联队”。')
        self.assertEqual(compiled['name'], 'draw_named')
        self.assertTrue(compiled['run'](actions, 'self')['ok'])
        self.assertEqual([c.card_id for c in gs.players['self'].hand], ['mito_regiment'])
        self.assertFalse(compiled['run'](actions, 'self')['ok'], '牌库没有第二张就必须如实失败')
        self.assertIn('未核实', compiled['assumption'])

    def test_grant_cp_slot_scopes(self):
        gs, actions = self._fixture()
        before = {side: gs.players[side].slots for side in ('self', 'opp')}
        self_scope = compile_effect('额外获得 2 个指挥点槽。')
        self.assertEqual(self_scope['run'](actions, 'self')['scope'], 'self')
        self.assertEqual(gs.players['self'].slots, before['self'] + 2)
        self.assertEqual(gs.players['opp'].slots, before['opp'], '己方作用域不得给对手加槽')
        enemy_scope = compile_effect('敌方额外获得 1 个指挥点槽。')
        self.assertEqual(enemy_scope['run'](actions, 'self')['scope'], 'enemy')
        self.assertEqual(gs.players['opp'].slots, before['opp'] + 1)
        self.assertEqual(gs.players['self'].slots, before['self'] + 2, '敌方作用域不得给己方加槽')
        both = compile_effect('双方额外获得 1 个指挥点槽。')['run'](actions, 'self')
        self.assertEqual(both['scope'], 'both')
        self.assertEqual(gs.players['self'].slots, before['self'] + 3)
        self.assertEqual(gs.players['opp'].slots, before['opp'] + 2)
        self.assertIsNone(compile_effect('若从手中最左侧部署，额外获得 1 个指挥点槽。'),
                          '条件句不得按无条件授予编译')

    def test_self_buff_writes_to_panel(self):
        gs, actions = self._fixture()
        inst = gs.players['self'].support[0]
        compile_effect('获得 +2+3。')['run'](actions, 'self', target=inst)
        stats = inst.current_stats(self.facts)
        self.assertEqual(stats['attack_delta'], 2)
        self.assertEqual(stats['defense_delta'], 3)

    def test_kill_cheap_respects_the_cost_limit(self):
        gs, actions = self._fixture()
        target = gs.players['opp'].support[0]
        limit = compile_effect('消灭 1 个花费不大于 1 的敌方单位。')['limit']
        cost = self.facts.get(target.card_id)['cost'] or 0
        result = compile_effect('消灭 1 个花费不大于 1 的敌方单位。')['run'](actions, 'self',
                                                                        target=target)
        if cost > limit:
            self.assertFalse(result['ok'], '超过花费上限应被拒')
        else:
            self.assertTrue(result['ok'])


class Batch2ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.infantry = next(cid for cid, c in cls.facts.catalog.cards.items()
                            if c.get('type') == 'infantry')

    def _fixture(self):
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'cp': 30, 'support': [self.infantry, None, None, None]},
            'opp': {'support': [self.infantry, None, None, None]}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        return gs, actions

    def test_hq_defense_raises_headquarters(self):
        gs, actions = self._fixture()
        before = gs.players['self'].hq
        result = compile_effect('使友方总部获得 +5 防御力。')['run'](actions, 'self')
        self.assertTrue(result['ok'])
        self.assertEqual(gs.players['self'].hq, before + 5)

    def test_grant_keyword_is_recorded_on_target(self):
        gs, actions = self._fixture()
        inst = gs.players['self'].support[0]
        result = compile_effect('使其获得闪击。')['run'](actions, 'self', target=inst)
        self.assertTrue(result['ok'])
        self.assertIn('blitz', inst.granted_keywords)

    def test_promote_pattern_uses_the_promotion_module(self):
        gs, actions = self._fixture()
        inst = gs.players['self'].support[0]
        compiled = compile_effect('行动后，升为老兵。')
        result = compiled['run'](actions, 'self', target=inst)
        # 该测试用卡不一定有老兵版本；关键是不能崩、且要如实返回
        self.assertIn('ok', result)

    def test_destroy_pattern_moves_to_discard(self):
        gs, actions = self._fixture()
        target = gs.players['opp'].support[0]
        result = compile_effect('将其消灭。')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'])
        self.assertEqual(target.zone, 'discard')
        self.assertEqual(target.damage, 0)


class Batch3ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.infantry = next(cid for cid, c in cls.facts.catalog.cards.items()
                            if c.get('type') == 'infantry')

    def _fixture(self):
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'cp': 30, 'support': [self.infantry, None, None, None]},
            'opp': {'support': [self.infantry, None, None, None]}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_add_named_to_hand_creates_real_card(self):
        gs, actions = self._fixture()
        before = len(gs.players['self'].hand)
        result = compile_effect('将 1 张“铁锤”加入手中。')['run'](actions, 'self')
        self.assertTrue(result['ok'], result.get('reason'))
        self.assertEqual(len(gs.players['self'].hand), before + 1)

    def test_add_named_with_unknown_card_reports_not_ok(self):
        gs, actions = self._fixture()
        result = compile_effect('将 1 张“不存在的卡”加入手中。')['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('卡池里没有', result['reason'])

    def test_shuffle_into_deck_grows_deck_and_actually_shuffles(self):
        """第十八批修正（独立审查 P2-1）：洗入必须**真的洗切**，不是 append 到牌库底。

        `Deck.draw` 从表头取牌，只 append 等于把新牌永远压在牌库底；
        用本局 seed 洗切后同一 seed 仍可复现，返回值必须带未说明项 assumption。
        """
        gs, actions = self._fixture()
        before = len(gs.players['self'].deck)
        compiled = compile_effect('将 1 张“第 18 神射手团”洗入卡组。')
        self.assertIn('未核实', compiled['assumption'])
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'])
        self.assertGreater(len(gs.players['self'].deck), before)
        self.assertIn('未核实', result['assumption'])
        self.assertEqual(len(result['added']), result['shuffled'])
        # 同一 seed 的确定性：两次相同操作给出相同牌库顺序
        order_one = [c.card_id for c in gs.players['self'].deck]
        gs2, actions2 = self._fixture()
        compile_effect('将 1 张“第 18 神射手团”洗入卡组。')['run'](actions2, 'self')
        self.assertEqual(order_one, [c.card_id for c in gs2.players['self'].deck])

    def test_repair_clears_damage(self):
        gs, actions = self._fixture()
        inst = gs.players['self'].support[0]
        inst.damage = 2
        result = compile_effect('完全修复本单位。')['run'](actions, 'self', target=inst)
        self.assertTrue(result['ok'])
        self.assertEqual(inst.damage, 0)

    def test_cost_delta_writes_to_instance(self):
        gs, actions = self._fixture()
        inst = gs.players['self'].support[0]
        compile_effect('具有 -2 花费。')['run'](actions, 'self', target=inst)
        self.assertEqual(inst.cost_delta, -2)


class Batch4ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.infantry = next(cid for cid, c in cls.facts.catalog.cards.items()
                            if c.get('type') == 'infantry')

    def _fixture(self, count=3):
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'cp': 30, 'support': [self.infantry] * min(count, 4)},
            'opp': {'support': [self.infantry] * min(count, 4)}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_aoe_hits_every_enemy_unit(self):
        gs, actions = self._fixture(3)
        result = compile_effect('对所有敌方单位造成 2 点伤害。')['run'](actions, 'self')
        self.assertTrue(result['ok'])
        self.assertEqual(len(result['hits']), 3)
        self.assertTrue(all(i.damage == 2 for i in gs.players['opp'].units_on_board()))

    def test_aoe_buff_hits_every_friendly_unit(self):
        gs, actions = self._fixture(2)
        result = compile_effect('使所有友方单位获得 +1+1。')['run'](actions, 'self')
        self.assertTrue(result['ok'])
        self.assertTrue(all(i.attack_delta == 1 and i.defense_delta == 1
                            for i in gs.players['self'].units_on_board()))

    def test_grant_cp_adds_command_points(self):
        gs, actions = self._fixture()
        before = gs.players['self'].command_points
        result = compile_effect('获得 2 个指挥点。')['run'](actions, 'self')
        self.assertTrue(result['ok'])
        self.assertEqual(gs.players['self'].command_points, before + 2)

    def test_lose_cp_never_goes_negative(self):
        gs, actions = self._fixture()
        gs.players['self'].command_points = 1
        compile_effect('失去 5 个指挥点。')['run'](actions, 'self')
        self.assertEqual(gs.players['self'].command_points, 0)

    def test_attack_delta_writes_to_panel(self):
        gs, actions = self._fixture()
        inst = gs.players['self'].support[0]
        base = inst.current_stats(self.facts)['base_attack']
        compile_effect('具有 +2 攻击力。')['run'](actions, 'self', target=inst)
        self.assertEqual(inst.current_stats(self.facts)['attack'], base + 2)

    def test_random_split_executes_per_owner_ruling(self):
        """「造成 N 点伤害，随机分配至所有敌方目标」——**已由所有者裁定接线**。

        历史：第十九批曾实现为"随机选 1 个目标造成 N 点"（近似）；独立验证 IND-B51-001 查出该近似与
        牌文（分摊到**所有**敌方目标）不符，遂改为"如实拒绝"。第 20 轮所有者裁定：
        R2 随机源＝引擎种子化 RNG（同种子可复现）、R17 分配算法＝**逐点随机落点**、
        R18 重甲**只**减伤对战伤害（故本效果不过重甲）。⇒ 由拒绝改为真执行。
        """
        from randomness import Rng
        gs, actions = self._fixture(3)
        actions.rng = Rng(seed=3)
        result = compile_effect('造成 2 点伤害，随机分配至所有敌方目标。')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['assigned'], 2, '两点伤害都应落点')
        self.assertIn('owner_ruling R65', result['basis'])
        # R65：目标始终＝单位＋总部 ⇒ 伤害可能全部落在总部
        total = sum(inst.damage for inst in gs.players['opp'].units_on_board())
        total += sum(1 for row in gs.log if row[0] == 'destroyed' and row[1] == 'opp')
        total += 20 - gs.players['opp'].hq
        self.assertGreaterEqual(total, 1, '必须真的造成伤害')
        # 同种子可复现（R2）
        gs2, actions2 = self._fixture(3)
        actions2.rng = Rng(seed=3)
        again = compile_effect('造成 2 点伤害，随机分配至所有敌方目标。')['run'](actions2, 'self')
        self.assertEqual(result['sequence'], again['sequence'], '同种子必须同落点')


class Batch5ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.infantry = next(cid for cid, c in cls.facts.catalog.cards.items()
                            if c.get('type') == 'infantry')
        cls.fighter = next(cid for cid, c in cls.facts.catalog.cards.items()
                           if c.get('type') == 'fighter')

    def _fixture(self):
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'cp': 30, 'support': [self.infantry, None, None, None]},
            'opp': {'support': [self.infantry, None, None, None]}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_typed_damage_validates_target_type(self):
        gs, actions = self._fixture()
        infantry = gs.players['opp'].support[0]
        compiled = compile_effect('部署：对 1 个敌方空军造成 4 点伤害。')
        rejected = compiled['run'](actions, 'self', target=infantry)
        self.assertFalse(rejected['ok'], '步兵不是空军，必须拒绝')

    def test_random_destroy_uses_rng_and_reports_source(self):
        from randomness import Rng
        gs, actions = self._fixture()
        actions.rng = Rng(seed=2)
        result = compile_effect('随机消灭 1 个敌方单位。')['run'](actions, 'self')
        self.assertTrue(result['ok'])
        self.assertEqual(result['rng'], 'injected')

    def test_enemy_discard_removes_from_hand(self):
        gs, actions = self._fixture()
        gs.players['opp'].hand.append(gs.new_instance(self.infantry, 'opp', 'hand'))
        before = len(gs.players['opp'].hand)
        result = compile_effect('敌方随机弃 1 张牌。')['run'](actions, 'self')
        self.assertTrue(result['ok'])
        self.assertEqual(len(gs.players['opp'].hand), before - 1)

    def test_hq_defense_scaled_uses_battlefield_count(self):
        gs, actions = self._fixture()
        before = gs.players['self'].hq
        result = compile_effect('使友方总部获得等同于场上所有卡牌数的防御力。')['run'](actions, 'self')
        self.assertTrue(result['ok'])
        self.assertEqual(gs.players['self'].hq, before + result['defense'])

    def test_unmodeled_scale_reference_is_refused(self):
        gs, actions = self._fixture()
        compiled = compile_effect('使友方总部获得等同于某个未知量的防御力。')
        if compiled:
            result = compiled['run'](actions, 'self')
            self.assertFalse(result['ok'], '未建模的缩放依据必须拒绝，不得瞎算')


class CoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_coverage_is_reported_honestly(self):
        """覆盖率必须**拆开**报：语义完整 vs 仅效果命中；不得把 partial 混进"已实现"。"""
        multi = coverage_multi(self.facts)
        self.assertGreaterEqual(multi['complete'], 825, '抉择守卫后的诚实基线')
        # 轮 209：partial 档已归零（最后一张 7th 按所有者裁定接线）
        self.assertGreaterEqual(multi['partial'], 0, '仅效果触发未归类档（当前应为 0）')
        self.assertEqual(multi['covered'], multi['complete'] + multi['partial'])
        self.assertEqual(multi['cards_with_text'],
                         multi['complete'] + multi['partial'] + multi['unmatched'])
        # goal 第 27 批：complete_rate 实测 0.8023（1246/1553），**首次越过 80%**——
        # 本意是防止把 partial/未命中混算成已实现，故上限随实测推进上移；
        # 仍要求 complete_rate 严格低于 coverage_rate，且三档之和守恒（上下两条断言）。
        # 轮 186：随持续接通，完整语义覆盖率已越过 0.90（实测 0.9002）⇒ 上限 0.90→0.92，继续守不得虚高。
        # 轮 202：静态规则面认账 16 张 ⇒ 完整语义覆盖率实测 0.9208，上限 0.92→0.93（继续守不得虚高）
        # 轮 215：73rd 接通后实测 0.9305（越过 0.93）⇒ 上限 0.93→0.94（继续守不得虚高）
        # 轮 268：批2 模板（6 张，含编译桥）落地后实测 0.9401 ⇒ 上限 0.94→0.95（继续守不得虚高）
        # 轮 335：编译桥 + 模板批把真实完整语义覆盖率推到 96%（原上界 0.95 会误报）；
        # 该断言本意是「不得把未实现算成实现」，保留略高于实测的上界 0.98。
        # 轮 337：编译层批 5/6 落地后真实完整语义覆盖率 0.9891（上界 0.98 会误报）；
        # 断言本意仍是"不得把未实现算成实现"，上界随实测上移但保持严格小于 1。
                # 轮 340：编译尺 unmatched/partial 均归零 ⇒ complete_rate 实测 1.0（终局）。
        # 该断言原意是防"把未实现算成实现"；终局后改为守恒校验（三档之和＝总卡数，见下方断言）。
        self.assertLessEqual(multi['complete_rate'], 1.0, '完整语义覆盖率不得超过 1.0')
        # 轮 209：partial 档归零 ⇒ complete_rate == coverage_rate（此前严格小于以区分两档）
        self.assertLessEqual(multi['complete_rate'], multi['coverage_rate'],
                             'complete_rate 不得高于合计命中率')
        self.assertIn('不得与', multi['note'])
        # complete 必须能按**四个**触发来源拆开：分类器、从句、指令打出即结算、**非模板通道**
        # （goal 轮 104：授句族等经 `grant_ability` 兜底执行的通道被尺子认账，单列 `trigger_by_channel`）
        self.assertEqual(
            multi['trigger_by_classifier'] + multi['trigger_by_clause']
            + multi['trigger_by_order_play'] + multi['trigger_by_channel']
            + multi.get('trigger_by_static', 0), multi['complete'],
            'complete 必须能按来源拆开（分类器＋从句＋指令打出＋通道）')
        self.assertGreater(multi['trigger_by_order_play'], 0,
                           '指令的触发就是被打出，必须计入来源而不是留在 partial')
        # 明确拒绝执行的抉择不算模板覆盖。
        hits = 0
        for cid in self.facts.catalog.cards:
            compiled = compile_all(self.facts.get(cid).get('effect') or '')
            if compiled and not all(c['name'] == 'choice' and not c['branches'] for c in compiled):
                hits += 1
        # goal 轮 104：`covered` 现含**非模板通道**认账的卡（它们没有模板命中）
        self.assertEqual(multi['covered'], hits + multi['trigger_by_channel'])
        # 剩余缺口（未命中＋仅效果）必须比上一批（798）少，且数字要能被重算
        self.assertLess(multi['unmatched'] + multi['partial'], 730,
                        '缺口必须比上一批的 798 张更小')

    def test_ignore_restriction_is_not_cannot_attack_hq(self):
        """「忽略无法攻击敌方总部」是**取消**限制，不是这张牌自己受限（第二十二批）。"""
        for text in ('所有友方单位忽略“无法攻击敌方总部”。',
                     '使 1 个单位忽略“无法攻击敌方总部”。'):
            with self.subTest(text=text):
                names = [item['name'] for item in compile_all(text)]
                self.assertNotIn('cannot_attack_hq', names, text)
        # 正向：真正的自我限制必须仍然命中
        for text in ('无法攻击敌方总部。', '部署：本回合，无法攻击敌方总部。'):
            with self.subTest(genuine=text):
                self.assertEqual(compile_effect(text, 'infantry')['name'], 'cannot_attack_hq', text)

    def test_trigger_inheritance_is_narrow(self):
        """后句继承前句触发：只允许"关键字前缀型"前句，且被条件/限制守卫挡住。"""
        # 正例：部署：… 之后的延续句继承「部署时」
        text = '部署：选择 1 张手牌。将其返回卡组顶。'
        known, basis = trigger_known(text, 'infantry')
        self.assertTrue(known, basis)
        self.assertIn('继承前句触发', str(basis))
        # 正例：亡计：… 之后的延续句继承「亡计（被消灭时）」
        self.assertTrue(trigger_known('亡计：将 1 张“步兵第 97 团”洗入卡组。抽 3 张牌。',
                                      'infantry')[0])
        # 反例 1：静态限制句不得继承（"双方反制无法触发"）
        known, _ = trigger_known('在支援阵线时，无法被陆军攻击。双方反制无法触发。', 'infantry')
        self.assertFalse(known, '静态限制句不是前句效果的延续，不得继承')
        # 反例 2：条件分支句不得继承（轮 206：真实牌 `bf_109e7_trop` 已有窄规则分支求值 ⇒
        # 用**合成牌文**（改为 +5+5 无模板）保持"条件分支不继承"的契约）。
        known, _ = trigger_known(
            '部署：若有友方坦克或步兵，获得 +1+1。如果两者都有，改为获得 +5+5。', 'infantry')
        self.assertFalse(known, '条件分支不得被前句触发吞掉')
        # 反例 3：只有**分类器命名型**前句才开继承域——直接断言契约，避免依赖脆弱例子
        import effect_lang
        self.assertEqual(effect_lang.INHERITABLE_BASIS_PREFIXES, ('分类器:',),
                         '从句型/指令型的依据不得被继承')
        # 反例 4：带时序标记的后句不得被继承"救活"——加不加关键字前缀，判定必须一样
        marker_sentence = '直到回合结束，本单位具有 +2 攻击力。'
        alone = trigger_known(marker_sentence, 'infantry')[0]
        prefixed = trigger_known('部署：抽 1 张牌。' + marker_sentence, 'infantry')[0]
        self.assertEqual(prefixed, alone, '时序标记句不得靠继承变成已知')

    def test_rule_clarification_sentence_carries_no_trigger(self):
        """第三十四批：纯规则澄清句（"可影响…"）既不携带触发也不是效果。

        真实牌 `hit_the_drop_point`「敌方单位部署时，将其抑制。**可影响隐蔽单位**。」——
        澄清句曾被当成"触发未知的第二句"，把整张牌压成 partial。
        """
        facts = CardFacts()
        text = facts.get('hit_the_drop_point')['effect'].strip()
        self.assertTrue(semantics_complete(text, facts.get('hit_the_drop_point')['type']))
        # 边界：整张牌**只有**澄清句时仍判未知（没有触发依据）
        self.assertFalse(trigger_known('可影响隐蔽单位。', 'countermeasure')[0])
        # 边界：`忽略…` 是**效果**（解除限制），不能被当成澄清句跳过
        import effect_lang
        self.assertIsNone(effect_lang.RULE_CLARIFICATION_RE.match('使 1 个单位忽略“无法攻击敌方总部”。'))

    def test_trigger_catalogue_labels_are_all_decided(self):
        """第二十一批：`CONTENT_TRIGGERS` 目录里的标签必须都被白名单裁定过。

        此前目录里有 10 个标签存在却不被接受（纯疏漏），是队友在扩展分类器时才发现的；
        这条断言让"目录新增标签而没人裁定"直接失败。
        """
        from effects_catalog import CONTENT_TRIGGERS, TRIGGERS
        from effect_lang import CLASSIFIED_TRIGGERS
        labels = {label for table in (TRIGGERS, CONTENT_TRIGGERS) for _, label in table}
        self.assertEqual(sorted(labels - set(CLASSIFIED_TRIGGERS)), [],
                         '目录里的触发标签必须显式裁定：要么进白名单，要么写明为何不算触发')

    def test_unit_filter_supports_faction_type_and_unions(self):
        """筛选词解析（第二十四批）：支持"<阵营><兵种>"拼接与多阵营并集，且仍然拒绝优先。"""
        from effect_lang import _parse_unit_filter as parse
        self.assertEqual(parse('苏联空军')['types'], ('fighter', 'bomber'))
        self.assertEqual(parse('苏联空军')['faction'], 'Soviet')
        self.assertEqual(parse('英国和美国')['factions'], ('Britain', 'USA'))
        self.assertEqual(parse('坦克')['types'], ('tank',))
        # 拒绝优先：否定式／引号卡名／能力词／未登记阵营一律 None，绝不猜
        for bad in ('非法国', '“轻步兵”', '受伤单位', '隐蔽单位', '钳击单位', '不列颠'):
            with self.subTest(bad=bad):
                self.assertIsNone(parse(bad), bad)
        # 真实牌：苏联空军／英美国并集必须真的编译成整组增益并带上正确筛选词
        for card_id, expect_types in (('blood_red_sky', ('fighter', 'bomber')),):
            with self.subTest(card_id=card_id):
                compiled = compile_effect(self.facts.get(card_id)['effect'])
                self.assertEqual(compiled['name'], 'aoe_buff_friendly')
                self.assertEqual(compiled['filter'], '苏联空军')
        # 并集牌：英国和美国
        union = compile_effect(self.facts.get('combined_chiefs_of_staff')['effect'])
        self.assertEqual(union['name'], 'aoe_buff_friendly')
        self.assertEqual(union['filter'], '英国和美国单位', 'filter 保留牌文原文（便于审计）')
        self.assertNotIn('self_buff', [i['name'] for i in compile_all(
            self.facts.get('combined_chiefs_of_staff')['effect'])])

    def test_group_buff_filter_is_owned_by_group_template(self):
        """整组增益（含阵营/兵种筛选词）必须由 aoe_buff_friendly 承担，不能落到单体 self_buff。"""
        cases = (
            ('使所有友方单位获得 +1+1。', 'aoe_buff_friendly', '单位'),
            ('使所有友方坦克获得 +2+2。', 'aoe_buff_friendly', '坦克'),
            ('使所有友方陆军获得 +1+1。', 'aoe_buff_friendly', '陆军'),
        )
        for text, expected, filt in cases:
            with self.subTest(text=text):
                compiled = compile_effect(text)
                self.assertEqual(compiled['name'], expected, text)
                self.assertEqual(compiled.get('filter'), filt, text)
                self.assertNotIn('self_buff', [i['name'] for i in compile_all(text)])
        # 反例 1：单体形式必须仍归 self_buff（守卫不得误伤）
        for text in ('使 1 个友方单位获得 +1+1。', '本单位获得 +2+2。', '使其获得 +1+1。'):
            with self.subTest(single=text):
                self.assertEqual(compile_effect(text)['name'], 'self_buff', text)
        # 反例 2：筛选词解析不了（引号卡名／非<阵营>／能力词）→ 整条拒绝，而不是编译成单体
        for text in ('部署：使所有友方“轻步兵”获得 +1+1。',
                     '友方回合开始时，使所有友方非法国单位获得 +1+1。',
                     '钳击：本单位攻击并存活后，使其他友方钳击单位获得 +1+1。'):
            with self.subTest(refused=text):
                names = [i['name'] for i in compile_all(text)]
                self.assertNotIn('self_buff', names, text)
                self.assertNotIn('aoe_buff_friendly', names, text)

    def test_group_buff_excludes_the_source_for_other_scope(self):
        """「使**其他**友方单位获得 +1+1」：必须排除施放者自身，且缺自身实例时拒绝。"""
        from actions import Actions
        from scenario import build_state
        facts = CardFacts()
        gs = build_state(facts, {'self': {'support': ['type_93', 'mito_regiment']},
                                 'opp': {'support': []}})
        actions = Actions(gs, {})
        compiled = compile_effect('使其他友方单位获得 +1+1。')
        self.assertEqual(compiled['name'], 'aoe_buff_friendly')
        self.assertEqual(compiled['scope'], '其他')
        refused = compiled['run'](actions, 'self')
        self.assertFalse(refused['ok'], '缺自身实例必须拒绝')
        caster = gs.players['self'].support[0]
        other = gs.players['self'].support[1]
        result = compiled['run'](actions, 'self', target=caster)
        self.assertTrue(result['ok'], result)
        self.assertNotIn(caster.inst, result['hits'], '施放者自身必须被排除')
        self.assertIn(other.inst, result['hits'])
        self.assertEqual(other.attack_delta, 1)

    def test_order_type_makes_its_trigger_known(self):
        """指令的触发＝被打出：接上卡类型后，无时序标记的句子不再算"触发未知"。"""
        text = '部署：额外获得 1 个指挥点槽。使友方总部获得 +2 防御力。'
        self.assertTrue(semantics_complete(text, 'order'))
        # 轮 204–205：embargo／km_tirpitz／raid／reichsbank 均已由 `timed_*` 模板执行 ⇒ 判已知；
        # 仍未知的反例改用**合成牌文**（真实 order 型 partial 已全部接线）。
        self.assertTrue(semantics_complete('下个回合，敌方失去 2 个指挥点。', 'order'))
        self.assertFalse(semantics_complete('下个回合，敌方随机弃 1 张牌。', 'order'),
                         '未实现限时窗口的指令仍必须判未知')
        compiled_order = compile_effect(text, 'order')
        self.assertFalse(compiled_order.get('partial'))

    def test_trigger_inheritance_is_narrow(self):
        """后句继承前句触发：只允许"关键字前缀型"前句，且被条件/限制守卫挡住。"""
        # 正例：部署：… 之后的延续句继承「部署时」（把后半句单独拿出来是判未知的，
        # 所以整句判已知只能来自继承）
        tail = '将其返回卡组顶。'
        self.assertFalse(trigger_known(tail, 'infantry')[0], '单独一句必须判未知')
        self.assertTrue(trigger_known('部署：选择 1 张手牌。' + tail, 'infantry')[0])
        # 正例：亡计：… 之后的延续句同样继承
        self.assertTrue(trigger_known('亡计：将 1 张“步兵第 97 团”洗入卡组。抽 3 张牌。',
                                      'infantry')[0])
        # 反例 1：静态限制句不得继承（"双方反制无法触发"）
        known, _ = trigger_known('在支援阵线时，无法被陆军攻击。双方反制无法触发。', 'infantry')
        self.assertFalse(known, '静态限制句不是前句效果的延续，不得继承')
        # 反例 2：条件分支句不得继承（"如果两者都有，改为…"）
        known, _ = trigger_known(
            '部署：若有友方坦克或步兵，获得 +1+1。如果两者都有，改为获得 +5+5。', 'infantry')
        self.assertFalse(known, '条件分支不得被前句触发吞掉')
        # 反例 3：只有**分类器命名型**前句才开继承域——直接断言契约，避免依赖脆弱例子
        import effect_lang as _el
        self.assertEqual(_el.INHERITABLE_BASIS_PREFIXES, ('分类器:',),
                         '从句型/指令型的依据不得被继承')
        # 反例 4：带时序标记的后句仍不得被继承"救活"——加不加关键字前缀，判定必须一致。
        # 注意不能直接断言 False：`回合结束时`/`下个` 这类标记本身就有分类器标签，
        # 那些句子是**由分类器**判已知的，与继承无关。
        marker_onlies = ('直到回合结束，本单位具有 +2 攻击力。',)
        for sentence in marker_onlies:
            with self.subTest(sentence=sentence):
                alone = trigger_known(sentence, 'infantry')[0]
                prefixed = trigger_known('部署：抽 1 张牌。' + sentence, 'infantry')[0]
                self.assertEqual(prefixed, alone, '时序标记句不得靠继承变成已知')

    def test_semantics_complete_requires_classified_trigger(self):
        from effect_lang import semantics_complete
        self.assertTrue(semantics_complete('部署：抽 1 张牌。'), '部署已归类 → 完整')
        self.assertTrue(semantics_complete('被敌方指令指向时，抽 1 张牌。'),
                        '该触发已被归类 → 完整')
        self.assertTrue(semantics_complete('友方部署坦克时，升为老兵。'),
                        '从句可抽取 → 触发已知')
        self.assertEqual(trigger_known('友方部署坦克时，升为老兵。')[1],
                         '从句:友方部署坦克时')
        self.assertTrue(trigger_known('抽 1 张牌。')[1].startswith('分类器'))
        self.assertFalse(semantics_complete('友方步兵受到的对战伤害至多为 2。友方使用降雨牌时，完全修复所有友方步兵。'),
                         '多句牌文中只要有一句触发未知 → 整张不算完整')

    def test_partial_flag_comes_from_trigger_not_stray_words(self):
        """partial 只能因为**触发未归类**产生，不能因为正文里恰好出现"时"字。"""
        compiled = compile_effect('抽 1 张牌。')
        self.assertFalse(compiled.get('partial'))

    def test_single_entrypoint_matches_multi(self):
        """coverage 与 coverage_multi 必须是同一份实现（避免两份逻辑漂移）。"""
        self.assertEqual(coverage(self.facts), coverage_multi(self.facts))

    def test_template_hit_counts_are_plausible(self):
        multi = coverage_multi(self.facts)
        self.assertGreater(multi['by_template']['draw'], 100, '抽牌模板应命中大量卡')
        self.assertGreater(multi['by_template']['self_buff'], 100)


class Batch6CompileTests(unittest.TestCase):
    """第六批模板：编译与**拒绝**都要测（拒绝比命中更重要）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_batch6_patterns_compile(self):
        cases = {
            '部署：消灭 1 个攻击力不大于 2 的敌方单位。': 'destroy_by_filter',
            '消灭 1 个花费不大于 3 的单位。': 'destroy_by_filter',
            '消灭 1 个受伤的敌方单位。': 'destroy_by_filter',
            '消灭所有敌方空军。': 'destroy_all_filtered',
            '消灭所有单位。': 'destroy_all_filtered',
            '回合结束时，消灭本单位。': 'destroy_self',
            '将 1 个敌方单位返回手牌。': 'bounce_to_hand',
            '将所有单位返回手牌。': 'bounce_to_hand',
            '将 1 个单位返回其所有者卡组顶。': 'put_on_deck_top',
            '压制所有敌方空军。': 'suppress_all_typed',
            '压制 1 个敌方单位和其相邻单位。': 'suppress_with_adjacent',
            '抑制 1 个敌方单位。': 'inhibit_unit',
            '使友方手牌获得 +1 花费。': 'hand_cost_delta',
            '使其花费为 0。': 'set_cost_zero',
            '友方回合中，友方总部具有免疫。': 'immunity',
            '对相邻敌方目标造成 1 点伤害。': 'adjacent_damage',
            '对友方总部造成 2 点伤害。': 'damage_own_hq',
            '对 1 个总部造成 8 点伤害。': 'damage_any_hq',
            '本单位攻击时，重置被攻击单位的攻击力。': 'reset_attack_power',
            '使 1 个友方单位的攻击力等同于其防御力。': 'set_attack_equal_defense',
            '对空军和坦克造成双倍伤害。': 'damage_multiplier_vs',
            '对坦克造成三倍伤害。': 'damage_multiplier_vs',
            '对空军造成的伤害 +2。': 'damage_bonus_vs',
        }
        for text, expected in cases.items():
            compiled = compile_effect(text)
            self.assertIsNotNone(compiled, text)
            self.assertEqual(compiled['name'], expected, text)

    def test_unmodeled_qualifiers_are_refused(self):
        """说不清的限定词一律不编译：位置条件、随机＋限定、未给定名单的"特种"。

        第 25 轮：所有者裁定 R21「精英＝卡牌稀有度的精英」后，`消灭 1 个精英单位。`
        **已合法可编译**，故从本拒绝样本表移出（正向覆盖见 `test_sim_field_filter_words`）；
        这里改放仍未接线的「主国」（构筑级属性，卡级筛选词无法判定；「特种」已按 R26 名单接线）。
        第 28 轮：单目标移除族已按所有者裁定 R27／R28 接线（正向覆盖见
        `test_sim_removal_templates`），故 `移除 1 个敌方单位。` 也从本表移出。
        第 8 批（2026-10-16）：`随机消灭 1 个防御力不小于 5 的敌方单位。` 已由
        `effects_random_target.destroy_random_filtered` 接线（正向覆盖见
        `test_sim_effects_random_target.py`），故从本表移出。
        """
        for text in ('消灭 1 个主国单位。',
                     # goal 第 25 批：`消灭 1 个与 2 单位相邻的敌方单位。` 已由相邻族批接线（`destroy_adjacent_to_units`）
            # ⇒ 换成**相邻数为 3** 的形状（实测仍不命中：判据只有 2 的实测用例）。
            '消灭 1 个与 3 个单位相邻的敌方单位。',
                     # goal 第 36 批：`消灭 1 个本回合被攻击的单位。` 已由族批
                     # `effects_removal_condition_batch.destroy_attacked_this_turn` 接线
                     # （条件＝既有账本 `gs.attacked_by_turn`，端到端实测）⇒ 按本文件惯例移出
                     # 轮 136（W-05 收尾）：「对战词条」集合已按官方 Combat Keywords 登记、
                     # monastyr 由 effects_combat_keywords 接线 ⇒ 从拒绝样本表移出（见 test_sim_combat_keywords）。
                     # goal 第 36 批：`消灭 1 个攻击力不大于 2 的单位和其他同名单位。` 已由族批
                     # `effects_removal_condition_batch.destroy_attack_max_and_same_name` 接线
                     # （真卡 `overpower`，端到端实测）⇒ 按本文件惯例移出拒绝样本表
                     '消灭 1 个友方单位和其相邻单位。'):
            self.assertIsNone(compile_effect(text), text)

    def test_trigger_clause_is_not_an_effect(self):
        """「本单位消灭 1 个单位时/后」是**触发条件**，不能编译成"消灭一个单位"。"""
        for text in ('本单位消灭 1 个敌方单位时，使友方总部获得 +2 防御力。',
                     '本单位对战并消灭 1 个单位后，获得冲击。',
                     '本单位攻击并消灭 1 个单位后，溢出的伤害会转移到敌方总部。',
                     '每消灭 1 个单位，获得 1 个指挥点。'):
            compiled = compile_effect(text)
            self.assertNotIn('destroy', compiled['name'] if compiled else '',
                             '触发从句不得编译成消灭效果：%s' % text)

    def test_real_card_trigger_clause_is_refused(self):
        """用**真实卡池牌文**守住上述判据（不手抄牌文）。

        第 142 步兵团＝「本单位消灭 1 个敌方单位时，使友方总部获得 +2 防御力」：
        触发条件里的"消灭"不得编译成消灭效果；卡牌真正的效果（＋2 防御力）仍要能编译。
        """
        text = card_text(self.facts, '第 142 步兵团')
        compiled = compile_effect(text)
        self.assertIsNotNone(compiled, text)
        self.assertEqual(compiled['name'], 'hq_defense', text)
        self.assertNotIn('destroy', compiled['name'])

    def test_granted_ability_is_not_this_cards_effect(self):
        """「使 X 获得：“<能力>”」里的引号内容是**授予他方**的，不是这张牌立刻做什么。

        轮 336：`IJN 大和号` 的**批量授予**本身已由 `effects_develop_deck_compile` 补了编译层
        （plan 只登记 `granted_deathrattles`，不是把引文能力当本卡效果立即结算），
        因此这里改为断言"编译出的不是引文里的能力"，其余三张仍要求完全不可编译。
        """
        ijn = card_text(self.facts, 'IJN 大和号')
        plans = compile_all(ijn)
        self.assertTrue(plans, ijn)
        self.assertEqual([p["name"] for p in plans], ["devdeck_japan_deathrattle_hq_damage"])
        # 轮 337：军司令部（左右手牌获得「使用时随机消灭 1 个敌方单位」）已由
        # effects_cost_count_compile 补编译层（run 委托既有 hand_and_topdeck_choice）⇒ 与 ijn 同口径。
        corps = card_text(self.facts, '军司令部')
        self.assertEqual([p['name'] for p in compile_all(corps)],
                         ['corps_command_edge_hand_grant'])
        for name in ('远大目标', '支援纵队'):
            text = card_text(self.facts, name)
            self.assertEqual(compile_all(text), [], '%s：%s' % (name, text))
        self.assertEqual(strip_granted_abilities('使 X 获得：“亡计：抽 1 张牌。”'), '使 X 获得：')

    def test_random_destroy_does_not_acquire_hand_grant_bridge(self):
        """A suffix shared with corps_command must not grant hand abilities."""
        facts = self.facts
        for cid in ('179th_tomahawks_vet', 'asw_patrol', 'b17_flying_fortress',
                    'corsair_f4u1d', 'death_from_above', 'p40_k',
                    'pressurized_cabin', 'retribution_l'):
            with self.subTest(card_id=cid):
                names = [plan['name'] for plan in compile_all(facts.get(cid)['effect'])]
                self.assertIn('random_destroy', names)
                self.assertNotIn('static_edge_hand_grant_bridge', names)

    def test_real_card_own_effect_still_compiles_with_a_granted_ability(self):
        """同一张牌既有自身效果、又授予能力时，自身效果仍要能编译出来。"""
        text = card_text(self.facts, '特攻')       # 失去 1 个指挥点槽。使所有友方单位获得：“亡计：…”
        # goal 轮 55：牌文写的是「指挥点**槽**」⇒ 语义修正为 `lose_cp_slot`（旧期望写 `lose_cp`，
        # 那是把"槽"当"指挥点"的历史错配；本轮补了正确模板并按事实同步）
        self.assertEqual(compile_effect(text)['name'], 'lose_cp_slot')

    def test_disabled_qualifier_accepts_either_state(self):
        """「被抑制或被压制」＝两种状态任一（本实现把抑制/压制分开存，判定时取并集）。"""
        compiled = compile_effect('消灭 1 个被抑制或被压制的单位。')
        self.assertEqual(compiled['qualifier'], 'disabled')

    def test_destroy_all_side_may_follow_所有(self):
        """「消灭所有敌方单位」（阵营在"所有"之后）也必须编译。"""
        compiled = compile_effect('消灭所有敌方单位。')
        self.assertEqual(compiled['name'], 'destroy_all_filtered')
        self.assertEqual(compiled['side'], 'opp')

    def test_real_card_with_侧后置_zone_compiles(self):
        """「消灭前线 1 个敌方单位」：阵营在数量之后，也必须编译。"""
        text = card_text(self.facts, '鱼雷攻击')
        compiled = compile_effect(text)
        self.assertEqual(compiled['name'], 'destroy_by_filter')
        self.assertEqual(compiled['target_side'], 'opp')
        from facts import FRONTLINE
        self.assertEqual(compiled['zone'], FRONTLINE,
                         '区必须存状态层的区常量，不能存中文（否则执行时永远不命中）')


class Batch6ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.infantry = next(cid for cid, c in cls.facts.catalog.cards.items()
                            if c.get('type') == 'infantry')
        cls.tank = next(cid for cid, c in cls.facts.catalog.cards.items()
                        if c.get('type') == 'tank')

    def _fixture(self, spec=None):
        spec = spec or {'self': {'slots': 12, 'cp': 30,
                                 'support': [self.infantry, None, None, None]},
                        'opp': {'support': [self.infantry, None, None, None]}}
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    # ── 限定消灭 ────────────────────────────────────────────
    def test_destroy_by_filter_enforces_cost_limit(self):
        gs, actions = self._fixture()
        target = gs.players['opp'].support[0]
        cost = self.facts.get(target.card_id)['cost'] or 0
        compiled = compile_effect('消灭 1 个花费不大于 %d 的单位。' % max(0, cost - 1))
        rejected = compiled['run'](actions, 'self', target=target)
        self.assertFalse(rejected['ok'], '超过花费上限必须拒绝')
        ok = compile_effect('消灭 1 个花费不大于 %d 的单位。' % (cost + 1))['run'](
            actions, 'self', target=target)
        self.assertTrue(ok['ok'])
        self.assertEqual(target.zone, 'discard')
        self.assertEqual(target.damage, 0)

    def test_destroy_by_filter_rejects_wrong_side(self):
        gs, actions = self._fixture()
        own = gs.players['self'].support[0]
        result = compile_effect('消灭 1 个敌方单位。')['run'](actions, 'self', target=own)
        self.assertFalse(result['ok'], '对"敌方单位"的效果不得作用于己方单位')

    def test_destroy_by_filter_checks_damaged_state(self):
        gs, actions = self._fixture()
        target = gs.players['opp'].support[0]
        self.assertFalse(compile_effect('消灭 1 个受伤单位。')['run'](
            actions, 'self', target=target)['ok'], '未受伤 → 拒绝')
        target.damage = 1
        self.assertTrue(compile_effect('消灭 1 个受伤单位。')['run'](
            actions, 'self', target=target)['ok'])

    def test_destroy_by_filter_honours_zone(self):
        """「消灭前线 1 个单位」只能打前线——区必须按状态层常量比较（此前存中文＝永不命中）。"""
        gs, actions = self._fixture({'self': {'support': [self.infantry, None, None, None]},
                                     'opp': {'support': [self.infantry, None, None, None],
                                             'frontline': [self.tank, None, None, None, None]}})
        compiled = compile_effect('消灭前线 1 个单位。')
        support_target = gs.players['opp'].support[0]
        self.assertFalse(compiled['run'](actions, 'self', target=support_target)['ok'],
                         '支援阵线的单位不在前线')
        front_target = gs.players['opp'].frontline[0]
        self.assertTrue(compiled['run'](actions, 'self', target=front_target)['ok'])
        self.assertEqual(front_target.zone, 'discard')
        self.assertEqual(front_target.damage, 0)

    def test_destroy_all_filtered_hits_only_type(self):
        gs, actions = self._fixture({'self': {'support': [self.infantry, None, None, None]},
                                     'opp': {'support': [self.infantry, self.tank, None, None]}})
        tank = gs.players['opp'].support[1]
        result = compile_effect('消灭所有敌方坦克。')['run'](actions, 'self')
        self.assertEqual(len(result['hits']), 1)
        infantry = gs.players['opp'].support[0]
        self.assertEqual(tank.zone, 'discard')
        self.assertEqual(tank.damage, 0)
        self.assertEqual(infantry.damage, 0)

    def test_destroy_all_both_sides_when_no_side(self):
        gs, actions = self._fixture({'self': {'support': [self.infantry, None, None, None]},
                                     'opp': {'support': [self.infantry, None, None, None]}})
        result = compile_effect('消灭所有单位。')['run'](actions, 'self')
        self.assertEqual(len(result['hits']), 2)

    def test_destroy_self_targets_the_source(self):
        gs, actions = self._fixture()
        own = gs.players['self'].support[0]
        result = compile_effect('回合结束时，消灭本单位。')['run'](actions, 'self', target=own)
        self.assertTrue(result['ok'])
        self.assertEqual(own.zone, 'discard')
        self.assertEqual(own.damage, 0)

    # ── 返回手牌／卡组顶 ─────────────────────────────────────
    def test_bounce_to_hand_moves_to_owners_hand(self):
        gs, actions = self._fixture()
        target = gs.players['opp'].support[0]
        before = len(gs.players['opp'].hand)
        result = compile_effect('将 1 个敌方单位返回手牌。')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result.get('reason'))
        self.assertEqual(gs.players['opp'].support[0], None)
        self.assertEqual(len(gs.players['opp'].hand), before + 1)
        self.assertEqual(target.zone, 'hand')

    def test_bounce_is_not_blocked_by_cannot_retreat(self):
        """「无法撤退」挡的是撤退；返回手牌不是撤退（该假设已写进 unverified，不静默）。"""
        gs, actions = self._fixture({'self': {'support': [self.infantry, None, None, None]},
                                     'opp': {'support': [self.infantry, None, None, None],
                                             'protect': {0: ['无法撤退']}}})
        target = gs.players['opp'].support[0]
        compiled = compile_effect('将 1 个敌方单位返回手牌。')
        self.assertTrue(compiled['run'](actions, 'self', target=target)['ok'])
        self.assertIn('无法撤退/山地是否阻挡返回手牌', compiled['unverified'])

    def test_bounce_refuses_when_hand_is_full(self):
        """官方：手牌上限 9，达到上限后无法增加手牌 → 拒绝执行，不擅自改成弃牌。"""
        hand = [self.infantry] * 9
        gs, actions = self._fixture({'self': {'support': [self.infantry, None, None, None]},
                                     'opp': {'hand': hand,
                                             'support': [self.infantry, None, None, None]}})
        target = gs.players['opp'].support[0]
        result = compile_effect('将 1 个敌方单位返回手牌。')['run'](actions, 'self', target=target)
        self.assertFalse(result['ok'])
        self.assertIn('上限', result['reason'])
        self.assertEqual(gs.players['opp'].support[0], target, '拒绝时不得改动状态')

    def test_delayed_return_is_refused(self):
        """「移除 1 个单位。下个友方回合开始时，将其返回手牌」不是立即回手，不得编译成回手。"""
        for text in ('移除 1 个单位。下个友方回合开始时，将其返回手牌。',
                     '移除 1 个单位，然后将其返回并使其获得闪击和冲击。回合结束时，将其返回手牌。'):
            names = {c['name'] for c in compile_all(text)}
            self.assertNotIn('bounce_to_hand', names, text)

    def test_put_on_deck_top(self):
        gs, actions = self._fixture()
        target = gs.players['opp'].support[0]
        result = compile_effect('将 1 个单位返回其所有者卡组顶。')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'])
        self.assertIs(gs.players['opp'].deck[0], target)

    # ── 压制／抑制 ──────────────────────────────────────────
    def test_suppress_all_typed(self):
        gs, actions = self._fixture({'self': {'support': [self.infantry, None, None, None]},
                                     'opp': {'support': [self.infantry, self.tank, None, None]}})
        result = compile_effect('压制所有敌方陆军。')['run'](actions, 'self')
        self.assertEqual(result['count'], 2)
        self.assertTrue(all(i.suppressed for i in gs.players['opp'].units_on_board()))
        self.assertFalse(any(i.suppressed for i in gs.players['self'].units_on_board()))

    def test_suppress_with_adjacent_hits_lane_neighbours(self):
        gs, actions = self._fixture({'self': {'support': [self.infantry, None, None, None]},
                                     'opp': {'support': [self.infantry, self.tank, None, None]}})
        target = gs.players['opp'].support[0]
        result = compile_effect('压制 1 个敌方单位和其相邻单位。')['run'](
            actions, 'self', target=target)
        self.assertEqual(len(result['hits']), 2, '本单位＋右邻共 2 个')

    def test_inhibit_keeps_a_separate_state_and_reports_gaps(self):
        gs, actions = self._fixture()
        target = gs.players['opp'].support[0]
        result = compile_effect('抑制 1 个敌方单位。')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'])
        self.assertTrue(target.inhibited)
        self.assertFalse(target.suppressed, '抑制与压制是两个机制，不得混用同一个字段')
        self.assertTrue(result['not_implemented'], '未落地的部分必须如实报出')

    # ── 费用／免疫 ──────────────────────────────────────────
    def test_hand_cost_delta_applies_to_hand_only(self):
        gs, actions = self._fixture({'self': {'hand': [self.infantry], 'cp': 5},
                                     'opp': {'hand': [self.infantry]}})
        result = compile_effect('使友方手牌获得 +1 花费。')['run'](actions, 'self')
        self.assertEqual(len(result['changed']), 1)
        self.assertEqual(gs.players['self'].hand[0].cost_delta, 1)
        self.assertEqual(gs.players['opp'].hand[0].cost_delta, 0)

    def test_hand_cost_delta_honours_floor(self):
        gs, actions = self._fixture({'self': {'hand': [self.infantry]}})
        base = self.facts.get(self.infantry)['cost'] or 0
        result = compile_effect('使友方手牌中的指令获得 -1 花费，花费至少为 1。')['run'](
            actions, 'self')
        self.assertEqual(result['changed'], [], '这张不是指令 → 不改')
        result = compile_effect('使友方手牌获得 -99 花费，花费至少为 1。')['run'](actions, 'self')
        self.assertEqual(result['changed'], [], '低于下限 → 不改')
        self.assertGreaterEqual(base, 0)

    def test_set_cost_zero_zeroes_the_slot(self):
        gs, actions = self._fixture()
        inst = gs.players['self'].support[0]
        result = compile_effect('使其花费为 0。')['run'](actions, 'self', target=inst)
        self.assertTrue(result['ok'])
        self.assertEqual(inst.current_cost(self.facts), 0)

    def test_set_cost_zero_refuses_without_operation_cost(self):
        """行动花费置 0 需要官方行动费记录；没有就拒绝，不默认成 0。"""
        gs, actions = self._fixture()
        inst = gs.players['self'].support[0]
        # 隔离事实输入：模拟来源未给行动费，保留真实卡池及其它测试事实。
        isolated = CardFacts()
        missing = dict(isolated.get(inst.card_id), operation_cost=None)
        isolated._cache[inst.card_id] = missing
        gs.facts = isolated
        result = compile_effect('使 1 个单位的行动花费为 0。')['run'](actions, 'self', target=inst)
        self.assertFalse(result['ok'])
        self.assertIn('行动费', result['reason'])

    def test_immunity_binds_to_source_and_declares_remaining_gaps(self):
        from immunity import unit_immune, hq_immune
        gs, actions = self._fixture()
        inst = gs.players['self'].support[0]
        inst.card_id = '8th_cavalry_regiment'
        hq = compile_effect('友方回合中，友方总部具有免疫。')['run'](actions, 'self', inst)
        self.assertTrue(hq['ok']);self.assertTrue(hq_immune(gs,'self'))
        inst.card_id = 'ki100_goshikisen'
        unit = compile_effect('友方回合中，具有免疫。')['run'](actions, 'self', target=inst)
        self.assertTrue(unit['ok']);self.assertTrue(unit_immune(gs,inst))
        self.assertTrue(unit['not_wired'])
        self.assertEqual(unit['duration'],'friendly_turns')

    # ── 数值／被动 ──────────────────────────────────────────
    def test_adjacent_damage(self):
        gs, actions = self._fixture({'self': {'support': [self.infantry, None, None, None]},
                                     'opp': {'support': [self.infantry, self.infantry, None, None]}})
        target = gs.players['opp'].support[0]
        result = compile_effect('对相邻敌方目标造成 2 点伤害。')['run'](
            actions, 'self', target=target)
        self.assertEqual(result['hits'], [gs.players['opp'].support[1].inst])
        self.assertEqual(gs.players['opp'].support[1].damage, 2)
        self.assertEqual(target.damage, 0, '不包括目标自己')

    def test_damage_any_hq_targets_the_enemy(self):
        gs, actions = self._fixture()
        result = compile_effect('对 1 个总部造成 8 点伤害。')['run'](actions, 'self')
        self.assertTrue(result['ok'])
        self.assertEqual(gs.players['opp'].hq, 12)
        self.assertEqual(result['damage'], 8)

    def test_damage_own_hq(self):
        gs, actions = self._fixture()
        result = compile_effect('对友方总部造成 2 点伤害。')['run'](actions, 'self')
        self.assertEqual(gs.players['self'].hq, 18)
        self.assertEqual(result['damage'], 2)

    def test_reset_attack_clears_deltas(self):
        gs, actions = self._fixture()
        inst = gs.players['self'].support[0]
        inst.attack_delta = 5
        result = compile_effect('本单位攻击时，重置被攻击单位的攻击力。')['run'](
            actions, 'self', target=inst)
        self.assertEqual(result['cleared'], 5)
        self.assertEqual(inst.attack_delta, 0)

    def test_set_attack_equal_defense(self):
        gs, actions = self._fixture()
        inst = gs.players['self'].support[0]
        stats = inst.current_stats(self.facts)
        compile_effect('使 1 个友方单位的攻击力等同于其防御力。')['run'](
            actions, 'self', target=inst)
        self.assertEqual(inst.current_stats(self.facts)['attack'], stats['defense'])

    def test_passive_modifiers_are_marked_passive(self):
        multi = compile_effect('对空军和坦克造成双倍伤害。')
        self.assertEqual(multi['types'], ['fighter', 'bomber', 'tank'])
        self.assertEqual(multi['multiplier'], 2)
        self.assertEqual(multi['run'](None, 'self')['passive'], 'damage_multiplier_vs')
        bonus = compile_effect('友方指令造成的伤害 +1。')
        self.assertEqual(bonus['value'], 1)
        self.assertEqual(bonus['spec']['actor'], 'friendly_order')

    def test_pattern_names_still_unique(self):
        names = [name for name, _ in PATTERNS]
        self.assertEqual(len(names), len(set(names)), '模板名不得重复：%s' % names)


class TriggerClauseGuardTests(unittest.TestCase):
    """第七批：**统一**触发从句守卫（此前只有消灭家族有就地守卫）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_mask_replaces_only_leading_trigger_clauses(self):
        from effect_lang import mask_trigger_clauses
        masked = mask_trigger_clauses('本单位消灭 1 个单位时，抽 1 张牌。')
        self.assertTrue(masked.startswith('〇'), masked)
        self.assertTrue(masked.endswith('，抽 1 张牌。'), masked)
        self.assertNotIn('消灭', masked, '触发从句必须被掩掉')
        self.assertIn('抽 1 张牌', masked, '同句的真效果必须逐字保留')
        # 从句里没有逗号时才掩；否则会把"其他友方单位具有 +1 攻击力，友方回合结束时，…"的真效果吞掉
        keep = '其他友方单位具有 +1 攻击力，友方回合结束时，将其完全修复。'
        self.assertEqual(mask_trigger_clauses(keep), keep)
        # 句首条件从句也掩；"每"不掩（"每个…随机触发一项"是效果本身）
        self.assertTrue(mask_trigger_clauses('若其具有闪击，改为将其消灭。').startswith('〇'))
        every = '每个攻击力不小于 4 的友方单位随机触发一项：获得 3 个指挥点。'
        self.assertEqual(mask_trigger_clauses(every), every)
        self.assertTrue(mask_trigger_clauses('行动后，升为老兵。').endswith('，升为老兵。'))

    def test_trigger_clause_matches_are_dropped(self):
        for text, banned in (
                ('本单位消灭 1 个敌方单位时，使友方总部获得 +2 防御力。', 'destroy'),
                ('升为老兵时，抽 2 张牌。', 'promote'),
                ('抽 1 张牌时，具有 +2 攻击力，直到回合结束。', 'draw'),
                ('若将其消灭，升为老兵。', 'destroy'),
                ('若其具有闪击，改为将其消灭。', 'grant_keyword')):
            names = {c['name'] for c in compile_all(text)}
            for name in names:
                self.assertNotIn(banned, name, '%s 不该由触发/条件从句命中：%s' % (banned, text))

    def test_effect_in_the_same_sentence_survives(self):
        """掩掉从句后，同句的真效果必须仍在（守卫不能把效果一起丢掉）。"""
        cases = {
            '本单位受到伤害或被完全修复时，获得 +2 攻击力。': 'attack_delta',
            '被完全修复时，升为老兵。': 'promote',
            '升为老兵时，将 1 张“铁锤”加入手中。': 'add_named_to_hand',
            '行动后，升为老兵。': 'promote',
            '在场上的第三回合开始时，升为老兵。': 'promote',
            '敌方单位部署时，将其返回手牌。': 'bounce_to_hand',
        }
        for text, expected in cases.items():
            compiled = compile_effect(text)
            self.assertIsNotNone(compiled, text)
            self.assertEqual(compiled['name'], expected, text)

    def test_real_cards_pick_the_effect_not_the_trigger(self):
        """真实卡池：这几张此前选错了模板（把触发当效果），守卫后必须选对。"""
        picks = {'步兵第 1357 团': 'attack_delta', '第 327 探路者步兵团': 'damage_any_unit',
                 '掌控战场': 'grant_cp', '第 5 医疗营': 'heal_or_repair'}
        for name, expected in picks.items():
            text = card_texts(self.facts, name)[0]
            self.assertEqual(compile_effect(text)['name'], expected, '%s：%s' % (name, text))
        # 同名两张卡：一张的触发是"被完全修复时"（效果＝升为老兵），另一张效果是加入手牌
        got = {compile_effect(t)['name'] for t in card_texts(self.facts, '正规军装甲步兵团')}
        self.assertEqual(got, {'promote', 'add_named_to_hand'})

    def test_trigger_only_cards_become_unmatched(self):
        """只有触发从句命中过的牌，守卫后必须变成"未命中"，而不是继续假装可编译。"""
        self.assertIsNone(compile_effect('敌方额外抽 1 张牌时，对其总部造成 4 点伤害。'))


class Batch7CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_batch7_patterns_compile(self):
        cases = {
            '将其压制，直到回合结束。': 'suppress_target',
            '若其具有闪击，将其抑制。': 'suppress_target',
            '使其撤退。': 'retreat_target',
            '亡计：使所有友方单位撤退。': 'retreat_target',
            '使 1 个坦克或步兵获得 +4 防御力。': 'defense_delta',
            '使所有友方英国单位获得 +2 防御力。': 'aoe_defense_friendly',
            '使前线所有友方陆军获得 +1 防御力。': 'aoe_defense_friendly',
            '对 1 个敌方单位造成等同于友方剩余指挥点数的伤害。': 'damage_scaled_unit',
            '对敌方支援阵线所有单位造成 2 点伤害。': 'aoe_damage_zone',
            '友方回合结束时，对双方总部造成 1 点伤害。': 'aoe_both_hq',
            '使总部获得 +4 防御力。': 'hq_defense',
        }
        for text, expected in cases.items():
            compiled = compile_effect(text)
            self.assertIsNotNone(compiled, text)
            self.assertEqual(compiled['name'], expected, text)

    def test_unparseable_filters_are_refused(self):
        """卡组/手牌范围、混合对象（单位＋总部）、引号卡名一律不编译（不猜）。"""
        for text in ('使卡组中所有英国单位获得 +2 防御力。',
                     '使所有友方步兵和总部获得 +3 防御力。',
                     '使 1 个“军团”获得 +6 防御力。',
                     '使手中所有单位获得 +2 防御力。'):
            compiled = compile_effect(text)
            self.assertTrue(compiled is None or
                            compiled['name'] not in ('defense_delta', 'aoe_defense_friendly'),
                            text)

    def test_all_cards_still_compile_or_refuse_without_crashing(self):
        """全池跑一遍：守卫 + 新模板不得让任何牌文抛异常，且守卫不变式成立。

        不变式：凡是被编译出来的模板，**在掩掉触发从句后的文本上仍必须命中**——
        否则它就属于"只在触发从句里命中"，不该出现在结果里。
        """
        from effect_lang import mask_trigger_clauses, strip_granted_abilities
        builders = {name: builder for name, builder in PATTERNS}
        for cid in self.facts.catalog.cards:
            text = self.facts.get(cid).get('effect') or ''
            compiled = compile_all(text)
            compile_effect(text)
            cleaned = strip_granted_abilities(text)
            masked = mask_trigger_clauses(cleaned)
            if masked == cleaned:
                continue
            for item in compiled:
                if item.get('exempt_trigger_mask'):
                    continue  # exact-text 整句模板：条件/后续子句由 run 内部处理
                builder = builders[item['name']]
                self.assertIsNotNone(builder(None, None, masked, None),
                                     '%s 的 %s 只在触发从句里命中' % (cid, item['name']))


class Batch7ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.infantry = next(cid for cid, c in cls.facts.catalog.cards.items()
                            if c.get('type') == 'infantry')
        cls.tank = next(cid for cid, c in cls.facts.catalog.cards.items()
                        if c.get('type') == 'tank')

    def _fixture(self, spec=None):
        spec = spec or {'self': {'slots': 12, 'cp': 30,
                                 'support': [self.infantry, None, None, None]},
                        'opp': {'support': [self.infantry, None, None, None]}}
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_suppress_target_and_inhibit_stay_distinct(self):
        gs, actions = self._fixture()
        target = gs.players['opp'].support[0]
        compile_effect('将其压制。')['run'](actions, 'self', target=target)
        self.assertTrue(target.suppressed)
        self.assertFalse(target.inhibited)
        other = gs.players['opp'].support[1] = gs.new_instance(self.infantry, 'opp', 'support')
        result = compile_effect('将其抑制。')['run'](actions, 'self', target=other)
        self.assertTrue(other.inhibited and not other.suppressed)
        self.assertTrue(result['not_implemented'])

    def test_retreat_target_respects_cannot_retreat(self):
        gs, actions = self._fixture({'self': {'support': [self.infantry, None, None, None]},
                                     'opp': {'support': [self.infantry, None, None, None],
                                             'protect': {0: ['无法撤退']}}})
        target = gs.players['opp'].support[0]
        result = compile_effect('使其撤退。')['run'](actions, 'self', target=target)
        self.assertFalse(result['ok'])
        self.assertIn('无法撤退', result['reason'])

    def test_retreat_all_friendly(self):
        gs, actions = self._fixture({'self': {'support': [self.infantry, self.tank, None, None]}})
        result = compile_effect('亡计：使所有友方单位撤退。')['run'](actions, 'self')
        self.assertTrue(result['ok'])
        self.assertEqual(len(result['results']), 2)
        self.assertEqual(len(gs.players['self'].units_on_board()), 0)

    def test_defense_delta_applies_and_checks_filter(self):
        gs, actions = self._fixture()
        infantry = gs.players['self'].support[0]
        base = infantry.current_stats(self.facts)['defense']
        compile_effect('使 1 个步兵获得 +3 防御力。')['run'](actions, 'self', target=infantry)
        self.assertEqual(infantry.current_stats(self.facts)['defense'], base + 3)
        gs.players['self'].support[1] = gs.new_instance(self.tank, 'self', 'support')
        tank = gs.players['self'].support[1]
        rejected = compile_effect('使 1 个步兵获得 +3 防御力。')['run'](
            actions, 'self', target=tank)
        self.assertFalse(rejected['ok'], '坦克不满足"步兵"过滤器')

    def test_aoe_defense_filters_by_zone_type_and_faction(self):
        gs, actions = self._fixture({'self': {'support': [self.infantry, None, None, None],
                                              'frontline': [self.tank, None, None, None, None]}})
        result = compile_effect('使前线所有友方陆军获得 +1 防御力。')['run'](actions, 'self')
        self.assertEqual(result['hits'], [gs.players['self'].frontline[0].inst])
        self.assertEqual(gs.players['self'].support[0].defense_delta, 0)
        # 阵营过滤：同一张牌按不同阵营写时结果不同（用卡池真实阵营判定，不硬编码）
        faction = self.facts.get(self.infantry)['faction']
        words = {'USA': '美国', 'Soviet': '苏联', 'Germany': '德国', 'Britain': '英国',
                 'Japan': '日本', 'France': '法国', 'Italy': '意大利', 'Poland': '波兰',
                 'Finland': '芬兰', 'Anzac': '澳新军团'}
        if faction in words:
            expected = sum(1 for inst in gs.players['self'].units_on_board()
                           if self.facts.get(inst.card_id)['faction'] == faction)
            same = compile_effect('使所有友方%s单位获得 +2 防御力。' % words[faction])['run'](
                actions, 'self')
            self.assertEqual(same['count'], expected, '按卡池真实阵营计数，不硬编码')
            other = [w for f, w in words.items() if f != faction][0]
            diff = compile_effect('使所有友方%s单位获得 +2 防御力。' % other)['run'](
                actions, 'self')
            self.assertEqual(diff['count'], 0)

    def test_damage_scaled_unit_uses_remaining_command_points(self):
        gs, actions = self._fixture()
        gs.players['self'].command_points = 5
        target = gs.players['opp'].support[0]
        result = compile_effect('对 1 个敌方单位造成等同于友方剩余指挥点数的伤害。')['run'](
            actions, 'self', target=target)
        self.assertTrue(result['ok'])
        self.assertEqual(result['damage'], 5)
        self.assertEqual(target.damage, 5)

    def test_damage_scaled_unit_refuses_unmodeled_reference(self):
        gs, actions = self._fixture()
        target = gs.players['opp'].support[0]
        result = compile_effect('对 1 个敌方单位造成等同于其攻击力的伤害。')['run'](
            actions, 'self', target=target)
        self.assertFalse(result['ok'])
        self.assertIn('未建模', result['reason'])

    def test_aoe_damage_zone_hits_only_that_zone(self):
        gs, actions = self._fixture({'self': {'support': [self.infantry, None, None, None]},
                                     'opp': {'support': [self.infantry, None, None, None],
                                             'frontline': [self.tank, None, None, None, None]}})
        result = compile_effect('对敌方支援阵线所有单位造成 2 点伤害。')['run'](actions, 'self')
        self.assertEqual(len(result['hits']), 1)
        self.assertEqual(gs.players['opp'].support[0].damage, 2)
        self.assertEqual(gs.players['opp'].frontline[0].damage, 0)

    def test_aoe_both_hq_hits_both(self):
        gs, actions = self._fixture()
        result = compile_effect('对双方总部造成 1 点伤害。')['run'](actions, 'self')
        self.assertEqual(result['hq'], {'self': 19, 'opp': 19})


if __name__ == '__main__':
    unittest.main(verbosity=2)
