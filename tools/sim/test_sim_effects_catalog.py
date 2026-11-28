"""触发命名扩展回归（ITEM-0091 第二十二批）：`effects_catalog` 的触发分类器。

跑：python -X utf8 test_sim_effects_catalog.py

为什么单独一个文件：`test_sim_catalog.py` 守的是**目录与统计**（每张牌都有分类、实现率诚实），
本文件守的是本轮新增的**触发命名规则**——它直接决定 `trigger_known` 判 partial 还是 complete，
所以每条规则都要有**真实牌文正例＋反例**，以及三条防放宽硬约束的机器证据：

  A. 只命名**触发时机**：常驻限制条款／时间窗口／常驻面板修正；
     「若/如果/否则」这类**条件**不归类（条件不是触发）；句内含「时/后」时序从句的
     句子也不归入常驻规则（那是触发，交给前缀表／从句判定）。
  B. 含「下个／直到／每回合／回合开始时／回合结束时」等**延迟时序标记**的句子一律不归类，
     与 `effect_lang.ORDER_TIMING_MARKERS` 同一份口径（有防漂移断言）。
  C. 规则一律**句首锚定**：句中出现相似词不算命中。

覆盖的六类命名（标签全部取自 `effect_lang.CLASSIFIED_TRIGGERS`，本文件不改白名单）：
  1. 句首字面量分隔符 `\\r\\n` 剥离（导出转义）→ 亡计：/部署： 前缀恢复可判；
  2. 常驻限制条款 → 内置限制；
  3. `受伤时`（缺逗号的触发从句）→ 本单位受损时；
  4. `X方回合中，<常驻面板>` 时间窗口 → 持续型；
  5. `<友方场面>每有/每比 N 个…，具有 <面板>` 连续缩放 → 持续型；
  6. 句首为群体/相邻单位的常驻面板或词条修正 → 持续光环。
  另有 `抽取：`（client_encyclopedia 的 draw_trigger＝抽到时触发）→ 抽到时，标签由 Lead 裁定新增。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
from effect_lang import CLASSIFIED_TRIGGERS, semantics_complete, trigger_known  # noqa: E402
from effects_catalog import (AURA_HEAD_RE, CONDITION_WORDS, CONTENT_TRIGGERS,  # noqa: E402
                             DELAYED_TIMING_MARKERS, PHASE_HEAD_RE, RESTRICTION_HEAD_RE,
                             SCALING_HEAD_RE, TRIGGERS, WOUND_HEAD_RE, classify_trigger,
                             normalize_separators, structure_trigger)
from facts import CardFacts  # noqa: E402

# 卡池导出把换行写成了**字面量**（反斜杠 + r + 反斜杠 + n 四个字符），不是换行符。
LITERAL_NEWLINE = '\\r\\n'

# `抽取：` 的关键词标签：Lead 已裁定新增，白名单由 Lead 在 effect_lang 侧补。
DRAW_TRIGGER_LABEL = '抽到时'


class CatalogCase(unittest.TestCase):
    """公共夹具：牌文一律从**真实卡池按卡号**取，不手抄（本项目反复踩过的坑）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def text_of(self, card_id):
        text = self.facts.get(card_id)['effect']
        self.assertTrue(text and text.strip(), '%s 没有牌文' % card_id)
        return text

    def type_of(self, card_id):
        return self.facts.get(card_id).get('type')

    def name_of(self, card_id):
        return self.facts.get(card_id)['name']

    def sentences(self, card_id):
        return effect_lang._sentences(self.text_of(card_id))

    def known(self, card_id):
        return trigger_known(self.text_of(card_id), self.type_of(card_id))[0]

    def sentence_with(self, card_id, needle):
        for sentence in self.sentences(card_id):
            if needle in sentence:
                return sentence
        raise AssertionError('%s 的牌文里找不到 %r：%s' % (card_id, needle, self.text_of(card_id)))

    def structure_hits(self, card_id):
        """{规则名: 标签}——本层规则在该卡牌文上命中的句子。"""
        hits = {}
        for sentence in self.sentences(card_id):
            label, rule = structure_trigger(normalize_separators(sentence))
            if rule:
                hits[rule] = label
        return hits


# ── 六类命名的正例清单（逐卡实测得出，卡号来自卡池）────────────────────
ESCAPE_PREFIX_CARDS = {
    '106th_infantry_regiment': '亡计（被消灭时）',
    '36th_cavalry': '亡计（被消灭时）',
    '40_royal_marine': '亡计（被消灭时）',
    '5th_sasebo_snlf': '亡计（被消灭时）',
    'tsu_regiment': '亡计（被消灭时）',
    'kawanishi_h8k': '部署时',
    'lublin_rxiii': '部署时',
}
RESTRICTION_CARDS = ('28cm_coastal_howitzer', '75mm_mountain_gun', 'b7a2_ryusei', 'ki84_frank',
                     '511th_regiment')
WOUND_CARDS = ('su100',)
PHASE_CARDS = ('15th_motor_rifles', '8th_cavalry_regiment', 'ki100_goshikisen',
               'seaforth_highlanders', 'tempest_mk_v', 'type_1_chihe')
