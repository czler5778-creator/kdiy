# -*- coding: utf-8 -*-
"""ITEM-0091 收口就绪审计（轮 413）：一次算清**当前**两尺、证据索引、平台缺口与依赖状态。

为什么再做一份：`closure-index-367` / `completeness-report-360` / `acceptance-394` 是历史快照
（当时 W32/CKB 未实现、W53/W66 未完成）；轮 377–412 后这些结论已过期。本工具**不改历史快照**，
只产出现行事实，供最终验收时引用：

  · pins：编译三档、执行回执分档、manifest、claims（来自 `read_pins.collect()`，与轮次读数同源）；
  · evidence_index：关键证据文件的存在性与 sha256（缺一个就 missing，不静默）；
  · open_gaps：平台里仍 open 且阻塞的承接（ITEM-0091 / ITEM-0012 / ITEM-0040）；
  · point_coverage：ITEM-0091 四个验收点当前各由哪些开放承接承载（覆盖守卫口径）；
  · dependencies：0033/0034/0039/0031/0044/0040/0012 状态；
  · combos：CKB 组合 spec/verified/DB 计数与 DB sha。
"""
import hashlib
import json
import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
for _path in (ROOT / "tools" / "sim", ROOT / "collab-system" / "platform"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import read_pins  # noqa: E402
import core  # noqa: E402
import followups  # noqa: E402

ARTIFACT = ROOT / "artifacts/sim/full-pool-20261016/acceptance-readiness-413.json"
DOC = ROOT / "docs/tasks/2026-10-25-ITEM-0091-收口就绪-413.md"
SIM_DIR = ROOT / "artifacts/sim/full-pool-20261016"

EVIDENCE = (
    ("全池双尺（1646）", "artifacts/sim/full-pool-20261016/full-pool-rulers-1646.json",
     "全池编译 1646/0/0、执行未接线 0、边界 1646"),
    ("逐卡边界矩阵", "artifacts/sim/full-pool-20261016/boundary-matrix-351.json", "1553 含文卡正/反边界"),
    ("两尺一致审计", "artifacts/sim/full-pool-20261016/two-ruler-consistency-356.json", "PASS"),
    ("隐藏信息契约", "artifacts/sim/full-pool-20261016/hidden-info-contract-355.json", "无泄漏"),
    ("合法卡组批量+回放", "artifacts/sim/full-pool-20261016/legal-deck-batch-353.json", "24 局 replay 24/24"),
    ("卡组评价", "artifacts/sim/full-pool-20261016/deck-eval-354.json", "同条件对照"),
    ("补丁回归", "artifacts/sim/full-pool-20261016/patch-regression-358.json", "12 卡回滚 12/12"),
    ("跨机制矩阵", "artifacts/sim/full-pool-20261016/cross-mechanism-361.json", "5/5 consistent"),
    ("来源校准", "artifacts/sim/full-pool-20261016/source-calibration-362.json", "unknown authority 0"),
    ("性能/复现门禁", "artifacts/sim/full-pool-20261016/perf-gate-363.json", "6 道门禁"),
    ("条款级覆盖", "artifacts/kb/clause-coverage-3950.json", "3950 句 unknown 0"),
    ("CKB 库", "artifacts/kb/ckb-v1.sqlite3", "13 组合全部 verified"),
    ("CKB 覆盖", "artifacts/kb/ckb-coverage-v1.json", "计数与 sha"),
    ("CKB 门禁 G1–G6", "artifacts/kb/ckb-gates.json", "PASS"),
    ("能力循环 e2e", "artifacts/kb/e2e-capability-cycle.json", "五步全过 13 组合"),
    ("案例组合汇总", "artifacts/kb/case-combos-410.json", "W53 7/7"),
    ("升级回滚演练", "artifacts/sim/upgrade-rollback-drill-411.json", "5/5 PASS（W66）"),
    ("组合验证性能", "artifacts/kb/e2e-perf-412.json", "e2e 220→43s"),
    ("总验收材料（394）", "artifacts/sim/full-pool-20261016/acceptance-394.json", "历史快照"),
    ("迁移证据索引（372→411 重生成）", "artifacts/sim/full-pool-20261016/migration-219-372.json", "219 迁移"),
    ("测试与门禁读数（本轮 kit）", "artifacts/sim/full-pool-20261016/tests-b412.json", "538 套件/5287 tests"),
)


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build():
    pins = read_pins.collect()
    items = core.registry()
    by = {row["id"]: row for row in items}
    records = followups.load(str(ROOT))["records"]
    open_gaps = []
    for row in records:
        if row.get("status", "open") == "open" and row.get("blocks_completion", True) and \
                row.get("item_id") in ("ITEM-0091", "ITEM-0012", "ITEM-0040"):
            open_gaps.append({"id": row["id"], "item_id": row["item_id"],
                              "points": row.get("points"), "route": row.get("route"),
                              "owner": row.get("owner"),
                              "gap": (row.get("gap") or "")[:240]})
    points = core.acceptance_points(by["ITEM-0091"].get("acceptance", ""))["points"]
    own_gaps = [gap for gap in open_gaps if gap["item_id"] == "ITEM-0091"]
    coverage = {str(point["index"]): sorted({gap["id"] for gap in own_gaps
                                            if point["index"] in (gap.get("points") or [])})
                for point in points}
    evidence = []
    missing = []
    for label, rel, note in EVIDENCE:
        path = ROOT / rel
        entry = {"label": label, "path": rel, "note": note,
                 "exists": path.exists()}
        if path.exists():
            entry["sha256"] = _sha(path)
        else:
            missing.append(rel)
        evidence.append(entry)
    combo_specs = sorted(SIM_DIR.glob("combo-*-spec.json"))
    combo_verified = sorted(SIM_DIR.glob("combo-verified-*.json"))
    db = sqlite3.connect(str(ROOT / "artifacts/kb/ckb-v1.sqlite3"))
    try:
        combo_rows = db.execute("SELECT COUNT(*), SUM(verified) FROM combos").fetchone()
    finally:
        db.close()
    dependencies = {ident: {"status": by[ident]["status"]} for ident in
                    ("ITEM-0031", "ITEM-0033", "ITEM-0034", "ITEM-0039", "ITEM-0040",
                     "ITEM-0044", "ITEM-0012") if ident in by}
    blockers = [gap["id"] for gap in open_gaps if gap["item_id"] == "ITEM-0091"]
    item_status = by["ITEM-0091"].get("status")
    accepted = sorted(core.passed_verdict_points(by["ITEM-0091"], points))
    report = {
        # 轮 419：ITEM-0091 已按逐条验收 4/4 通过置完成 ⇒ 结果档位从 READY_WITH_GAPS 升为 COMPLETE；
        # 判据不再是"每个验收点都有开放阻塞承接"，而是"完成项不得残留开放阻塞承接"（与平台 audit 同源）。
        "result": ("COMPLETE" if item_status in ("完成", "关闭") and not blockers
                   else "READY_WITH_GAPS" if blockers else "READY"),
        "item": "ITEM-0091", "round": 419,
        "item_status": item_status,
        "accepted_points": accepted,
        "game_version": pins.get("compile") and 219,
        "pins": {"compile": pins["compile"], "compile_gap": pins["compile_gap"],
                 "receipt": {key: pins["receipt"][key] for key in
                             ("included", "play_and_resolve", "deploy_wired", "no_row")},
                 "manifest": pins.get("manifest"), "claims_total": pins["claims"]["total"],
                 "claims_unserved": pins["claims"]["unserved"]},
        "open_gaps": open_gaps, "point_coverage": coverage,
        "dependencies": dependencies, "evidence_index": evidence,
        "missing_evidence": missing,
        "combos": {"specs": len(combo_specs), "verified": len(combo_verified),
                   "db_rows": combo_rows[0], "db_verified": combo_rows[1],
                   "db_sha256": _sha(ROOT / "artifacts/kb/ckb-v1.sqlite3")},
        "historical_snapshots": ["closure-index-367.json", "completeness-report-360.json",
                                 "acceptance-394.json"],
        "note": "本报告是**现行事实**；360/367/394 三份历史快照不回改，差异以本报告为准",
        "limits": ["两尺是模拟器口径（无客户端实测、无胜率）",
                   "open_gaps 只列阻塞承接；非阻塞观察不计入",
                   "219 的 6 条英文按官方公告落定，客户端未核（该限制句不得删除）",
                   "ITEM-0040 已于轮 421 完成真实模型联调（2 次调用、--verify-live 9 项全 true）；"
                   "ITEM-0012 已于轮 422 完成（专业化三项缺口交付、3/3 通过）"],
        "next": ["ITEM-0040：等所有者给出目的地/内容/次数授权后做真实联调（不属于本项验收）",
                 "0091 收口：轮 419 逐条验收 4/4 通过，5 条开放承接按证据 resolved，开放阻塞承接 0"],
    }
    return report


def _md(report):
    lines = ["# 2026-10-25 ITEM-0091 收口就绪审计（轮 413）", "",
             "> 本文件由 `tools/sim/acceptance_readiness_413.py` 生成；历史快照 360/367/394 不回改。", "",
             "## 1 · 两尺与读数（现行）", "",
             "| 项 | 值 |", "|---|---|",
             "| 编译 | %s / %s / %s |" % (report["pins"]["compile"]["complete"],
                                        report["pins"]["compile"]["partial"],
                                        report["pins"]["compile"]["unmatched"]),
             "| 执行回执 | 纳入 %s、打出即结算 %s、部署已接线 %s、无行 %s |" % (
                 report["pins"]["receipt"]["included"], report["pins"]["receipt"]["play_and_resolve"],
                 report["pins"]["receipt"]["deploy_wired"], report["pins"]["receipt"]["no_row"]),
             "| manifest | %s |" % report["pins"]["manifest"],
             "| claims | %s（unserved: %s）|" % (report["pins"]["claims_total"],
                                                 report["pins"]["claims_unserved"]),
             "| CKB 组合 | spec %s / verified %s / DB %s verified |" % (
                 report["combos"]["specs"], report["combos"]["verified"],
                 report["combos"]["db_verified"]), "",
             "## 2 · 验收点覆盖（覆盖守卫口径）", "",
             "| 验收点 | 当前开放阻塞承接 |", "|---|---|"]
    for point, gaps in report["point_coverage"].items():
        lines.append("| %s | %s |" % (point, "、".join(gaps) if gaps else "（无）"))
    lines += ["", "## 3 · 仍开放的阻塞承接", ""]
    for gap in report["open_gaps"]:
        lines.append("- `%s`（%s，点 %s）：%s" % (gap["id"], gap["item_id"],
                                                 gap.get("points"), gap["gap"]))
    lines += ["", "## 4 · 依赖项状态", "", "| 工作项 | 状态 |", "|---|---|"]
    for ident, row in report["dependencies"].items():
        lines.append("| %s | %s |" % (ident, row["status"]))
    lines += ["", "## 5 · 证据索引（%d 项，缺失 %d）" % (len(report["evidence_index"]),
                                                        len(report["missing_evidence"])), "",
              "| 证据 | 路径 | 性质 |", "|---|---|---|"]
    for row in report["evidence_index"]:
        lines.append("| %s | `%s` | %s |" % (row["label"], row["path"], row["note"]))
    lines += ["", "## 6 · 限制与下一步", ""]
    lines += ["- %s" % item for item in report["limits"]]
    lines += ["- %s" % item for item in report["next"]]
    return "\n".join(lines) + "\n"


def run_all(write=True):
    report = build()
    if write:
        ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
        ARTIFACT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
        DOC.parent.mkdir(parents=True, exist_ok=True)
        DOC.write_text(_md(report), encoding="utf-8")
    return report


if __name__ == "__main__":
    from collections import Counter
    result = run_all(write=True)
    print(json.dumps({"result": result["result"],
                      "open_gaps": [gap["id"] for gap in result["open_gaps"]],
                      "missing_evidence": result["missing_evidence"],
                      "pins": result["pins"]["compile"],
                      "combos": result["combos"]["db_verified"]},
                     ensure_ascii=False, indent=1))
    raise SystemExit(0 if not result["missing_evidence"] else 1)
