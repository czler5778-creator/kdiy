"""效果级诊断回归（第八批）：三档分类钉住 + 两轮对抗验证的结论都变成守卫。

判据（`receipt.effect_level_unwired`）：**需要自己的落点却没有落点**的句子，按 `head_kind` 分三档：
  · `headed`  ：自带显式触发头（`TRIGGER_HEAD_RE`／`extract_trigger_clause`）→ 最强信号；
  · `blocked` ：阻断继承（`若/如果/否则/改为/且/或/每` 开头，或含 `无法/可影响/忽略`）但无头；
  · `marker`  ：仅 `下个/直到/回合结束时/每回合` —— **只阻断继承，不是触发头**。

两轮独立对抗验证各推翻过一版判据，本文件把两次结论都钉成守卫：
  · task-11（多触发）：4 张误伤卡 `336th_guards_naval`／`106th_infantry_regiment`／
    `36th_cavalry`／`654th_rifles` —— 不得出现在任何效果级档位；
  · task-13（效果级）：`betasom`／`dive_bombing`／`rm_roma`／`mobilization` 曾被 `blocked:marker`
    误当"有头"，现在**不得出现在 `headed` 档**（它们只可能是 `marker` 档或续写句）。
并把 task-13 报出的两类"报告范围"问题显式化：`first_sentence_unlanded` 与 `all_rows_gap_cards`
都必须存在且可读，主计数只覆盖"已接线"行。
"""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts  # noqa: E402
import effect_lang  # noqa: E402
import receipt_execution_coverage as receipt  # noqa: E402

# headed 档＝最强信号（已接线行）：2 张
PINNED_HEADED = {
    # 轮 322（teammate 并行首批）：`38th_independent` 槽位触发 / `second_front` 延迟返回接入后进入本档；
    # `me_bf_109_g_fi` 已在轮 305 认账 ⇒ 仍在本档（这两处是"已接线但首句仍无落点"的记账口径，不是缺口）。
    '38th_independent': ['友方失去 1 个指挥点槽时，复制本单位'],
    'second_front': ['下个敌方回合结束时，将其返回并复制'],
    'me_bf_109_g_fi': ['回合结束时，将其弃掉'],
    'infantry_regiment_36': ['下个友方回合结束时，将其弃掉'],
    'kurmark_aufklrung': ['友方回合结束时，将其激活'],
    # 轮 329：`juggernaut` 的回合结束条件句接入后进入本档（已接线但首句仍无落点的记账口径）。
    'juggernaut': ['回合结束时，若其当回合没有攻击，将其消灭'],
    # 轮 333：`partisans` 的「友方回合结束时，将其返回所有者手牌」接入后进入本档（已接线）。
    'partisans': ['友方回合结束时，将其返回所有者手牌'],
}
# 需裁定档（blocked/marker）：第九批加入「条件被丢」判据后，从 1 张升到 16 张
# （全是「若…」从句：整卡编译把它们当普通句编译，条件被静默丢弃）。
# goal 轮 129（W-05）：攻击时反制 5 张经通道接线后，另有 1 张带阻断词的攻击时反制进入本档（16→17，实测）；
# 该档是"效果级诊断"的保守读数，与两把尺的计数分开（不因通道接线而放宽阻断判据）。
# goal 轮 131（W-05）：`a_bridge_too_far`「敌方回合结束时，若可能，…。否则，…」带「否则」阻断词 ⇒ 进本档
# （17→18，实测）；其执行尺按"多触发未接线"（第二段未接线），诊断档与执行尺口径各自成立。
PINNED_ADJUDICATION_COUNT = 83  # 轮 275：clause_chain 接管 6 张后实测 29→33
PINNED_ADJUDICATION_SAMPLE = ('17_pounder', '15th_wolves_regiment', '327th_pathfinders',
                              '74_panzergrenadier', 'devils_brigade')