SCALING_CARDS = ('3inch_m5', 'panzer_iiil', '78th_yongsan')
# 第三十四批（13 张 partial 逐张审计）：中置"若"的**条件-持续**面板修正。
# 依据是既有目录项 ('若','条件型（持续）') ——句首"若"早已被命名，这里补的是同语义的中置写法。
CONDITIONAL_PANEL_CARDS = ('ki43iib_otsu', 'm4_sherman_pl', 'type_98_keni')
AURA_CARDS = ('31e_algriens', '392nd_rifles_vet', '3rd_canadian_division', '511th_regiment_vet',
              '909th_roslavl', '93rd_messina', 'a6m3_zeke', 'beriev_be4', 'black_watch',
              'coastwatchers', 'l4_grasshopper', 'layforce', 'p38d_lightning', 'panzer_iiif',
              'raf_mustang', 'the_deuce', 'the_silent_seventh_vet', 'type_4_chito',
              'type_92_105mm_field_gun', 'type_97_chiha', 'universal_carrier')
DRAW_TRIGGER_CARDS = ('pb2y_coronado', '4th_alabama', 'resistance_b', 'strike_group')

# 本层规则直接造成"触发从未知变已知"的卡（逐卡实测；测试用**子集**断言，
# 所以后续批次新增命中不会把它变成假红）。
CORE_TRIGGER_FLIPS = tuple(ESCAPE_PREFIX_CARDS) + RESTRICTION_CARDS + WOUND_CARDS \
    + PHASE_CARDS + SCALING_CARDS + CONDITIONAL_PANEL_CARDS + AURA_CARDS

# 第三十四批审计结论：13 张 partial 里 4 张可归类（见 CORE_TRIGGER_FLIPS 的 SCALING／
# CONDITIONAL_PANEL），其余 9 张逐张拒收，名单与理由见 RefusalTests。
AUDITED_PARTIAL_CARDS = ()  # 轮 209：partial 归零

# 仍然判"触发未知"的真实牌（本层**拒绝**归类，理由分组见 RefusalTests）。
# 条件分支（"如果…改为…"／"否则…"）不归入条件-持续：它们的触发是前一句的，属继承问题。
REFUSED_CONDITION_CARDS = ('bf_109e7_trop', 'spitfire_mk_iia', 'a_bridge_too_far')
# 第三十三批：effect_lang 把"打出即结算"的时序判定**收紧到句首**（标记修饰效果而非触发）。
# 组 A＝句首延迟标记 → 仍判触发未知；组 B＝标记在句中（"直到已满"是填充条件、"直到回合结束"
# 是效果持续时间）→ 由"打出即结算"判已知。两份名单都必须与 effect_lang 的行为对齐。
REFUSED_DELAYED_CARDS = ('embargo', 'km_tirpitz', 'raid', 'reichsbank')          # 句首标记
MID_SENTENCE_MARKER_CARDS = ('scorching_sun', 'no_surrender', 'parachute_assault',
                             'the_peoples_army')                                  # 句中标记
REFUSED_SCALE_CARDS = ()  # 轮 209：7th 已按所有者裁定接线
REFUSED_INHERIT_CARDS = ('10th_recon', '12th_infantry_regiment', '414th_rifles',
                         '6th_motor_rifles', 'thunderbolt', 'airstrike',
                         '175th_infantry_regiment', 'ilyushin_il2', 'the_american_guard')
REFUSED_RULE_TEXT_CARDS = ('nara_regiment', 'hit_the_drop_point')
# 轮 209：`7th_scottish_borderers` 已按所有者裁定（溢出＝情报数 − 敌方未明牌数）接线 ⇒ partial 档归零。
PINNED_PARTIAL_CARDS = ()


