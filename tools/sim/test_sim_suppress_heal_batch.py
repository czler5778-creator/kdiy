"""`effects_suppress_heal_batch` 的正反用例（ITEM-0091，族批：压制抑制余量＋修复复核）。

证明：
  ①`hold_the_line`（坚守阵线·反制）从**未编译**变为编译到 `suppress_frontline_all`，且**掩码形态**
    （`mask_trigger_clauses` 把触发从句掩成「〇〇〇〇〇〇〇〇〇，」）仍命中——本仓库最常见的返工点；
  ②`strafing` 抉择支那句「压制前线所有单位。」单独也编译（原语已备；锚定条目在共享的
    `effects_choice.py`，不归本批）；
  ③`the_white_death` 的「抑制所有敌方单位。」与 `vicious_salvo` 的「抑制其相邻单位。」两个**子句**
    编译到本层（整卡仍是历史模板胜出，子句级补齐不等于整卡多效果接线，回执如实写）；
  ④执行层：`hold_the_line` 编译侧 `run` 真的压制**双方前线**并各造成 1 点伤害、支援阵线不动，
    且与 `movement.py` 的反制消费点**状态一致**；
  ⑤`inhibit_all_typed` 真的把敌方全体 `inhibited=True` 并清掉面板修正，友方不动；
    `无法被抑制` 的目标如实进 `refused` 而不是被当成成功；
  ⑥`inhibit_adjacent_of_target` 只动相邻、不动目标本身；无目标／空相邻如实返回；
  ⑦反例：本批拒绝的形状（`jungle_fever`／`tottori_regiment`／`tiger_ih`／`252nd_rifles_vet`／
    `t3485_1945`／`14_panzergrenadier_vet`／`wirbelwind`／`exhaust_all_options`／`under_fire`／
    `38th_independent`）仍是未编译；合成句「抑制所有单位。」（没写阵营）、「修复 3 点。」也不被吃；
  ⑧逐模板命中集合＝冻结值（不得悄悄扩面）；本层逻辑里不得硬编码卡号、不得依赖随机。
"""
import ast
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang
import effect_registry
from actions import Actions
from facts import CardFacts
from match_session import SimulationSession
from scenario import build_state
from triggers import RuleRegistry

MODULE_PATH = pathlib.Path(__file__).resolve().parent / 'effects_suppress_heal_batch.py'

MINE = ('suppress_frontline_all', 'inhibit_all_typed', 'inhibit_adjacent_of_target')

# 逐模板命中集合＝冻结值（全池扫描，改前→改后只在下面这三张上变化）
PINNED_HITS = {
    'suppress_frontline_all': {'hold_the_line'},
    'inhibit_all_typed': {'the_white_death'},
    # goal 第 27 批：`vicious_salvo` 的整句已由组合子句模板（`damage_target_inhibit_adjacent`）
    # 吃下（`declare_combined` 整句形态）⇒ 子句级模板不再命中该卡；本层模板仍被 `the_white_death`
    # 这类「单独一句」的牌用（见 `inhibit_all_typed`）。
    'inhibit_adjacent_of_target': set(),
}

