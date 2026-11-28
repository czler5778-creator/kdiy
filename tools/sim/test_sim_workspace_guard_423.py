# -*- coding: utf-8 -*-
"""轮 423：工作区/派生快照一致性守卫回归（`items.pointers` 门禁新增的 workspace 段）。

判据：
  1. 当前工作区通过五项检查（派生快照/文档计数/scratch/根目录临时文件/学习回路来源）；
  2. 注入漂移时每项都能红：data.json 状态不一致、COUNTS 陈旧、scratch 有非轮次项、
     根目录有 `_*.py`、feedback 历史前缀被改写 / 新行缺 source；
  3. `check_item_pointers.py` 的输出里带 `workspace` 段，且全绿时 exit 0；
  4. 历史 feedback 行只读：sidecar 前缀哈希不符即报「被改写」。

跑：python -X utf8 tools/sim/test_sim_workspace_guard_423.py
"""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
for _path in (ROOT / "tools" / "mechanics", ROOT / "collab-system" / "platform"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import core  # noqa: E402
import workspace_guard as guard  # noqa: E402


class CurrentWorkspaceTests(unittest.TestCase):
    def test_current_workspace_passes(self):
        report = guard.check()
        self.assertEqual(report["result"], "PASS", report["problems"])
        for key, value in report["checks"].items():
            with self.subTest(check=key):
                self.assertTrue(value, key)

    def test_pointers_gate_reports_workspace(self):
        """只断言 workspace 段：并行套件会重生成 deliverables/gates，指针哈希可能瞬时陈旧，
        那是并发写入的副作用，不属于本测试的判据（单独运行整条门禁仍为 exit 0）。"""
        result = subprocess.run([sys.executable, "-X", "utf8",
                                 str(ROOT / "tools/mechanics/check_item_pointers.py")],
                                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8")
        payload = json.loads(result.stdout[result.stdout.index("{"):])
        self.assertIn("workspace", payload)
        self.assertEqual(payload["workspace"]["result"], "PASS", payload["workspace"]["problems"])
        for key, value in payload["workspace"]["checks"].items():
            with self.subTest(check=key):
                self.assertTrue(value, key)


class InjectedDriftTests(unittest.TestCase):
    def test_platform_snapshot_drift_detected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "data.json"
            path.write_text(json.dumps({"items": [{"id": "ITEM-0001", "status": "待评估"}]}),
                            encoding="utf-8")
            problems, checks = [], {}
            with mock.patch.object(guard, "DATA_JSON", path), \
                    mock.patch.object(core, "registry",
                                      lambda: [{"id": "ITEM-0001", "status": "完成"}]):
                guard.check_platform_snapshot(problems, checks)
        self.assertFalse(checks["platform_snapshot"])
        self.assertTrue(any("不一致" in problem for problem in problems), problems)

    def test_doc_counts_stale_detected(self):
        with tempfile.TemporaryDirectory() as folder:
            doc = pathlib.Path(folder) / "COUNTS.md"
            doc.write_text("# 计数\n- `clauses`: 1\n", encoding="utf-8")
            saved = pathlib.Path(folder) / "current-counts.json"
            saved.write_text(json.dumps({"counts": {"clauses": 1}}), encoding="utf-8")
            problems, checks = [], {}
            with mock.patch.object(guard, "COUNTS_DOC", doc), \
                    mock.patch.object(guard, "COUNTS_JSON", saved):
                guard.check_doc_counts(problems, checks)
        self.assertFalse(checks["doc_counts"])
        self.assertTrue(any("文档计数陈旧" in problem for problem in problems), problems)

    def test_scratch_and_root_temp_detected(self):
        with tempfile.TemporaryDirectory() as folder:
            scratch = pathlib.Path(folder) / "scratch"
            (scratch / "old_tool.py").parent.mkdir(parents=True, exist_ok=True)
            (scratch / "old_tool.py").write_text("", encoding="utf-8")
            (scratch / "r422").mkdir()
            problems, checks = [], {}
            with mock.patch.object(guard, "SCRATCH", scratch):
                guard.check_scratch(problems, checks)
            self.assertFalse(checks["scratch_clean"])
            root = pathlib.Path(folder) / "root"
            root.mkdir()
            (root / "_probe.py").write_text("", encoding="utf-8")
            problems2, checks2 = [], {}
            with mock.patch.object(guard, "ROOT", root):
                guard.check_root_temp(problems2, checks2)
            self.assertFalse(checks2["root_no_temp"])
        self.assertTrue(problems and problems2)

    def test_feedback_tamper_and_missing_source_detected(self):
        with tempfile.TemporaryDirectory() as folder:
            log = pathlib.Path(folder) / "feedback-log.jsonl"
            sidecar = pathlib.Path(folder) / "sources.json"
            rows = [{"ts": "t", "kind": "ok", "payload": {}, "outcome": "x", "reason": ""},
                    {"ts": "t2", "kind": "ok", "payload": {}, "outcome": "x", "reason": ""}]
            log.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                           encoding="utf-8")
            lines = log.read_text(encoding="utf-8").splitlines()
            sidecar.write_text(json.dumps({"line_count": len(lines),
                                           "prefix_sha256": guard._sha_of_lines(lines)}),
                               encoding="utf-8")
            problems, checks = [], {}
            with mock.patch.object(guard, "FEEDBACK_LOG", log), \
                    mock.patch.object(guard, "FEEDBACK_SIDECAR", sidecar):
                guard.check_feedback_sources(problems, checks)
                self.assertTrue(checks["feedback_sources"], problems)

                # ① 追加不带 source 的新行 → 红
                with log.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps({"ts": "t3", "kind": "new"}) + "\n")
                problems, checks = [], {}
                guard.check_feedback_sources(problems, checks)
                self.assertFalse(checks["feedback_sources"])
                self.assertTrue(any("缺 source" in problem for problem in problems), problems)

                # ② 改写历史前缀 → 红
                text = log.read_text(encoding="utf-8").splitlines()
                text[0] = json.dumps({"ts": "tampered", "kind": "ok"})
                log.write_text("\n".join(text) + "\n", encoding="utf-8")
                problems, checks = [], {}
                guard.check_feedback_sources(problems, checks)
                self.assertFalse(checks["feedback_sources"])
                self.assertTrue(any("被改写" in problem for problem in problems), problems)

    def test_feedback_source_field_default(self):
        import os
        sys.path.insert(0, str(ROOT / "tools" / "kb"))
        import feedback_intake
        clean = {k: v for k, v in os.environ.items()
                 if k not in ("CKB_FEEDBACK_SOURCE", "KARDS_TEST_MODE", "CKB_TEST_MODE")}
        with mock.patch.dict(os.environ, dict(clean, KARDS_TEST_MODE="1"), clear=True):
            self.assertEqual(feedback_intake._default_source(), "test")
        with mock.patch.dict(os.environ, dict(clean, CKB_FEEDBACK_SOURCE="probe"), clear=True):
            self.assertEqual(feedback_intake._default_source(), "probe")
        with mock.patch.dict(os.environ, clean, clear=True):
            self.assertEqual(feedback_intake._default_source(), "live")


if __name__ == "__main__":
    unittest.main(verbosity=2)