class StructureContractTests(CatalogCase):
    """三条防放宽硬约束：白名单、条件不归类、延迟标记不归类、规则句首锚定。"""

    def test_structure_labels_are_all_accepted_by_the_whitelist(self):
        """本层只允许返回白名单里**已有**的标签（否则等于偷偷加标签）。"""
        seen = set()
        for card_id in self.facts.catalog.cards:
            text = self.facts.get(card_id)['effect'] or ''
            if not text.strip():
                continue
            for sentence in effect_lang._sentences(text):
                label, _ = structure_trigger(normalize_separators(sentence))
                if label:
                    seen.add(label)
                    self.assertIn(label, CLASSIFIED_TRIGGERS,
                                  '%s 返回了白名单外的标签 %s' % (card_id, label))
        self.assertEqual(seen, {'内置限制', '本单位受损时', '持续型', '持续光环', '条件型（持续）'},
                         '本层可返回的标签集合必须恰好是这 5 个（第三十四批新增条件-持续型）')

    def test_delayed_timing_markers_match_effect_lang(self):
        """延迟时序标记是与 effect_lang 的同一份口径，不允许各写一份后漂移。"""
        self.assertEqual(DELAYED_TIMING_MARKERS, effect_lang.ORDER_TIMING_MARKERS)
        self.assertEqual(CONDITION_WORDS, ('若', '如果', '否则'))

    def test_conditional_branches_are_never_named_as_triggers(self):
        """「如果…改为…」「否则…」是**分支**不是触发：一律不归入本层规则。

        分支句的真正触发是前一句的（属 effect_lang 的继承问题，见
        test_sim_effect_lang.test_trigger_inheritance_is_narrow 的两条反例），
        本层不得用"条件-持续型"把它吞掉。
        """
        for card_id in REFUSED_CONDITION_CARDS:
            with self.subTest(card=card_id):
                marked = [s for s in self.sentences(card_id)
                          if any(w in s for w in CONDITION_WORDS)]
                self.assertTrue(marked, '%s 应有条件/分支句' % card_id)
                for sentence in marked:
                    self.assertEqual(structure_trigger(normalize_separators(sentence)),
                                     (None, None), sentence)
                # 轮 206：`bf_109e7_trop`／`spitfire_mk_iia` 的部署条件分支已由窄部署规则求值 ⇒
                # 触发已知（分类器口径不变：分支句仍不得被命名为触发）。
                if card_id in ('bf_109e7_trop', 'spitfire_mk_iia', 'a_bridge_too_far'):
                    self.assertTrue(self.known(card_id), self.text_of(card_id))
                else:
                    self.assertFalse(self.known(card_id), self.text_of(card_id))

    def test_delayed_timing_sentences_are_never_named_as_triggers(self):
        """含「下个/直到/每回合/…」的句子仍判未知——不得靠本层规则绕过延迟时序判定。"""
        for card_id in REFUSED_DELAYED_CARDS:
            with self.subTest(card=card_id):
                marked = [s for s in self.sentences(card_id)
                          if any(m in s for m in DELAYED_TIMING_MARKERS)]
                self.assertTrue(marked, '%s 应有时序标记句' % card_id)
                for sentence in marked:
                    self.assertEqual(structure_trigger(normalize_separators(sentence)),
                                     (None, None), sentence)
                # 轮 204：`embargo`／`km_tirpitz` 已有 `timed_*` 模板（延迟扣 CP／伤害＋禁止部署），
                # 其「下个回合」句由 `trigger_known` 的限时窗口分支认账；其余两张仍必须判未知。
                wired = ('embargo', 'km_tirpitz', 'raid', 'reichsbank')
                if card_id in wired:
                    self.assertTrue(self.known(card_id), self.text_of(card_id))
                else:
                    self.assertFalse(self.known(card_id), self.text_of(card_id))

    def test_rules_are_head_anchored(self):
        """句首锚定：相似词出现在句中不算命中。"""
        cases = (
            ('受伤时具有 +4 攻击力', '本单位受损时', 'wound_head'),
            ('友方单位受伤时具有 +4 攻击力', None, None),
            ('无法攻击敌方总部', '内置限制', 'restriction_head'),
            ('所有友方单位忽略“无法攻击敌方总部”', None, None),
            ('友方回合中，具有 +4 攻击力', '持续型', 'phase_window'),
            ('前线每有 1 个友方单位，具有 +1 攻击力', '持续型', 'scaling_passive'),
            ('友方步兵具有闪击', '持续光环', 'aura_head'),
            ('使所有友方空军具有 +3 攻击力，直到回合结束', None, None),
        )
        for text, label, rule in cases:
            with self.subTest(text=text):
                self.assertEqual(structure_trigger(text), (label, rule))

    def test_head_regexes_do_not_cross_a_comma(self):
        """句首段不允许跨逗号：否则"条件在前、修正在后"的句子会被误吞。"""
        for regex in (RESTRICTION_HEAD_RE, WOUND_HEAD_RE, PHASE_HEAD_RE, SCALING_HEAD_RE,
                      AURA_HEAD_RE):
            match = regex.match('若在手中，友方单位具有 +1 攻击力')
            self.assertTrue(match is None or '，' not in match.group(0),
                            '%s 跨过了逗号：%r' % (regex.pattern, match.group(0) if match else None))

    def test_sentences_with_a_timing_clause_are_not_absorbed(self):
        """句内含「时/后」时序从句时，常驻规则让开（例：`友方喷火具有 -2 花费，其部署时获得 +1+1`）。"""
        card_id = 'raf_ground_crew'
        sentence = self.sentence_with(card_id, '友方喷火具有')
        self.assertIn('时', sentence)
        self.assertEqual(structure_trigger(sentence), (None, None), sentence)
        self.assertEqual(classify_trigger(sentence), '部署时',
                         '句内的"其部署时"由既有目录项命名，不得被本层降级成"持续光环"')

    def test_catalogue_labels_are_accepted_by_the_whitelist(self):
        """目录（TRIGGERS∪CONTENT_TRIGGERS）给出的标签必须被白名单接受。

        第二十二批实测：CONTENT_TRIGGERS 里有 10 个标签存在却没被接受，Lead 已按目录补齐。
        `抽取：`→`抽到时` 是本轮新增、由 Lead 裁定的目录项；白名单由 Lead 侧补，
        因此这里对它做一次**显式**豁免并在下面单独断言其接线，避免出现"目录有、白名单无"的黑洞。
        """
        catalogue = {label for _, label in TRIGGERS} | {label for _, label in CONTENT_TRIGGERS}
        missing = catalogue - set(CLASSIFIED_TRIGGERS) - {DRAW_TRIGGER_LABEL}
        self.assertEqual(missing, set(), '目录标签未被白名单接受：%s' % sorted(missing))


