# -*- coding: utf-8 -*-
"""轮 415 回归：218↔219 唯一差异三源核对（公告文字＋公告图片识图＋两个 official release）。

判据：
  1. release diff 恰为 12 张卡、17 个叶子字段（中文 zh-Hans＋费用/攻防/类型/词条），新增/移除 0；
  2. 每张变化卡都绑定公告文字与图片文件；图片文件存在、非占位图、sha256 与工件一致；
  3. 图片独有字段（费用/攻防）的识图读数与 release diff 一一相等；
  4. 英文 en-EN 未随补丁更新的 6 条被发现（applied 0 条），作为数据缺口在工件中列出。
"""
import hashlib
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
for _path in (ROOT / "tools" / "sim", ROOT / "tools" / "mvp"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import patch_diff_218_219 as patch  # noqa: E402

ARTIFACT = ROOT / "artifacts/sim/full-pool-20261016/patch-218-219-evidence.json"
DOC = ROOT / "docs/tasks/2026-10-25-218-219差异核对-415.md"


class PatchDiff218219Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = patch.run_all(write=True)

    def test_diff_shape(self):
        self.assertEqual(self.report["result"], "PASS")
        self.assertEqual(self.report["summary"]["changed_cards"], 12)
        self.assertEqual(self.report["summary"]["changed_fields"], 17)
        self.assertEqual(self.report["summary"]["added"], [])
        self.assertEqual(self.report["summary"]["removed"], [])
        self.assertEqual(self.report["problems"], [])

    def test_every_card_has_article_and_image(self):
        self.assertEqual(len(self.report["cards"]), 12)
        for row in self.report["cards"]:
            self.assertTrue(row["article"])
            self.assertTrue(row["image"]["file"])
            self.assertTrue(row["image"]["exists"], row["card_id"])
            self.assertEqual(len(row["image"]["sha256"]), 64)
            path = ROOT / "artifacts/sim/full-pool-20261016/patch-218-219" / row["image"]["file"]
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), row["image"]["sha256"])

    def test_image_readings_match_release(self):
        for row in self.report["cards"]:
            for coverage in row["coverage"]:
                self.assertTrue(coverage["ok"], (row["card_id"], coverage))
                if coverage["by"] == "image":
                    field = coverage["path"].rsplit("/", 1)[-1]
                    reading = row["image"]["reading"][field]
                    self.assertEqual(reading["old"], row["fields"][coverage["path"]]["old"])
                    self.assertEqual(reading["new"], row["fields"][coverage["path"]]["new"])

    def test_en_text_gap_found(self):
        findings = {row["card_id"]: row["status"] for row in self.report["en_text_findings"]}
        self.assertEqual(len(findings), 6)
        self.assertNotIn("applied", findings.values())
        self.assertTrue(self.report["findings"])

    def test_artifact_and_doc(self):
        saved = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        self.assertEqual(saved["round"], 415)
        self.assertEqual(saved["summary"]["changed_cards"], 12)
        self.assertTrue(DOC.exists())
        self.assertIn("218↔219", DOC.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
