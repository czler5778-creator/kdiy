# -*- coding: utf-8 -*-
"""轮 423：数据统一性核对（ITEM-0097 阶段 4.2）回归。

判据分两层：
  · **必须成立的硬结论**：主库唯一且卡数=PINS、CKB 超集可解释（27 张 weather_variant、0 张缺失）、
    16 个 SQLite 库全部有归属、每类库只有一个"当前"版本；
  · **已知缺口必须被如实报出**（不粉饰）：无来源绑定的派生文件只能是已知候选集合；
    旧版本被当成当前权威的引用要继续出现在报告里（旧源声明），
    直到对应工具改成读 v219——测试不要求 report 现在 PASS，只要求它说实话。

跑：python -X utf8 tools/sim/test_sim_data_unity_423.py
"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mechanics"))

import data_unity  # noqa: E402

KNOWN_UNBOUND = {
    "data/mechanics/derived-relations-v219.json",
    "data/mechanics/generation-pool-policy.json",
}
KNOWN_STALE = "tools/sim/derived_relations.py"


class DataUnityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = data_unity.report()

    def test_hard_checks_pass(self):
        checks = self.report["checks"]
        for key in ("exactly_one_main_official_db", "main_db_cards_match_pins",
                    "ckb_diff_explained", "ckb_combos_13", "derived_files_present",
                    "sqlite_count_16", "one_current_per_kind",
                    "ckb_meta_matches", "ckb_library_ids_match_official"):
            with self.subTest(check=key):
                self.assertTrue(checks[key], key)

    def test_main_db_is_profile_catalog_version(self):
        import json
        profile = json.loads((ROOT / "data/rules/kards-v219.json").read_text(encoding="utf-8"))
        main = self.report["main_official_db"]
        self.assertIn(profile["catalog_version"], main)
        officials = [row for row in self.report["databases"]
                     if row["kind"] == "official_cards"]
        # Retired official files now live under the archive and are catalogued
        # as snapshots; the active root must expose exactly one official DB.
        self.assertEqual(len(officials), 1)
        self.assertEqual([row for row in officials if row["role"] == "main"].__len__(), 1)

    def test_ckb_extra_are_weather_variants(self):
        diff = self.report["ckb_vs_official"]
        self.assertEqual(diff["official_cards"], 1646)
        self.assertEqual(diff["ckb_cards"], 1673)
        self.assertEqual(len(diff["extra_in_ckb"]), 27)
        self.assertEqual(diff["missing_from_ckb"], [])
        self.assertEqual(diff["ckb_source_kinds"], {"library": 1646, "weather_variant": 27})
        self.assertEqual(diff["clauses_of_extra"], 27)
        self.assertEqual(diff["features_of_extra"], 27)
        self.assertEqual(diff["clauses_total"], 3925 + 27)
        self.assertTrue(diff["explained"], diff["basis"])

    def test_all_sqlite_have_roles(self):
        roles = {row["path"]: row["role"] for row in self.report["databases"]}
        self.assertEqual(len(roles), len(self.report["databases"]))
        self.assertGreaterEqual(len(roles), 16)
        for path, role in roles.items():
            with self.subTest(path=path):
                self.assertIn(role, {"main", "superseded", "current", "rollback",
                                     "backup", "prototype"})

    def test_unbound_derived_is_honest(self):
        unbound = set(self.report["derived_bindings"]["unbound"])
        self.assertTrue(unbound <= KNOWN_UNBOUND, "出现新的无来源绑定派生文件：%s" % (unbound - KNOWN_UNBOUND))

    def test_no_stale_v218_authority(self):
        """旧版本不得再被当成当前权威（本轮已把 derived_relations 的 source_of_truth 改为按版本动态生成）。"""
        self.assertTrue(self.report["checks"]["no_source_of_truth_on_v218"])
        for hit in self.report["stale_sources"]["source_of_truth_hits"]:
            self.fail("仍有旧版本被当权威：%s:%s %s" % (hit["path"], hit["line"], hit["text"]))

    def test_result_reflects_known_gaps(self):
        # 在缺口未修之前 result 必须是 FAIL（不粉饰）；修好后允许 PASS
        if self.report["derived_bindings"]["unbound"] or \
                self.report["stale_sources"]["source_of_truth_hits"]:
            self.assertEqual(self.report["result"], "FAIL")
        else:
            self.assertEqual(self.report["result"], "PASS")

    def test_limits_present(self):
        self.assertGreaterEqual(len(self.report["limits"]), 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