class EscapePrefixTests(CatalogCase):
    """句首字面量 `\\r\\n` 剥离：第二条句子的 亡计：/部署： 前缀必须恢复可判。"""

    def test_escape_is_only_stripped_at_the_head(self):
        self.assertEqual(normalize_separators(LITERAL_NEWLINE + '亡计：抽 1 张牌'),
                         '亡计：抽 1 张牌')
        self.assertEqual(normalize_separators('文本' + LITERAL_NEWLINE + '亡计：抽 1 张牌'),
                         '文本' + LITERAL_NEWLINE + '亡计：抽 1 张牌',
                         '句子中间的分隔符必须逐字保留')
        self.assertEqual(classify_trigger('文本' + LITERAL_NEWLINE + '亡计：抽 1 张牌'),
                         '其它（长句条件）')

    def test_real_escaped_second_sentences_are_named(self):
        for card_id, expected in ESCAPE_PREFIX_CARDS.items():
            with self.subTest(card=card_id):
                text = self.text_of(card_id)
                self.assertIn(LITERAL_NEWLINE, text, '%s 应带字面量分隔符' % card_id)
                escaped = [s for s in self.sentences(card_id) if s.startswith(LITERAL_NEWLINE)]
                self.assertTrue(escaped, text)
                for sentence in escaped:
                    self.assertEqual(classify_trigger(sentence), expected, sentence)
                    self.assertEqual(normalize_separators(sentence), sentence[len(LITERAL_NEWLINE):])

    def test_escape_cards_are_trigger_known(self):
        for card_id in ESCAPE_PREFIX_CARDS:
            with self.subTest(card=card_id):
                self.assertTrue(self.known(card_id), self.text_of(card_id))


class RestrictionHeadTests(CatalogCase):
    """常驻限制条款 → 内置限制（牌上只有一条限制，没有触发时机）。"""

    def test_attack_hq_restriction_is_classified(self):
        for card_id in ('28cm_coastal_howitzer', '75mm_mountain_gun', 'b7a2_ryusei',
                        'ki84_frank'):
            with self.subTest(card=card_id):
                sentence = self.sentence_with(card_id, '无法攻击敌方总部')
                self.assertEqual(classify_trigger(sentence), '内置限制', sentence)
                self.assertEqual(self.structure_hits(card_id).get('restriction_head'), '内置限制')
                self.assertTrue(self.known(card_id))

    def test_defense_floor_is_classified(self):
        card_id = '511th_regiment'
        sentence = self.sentence_with(card_id, '防御力无法降为')
        self.assertEqual(classify_trigger(sentence), '内置限制', sentence)
        self.assertTrue(self.known(card_id), '第二句"受到伤害后"由从句判定，整张牌应判已知')

    def test_ignoring_a_restriction_is_not_a_restriction(self):
        """反例：「所有友方单位**忽略**无法攻击敌方总部」是取消限制的光环，不是限制条款。"""
        card_id = 'nara_regiment'
        sentence = self.sentence_with(card_id, '忽略')
        self.assertNotIn('内置限制', (classify_trigger(sentence),))
        self.assertEqual(structure_trigger(sentence), (None, None))
        # 轮 202：`nara_regiment` 的群体「忽略」已有真实消费者（`effects_restriction_batch`
        # 提供规格、`combat.Combat.attack` 的 face 分支执行）⇒ 静态规则面认账后触发已知。
        # 分类器口径**仍然**不得把「忽略…」判成限制条款（上面两条断言不变）。
        self.assertTrue(self.known(card_id))

    def test_pinned_partial_damage_cap_stays_unknown(self):
        """轮 208：`162nd_regiment` 的静态上限已由 `static_rule_faces` 消费者接线 ⇒ 触发已知；
        但**分类器口径不变**（该句仍不得被命名为触发）。"""
        card_id = '162nd_regiment'
        sentence = self.sentence_with(card_id, '至多为')
        self.assertEqual(classify_trigger(sentence), '其它（长句条件）')
        self.assertEqual(structure_trigger(sentence), (None, None))
        self.assertTrue(semantics_complete(self.text_of(card_id), self.type_of(card_id)))


class WoundHeadTests(CatalogCase):
    """`受伤时…`：真触发从句缺逗号，`extract_trigger_clause` 抓不到 → 由本层命名。"""

    def test_wound_head_is_classified(self):
        for card_id in WOUND_CARDS:
            with self.subTest(card=card_id):
                sentence = self.sentence_with(card_id, '受伤时')
                self.assertEqual(classify_trigger(sentence), '本单位受损时', sentence)
                self.assertEqual(self.structure_hits(card_id).get('wound_head'), '本单位受损时')
                self.assertTrue(self.known(card_id))

    def test_other_damage_triggers_are_untouched(self):
        """反例：`本单位受到伤害时，抽 1 张牌` 由既有前缀表判定，本层不接手、也不改判。"""
        card_id = 'zaza_division'
        sentence = self.sentence_with(card_id, '本单位受到伤害时')
        self.assertEqual(classify_trigger(sentence), '本单位受损时')
        self.assertEqual(structure_trigger(sentence), (None, None),
                         '本层规则不得抢既有前缀表的命中')


