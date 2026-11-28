# -*- coding: utf-8 -*-
"""W67 预置回归（轮 418）：英文修订暂存**不启用**。

判据：
  1. 暂存派生副本相对官方 219 只差 6 条 `json/text/en-EN`，且新句等于官方公告英文；
  2. 中文 zh-Hans / 费用 / 攻防 / 类型 / 词条 17 个已应用字段保持官方 219 原值（合计 23 字段口径）；
  3. 安全：官方 release 文件 sha 不变、consumer 仍绑官方 8f2b…(219)、未写 releases/、未改 DB/profile；
  4. 工件与说明文档生成，并写明"需所有者批准后才启用"。
"""
import hashlib
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
for _path in (ROOT / "tools" / "card_data", ROOT / "tools" / "sim"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import stage_en_correction as stage  # noqa: E402

ARTIFACT = ROOT / "artifacts/sim/full-pool-20261016/derived-219-en-verification.json"
DOC = ROOT / "docs/tasks/2026-10-25-W67英文修订预置-418.md"
STAGING = ROOT / "artifacts/sim/full-pool-20261016/derived-219-en-staging.json"


class EnStagingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = stage.build()

    def test_staged_and_diff_is_six_en_fields(self):
        self.assertEqual(self.report["result"], "PASS")
        self.assertEqual(self.report["problems"], [])
        self.assertTrue(self.report["diff_only_six_en_fields"])
        self.assertEqual(sorted(self.report["diff_vs_official_219"]), sorted(stage.CORRECTIONS))
        for card_id, fields in self.report["diff_vs_official_219"].items():
            self.assertEqual(set(fields), {"/json/text/en-EN"}, card_id)

    def test_en_texts_match_announcement(self):
        staged = json.loads(STAGING.read_text(encoding="utf-8"))
        for card_id, (old_text, new_text) in stage.CORRECTIONS.items():
            self.assertEqual(staged["cards"][card_id]["json"]["text"]["en-EN"], new_text)
        self.assertTrue(self.report["en_values_match_announcement"])

    def test_protected_fields_unchanged(self):
        self.assertTrue(all(self.report["protected_zh_numeric_fields_unchanged"].values()))
        self.assertEqual(self.report["field_count"],
                         {"zh_numeric_applied_219": 17, "en_corrected_in_staging": 6,
                          "total_register_scope": 23})

    def test_no_live_side_effects(self):
        """暂存工具**本身**不得写 releases/、不得改 consumer/DB/profile（静态计划字段）。"""
        safety = self.report["safety"]
        self.assertFalse(safety["wrote_releases_dir"])
        self.assertFalse(safety["changed_consumer"])
        self.assertFalse(safety["changed_db_or_profile"])
        self.assertTrue(self.report["base"]["sha_unchanged"])

    def test_activation_applied_through_the_approved_path(self):
        """轮 419：所有者 2026-10-25 选定 B 路线后**已启用**派生 219。

        与上一条不冲突：上一条证明"暂存工具自己不启用"，本条证明"启用是走批准后的独立步骤完成的"。
        旧期望「consumer 仍绑官方 8f2b…」是轮 418 的**暂存期**状态，轮 419 启用后必须更新（附理由）。
        """
        consumer = json.loads((ROOT / "data/provenance/consumer.json").read_text(encoding="utf-8"))
        self.assertEqual(consumer["game_version"], 219)
        self.assertEqual(consumer["release"], self.report["derived_id"],
                         "启用后 consumer 必须绑派生 219（含 6 条英文修订）")
        derived = ROOT / "data/provenance/releases" / (self.report["derived_id"] + ".json")
        self.assertTrue(derived.exists(), "派生 release 必须已落盘")
        self.assertEqual(hashlib.sha256(derived.read_bytes()).hexdigest(), self.report["derived_id"],
                         "release 文件名＝文件字节 sha256（store.load 的硬约束）")

    def test_activation_requires_approval(self):
        activation = self.report["activation"]
        self.assertEqual(activation["status"], "staged_not_activated")
        self.assertTrue(activation["owner_approval_required"])
        self.assertTrue(activation["steps"])
        saved = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        self.assertEqual(saved["result"], "PASS")
        self.assertEqual(hashlib.sha256(STAGING.read_bytes()).hexdigest(),
                         saved["staging_sha256"])
        self.assertTrue(DOC.exists())
        self.assertIn("需所有者批准", DOC.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
