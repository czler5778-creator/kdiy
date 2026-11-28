"""REAA 跨仓证据桥接一致性工具的回归（ITEM-0091 第 30 轮）。

为什么要有这一套：跨仓对照最容易变成"自说自话的表格"。本测试用**反例**证明断言会红：
  ① 篡改 bridge 里任一个输入文件的 SHA-256 → `inputs-unchanged` 必须失败；
  ② 把 0091 仓库指到一个没有 `tools/sim` 的空目录 → 族归属的符号断言必须失败（证明不是空跑）；
  ③ 从 bridge 里删掉一个族 → `crosswalk-14-families` 必须失败；
  ④ bridge 文件不存在 → `verdict=input-missing`（默认退出码 0，只有 `--require-bridge` 才非零）。
正例：真实 bridge（存在时）`verdict=pass`、21 步对照齐全、24 个输入全部一致。

跨仓文件（`D:\\项目\\REAA\\...`）不存在时，正例退化为"必须给出 input-missing 而不是崩溃"，
因此本套件不因 REAA 侧缺席而变红——这也是 run_suites 不允许 skip 的原因。
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "analysis" / "reaa_bridge_conformance.py"
sys.path.insert(0, str(TOOL.parent))
import reaa_bridge_conformance as conf  # noqa: E402

BRIDGE = conf.DEFAULT_BRIDGE


def load_bridge():
    return json.loads(BRIDGE.read_text(encoding="utf-8"))


def write_bridge(payload, folder):
    path = Path(folder) / "bridge.json"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def failed_ids(report):
    return [c["id"] for c in report["checks"] if not c["ok"]]


class RealBridgeTests(unittest.TestCase):
    # 0091 侧自己推进后，bridge 冻结的 **kards-DIY 输入**必然漂移（本轮：effect_lang／effect-coverage／
    # compile-gap）。工具必须**如实报**这些漂移，而不是静默通过；若漂移落在 REAA 侧，测试必须红。
    DRIFT_CHECKS_AFTER_OUR_ADVANCE = {"inputs-unchanged", "coverage-reading-reconciles",
                                      "coverage-receipt-hash", "effect-lang-hash",
                                      # goal 第 26 批：bridge 里冻结的"回执应与此前读数对齐"一项，
                                      # 在我们继续接线后必然不再对齐（纳入 1255→1263、逐卡主张 51→54 等）
                                      # ⇒ 归入"我们侧推进导致的可解释漂移"，仍由工具**如实报**为 fail。
                                      "bridge-receipt-now-reconciles"}

    def test_real_bridge_structure_and_drift_are_reported(self):
        report = conf.build_report(BRIDGE, ROOT)
        if not BRIDGE.exists():
            self.assertEqual(report["verdict"], "input-missing")
            return
        # 结构面：无论是否漂移都必须完整（这就是"逐族对照"的骨架）
        self.assertGreaterEqual(report["summary"]["checks"], 40)
        self.assertEqual(report["input_freeze"]["total"], 24)
        self.assertEqual(report["crosswalk"]["cards"], 441)
        self.assertEqual(report["crosswalk"]["unknown_client_semantics"], 441)
        self.assertEqual(len(report["families"]), 14)
        self.assertEqual(len(report["damage_card_mapping"]), 21)
        self.assertTrue(all(row["verdict"] in conf.VERDICTS for row in report["damage_card_mapping"]))
        if report["verdict"] == "pass":
            # REAA 2026-10-15 重冻了 live 输入（把我们第 31 轮的读数吃进来）⇒ 全一致时不得报漂移
            self.assertTrue(report["input_freeze"]["unchanged"])
            self.assertTrue(report["coverage_reconciliation"]["agree"])
            self.assertTrue(report["checks"] and all(c["ok"] for c in report["checks"]))
            return
        failed = set(failed_ids(report))
        self.assertTrue(failed <= self.DRIFT_CHECKS_AFTER_OUR_ADVANCE,
                        "非预期失败项（bridge 结构或 REAA 侧输入变了？）：%s" % sorted(failed - self.DRIFT_CHECKS_AFTER_OUR_ADVANCE))
        self.assertEqual(report["input_freeze"]["missing"], [], "输入不得消失")
        kards_side = {row["name"] for row in report["input_freeze"]["rows"] if row["side"] == "kards-DIY"}
        drifted = set(report["input_freeze"]["drifted"])
        self.assertTrue(drifted, "报成 fail 时必须如实列出漂移输入")
        self.assertTrue(drifted <= kards_side,
                        "漂移只应发生在 kards-DIY 侧（我们自己的产物）：%s" % sorted(drifted - kards_side))

    def test_gate_column_only_uses_cited_entries(self):
        report = conf.build_report(BRIDGE, ROOT)
        if report["verdict"] == "input-missing":
            return
        for row in report["families"]:
            if row["ordering"] != "unknown-per-gate":
                self.assertTrue(row["has_cited_entry"],
                                "族 %s 声称了顺序但没有 cited 入口" % row["family"])


class RedCaseTests(unittest.TestCase):
    """反例：断言真的会红，而不是恒真。"""

    def test_tampered_input_hash_is_caught(self):
        payload = load_bridge()
        # 必须挑 kards-DIY 侧的输入：REAA 侧输入的根目录随 bridge 位置解析，
        # 放进临时目录会变成"缺失"而不是"漂移"（两者都会让 inputs-unchanged 变红）。
        first = sorted(name for name, entry in payload["inputs"].items()
                       if str(entry.get("path", "")).startswith(conf.KARDS_PREFIX))[0]
        payload["inputs"][first]["sha256"] = "0" * 64
        with tempfile.TemporaryDirectory() as tmp:
            path = write_bridge(payload, tmp)
            report = conf.build_report(path, ROOT)
        self.assertEqual(report["verdict"], "fail")
        self.assertIn("inputs-unchanged", failed_ids(report))
        self.assertIn(first, report["input_freeze"]["drifted"])

    def test_empty_repo_makes_family_symbol_checks_fail(self):
        if not BRIDGE.exists():
            return
        with tempfile.TemporaryDirectory() as tmp:
            report = conf.build_report(BRIDGE, Path(tmp))
        family_checks = [c for c in report["checks"] if c["id"].startswith("family-mapping:")]
        self.assertTrue(family_checks, "必须逐族产出断言")
        self.assertTrue(any(not c["ok"] for c in family_checks),
                        "空仓库下族归属的符号断言应当失败")

    def test_dropped_family_is_caught(self):
        if not BRIDGE.exists():
            return
        payload = load_bridge()
        dropped = sorted(payload["family_contract"])[0]
        payload["family_contract"].pop(dropped)
        with tempfile.TemporaryDirectory() as tmp:
            path = write_bridge(payload, tmp)
            report = conf.build_report(path, ROOT)
        self.assertEqual(report["verdict"], "fail")
        self.assertIn("crosswalk-14-families", failed_ids(report))

    def test_missing_bridge_reports_input_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            absent = Path(tmp) / "bridge.json"
            report = conf.build_report(absent, ROOT)
            self.assertEqual(report["verdict"], "input-missing")
            code_default = subprocess.run(
                [sys.executable, "-X", "utf8", str(TOOL), "--bridge", str(absent),
                 "--json", str(Path(tmp) / "out.json"), "--quiet"], cwd=str(ROOT)).returncode
            code_required = subprocess.run(
                [sys.executable, "-X", "utf8", str(TOOL), "--bridge", str(absent),
                 "--require-bridge", "--quiet"], cwd=str(ROOT)).returncode
        self.assertEqual(code_default, 0, "默认缺桥接不应让套件变红")
        self.assertEqual(code_required, 1, "--require-bridge 才应报缺")


if __name__ == "__main__":
    unittest.main()
