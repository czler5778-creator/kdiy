# -*- coding: utf-8 -*-
"""219 迁移收口：逐项证据索引 ＋ 验收③④缺口清单 ＋ v218 保留/回滚说明（轮 372）。

只汇总已存在证据；不重跑套件、不改版本。
产物：
  · `docs/tasks/2026-10-22-ITEM-0091-219迁移-证据索引与验收缺口.md`
  · `artifacts/sim/full-pool-20261016/migration-219-372.json`
"""
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "provenance"))
import layout as _layout  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "migration-219-372.json"
DOC = ROOT / "docs" / "tasks" / "2026-10-22-ITEM-0091-219迁移-证据索引与验收缺口.md"
CLOSURE = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "closure-index-367.json"
SNAPSHOT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "ruler-snapshot.json"
KIT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "round-kit-b371.json"
UPGRADE_RECEIPT = ROOT / "artifacts" / "sim" / "upgrade-219.json"
BACKUP = ROOT / "artifacts" / "sim" / "upgrade-219-backup"

# 已迁移到「按版本动态解析」的 residue 文件（本轮/前轮实际改过）
MIGRATED = {
    "tools/mechanics/domain.py", "tools/mechanics/library.py",
    "tools/mechanics/verify_sourced_rules.py", "tools/mechanics/relation_boundaries.py",
    "tools/mechanics/classify_differences.py", "tools/mechanics/review_differences.py",
    "tools/mechanics/card_semantics.py", "tools/mechanics/test_library.py",
    "tools/mechanics/card_semantics_report.py", "tools/mechanics/render_repro_checklist.py",
    "tools/sim/derived_relations.py", "tools/sim/source_calibration.py",
    "tools/sim/unresolved_audit.py", "tools/sim/completeness_report.py",
    "tools/sim/mode_rules.py", "tools/sim/deckbuilder.py",
}
# 仍写死旧版字面量但属**历史归档/上游扫描器**，不冒充已迁移（逐条写明）
HISTORICAL = {
    "tools/card_data/upgrade_release.py": "版本升级器自身：包含 residue 扫描字符串作检测用",
    "tools/deck_rules/build_profile.py": "离线 profile 生成器（一次性，历史输入）",
    "tools/deck_rules/record_item.py": "ITEM-0003 历史记录",
    "tools/analysis/unmatched_worklist.py": "分析工具：读 library-v218 历史库",
    "tools/mvp/derive.py": "MVP 历史派生工具（v218 基础卡池）",
    "tools/mvp/diy.py": "MVP 历史工具",
    "tools/mvp/verify_epic.py": "MVP 历史校验",
    "tools/planning/full_combat_coverage.py": "规划工具（历史覆盖清单）",
    "tools/mechanics/build_timing_contracts.py": "ITEM-0043 历史时序契约构建（v218 输入）",
    "tools/mechanics/current_rules.py": "ITEM-0017 历史现状规则（v218 快照读取）",
    "tools/mechanics/gates.py": "门禁登记（artifact 名固定为历史文件）",
    "tools/mechanics/catalog.py": "机制目录（证据串中含历史路径）",
    "tools/mechanics/record_suppression.py": "ITEM-0017 历史压制记录",
    "tools/mechanics/topic_audit.py": "历史主题审计",
    "tools/mechanics/u008_ledger.py": "U008 历史台账",
    "tools/mechanics/verify_item0017.py": "ITEM-0017 历史验收",
    "tools/mechanics/verify_trace_scenarios.py": "ITEM-0042 历史轨迹校验",
    "tools/mechanics/verify_veteran_audit.py": "历史老兵审计",
    "tools/mechanics/render_repro_checklist.py": "已迁移渲染器（输入清单仍指向历史 artifact 名）",
    "tools/sim/item0019_scope_manifest.py": "ITEM-0019 历史范围清单（v218 快照）",
    "tools/sim/item0022_semantic_map.py": "ITEM-0022 历史语义映射（v218 输入）",
    "tools/sim/registry_reconcile.py": "登记册核对（读取 kards-v218 作历史基线）",
    "tools/sim/prepare_client_capture.py": "客户端抓取准备（历史）",
    "tools/sim/kards_api_probe.py": "官方 API 探针（历史快照）",
    "tools/sim/kards_api_align.py": "官方 API 对齐（历史快照）",
    "tools/sim/test_item0019_scope_manifest.py": "ITEM-0019 历史清单回归",
}


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build():
    consumer = json.loads((ROOT / "data" / "provenance" / "consumer.json").read_text(encoding="utf-8"))
    profile_path = _layout.profile_path()
    db_path = _layout.database_path()
    semantics_latest = (_layout.semantics_dir() / "LATEST").read_text(encoding="utf-8").strip()
    library = json.loads(_layout.library_path().read_text(encoding="utf-8"))
    derived = json.loads((_layout.mechanics_dir() / "derived-relations-v219.json")
                         .read_text(encoding="utf-8"))
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    kit = json.loads(KIT.read_text(encoding="utf-8"))
    kit_steps = {row.get("step"): row for row in kit if isinstance(row, dict)}
    closure = json.loads(CLOSURE.read_text(encoding="utf-8"))
    receipt = json.loads(UPGRADE_RECEIPT.read_text(encoding="utf-8"))
    residue = receipt.get("residue_version_literals") or []
    historical_annotations = dict(HISTORICAL)
    for row in residue:
        f = row.get("file")
        if f and f not in MIGRATED and f not in historical_annotations:
            historical_annotations[f] = "历史归档；未迁移（保持旧版字面量，不冒充已迁移）"

    backup_files = sorted(p.name for p in BACKUP.rglob("*") if p.is_file()) if BACKUP.exists() else []
    steps = [
        {"step": "① 两张新牌文接线", "evidence": [
            "tools/sim/effects_patch_219.py（deploy_forecast_only／retreat_then_copy）",
            "tools/sim/test_sim_patch219_wiring_368.py（6 项）",
            "tools/sim/test_sim_patch_regression_358.py（历史 12 卡/23 字段/回滚）"],
         "result": "219 文本编译为模板；yokosuka 部署触发预报；tactical_retreat 指令撤退＋复制"},
        {"step": "② 219 系统绑定与知识层", "evidence": [
            "artifacts/sim/upgrade-219.json（升级回执：5 个目标、changed=12、knowledge ready）",
            "data/rules/kards-v219.json（%s）" % profile_path.name,
            "官方 DB %s" % db_path.name,
            "data/mechanics/card-semantics-v219（LATEST=%s）" % semantics_latest,
            "data/mechanics/library-v219.json/sqlite3（library_version=%s）" % library["library_version"][:12],
            "data/mechanics/derived-relations-v219.json（%d 条，unresolved=%d）"
            % (len(derived["relations"]), len(derived["unresolved"]))],
         "result": "consumer/release/DB/profile/知识层均已切 219"},
        {"step": "③ 219 双尺与全量门禁", "evidence": [
            "artifacts/sim/full-pool-20261016/ruler-snapshot.json（26 键）",
            "artifacts/sim/full-pool-20261016/round-kit-b371.json（kit PASS 8/8）",
            "artifacts/sim/full-pool-20261016/tests-b371.json（523 套件、零跳过）",
            "fast_pins：519 套件 0 失败（轮 371 记录）"],
         "result": "编译 %s/%s/%s；执行未接线 %s；turn_manifest %s；kit=%s"
                   % (snapshot.get("compile_complete"), snapshot.get("compile_partial"),
                      snapshot.get("compile_unmatched"), snapshot.get("unwired_total"),
                      snapshot.get("turn_manifest"), kit_steps.get("gates", {}).get("line", ""))},
        {"step": "④ v218 保留与回滚", "evidence": [
            "备份目录 artifacts/sim/upgrade-219-backup（%d 个文件）" % len(backup_files),
            "回滚命令：python -X utf8 tools/card_data/upgrade_release.py --rollback 219",
            "v218 资产保留：data/provenance/releases/4cfe…（218）、data/rules/kards-v218.json、"
            "data/mechanics/library-v218.*、data/mechanics/card-semantics-v218/"],
         "result": "可回滚；v218 历史版本完整保留（未演练回滚，避免破坏当前 219 绑定）"},
    ]
    payload = {
        "schema": 1,
        "task": "219-migration-closure",
        "consumer": {"release": consumer.get("release"), "game_version": consumer.get("game_version")},
        "artifacts": {
            "profile": str(profile_path.relative_to(ROOT)), "profile_sha256": _sha(profile_path),
            "official_db": str(db_path.relative_to(ROOT)), "official_db_sha256": _sha(db_path),
            "semantics_sha": semantics_latest,
            "library_version": library["library_version"],
            "derived_relations_count": len(derived["relations"]),
        },
        "dual_rulers": {key: snapshot.get(key) for key in
                        ("cards_with_text", "compile_complete", "compile_partial",
                         "compile_unmatched", "unwired_total", "turn_manifest",
                         "play_and_resolve", "order_total")},
        "steps": steps,
        "rollback": {"backup_dir": str(BACKUP.relative_to(ROOT)),
                     "backup_files": backup_files,
                     "command": "python -X utf8 tools/card_data/upgrade_release.py --rollback 219"},
        "residue": {
            "total": len(residue),
            "migrated_files": sorted(MIGRATED),
            "historical_annotations": historical_annotations,
            "rows": [dict(row, disposition=("migrated" if row.get("file") in MIGRATED
                                            else "historical_annotated"))
                     for row in residue],
        },
        "acceptance_3": {"covered": closure.get("acceptance_3", {}).get("covered", []),
                         "gaps": closure.get("acceptance_3", {}).get("gaps", [])},
        "acceptance_4": {"covered": closure.get("acceptance_4", {}).get("covered", []),
                         "gaps": closure.get("acceptance_4", {}).get("gaps", [])},
        "officially_verified": False,
    }
    return payload