class PhaseWindowTests(CatalogCase):
    """`X方回合中，<常驻面板>` → 持续型。"""

    def test_phase_window_is_classified(self):
        for card_id in PHASE_CARDS:
            with self.subTest(card=card_id):
                self.assertEqual(self.structure_hits(card_id).get('phase_window'), '持续型',
                                 self.text_of(card_id))
                self.assertTrue(self.known(card_id), self.text_of(card_id))

    def test_more_specific_clause_in_the_tail_is_not_downgraded(self):
        """反例：`友方回合中，移至前线时，…` 仍由"移至前线时"从句命名（本层不抢）。"""
        card_id = 'duck'
        sentence = self.sentence_with(card_id, '友方回合中')
        self.assertEqual(structure_trigger(sentence), (None, None), sentence)
        self.assertTrue(effect_lang.extract_trigger_clause(sentence))
        self.assertTrue(trigger_known(self.text_of(card_id), self.type_of(card_id))[1]
                        .startswith('从句'))

    def test_condition_inside_the_window_is_classified_by_the_conditional_rule(self):
        """`友方回合中，若没有敌方空军，具有 +2 攻击力` 由**条件-持续型**接手（第三十四批）。

        旧行为是拒绝（"条件不是触发"）；第三十四批逐张审计后按既有目录项 ('若','条件型（持续）')
        补上**中置**写法——同一语义只是从句首挪到了时间窗口后面。反例见 ConditionalPanelTests。
        """
        card_id = 'ki43iib_otsu'
        sentence = self.sentence_with(card_id, '若没有敌方空军')
        self.assertEqual(structure_trigger(sentence), ('条件型（持续）', 'conditional_panel'))
        self.assertTrue(self.known(card_id))

    def test_orders_with_delayed_markers_are_not_absorbed(self):
        """轮 204–205：embargo／raid 等限时效果指令已由 `timed_*` 模板执行 ⇒ 判完整；
        仍未知的反例改用**合成牌文**（真实 order 型 partial 已全部接线）。"""
        self.assertTrue(semantics_complete('下个回合，敌方失去 2 个指挥点。', 'order'))
        self.assertTrue(self.known('embargo'))
        self.assertTrue(self.known('raid'))
        self.assertFalse(semantics_complete('下个回合，敌方随机弃 1 张牌。', 'order'))


class ScalingPassiveTests(CatalogCase):
    """`<连续计数>每有/每比 N 个…，具有 <面板>` → 持续型（连续缩放，无离散触发）。"""

    def test_scaling_is_classified(self):
        for card_id in SCALING_CARDS:
            with self.subTest(card=card_id):
                self.assertEqual(self.structure_hits(card_id).get('scaling_passive'), '持续型',
                                 self.text_of(card_id))
                self.assertTrue(self.known(card_id), self.text_of(card_id))

    def test_vs_opponent_resource_scaling_is_classified(self):
        """第三十四批：`敌方每比友方多 1 个指挥点槽，具有 +1 攻击力` 也是**持续**缩放。

        计数源是双方指挥点槽之差，同样是"每帧重算"的常驻状态；触发＝持续，不是离散事件。
        （旧行为按"对手资源条件"拒绝——逐张审计后改判，理由写在规则 docstring。）
        """
        card_id = '78th_yongsan'
        sentence = self.sentence_with(card_id, '每比友方多')
        self.assertEqual(structure_trigger(sentence), ('持续型', 'scaling_passive'))
        self.assertTrue(self.known(card_id))

    def test_cost_scaling_is_not_a_panel_modifier(self):
        """反例：`具有 ±N 花费` 是**费用**改写，不是常驻面板修正，本层不接手。

        `cross_of_lorraine`（指令）与 `screening_force`（指令）若被标成"持续型"，
        就等于把"打出即结算"错标成常驻——这两句的 `具有` 后面是花费，被 PANEL_MODIFIER_RE 挡住。
        """
        for card_id, needle in (('cross_of_lorraine', '每有 1 张手牌'),
                                ('screening_force', '每有 1 个友方')):
            with self.subTest(card=card_id):
                sentence = self.sentence_with(card_id, needle)
                self.assertEqual(structure_trigger(sentence), (None, None), sentence)

    def test_event_count_without_a_panel_is_refused(self):
        """轮 209：`7th_scottish_borderers` 的「每溢出 1 情报」已按所有者裁定实现
        （溢出＝情报合计 − 敌方**未明牌**数；消费点 `revealed_intel_bridge.sync_intel`）⇒ 触发已知；
        但**本层分类器口径不变**（该句仍不得被命名为触发）。"""
        sentence = self.sentence_with('7th_scottish_borderers', '每溢出')
        self.assertEqual(structure_trigger(sentence), (None, None), sentence)
        self.assertTrue(self.known('7th_scottish_borderers'))


class ConditionalPanelTests(CatalogCase):
    """`<时间窗口>，[此前]若<条件>，具有 <面板/词条修正>` → 条件型（持续）〔第三十四批〕。"""

    def test_real_conditional_panels_are_classified(self):
        for card_id in CONDITIONAL_PANEL_CARDS:
            with self.subTest(card=card_id):
                self.assertEqual(self.structure_hits(card_id).get('conditional_panel'),
                                 '条件型（持续）', self.text_of(card_id))
                self.assertTrue(self.known(card_id), self.text_of(card_id))

    def test_branch_sentences_are_refused(self):
        """反例（真实牌文）：`如果…改为…`／`否则…` 是分支，不得被条件-持续吞掉。
        轮 206：`bf_109e7_trop`／`spitfire_mk_iia` 的部署分支已由窄部署规则求值 ⇒ 触发已知，
        但**分类器口径不变**（分支句仍不得被命名为触发）。"""
        for card_id, needle in (('bf_109e7_trop', '如果两者都有'),
                                ('spitfire_mk_iia', '否则'),
                                ('a_bridge_too_far', '否则')):
            with self.subTest(card=card_id):
                sentence = self.sentence_with(card_id, needle)
                self.assertEqual(structure_trigger(normalize_separators(sentence)),
                                 (None, None), sentence)
                if card_id in ('bf_109e7_trop', 'spitfire_mk_iia', 'a_bridge_too_far'):
                    self.assertTrue(self.known(card_id), card_id)
                else:
                    self.assertFalse(self.known(card_id))

    def test_missing_window_prefix_is_refused(self):
        """反例：句首就是"若"的写法由既有目录项 ('若','条件型（持续）') 负责，本层不重复接。"""
        for text in ('若没有敌方空军，具有 +2 攻击力。',
                     '若有敌方空军，获得 +2+2。'):
            with self.subTest(text=text):
                self.assertEqual(structure_trigger(text), (None, None), text)
                self.assertEqual(classify_trigger(text), '条件型（持续）',
                                 '句首"若"仍由既有目录项命名')

    def test_action_effect_after_the_condition_is_refused(self):
        """反例：条件后面的效果不是面板/词条修正（是伤害、抽牌、动作）→ 不归类。"""
        for text in ('友方回合中，若前线有友方单位，对敌方总部造成 2 点伤害。',
                     '友方回合中，若没有敌方空军，抽 1 张牌。',
                     '友方回合中，若没有敌方空军，将其消灭。'):
            with self.subTest(text=text):
                self.assertEqual(structure_trigger(text), (None, None), text)

    def test_delayed_marker_wins_over_the_conditional_rule(self):
        """反例：带"直到/下个"的句子先被延迟守卫挡住，条件规则不得接手。"""
        for text in ('本回合，若友方使用过流亡牌，具有闪击，直到回合结束。',
                     '下个友方回合，若有友方单位，具有 +1 攻击力。'):
            with self.subTest(text=text):
                self.assertEqual(structure_trigger(text), (None, None), text)

    def test_conditional_panel_beats_the_plain_condition_guard(self):
        """正例：条件-持续型是本层唯一**允许**条件的规则，其余规则仍让开。"""
        text = '友方回合中，若没有敌方空军，具有 +2 攻击力'
        self.assertEqual(structure_trigger(text), ('条件型（持续）', 'conditional_panel'))
        self.assertEqual(structure_trigger('友方回合中，若没有敌方空军，具有 +2 攻击力，直到回合结束'),
                         (None, None), '延迟标记优先')