# 本批**拒绝**的真实牌（每张都写明为什么；见模块 docstring「本批拒绝」）。
# 第一段＝本层绝不能吃的牌；第二段＝这些牌当前的整卡编译结果也必须原样不动
# （`None`＝仍不可编译）。**只在"本批自己的地盘"上硬钉**：`tiger_ih`／`252nd_rifles_vet`／
# `t3485_1945`／`14_panzergrenadier_vet`／`wirbelwind` 归共享门／事件钩子的批次，落地时会合理地
# 变成可编译，因此只验"本层没吃"，不钉整卡结果。
REFUSED = (
    ('jungle_fever', '第一句「使所有单位获得 +3 攻击力」在池里没有任何模板 ⇒ 半编译，按多子句纪律拒'),
    # goal 轮 92：**规则已接通**——`heal_or_repair` 现查 `static_rule_faces.repair_blocked`（零改动拒绝），
    # 并加了 `static_rule_passthrough` 编译绑定 ⇒ 不再是"没有禁疗消费者"
    ('tottori_regiment', '「所有单位无法被修复」现由 heal_or_repair 守卫；编译绑定 static_rule_passthrough'),
    ('tiger_ih', '「无法被压制」没有消费者（Instance.pin 只查钳击免疫）'),
    ('252nd_rifles_vet', '「无法被压制或被抑制」混了有消费者与无消费者的分句'),
    ('t3485_1945', '「无法被抑制或失去冲击」第二分句没有消费者'),
    ('14_panzergrenadier_vet', '要改 Movement.can_act 的压制门（共享文件）'),
    ('wirbelwind', '需要「进入战场」事件的被动消费点（共享文件）'),
    ('exhaust_all_options', '第二句「压制下回合部署或加入的敌方单位」缺挂账＋部署钩子（共享文件）'),
    ('under_fire', '第一句无模板且要跨句绑定「此伤害」'),
    ('38th_independent', '另两句（无法攻击或移动／指挥点槽复制）都说不清'),
)

# 硬钉：卡号 → 当前胜出的模板（`None`＝整卡仍不可编译）。
# 若 Lead 落地共享修复（禁疗消费者／事件钩子等），这里就是需要同步更新的那一处。
HARD_PIN = {
    'jungle_fever': 'temp_all_attack_then_suppress_unattacked',
    # goal 第 30 批：整卡由族批 `effects_permission_batch2` 的**整句锚定**组合模板接走
    # ⇒ 本层此前「第一句在池里没有模板 ⇒ 半编译」的拒绝理由已解除（该文件注释本就写明待更新）。
    # 本层自身仍**不得**吃这张牌（见 test_refused 的逐卡断言）。,
    'tottori_regiment': 'static_rule_passthrough',  # goal 轮 92：静态规则模板绑定（原为 None）
    # goal 第 25 批：`under_fire` 的「目标＋相邻各 1 伤并压制」由相邻族批接线
    # （`effects_adjacent_batch.damage_unit_and_adjacent_then_pin`）⇒ 不再是 None 拒绝
    'under_fire': 'damage_unit_and_adjacent_then_pin',
    '38th_independent': 'static_pincer_copy_bridge',  # 轮 336：编译桥承接
    'exhaust_all_options': 'suppress',
}

FRONTLINE = 'frontline'
SUPPORT = 'support'


# goal 轮 62: the first-sentence preference (only fires when the winner REQUIRES a target but the
# first sentence's template does not) intentionally changes these 12 cards. Each was previously
# unplayable because a broad template stole a spurious target requirement from a later clause.
ALLOWED_DRIFT_20261017 = ['audacity', 'gordon_highlanders', 'hull_down', 'ijn_akagi', 'imperial_weapon_no_2', 'iron_division', 'jet_prototype', 'kings_african_rifles', 'maus', 'mobile_defense', 'the_silent_seventh', 'the_white_death']