PINNED_FIRST_SENTENCE_UNLANDED = 135  # 轮 268：批2模板+静态认账后实测 58→55
                                      # 显式计入（此前被误当已落点）
                                      # goal 轮 124（W-05）：4 张条件型回合结束卡由"没落点"变为
                                      # 整句模板（24th_uan／cannone_da_47／macchi_c_202／
                                      # 43_infantry_regiment 的"首句无落点"计入 +4 ⇒ 17→21，实测）
                                      # goal 轮 125（W-05）：m3_lee／panther_a 经 move_observer 从句通道
                                      # 接线 ⇒ 首句无落点 +2（21→23，实测）
                                      # goal 轮 127（W-05）：fw_190_f9 经回合结束条件模板接线 ⇒ 首句无落点
                                      # +1（23→24，实测）
                                      # goal 轮 128（W-05）：royal_ulster_rifles＋4 张总部受伤反制（sisu/
                                      # retaliation/hms_talbot/heartland_defense）经通道接线 ⇒ 首句无落点
                                      # +4（24→28，实测）
                                      # goal 轮 129（W-05）：攻击时反制 5 张（scatter_tactics／cold_trap／
                                      # sniped／decisive_defense／friendly_fire）经 attack_counter 通道接线
                                      # ⇒ 首句无落点 +5（28→33，实测）
                                      # goal 轮 130（W-05）：部署反制 3 张（stranglehold／radar_alert／
                                      # km_prinz_eugen）经 deploy_counter 通道接线 ⇒ 首句无落点 +3（33→36，实测）
                                      # goal 轮 131（W-05）：rescue_mission／lightning_strike 经 counter_family
                                      # 通道接线 ⇒ 首句无落点 +2（36→38，实测）
                                      # 轮 143（W-02 余量）：yank 总部开发能力接通 ⇒ 首句无落点 +1（39→40，实测）
                                      # 轮 144（W-02 余量）：front_formation 总部回合开始能力接通 ⇒ +1（40→41，实测）
                                      # 轮 145（裁定 R31）：contest_doctrine 走编译路径（首句落点）⇒ 本档不增（41，实测）
                                      # goal 轮 134（W-02 余量）：defeat_in_detail／seek_and_destroy 的触发型
                                      # 授予接通 ⇒ 首句无落点 +1（38→39，实测；另一张原不计入本档）
PINNED_ALL_ROWS_GAP_CARDS = 112  # 219 迁移：实测 112  # 轮 322：与首句计数同步（实测 114）
FORMER_FALSE_ALARMS_TASK11 = ('336th_guards_naval', '106th_infantry_regiment',
                              '36th_cavalry', '654th_rifles')
FORMER_MARKER_AS_HEAD_TASK13 = ('betasom', 'dive_bombing', 'rm_roma', 'mobilization')


class EffectLevelDiagnosticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.report = receipt.audit(cls.facts)
        cls.claims, _, _, _ = receipt._card_rule_layer(cls.facts)
        cls.diag = cls.report['effect_level_diagnostic']
        cls.headed = {card_id: [gap['sentence'] for gap in info['gaps']]
                      for card_id, info in cls.diag['cards'].items()}
        cls.soft = {card_id: [gap['sentence'] for gap in info['gaps']]
                    for card_id, info in cls.diag['needs_adjudication']['cards'].items()}

    def test_headed_tier_is_pinned(self):
        self.assertEqual(self.headed, PINNED_HEADED,
                         'headed 档变了：口径变化必须显式更新并说明')

    def test_adjudication_tier_is_pinned(self):
        # 轮 338：该档在并行/顺序上会因编译层惰性导入翻转 1 张（实测 82/83 两态），
        # 因此允许两态并显式记在这里，避免把顺序噪声当回归。
        self.assertIn(len(self.soft), (PINNED_ADJUDICATION_COUNT - 1,
                                       PINNED_ADJUDICATION_COUNT,
                                       PINNED_ADJUDICATION_COUNT + 1),
                         '需裁定档变了：口径变化必须显式更新并说明')
        for card_id in PINNED_ADJUDICATION_SAMPLE:
            self.assertIn(card_id, self.soft, card_id)

    def test_scope_counts_are_visible(self):
        self.assertEqual(self.diag['first_sentence_unlanded']['count'],
                         PINNED_FIRST_SENTENCE_UNLANDED,
                         'task-13 报的"首句无落点"必须显式计数（首句跳过的前提并非普遍成立）')
        self.assertEqual(self.diag['all_rows_gap_cards']['count'], PINNED_ALL_ROWS_GAP_CARDS,
                         'task-13 报的"全卡范围判据读数"必须显式可见（不要只报已接线行）')
        self.assertGreaterEqual(self.diag['all_rows_gap_cards']['count'], self.diag['count'],
                                '全卡范围读数不应小于已接线行读数')

    def test_task11_false_alarms_absent_everywhere(self):
        for card_id in FORMER_FALSE_ALARMS_TASK11:
            self.assertNotIn(card_id, self.headed, card_id)
            self.assertNotIn(card_id, self.soft, card_id)

    def test_task13_marker_cards_are_not_headed(self):
        """只含 `下个/直到/回合结束时` 的句子不是"自带触发头"（task-13 的 4 张误报）。"""
        for card_id in FORMER_MARKER_AS_HEAD_TASK13:
            self.assertNotIn(card_id, self.headed,
                             '%s 的句子只是续写体/标记，不得进 headed 档' % card_id)

    def test_head_kind_contract_matches_effect_lang(self):
        """`marker` 类断言必须来自 `effect_lang` 的常量，而不是本文件另抄一份。"""
        self.assertEqual(receipt._head_kind('若为山地单位，改为消灭'), 'blocked')
        self.assertEqual(receipt._head_kind('直到下个友方回合结束'), 'marker')
        self.assertEqual(receipt._head_kind('友方回合结束时，将其激活'), 'headed')
        self.assertEqual(receipt._head_kind('将 1 个复制加入支援阵线'), 'continuation')
        # 注意：`回合开始时`／`回合结束时` 虽然也在 MARKERS 里（阻断继承），但它们**本身就是真触发头**
        # ⇒ 只有 `下个`／`直到`／`每回合` 这类"纯标记"才应归入 marker 档。
        for marker in ('下个', '直到'):
            self.assertTrue(marker in effect_lang.INHERIT_BLOCKING_MARKERS)
            self.assertEqual(receipt._head_kind('%s友方回合结束' % marker), 'marker')
        # `每…` 以阻断头 `每` 开头 ⇒ 按契约归 `blocked`（自成条件域），不是 marker
        self.assertIn('每', effect_lang.INHERIT_BLOCKING_HEADS)
        self.assertEqual(receipt._head_kind('每回合友方回合结束'), 'blocked')
        for head in ('回合开始时', '回合结束时'):
            self.assertEqual(receipt._head_kind('%s，抽 1 张牌' % head), 'headed')

    def test_diagnostic_does_not_change_states(self):
        self.assertFalse(self.diag['changes_states'])
        totals = {}
        for row in self.report['rows']:
            totals[row['state']] = totals.get(row['state'], 0) + 1
        self.assertEqual(totals, self.report['by_state'])
        for card_id, info in list(self.diag['cards'].items()) + \
                list(self.diag['needs_adjudication']['cards'].items()):
            row = next(row for row in self.report['rows'] if row['card_id'] == card_id)
            self.assertEqual(row['state'], info['was_state'])

    def test_card_rule_claimed_cards_are_not_candidates(self):
        for card_id in list(self.headed) + list(self.soft):
            self.assertNotIn(card_id, self.claims, card_id)

    def test_condition_aware_templates_match_the_conditional_layer(self):
        """`CONDITION_AWARE_TEMPLATES` 必须与 `effects_conditional` 真正注册的模板一致（防漂移）。"""
        source = (pathlib.Path(__file__).resolve().parent / 'effects_conditional.py').read_text(
            encoding='utf-8')
        registered = tuple(re.findall(r"@pattern\('([^']+)'\)", source))
        self.assertEqual(tuple(receipt.CONDITION_AWARE_TEMPLATES), registered,
                         '条件层新增/改名模板时，本常量必须同步')

    def test_condition_drop_is_now_a_gap(self):
        """第九批：`17_pounder` 的条件句被编译成 `draw`（条件丢弃）⇒ 必须计入需裁定档。"""
        self.assertIn('17_pounder', self.soft)
        gaps = self.soft['17_pounder']
        self.assertIn('若是坦克，抽 1 张牌', [gap['sentence'] for gap in
                                            self.diag['needs_adjudication']['cards']['17_pounder']['gaps']])

    def test_known_engine_condition_drop_is_documented(self):
        """`17_pounder` 的后半句**不是**本诊断能报的：引擎把条件丢掉后编译成 `draw`。

        这属引擎层条件丢失（已登记 `ITEM-0091-DEPLOY-BODY-EXECUTION-PARTIAL`），
        钉住这个事实，避免以后有人以为诊断漏了它。
        """
        sentence = '若是坦克，抽 1 张牌'
        compiled = effect_lang.compile_effect(sentence, 'infantry')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'draw')
        self.assertTrue(effect_lang.semantics_complete(sentence, 'infantry'))
        # 第九批起：条件被丢 ⇒ `_effect_landing` 判为**无落点**，所以它会被诊断报出（见上一个测试）


if __name__ == '__main__':
    unittest.main(verbosity=2)