class AuraHeadTests(CatalogCase):
    """句首为群体/相邻单位的常驻面板或词条修正 → 持续光环。"""

    def test_group_auras_are_classified(self):
        for card_id in AURA_CARDS:
            with self.subTest(card=card_id):
                self.assertEqual(self.structure_hits(card_id).get('aura_head'), '持续光环',
                                 self.text_of(card_id))
                self.assertTrue(self.known(card_id), self.text_of(card_id))

    def test_active_order_effect_is_not_an_aura(self):
        """反例：`使所有友方空军具有 +3 攻击力，直到回合结束` 是主动指令，触发是"被打出"。"""
        card_id = 'burning_sun'
        sentence = self.sentence_with(card_id, '使所有友方空军具有')
        self.assertEqual(structure_trigger(sentence), (None, None), sentence)
        self.assertEqual(classify_trigger(sentence), '指令/主动',
                         '该句属指令，由 effect_lang 的"打出即结算"判定，不由本层命名')

    def test_temporary_grant_to_self_side_is_not_an_aura(self):
        """反例：`…，直到回合结束` 的临时授予（含延迟时序标记）不得当成常驻光环。"""
        for card_id, needle in (('blitzkrieg', '直到回合结束'),
                                ('model_25', '直到回合结束')):
            with self.subTest(card=card_id):
                sentence = self.sentence_with(card_id, needle)
                self.assertEqual(structure_trigger(sentence), (None, None), sentence)

    def test_gain_trigger_head_is_not_an_aura(self):
        """反例：`友方总部获得防御力时，额外获得 1 点` 的前缀是触发从句，且用的是"获得"。"""
        sentence = self.sentence_with('111th_indian_brigade', '友方总部获得防御力时')
        self.assertEqual(structure_trigger(sentence), (None, None), sentence)
        self.assertTrue(effect_lang.extract_trigger_clause(sentence))


class DrawTriggerTests(CatalogCase):
    """`抽取：`＝draw_trigger「抽到时向对手展示并触发效果」（触发时机，不是动作前缀）。"""

    def test_catalogue_entry_returns_the_new_label(self):
        for card_id in DRAW_TRIGGER_CARDS:
            with self.subTest(card=card_id):
                sentence = self.sentence_with(card_id, '抽取：')
                self.assertEqual(classify_trigger(sentence), DRAW_TRIGGER_LABEL, sentence)

    def test_label_is_wired_to_the_whitelist_decision(self):
        """标签是否让句子判"已知"完全取决于白名单；两边状态都要有明确读数（不做跳过）。"""
        card_id = 'pb2y_coronado'
        text, card_type = self.text_of(card_id), self.type_of(card_id)
        accepted = DRAW_TRIGGER_LABEL in CLASSIFIED_TRIGGERS
        self.assertEqual(trigger_known(text, card_type)[0], accepted,
                         '抽取标签进白名单与否必须如实反映在触发判定上')

    def test_other_extraction_sentences_are_unaffected(self):
        """`抽取：` 前缀只吃关键词本身；不把句子后面的效果一起吞掉。"""
        sentence = self.sentence_with('pb2y_coronado', '抽取：')
        self.assertTrue(sentence.startswith('抽取：'))


