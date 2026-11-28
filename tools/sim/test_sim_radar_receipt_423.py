# -*- coding: utf-8 -*-
"""轮 423：雷达档位敏感性回执重录的防陈旧测试（ITEM-0064）。

判据：
  1. 磁盘回执与**现场重算**逐字段一致（baseline / raw_counts / sweeps / stability）——
     回执一旦陈旧，本测试立刻红；
  2. 回执写明数据来源（catalog_version / catalog_sha256）且与 `data/rules/kards-v219.json` 一致；
  3. `deltas_vs_previous` 与旧回执（若存在）逐条对应：本次重录的变化必须被记录，不能悄悄换掉 baseline；
  4. `ninth_tier_observable` 与现场计算一致（9 档 vs 8 档真实变化），并且非空；
  5. 回执的 limits 非空。

跑：python -X utf8 tools/sim/test_sim_radar_receipt_423.py
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
for _sub in ("tools/mvp", "tools/deck_rules", "tools/provenance"):
    if str(ROOT / _sub) not in sys.path:
        sys.path.insert(0, str(ROOT / _sub))

import radar_receipt  # noqa: E402


class RadarReceiptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old, cls.fresh, cls.rebuilt = radar_receipt.build()
        cls.saved = json.loads(radar_receipt.RECEIPT.read_text(encoding="utf-8"))

    def test_saved_receipt_matches_live_recomputation(self):
        for key in ("baseline", "raw_counts", "sweeps", "stability"):
            with self.subTest(section=key):
                self.assertEqual(self.saved[key], self.fresh[key],
                                 "回执的 %s 与现场重算不一致（回执陈旧）" % key)

    def test_receipt_records_data_source(self):
        profile = json.loads(radar_receipt.PROFILE.read_text(encoding="utf-8"))
        source = self.saved["data_source"]
        self.assertEqual(source["catalog_version"], profile["catalog_version"])
        self.assertEqual(source["catalog_sha256"], profile.get("catalog_sha256"))
        self.assertTrue(self.saved.get("recorded_at"))
        self.assertTrue(self.saved.get("note"))

    def test_rebaseline_deltas_are_recorded(self):
        recorded = {row["deck"]: row for row in self.saved["deltas_vs_previous"]}
        for row in self.rebuilt["deltas_vs_previous"]:
            with self.subTest(deck=row["deck"]):
                self.assertIn(row["deck"], recorded)

    def test_ninth_tier_observable_matches_live(self):
        self.assertTrue(self.saved["ninth_tier_observable"],
                        "当前数据下第 9 档在所有 deck×轴上都观察不到，需要重新评估档位表")
        self.assertEqual(self.saved["ninth_tier_observable"], self.rebuilt["ninth_tier_observable"])
        for row in self.saved["ninth_tier_observable"]:
            self.assertIn("deck", row)
            self.assertIn("axis", row)

    def test_limits_present(self):
        self.assertTrue(self.saved.get("limits"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
