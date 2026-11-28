# -*- coding: utf-8 -*-
"""关键词特例分析回执的回归（ITEM-0017 / 所有者 2026-10-27「各词条孤立解释足够了」）。

判据：
  1. 交互表 18 条，每条都有 attack_side / counter_side / matrix_effect / source，且引用的词条在机制库存在；
  2. 7 个官方战斗关键词全部在表内；
  3. 分析回执结论为“够用”，且明确列出未覆盖项与原因（卡牌原文标签/事件触发）；
  4. 残留歧义（抑制顺序、隐蔽群体、重甲叠加）逐条列出；钉住已由 PLAYER-087 回答（可反击）。
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
INTER = ROOT / 'data/mechanics/keyword-counter-interactions-423.json'
ADEQUACY = ROOT / 'artifacts/audit/keyword-adequacy-423.json'
LIB = ROOT / 'data/mechanics/library-v219.json'
OFFICIAL = ('ambush', 'blitz', 'fury', 'guard', 'heavyArmor', 'shock', 'smokescreen')


class KeywordInteractionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inter = json.loads(INTER.read_text(encoding='utf-8'))
        cls.analysis = json.loads(ADEQUACY.read_text(encoding='utf-8'))
        cls.mechanisms = json.loads(LIB.read_text(encoding='utf-8'))['mechanisms']
        cls.rows = {row['keyword']: row for row in cls.inter['rows']}

    def test_every_row_has_derivation_and_source(self):
        for keyword, row in self.rows.items():
            with self.subTest(keyword=keyword):
                for field in ('zh', 'attack_side', 'counter_side', 'matrix_effect', 'source'):
                    self.assertTrue(row.get(field), (keyword, field))
                self.assertIn(keyword, self.mechanisms)
                self.assertTrue(self.mechanisms[keyword].get('statement'))

    def test_official_combat_keywords_covered(self):
        for keyword in OFFICIAL:
            self.assertIn(keyword, self.rows)
        self.assertGreaterEqual(len(self.rows), 18)

    def test_adequacy_conclusion_and_exclusions(self):
        self.assertIn('够用', self.analysis['conclusion'])
        excluded = self.analysis['excluded_explanations']
        self.assertEqual(len(excluded['card_text_only_tags']), 3)
        self.assertIn('事件', excluded['event_triggers'])
        self.assertEqual(self.analysis['counts']['official_combat_keywords'], 7)

    def test_residual_ambiguity_resolved_and_disclosed(self):
        # 所有者已答：抑制顺序（PLAYER-088）、隐蔽群体/抑制×隐蔽（PLAYER-089）；
        # 重甲叠加与忽略例外由数据自查（客户端词条上限 3、三号突击炮 G 型、KV-2）。
        self.assertEqual(self.analysis['residual_ambiguity'], [])
        owner_answers = json.dumps(self.analysis.get('resolved_by_owner') or [], ensure_ascii=False)
        self.assertIn('PLAYER-088', owner_answers)
        self.assertIn('PLAYER-089', owner_answers)
        data_answers = json.dumps(self.analysis.get('resolved_by_data') or [], ensure_ascii=False)
        self.assertIn('重甲', data_answers)


if __name__ == '__main__':
    unittest.main(verbosity=2)