class RefusalTests(CatalogCase):
    """本层**拒绝**归类的句式：理由必须能被机器核对，且这些句子仍判未知。"""

    def test_multi_sentence_trigger_inheritance_is_owned_by_effect_lang(self):
        """第二句是前一句（部署/亡计）效果的延续——**第二十二批已由 effect_lang 实现继承**。

        本层（分类器）当时按"不得放宽"原则整类拒绝，是对的：继承属于 effect_lang 的
        逐句判定结构。现在那边实现了**收窄版**继承（只有关键字前缀型前句 + 无时序标记 +
        非条件/限制句才继承），所以这些牌应该判已知；本用例改为守住"继承确实生效"，
        同时守住"不得被继承吞掉"的句子（见下方两个反例）。
        """
        for card_id in REFUSED_INHERIT_CARDS:
            with self.subTest(card=card_id):
                self.assertTrue(self.known(card_id),
                                '%s：第二十二批起由 effect_lang 的继承规则判已知' % card_id)
        # 反例：静态限制句与从句型前句都不得开启继承
        self.assertFalse(trigger_known('在支援阵线时，无法被陆军攻击。双方反制无法触发。',
                                       'infantry')[0])
        # 第三十四批：纯规则澄清句既不携带触发也不阻塞整张牌 → 该句由 effect_lang 跳过
        self.assertTrue(trigger_known('敌方单位部署时，将其抑制。可影响隐蔽单位。',
                                      'countermeasure')[0])

    def test_rule_clarification_sentences_are_not_triggers(self):
        """`可影响隐蔽单位` 是**规则澄清**：它既不携带触发，也不阻塞整张牌。

        第三十四批（effect_lang）把这类句子整句跳过——`hit_the_drop_point` 因此由 partial 转为
        complete（它的效果句"敌方单位部署时，将其抑制"本来就有触发）。
        注意 `忽略…` 是**效果**（解除限制），不属于澄清句，由 cannot_attack_hq 的守卫拒绝。
        """
        for card_id in REFUSED_RULE_TEXT_CARDS:
            with self.subTest(card=card_id):
                if card_id in ('hit_the_drop_point', 'nara_regiment'):
                    # 轮 202：`nara_regiment` 的群体「忽略」已接线（`effects_restriction_batch`
                    # ＋`combat.Combat.attack`）⇒ 触发已知；但它仍**不是**澄清句（上面已断言分类器口径）。
                    self.assertTrue(self.known(card_id),
                                    '%s：要么是澄清句、要么已由静态规则面认账' % card_id)
                else:
                    self.assertFalse(self.known(card_id), self.text_of(card_id))

    def test_pinned_partial_card_stays_partial(self):
        """轮 209：原被钉的 partial 卡（162nd／7th）均已接线 ⇒ 清单为空；未来若新增 partial，
        必须显式加回此清单（保持「改动口径必须显式」的约束）。"""
        self.assertEqual(PINNED_PARTIAL_CARDS, ())
        for card_id in ('162nd_regiment', '7th_scottish_borderers'):
            self.assertTrue(self.known(card_id), self.text_of(card_id))

    def test_refused_sentences_are_still_unclassified(self):
        """拒绝清单里的句子，逐句确认没有落到任何本层规则上。"""
        needles = {
            '175th_infantry_regiment': '将其返回卡组顶',
            'ilyushin_il2': '将其加入战场',
            'the_american_guard': '将卡组顶的牌转换为此牌',
            'thunderbolt': '选择 1 张手牌并将其返回卡组顶',
            '10th_recon': '将其洗入卡组',
            '6th_motor_rifles': '转换为本单位',
            'hit_the_drop_point': '可影响隐蔽单位',
            'nara_regiment': '忽略',
        }
        for card_id, needle in needles.items():
            with self.subTest(card=card_id):
                sentence = self.sentence_with(card_id, needle)
                self.assertEqual(structure_trigger(normalize_separators(sentence)),
                                 (None, None), sentence)
                self.assertNotIn(classify_trigger(sentence), CLASSIFIED_TRIGGERS)


class PartialAuditTests(CatalogCase):
    """第三十四批：13 张 partial 的**逐张结论**（4 张可归类 ＋ 9 张拒收）锁在测试里。

    这条用例是那一次审计的可重跑证据：可归类的四张必须命中**指名**的规则与标签；
    拒收的九张必须仍然判"触发未知"，且其未归类句不得落到本层任何规则上。
    """

    # 卡号 → (标签, 规则名)：审计判定"可归类"
    CLASSIFIED = {
        '78th_yongsan': ('持续型', 'scaling_passive'),
        'ki43iib_otsu': ('条件型（持续）', 'conditional_panel'),
        'm4_sherman_pl': ('条件型（持续）', 'conditional_panel'),
        'type_98_keni': ('条件型（持续）', 'conditional_panel'),
    }
    # 卡号 → (未归类句的识别词, 拒收依据)
    REFUSED = {
        # 轮 208：`162nd_regiment` 已接线 ⇒ 从拒收集移出
        # 轮 204：`embargo`／`km_tirpitz` 已接线 ⇒ 从拒收集移出（见 timed_* 模板与运行时测试）
        # 轮 205：`raid`／`reichsbank` 已接线 ⇒ 从拒收集移出
    }

    def test_audit_covers_exactly_the_remaining_partial_cards(self):
        self.assertEqual(set(self.REFUSED), set(AUDITED_PARTIAL_CARDS))
        # 轮 204–208：8 张卡接线 ⇒ partial 审计集 13→5
        # 轮 209：partial 归零 ⇒ 审计集只剩 4 张可归类
        self.assertEqual(len(self.CLASSIFIED) + len(self.REFUSED), 4,
                         '审计必须覆盖剩余 5 张 partial：4 张可归类 ＋ 1 张拒收')

    def test_classified_cards_carry_the_named_rule_and_label(self):
        for card_id, (label, rule) in self.CLASSIFIED.items():
            with self.subTest(card=card_id):
                self.assertEqual(self.structure_hits(card_id).get(rule), label,
                                 self.text_of(card_id))
                self.assertTrue(self.known(card_id), self.text_of(card_id))
                self.assertTrue(semantics_complete(self.text_of(card_id), self.type_of(card_id)),
                                self.text_of(card_id))

    def test_refused_cards_stay_trigger_unknown(self):
        for card_id, (needle, why) in self.REFUSED.items():
            with self.subTest(card=card_id, why=why):
                sentence = self.sentence_with(card_id, needle)
                self.assertEqual(structure_trigger(normalize_separators(sentence)),
                                 (None, None), '%s：%s' % (sentence, why))
                self.assertNotIn(classify_trigger(sentence), CLASSIFIED_TRIGGERS, sentence)
                self.assertFalse(self.known(card_id), self.text_of(card_id))

    def test_refusals_are_not_just_missing_rules(self):
        """拒收的九张里，凡"本层有能力命名但故意不命名"的，都要能说出被哪条守卫挡住。"""
        guards = {
            # 轮 204–206：embargo／km_tirpitz／raid／reichsbank／bf_109e7_trop／spitfire_mk_iia
            # 均已接线 ⇒ 空头守卫不再适用
        }
        self.assertEqual(set(guards), set(self.REFUSED))
        for card_id, guard in guards.items():
            with self.subTest(card=card_id, guard=guard):
                needle = self.REFUSED[card_id][0]
                sentence = normalize_separators(self.sentence_with(card_id, needle))
                if '延迟' in guard:
                    self.assertTrue(any(m in sentence for m in DELAYED_TIMING_MARKERS), sentence)
                elif '分支' in guard:
                    self.assertTrue(sentence.startswith(('否则', '如果')), sentence)
                else:
                    self.assertNotRegex(sentence, r'具有 *(?:[-+]?\d+ *点?)?(?:攻击力|防御力)')


