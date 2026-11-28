"""W-18 隐藏信息/非法动作契约回归（轮 355）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import hidden_info_contract as hic  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "hidden-info-contract-355.json"


class HiddenInfoContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = hic.build()

    def test_no_observation_leakage(self):
        leaks = self.payload['leakage']
        self.assertEqual(len(leaks), 3)
        for row in leaks:
            with self.subTest(case=row['label']):
                self.assertTrue(row['observe_equal'],
                                '隐藏信息变化不得改变观察面：%s' % row['label'])
                self.assertTrue(row['legal_actions_equal'],
                                '隐藏信息变化不得改变合法动作：%s' % row['label'])
                self.assertTrue(row['opp_hand_is_count_only'],
                                '对手手牌只能给数量')
                self.assertTrue(row['deck_count_only'], '牌库只能给数量')

    def test_illegal_requests_are_refused_with_zero_change(self):
        self.assertEqual(self.payload['summary']['illegal_not_refused'], 0)
        self.assertEqual(self.payload['summary']['illegal_changed_state'], 0)
        for row in self.payload['illegal']:
            with self.subTest(case=row['label']):
                self.assertTrue(row['refused'], row)
                self.assertTrue(row['state_unchanged'], row)

    def test_no_leaks_summary(self):
        self.assertEqual(self.payload['summary']['leaks_found'], 0)
        self.assertEqual(self.payload['summary']['leakage_checks'], 3)
        self.assertEqual(self.payload['summary']['illegal_checks'], 12)

    def test_artifact_written_and_stable(self):
        path = hic.write(self.payload)
        before = path.read_text(encoding='utf-8')
        again = hic.write(hic.build())
        self.assertEqual(again.read_text(encoding='utf-8'), before)
        payload = json.loads(before)
        self.assertEqual(payload['summary']['leaks_found'], 0)
        self.assertEqual(payload['summary']['illegal_not_refused'], 0)
        self.assertFalse(payload['officially_verified'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
