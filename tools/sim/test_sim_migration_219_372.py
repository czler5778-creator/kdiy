"""219 迁移证据索引回归（轮 372）。"""
import hashlib
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))
sys.path.insert(0, str(ROOT / "tools" / "provenance"))

import migration_219_index as mi  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "migration-219-372.json"
DOC = ROOT / "docs" / "tasks" / "2026-10-22-ITEM-0091-219迁移-证据索引与验收缺口.md"


class Migration219IndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))

    def test_consumer_is_219(self):
        consumer = self.payload["consumer"]
        self.assertEqual(consumer["game_version"], 219)
        # 轮 419：派生 219 已启用（6 条英文按官方公告落定）⇒ 本索引是**现行快照**，
        # 记录的是派生 1af6add9…；官方基线 8f2b… 记录在 derived-219-activation.json 的 base 段。
        live = json.loads((ROOT / "data/provenance/consumer.json").read_text(encoding="utf-8"))
        self.assertEqual(consumer["game_version"], live["game_version"])
        self.assertEqual(consumer["release"], live["release"],
                         "索引必须与 live consumer 一致（它是现行快照，不是冻结历史）")
        activation = json.loads(
            (ROOT / "artifacts/sim/full-pool-20261016/derived-219-activation.json")
            .read_text(encoding="utf-8"))
        self.assertEqual(live["release"], activation["derived"]["id"])
        self.assertEqual(activation["base"]["id"],
                         "8f2b24729a7060eba3fc2b607c8e28bcd79da387186ac70690cd1b174192aa61")

    def test_dual_rulers_219(self):
        rulers = self.payload["dual_rulers"]
        self.assertEqual(rulers["cards_with_text"], 1553)
        self.assertEqual(rulers["compile_complete"], 1553)
        self.assertEqual(rulers["compile_partial"], 0)
        self.assertEqual(rulers["compile_unmatched"], 0)
        self.assertEqual(rulers["unwired_total"], 0)
        self.assertEqual(rulers["turn_manifest"], 959)
        self.assertEqual(rulers["play_and_resolve"], 476)
        self.assertEqual(rulers["order_total"], 476)

    def test_artifact_hashes_match_files(self):
        for key in ("profile", "official_db"):
            path = ROOT / self.payload["artifacts"][key]
            self.assertTrue(path.exists(), path)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),
                             self.payload["artifacts"][key + "_sha256"], key)
        semantics = ROOT / f"data/mechanics/card-semantics-v219"
        self.assertEqual((semantics / "LATEST").read_text(encoding="utf-8").strip(),
                         self.payload["artifacts"]["semantics_sha"])
        self.assertEqual(self.payload["artifacts"]["derived_relations_count"], 769)

    def test_rollback_path(self):
        rollback = self.payload["rollback"]
        self.assertTrue((ROOT / rollback["backup_dir"]).exists())
        self.assertGreater(len(rollback["backup_files"]), 0)
        self.assertIn("--rollback 219", rollback["command"])
        for preserved in ("data/rules/kards-v218.json", "data/mechanics/library-v218.json"):
            self.assertTrue((ROOT / preserved).exists(), preserved)

    def test_residue_is_classified_not_hidden(self):
        residue = self.payload["residue"]
        receipt = json.loads((ROOT / "artifacts/sim/upgrade-219.json").read_text(encoding="utf-8"))
        self.assertEqual(residue["total"], len(receipt.get("residue_version_literals") or []))
        self.assertGreaterEqual(len(residue["migrated_files"]), 10)
        self.assertEqual(len(residue["rows"]), residue["total"])
        for row in residue["rows"]:
            self.assertIn(row["disposition"], ("migrated", "historical_annotated"))
            if row["disposition"] == "historical_annotated":
                self.assertIn(row["file"], residue["historical_annotations"])

    def test_acceptance_gaps_listed(self):
        self.assertEqual(len(self.payload["acceptance_3"]["gaps"]), 2)
        self.assertEqual(len(self.payload["acceptance_4"]["gaps"]), 2)
        joined = "\n".join(self.payload["acceptance_4"]["gaps"]
                           + self.payload["acceptance_4"]["covered"])
        self.assertIn("219 版本迁移已完成", joined)

    def test_doc_has_sections(self):
        text = DOC.read_text(encoding="utf-8")
        for heading in ("219 版本矩阵", "四步证据", "v218 保留与回滚", "验收③", "验收④"):
            self.assertIn(heading, text)

    def test_build_is_deterministic(self):
        again = mi.build()
        self.assertEqual(again["consumer"], self.payload["consumer"])
        self.assertEqual(again["dual_rulers"], self.payload["dual_rulers"])
        self.assertEqual(again["residue"], self.payload["residue"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