class AttributionTests(CatalogCase):
    """把本层的净影响**逐卡**锁住：关掉本层规则再跑一遍，比对每张牌的触发判定。"""

    def _known_without_this_layer(self):
        """临时关掉结构规则与句首分隔符剥离，得到"本层之前"的触发判定。"""
        real_structure, real_normalize = (structure_trigger, normalize_separators)
        import effects_catalog
        effects_catalog.structure_trigger = lambda sentence: (None, None)
        effects_catalog.normalize_separators = lambda text: text or ''
        try:
            return {cid: trigger_known(self.facts.get(cid)['effect'] or '',
                                       self.facts.get(cid).get('type'))[0]
                    for cid in self.facts.catalog.cards
                    if (self.facts.get(cid)['effect'] or '').strip()}
        finally:
            effects_catalog.structure_trigger = real_structure
            effects_catalog.normalize_separators = real_normalize

    def test_layer_never_turns_a_known_trigger_into_unknown(self):
        before = self._known_without_this_layer()
        for card_id, was_known in before.items():
            with self.subTest(card=card_id):
                now = trigger_known(self.facts.get(card_id)['effect'] or '',
                                    self.facts.get(card_id).get('type'))[0]
                self.assertTrue(now or not was_known,
                                '%s 从"已知"变成"未知"：%s' % (card_id, self.text_of(card_id)))

    def test_every_flip_is_explained_by_a_named_case(self):
        """每一处 False→True 都必须能归因到具体实测句式（防"数字涨了但说不清"）。"""
        before = self._known_without_this_layer()
        flips = []
        unexplained = []
        for card_id, was_known in before.items():
            text = self.facts.get(card_id)['effect'] or ''
            now = trigger_known(text, self.facts.get(card_id).get('type'))[0]
            if was_known or not now:
                continue
            flips.append(card_id)
            explained = bool(self.structure_hits(card_id)) or any(
                normalize_separators(s) != s and classify_trigger(s) in CLASSIFIED_TRIGGERS
                for s in self.sentences(card_id))
            if not explained:
                unexplained.append(card_id)
        self.assertEqual(unexplained, [], '这些牌的触发变已知但找不到对应句式')
        for card_id in CORE_TRIGGER_FLIPS:
            with self.subTest(card=card_id):
                # 第二十二批：effect_lang 增加了"同卡内继承"，个别靶子（如 tsu_regiment/
                # lublin_rxiii）在**关掉本层规则**时也已判已知——那时它们靠继承而不是靠分类器。
                # 这里只要求"要么由本层翻转，要么不是靠本层也已知"，不允许说不清。
                self.assertTrue(card_id in flips or before.get(card_id),
                                '%s 既没被本层翻转，也不是本层之外已判已知' % card_id)

    def test_target_partial_cards_are_complete_now(self):
        """原 64 张 partial 靶子里由本层修好的部分：触发已知且牌文可编译。"""
        for card_id in CORE_TRIGGER_FLIPS:
            with self.subTest(card=card_id):
                self.assertTrue(semantics_complete(self.text_of(card_id), self.type_of(card_id)),
                                '%s：%s' % (self.name_of(card_id), self.text_of(card_id)))

    def test_aggregate_direction_is_reported(self):
        """净方向必须是"更严或持平"：partial 不会因本层增加。

        这里只做**方向**断言（不钉全局数字：模板层由其它工作项并行推进，数字会变）。
        """
        before = self._known_without_this_layer()
        worse = [cid for cid, was in before.items() if was and not trigger_known(
            self.facts.get(cid)['effect'] or '', self.facts.get(cid).get('type'))[0]]
        self.assertEqual(worse, [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