def _md(payload):
    lines = ["# ITEM-0091：219 迁移证据索引与验收③④缺口清单", "",
             "> 只汇总已存在证据。版本矩阵：consumer release `%s`、game_version **%s**。"
             % (payload["consumer"]["release"][:12], payload["consumer"]["game_version"]), "",
             "## 一、219 版本矩阵", "", "| 项 | 值 |", "|---|---|"]
    for key, value in payload["artifacts"].items():
        lines.append("| %s | `%s` |" % (key, value))
    for key, value in payload["dual_rulers"].items():
        lines.append("| 双尺 %s | %s |" % (key, value))
    lines += ["", "## 二、四步证据", ""]
    for step in payload["steps"]:
        lines.append("### " + step["step"])
        lines.append("")
        lines.append("- 结果：" + step["result"])
        for evidence in step["evidence"]:
            lines.append("- 证据：" + evidence)
        lines.append("")
    lines += ["## 三、v218 保留与回滚", "",
              "- 备份：" + payload["rollback"]["backup_dir"] + "（%d 个文件）"
              % len(payload["rollback"]["backup_files"]),
              "- 回滚命令：`" + payload["rollback"]["command"] + "`",
              "- v218 资产保留：release `4cfe…`、`kards-v218.json`、`library-v218.*`、"
              "`card-semantics-v218/`（未演练回滚，避免破坏当前 219 绑定）。", "",
              "## 四、旧版字面量（residue）处置", "",
              "- 总计 %d 处；已迁移 %d 个文件；其余按历史归档逐条标注（不冒充已迁移）。"
              % (payload["residue"]["total"], len(payload["residue"]["migrated_files"])), "",
              "## 五、验收③覆盖与缺口", ""]
    lines += ["- 覆盖：" + item for item in payload["acceptance_3"]["covered"]]
    lines += ["- 缺口：" + item for item in payload["acceptance_3"]["gaps"]]
    lines += ["", "## 六、验收④覆盖与缺口", ""]
    lines += ["- 覆盖：" + item for item in payload["acceptance_4"]["covered"]]
    lines += ["- **缺口**：" + item for item in payload["acceptance_4"]["gaps"]]
    return "\n".join(lines) + "\n"


def write(payload=None):
    payload = payload or build()
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    DOC.parent.mkdir(parents=True, exist_ok=True)
    DOC.write_text(_md(payload), encoding="utf-8")
    return ARTIFACT, DOC


if __name__ == "__main__":
    a, d = write()
    payload = json.loads(a.read_text(encoding="utf-8"))
    print("已写", a.relative_to(ROOT), "|", d.relative_to(ROOT))
    print("matrix:", payload["dual_rulers"])
    print("residue:", payload["residue"]["total"], "| acceptance_4 gaps:",
          len(payload["acceptance_4"]["gaps"]))