def _names(text):
    return [item['name'] for item in effect_lang.compile_all(text)]


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.texts = {cid: (cls.facts.get(cid)['effect'] or '')
                     for cid in cls.facts.catalog.cards}

    def _chosen(self, card_id):
        entry = self.facts.get(card_id)
        return effect_lang.compile_effect(entry['effect'].strip(), entry['type'])

    # ── ① 真实牌正例 ──────────────────────────────────────────
    def test_hold_the_line_lands_on_the_batch_template(self):
        compiled = self._chosen('hold_the_line')
        self.assertIsNotNone(compiled, self.texts['hold_the_line'])
        self.assertEqual(compiled['name'], 'suppress_frontline_all')
        self.assertEqual(compiled['amount'], 1, '牌文写「造成 1 点伤害」')
        self.assertFalse(compiled['requires_target'], '群体压制不需要指定目标')

    def test_masked_form_still_matches(self):
        """`_matches` 要求**掩码后仍命中**，否则命中被丢弃（本仓库最常见返工点）。"""
        for card_id in ('hold_the_line',):
            text = self.texts[card_id]
            masked = effect_lang.mask_trigger_clauses(text)
            self.assertNotEqual(masked, text, '该牌应含触发从句，掩码必然改变原文')
            self.assertIn('suppress_frontline_all', _names(masked), masked)

    def test_choice_branch_text_is_the_missing_primitive(self):
        """`strafing` 抉择支「压制前线所有单位。」：原语已备（锚定条目在共享文件，不归本批）。"""
        compiled = effect_lang.compile_effect('压制前线所有单位。')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'suppress_frontline_all')
        self.assertIsNone(compiled['amount'], '该支没有伤害小句')

    def test_two_inhibit_clauses_compile(self):
        self.assertIn('inhibit_all_typed', _names(self.texts['the_white_death']))
        # goal 第 27 批：`vicious_salvo` 的整句已由组合子句模板吃下（`declare_combined` 整句形态）
        # ⇒ `compile_all` 只返回组合模板；子句级命中仍由本层提供（`the_white_death` 见上一条）。
        self.assertIn('damage_target_inhibit_adjacent', _names(self.texts['vicious_salvo']))

    def test_whole_card_choice_and_history_are_not_stolen(self):
        """本层只补子句：整卡胜出的仍是历史模板，抉择牌仍归 choice。"""
        # goal round 63：首句优先后整卡胜出的是首句的 inhibit_all_typed
        # （旧期望 grant_keyword 是“宽模板抢走首句”时代的读数，按事实同步）
        self.assertEqual(self._chosen('the_white_death')['name'], 'inhibit_all_typed')
        # goal 第 27 批：`vicious_salvo`「对 1 个单位造成 3 点伤害。抑制其相邻单位。」是**同句双子句**，
        # 现由组合子句层原子化执行（`damage_target_inhibit_adjacent`，`declare_combined` 整句形态）
        # ⇒ 整卡不再只结算前半句。本层的 `inhibit_adjacent_of_target` 仍是该句的子句级命中（见上一条断言）。
        self.assertEqual(self._chosen('vicious_salvo')['name'],
                         'damage_target_inhibit_adjacent')
        self.assertEqual(self._chosen('strafing')['name'], 'choice')

    # ── ⑧ 命中集合冻结 ────────────────────────────────────────
    def test_hit_sets_are_pinned(self):
        for template, card_ids in PINNED_HITS.items():
            with self.subTest(template=template):
                hits = {cid for cid, text in self.texts.items()
                        if text.strip() and template in _names(text)}
                self.assertEqual(hits, set(card_ids))

    def test_this_batch_changes_exactly_three_cards(self):
        """本批只动这三张（全池逐卡比对；多一张就说明正则吃宽了）。"""
        changed = set()
        for cid, text in self.texts.items():
            if not text.strip():
                continue
            names = set(_names(text))
            if names & set(MINE):
                changed.add(cid)
        # goal 第 27 批：`vicious_salvo` 的整句已由组合子句模板吃下（`declare_combined`）⇒
        # 本层在该卡上的**子句级命中**随之消失（该卡仍被接线，只是归组合模板）。
        self.assertEqual(changed, {'hold_the_line', 'the_white_death'})

    # ── ⑦ 反例 ───────────────────────────────────────────────
    def test_refused_real_cards_are_not_eaten_by_this_layer(self):
        for card_id, why in REFUSED:
            with self.subTest(card_id=card_id):
                text = self.texts[card_id]
                self.assertFalse(set(_names(text)) & set(MINE),
                                 '%s 被本层误吃：%s（%s）' % (card_id, text, why))

    def test_hard_pinned_compile_results_are_unchanged(self):
        for card_id, expected in HARD_PIN.items():
            with self.subTest(card_id=card_id):
                text = self.texts[card_id]
                compiled = effect_lang.compile_effect(text.strip(),
                                                      self.facts.get(card_id).get('type'))
                self.assertEqual((compiled or {}).get('name'), expected,
                                 '%s 的编译结果变了：%s' % (card_id, text))

    def test_no_faction_word_means_no_guess(self):
        """「抑制所有单位」没写阵营 ⇒ 不猜（与 `suppress_all_typed` 同纪律）。"""
        self.assertNotIn('inhibit_all_typed', _names('抑制所有单位。'))
        self.assertIsNone(effect_lang.compile_effect('抑制所有单位。'))

    def test_unsupported_repair_wording_is_not_invented(self):
        """「修复 N 点」在卡池里不存在（所有者裁定）⇒ 本层不建该形状、不按『减 N』猜。

        注：历史模板 `heal_or_repair` 本身接受该合成句（`re.search(r'修复 *(\\d+) *点')`），
        本批**不动**它，只保证本层不新增第二条同句模板（否则同句双命中）。
        """
        self.assertFalse(set(_names('修复 3 点。')) & set(MINE))

    def test_other_suppress_shapes_are_left_to_their_layers(self):
        for text in ('压制未攻击的友方单位。', '压制所有前线单位。',
                     '所有被压制的敌方单位额外压制一回合。', '移除其压制。',
                     '压制受到此伤害的单位。', '所有单位无法被修复。',
                     '压制下回合部署或加入的敌方单位。', '抑制本单位。',
                     '使 1 个单位获得：“无法撤退或被抑制。”'):
            with self.subTest(text=text):
                self.assertFalse(set(_names(text)) & set(MINE), text)

    # ── 结构不变式 ───────────────────────────────────────────
    def test_priority_declared_after_every_historical_template(self):
        order = list(effect_registry.effect_order())
        historical = list(effect_lang.PRIORITY)
        self.assertEqual(order[:len(historical)], historical)
        last = len(historical) - 1
        extra = effect_registry.state()['priority_extra']
        for name in MINE:
            self.assertIn(name, order)
            self.assertGreater(order.index(name), last, name)
            self.assertIn(name, extra)

    def test_logic_has_no_card_ids_and_no_randomness(self):
        source = MODULE_PATH.read_text(encoding='utf-8')
        tree = ast.parse(source)
        lines = source.splitlines()
        head = tree.body[0] if tree.body else None
        if (isinstance(head, ast.Expr) and isinstance(head.value, ast.Constant)
                and isinstance(head.value.value, str)):
            del lines[head.lineno - 1:head.end_lineno]
        logic = '\n'.join(line for line in lines if not line.lstrip().startswith('#'))
        for card_ids in PINNED_HITS.values():
            for card_id in card_ids:
                self.assertNotIn(card_id, logic, '不得硬编码卡号：%s' % card_id)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertNotIn('random', [alias.name for alias in node.names])
            if isinstance(node, ast.ImportFrom):
                self.assertNotEqual(node.module, 'random')
            if isinstance(node, ast.Attribute):
                self.assertNotEqual(node.attr, 'rng')

    def test_assumption_is_reported_by_every_template(self):
        cases = ('hold_the_line', 'the_white_death', 'vicious_salvo')
        for card_id in cases:
            for item in effect_lang.compile_all(self.texts[card_id]):
                if item['name'] in MINE:
                    with self.subTest(card_id=card_id, template=item['name']):
                        self.assertTrue(item.get('assumption'))


class ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _plan(self, text, card_type=None):
        compiled = effect_lang.compile_effect(text, card_type)
        self.assertIsNotNone(compiled, text)
        return compiled

    # ── ④ hold_the_line：双方前线、先压制后伤害 ───────────────
    def test_hold_the_line_pins_and_damages_both_frontlines(self):
        gs, actions = self._setup({
            'self': {'cp': 20, 'support': ['2nd_infantry_regiment'],
                     'frontline': ['1_infantry_regiment']},
            'opp': {'cp': 20, 'support': ['2nd_infantry_regiment'],
                    'frontline': ['1_infantry_regiment']}})
        plan = self._plan(self.facts.get('hold_the_line')['effect'], 'countermeasure')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 2, '双方前线各 1 个单位')
        for side in ('self', 'opp'):
            unit = next(u for u in gs.players[side].units_on_board() if u.zone == FRONTLINE)
            self.assertTrue(unit.suppressed, '前线单位必须被压制（%s）' % side)
            self.assertEqual(unit.damage, 1, '前线单位各受 1 点伤害（%s）' % side)
            support = next(u for u in gs.players[side].units_on_board() if u.zone == SUPPORT)
            self.assertFalse(support.suppressed, '支援阵线不在作用域内（%s）' % side)
            self.assertEqual(support.damage, 0)
        self.assertIn('docs/tasks/2026-10-11', result['basis'])

    def test_hold_the_line_branch_text_only_pins(self):
        gs, actions = self._setup({
            'self': {'cp': 20, 'frontline': ['2nd_infantry_regiment']}, 'opp': {'cp': 20}})
        plan = self._plan('压制前线所有单位。')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        unit = gs.players['self'].units_on_board()[0]
        self.assertTrue(unit.suppressed)
        self.assertEqual(unit.damage, 0, '该支没有伤害小句，不得凭空造成伤害')

    def test_hold_the_line_with_empty_frontline_is_a_noop(self):
        gs, actions = self._setup({'self': {'cp': 20, 'support': ['1_infantry_regiment']},
                                   'opp': {'cp': 20}})
        plan = self._plan(self.facts.get('hold_the_line')['effect'], 'countermeasure')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'])
        self.assertEqual(result['count'], 0)
        self.assertEqual(gs.players['self'].units_on_board()[0].damage, 0)

    def test_countermeasure_path_agrees_with_the_compile_twin(self):
        """既有接线（`movement.py` 反制分支）与编译侧孪生必须给同一状态。"""
        sim = SimulationSession({'active': 'opp',
            'self': {'cp': 20, 'slots': 10, 'support': ['1_infantry_regiment'],
                     'frontline': ['1_infantry_regiment'],
                     'deck': ['production_order']},
            'opp': {'cp': 20, 'slots': 10, 'hand': ['hold_the_line']}}, facts=self.facts)
        counter = sim.gs.players['opp'].hand[0]
        self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                            'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        request = next(a for a in sim.legal_actions('self')
                       if a['kind'] == 'move' and a['index'] == 1)
        self.assertTrue(sim.execute('self', request)['ok'])
        frontline = [u for side in ('self', 'opp')
                     for u in sim.gs.players[side].units_on_board() if u.zone == FRONTLINE]
        self.assertEqual(len(frontline), 2, 'self 原有 1 个 + 刚移入 1 个')
        for unit in frontline:
            self.assertTrue(unit.suppressed, unit.inst)
            self.assertEqual(unit.damage, 1, unit.inst)

    # ── ⑤ 群体抑制 ───────────────────────────────────────────
    def test_inhibit_all_inhibits_every_enemy_unit_only(self):
        gs, actions = self._setup({
            'self': {'cp': 20, 'support': ['2nd_infantry_regiment']},
            'opp': {'cp': 20, 'support': ['2nd_infantry_regiment'],
                    'frontline': ['2nd_infantry_regiment']}})
        enemy_support = gs.players['opp'].lane(SUPPORT)[0]
        enemy_support.attack_delta = 3      # 抑制会重置面板修正：用读数证明真的执行了
        # 整卡胜出的是历史模板（grant_keyword）⇒ 取出本层那一条子句来执行
        text = self.facts.get('the_white_death')['effect']
        # goal round 63：首句优先后整卡编译到「抑制所有敌方单位」的 inhibit_all_typed
        self.assertEqual(self._plan(text, 'order')['name'], 'inhibit_all_typed',
                         '整卡仍是历史模板胜出（本批只补子句）')
        clause = next(item for item in effect_lang.compile_all(text)
                      if item['name'] == 'inhibit_all_typed')
        result = clause['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 2)
        self.assertEqual(result['refused'], [])
        for unit in gs.players['opp'].units_on_board():
            self.assertTrue(unit.inhibited, unit.inst)
        self.assertEqual(enemy_support.attack_delta, 0, '抑制重置指定三属性')
        self.assertFalse(gs.players['self'].units_on_board()[0].inhibited, '友方不在作用域内')

    def test_inhibit_all_reports_protected_targets_instead_of_succeeding(self):
        gs, actions = self._setup({
            'self': {'cp': 20},
            'opp': {'cp': 20, 'support': ['2nd_infantry_regiment'],
                    'protect': {0: ['无法被抑制']}}})
        clause = next(item for item in effect_lang.compile_all(
            self.facts.get('the_white_death')['effect'])
            if item['name'] == 'inhibit_all_typed')
        result = clause['run'](actions, 'self')
        self.assertTrue(result['ok'])
        self.assertEqual(result['count'], 0)
        self.assertEqual([row['reason'] for row in result['refused']], ['目标无法被抑制'])
        self.assertFalse(gs.players['opp'].lane(SUPPORT)[0].inhibited)

    def test_inhibit_all_empty_board_is_a_noop(self):
        gs, actions = self._setup({'self': {'cp': 20}, 'opp': {'cp': 20}})
        clause = next(item for item in effect_lang.compile_all(
            self.facts.get('the_white_death')['effect'])
            if item['name'] == 'inhibit_all_typed')
        result = clause['run'](actions, 'self')
        self.assertTrue(result['ok'])
        self.assertEqual(result['count'], 0)

    # ── ⑥ 相邻抑制 ───────────────────────────────────────────
    def test_inhibit_adjacent_inhibits_neighbours_not_the_target(self):
        gs, actions = self._setup({'self': {'cp': 20, 'support': [
            '2nd_infantry_regiment', '2nd_infantry_regiment', '2nd_infantry_regiment']},
            'opp': {'cp': 20}})
        lane = gs.players['self'].lane(SUPPORT)
        target = lane[1]
        clause = effect_lang.compile_effect('抑制其相邻单位。')   # goal 第 27 批：整句归组合模板 ⇒ 直接编译子句
        result = clause['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 2)
        self.assertTrue(lane[0].inhibited and lane[2].inhibited)
        self.assertFalse(target.inhibited, '「其相邻单位」不含目标本身')

    def test_inhibit_adjacent_requires_a_target(self):
        gs, actions = self._setup({'self': {'cp': 20, 'support': ['1_infantry_regiment']},
                                   'opp': {'cp': 20}})
        clause = effect_lang.compile_effect('抑制其相邻单位。')   # goal 第 27 批：整句归组合模板 ⇒ 直接编译子句
        result = clause['run'](actions, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('需要指定目标', result['reason'])
        self.assertFalse(gs.players['self'].units_on_board()[0].inhibited)

    def test_inhibit_adjacent_with_no_neighbour_is_a_noop(self):
        gs, actions = self._setup({'self': {'cp': 20, 'support': ['1_infantry_regiment']},
                                   'opp': {'cp': 20}})
        target = gs.players['self'].lane(SUPPORT)[0]
        clause = effect_lang.compile_effect('抑制其相邻单位。')   # goal 第 27 批：整句归组合模板 ⇒ 直接编译子句
        result = clause['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'])
        self.assertEqual(result['count'], 0)
        self.assertFalse(target.inhibited)


if __name__ == '__main__':
    unittest.main(verbosity=2)
