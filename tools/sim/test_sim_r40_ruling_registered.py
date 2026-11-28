"""裁定 R40 机读登记回归（轮 146）。

所有者原话：「德国轻型坦克是花费1-3k的坦克，中或重型是4k及以上」
本轮把它原文登记进 `artifacts/sim/owner-rulings-20261008/rulings.json`（R40），并在
`tools/mechanics/current_rules.py` 的 TOPICS 映射；生成物由 `current_rules.py verify` 重建。

判据：
  · 裁定库里有 R40 且**原话逐字**一致、authority 字段正确；
  · current_rules 视图（生成物）包含 R40、源哈希与裁定库当前 sha256 一致；
  · 实现侧口径与裁定一致（LIGHT_MAX_COST=3、中型/重型＝费用 ≥4）。
"""
import hashlib
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
RULINGS = ROOT / 'artifacts/sim/owner-rulings-20261008/rulings.json'
CURRENT = ROOT / 'data/mechanics/current-rules-v218.json'
VERBATIM = '德国轻型坦克是花费1-3k的坦克，中或重型是4k及以上'


class R40RegistrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rulings = json.loads(RULINGS.read_text(encoding='utf-8'))

    def test_library_contains_verbatim_ruling(self):
        rows = [row for row in self.rulings['rulings']
                if row['id'].startswith('R40-')]
        self.assertEqual(len(rows), 1, rows)
        row = rows[0]
        self.assertEqual(row['owner_answer_verbatim'], VERBATIM)
        self.assertEqual(row['basis_kind'], 'owner_ruling_official')
        self.assertIs(row['treated_as_official'], True)

    def test_current_rules_view_includes_it_and_hash_matches(self):
        current = json.loads(CURRENT.read_text(encoding='utf-8'))
        ids = [row['id'] for row in current['rules']]
        self.assertIn('R40-german-tank-weight-by-cost', ids)
        expected = hashlib.sha256(RULINGS.read_bytes()).hexdigest()
        key = 'artifacts/sim/owner-rulings-20261008/rulings.json'
        self.assertEqual(current['source_hashes'][key], expected,
                         'current-rules 的 rulings 源哈希必须与库文件一致（漂移需重跑 verify）')

    def test_implementation_matches_ruling(self):
        sys.path.insert(0, str(ROOT / 'tools' / 'sim'))
        import effects_develop_weight as edw
        self.assertEqual(edw.LIGHT_MAX_COST, 3)
        self.assertEqual(edw.WEIGHT_RANGES['轻型'], (1, 3))
        self.assertEqual(edw.WEIGHT_RANGES['中型或重型'], (4, 99))
        self.assertIn('R31', edw.ASSUMPTION)   # 实现 assumption 指向裁定（模拟器内编号 R31 为同一原话的旧称）


if __name__ == '__main__':
    unittest.main(verbosity=2)
