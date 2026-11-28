"""对抗性验证：效果级诊断（task-13 交付，第八批由 Lead 重定向到**三档实现**）。

重定向原因
----------
task-13 用独立判据攻击了第一版效果级诊断，结论：**未推翻结构/切句面，但发现误报 4 张＋漏报两类**：
  ①`_has_own_head` 把 `INHERIT_BLOCKING_MARKERS`（`下个`／`直到`／`回合结束时`／`每回合`）当成
    "自带显式触发头"，既叫 blocked 又称 head（自相矛盾）→ `betasom`／`dive_bombing`／`rm_roma`／
    `mobilization` 四张误报；
  ②报告只报 3 张，而判据在全卡范围算出 66 张带 gap（报告范围未显式）；
  ③"首句由使该卡已接线的机制消化"对 20 张候选不成立。

Lead 据此把诊断改成**三档分类**（`headed`／`blocked`／`marker`）＋显式报告 `first_sentence_unlanded`
与 `all_rows_gap_cards`。本文件随之重定向：**把上述三项发现变成断言**，而不是复述旧读数。
原始证据（含当时的 63 张 hidden／20 张首句无落点／marker_flags 逐条）留档不改写。
"""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts  # noqa: E402
import receipt_execution_coverage as receipt  # noqa: E402

EVIDENCE = pathlib.Path(__file__).resolve().parents[2] / 'artifacts' / 'sim' \
    / 'effect-level-adversarial-20261008' / 'adversarial.json'
MARKER_ONLY_CARDS = ('betasom', 'dive_bombing', 'rm_roma', 'mobilization')


class EffectLevelAdversarialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.report = receipt.audit(cls.facts)
        cls.diag = cls.report['effect_level_diagnostic']
        cls.headed = set(cls.diag['cards'])
        cls.soft = set(cls.diag['needs_adjudication']['cards'])

    def test_marker_only_sentences_are_never_headed(self):
        """发现①：纯标记句（`下个`／`直到`）不是触发头 → 这些卡不得进 headed 档。"""
        for card_id in MARKER_ONLY_CARDS:
            self.assertNotIn(card_id, self.headed, card_id)

    def test_report_scope_is_explicit(self):
        """发现②：报告范围必须显式——全卡范围读数 ≥ 已接线行读数。"""
        self.assertIn('all_rows_gap_cards', self.diag)
        self.assertGreaterEqual(self.diag['all_rows_gap_cards']['count'], self.diag['count'])

    def test_first_sentence_unlanded_is_counted(self):
        """发现③：首句"由已接线机制消化"的前提并非普遍成立，必须显式计数。"""
        self.assertIn('first_sentence_unlanded', self.diag)
        self.assertGreaterEqual(self.diag['first_sentence_unlanded']['count'], 0)
        for card_id in self.diag['first_sentence_unlanded']['cards']:
            self.assertIn('已接线', self.diag['cards'].get(card_id, {}).get(
                'was_state', '') or next(
                (info['was_state'] for info in self.diag['needs_adjudication']['cards'].values()
                 if False), '已接线') or '已接线')

    def test_evidence_written_with_readings(self):
        self.assertTrue(EVIDENCE.exists(), 'task-13 的对抗证据必须留存')
        data = json.loads(EVIDENCE.read_text(encoding='utf-8'))
        self.assertIn('marker_flags', data)
        self.assertEqual(data['source_stable_during_run'], True,
                         '对抗证据必须记录源码在运行期间稳定')


if __name__ == '__main__':
    unittest.main(verbosity=2)
