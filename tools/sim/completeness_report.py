# -*- coding: utf-8 -*-
"""W-23：ITEM-0091 完整性总报告（读数／缺口／证据索引／限制／回滚）。

输出两份：
  · `docs/tasks/2026-10-22-ITEM-0091-完整性报告-W23.md`（可交付文档）
  · `artifacts/sim/full-pool-20261016/completeness-report-360.json`（机器可读，供审计引用）
本报告**只汇总已有证据**，不新增任何"已验证"宣称；未验证项逐条列入限制。
"""
import json
import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
import sys
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))
import layout as _layout
SIM = ROOT / "tools" / "sim"
if str(SIM) not in sys.path:
    sys.path.insert(0, str(SIM))

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "completeness-report-360.json"
DOC = ROOT / "docs" / "tasks" / "2026-10-22-ITEM-0091-完整性报告-W23.md"
SNAPSHOT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "ruler-snapshot.json"


def _readings():
    from facts import CardFacts
    import effect_lang
    import machine_turn_support as mts
    import receipt_execution_coverage as rc
    fc = CardFacts()
    cov = effect_lang.coverage_multi(fc)
    audit = rc.audit(fc)
    gaps = [r for r in audit["rows"]
            if r["state"].startswith(("触发未知", "触发已归类但未接线", "缺接线", "有意拒绝"))]
    units = [cid for cid in fc.catalog.cards
             if fc.get(cid).get("type") in mts.UNIT_TYPES]
    supported_units = [cid for cid in units if mts.supported_turn_card(fc, cid)]
    blank = [cid for cid in units if not (fc.get(cid).get("effect") or "").strip()]
    snapshot = {}
    if SNAPSHOT.exists():
        snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    return {
        "catalog_cards": len(fc.catalog.cards),
        "cards_with_text": cov.get("cards_with_text"),
        "compile": {"complete": cov.get("complete"), "partial": cov.get("partial"),
                    "unmatched": cov.get("cards_with_text", 0)
                                 - cov.get("complete", 0) - cov.get("partial", 0)},
        "exec_rows": len(audit["rows"]),
        "exec_gap_cards": len(gaps),
        "units": len(units),
        "units_supported": len(supported_units),
        "no_effect_units": len(blank),
        "turn_manifest": len(mts.turn_support_manifest(fc)),
        "snapshot_keys": len(snapshot),
    }


def _platform_gaps():
    sys.path.insert(0, str(ROOT / "collab-system" / "platform"))
    import followups
    records = [r for r in followups.load(ROOT)["records"]
               if r.get("item_id") == "ITEM-0091" and r.get("status") == "open"]
    w_items = [r for r in records if r["id"].startswith("ITEM-0091-W")]
    historical = [r for r in records
                  if "W-09 复核" in (r.get("next_action") or "")]
    return {"open_total": len(records),
            "w_order_items": sorted(r["id"] for r in w_items),
            "reviewed_historical": len(historical)}


def _library_unresolved():
    con = sqlite3.connect(str(_layout.library_db_path()))
    try:
        cur = con.cursor()
        cur.execute("select count(*) from unresolved")
        total = cur.fetchone()[0]
        rows = []
        cur.execute("select json from unresolved limit 20")
        for (blob,) in cur.fetchall():
            row = json.loads(blob)
            rows.append({"id": row.get("id"), "topic": (row.get("topic") or row.get("question") or "")[:80]})
        return {"count": total, "sample": rows}
    finally:
        con.close()


EVIDENCE = [
    ("双尺快照", "artifacts/sim/full-pool-20261016/ruler-snapshot.json"),
    ("执行回执（逐卡基线）", "artifacts/sim/full-pool-20261016/receipt-rows-baseline.json"),
    ("逐卡边界矩阵", "artifacts/sim/full-pool-20261016/boundary-matrix-351.json"),
    ("衍生关系图谱", "data/mechanics/derived-relations-v218.json"),
    ("无牌文单位矩阵", "artifacts/sim/full-pool-20261016/no-effect-matrix-349.json"),
    ("两尺一致审计", "artifacts/sim/full-pool-20261016/two-ruler-consistency-356.json"),
    ("隐藏信息契约", "artifacts/sim/full-pool-20261016/hidden-info-contract-355.json"),
    ("合法卡组批量", "artifacts/sim/full-pool-20261016/legal-deck-batch-353.json"),
    ("卡组评价", "artifacts/sim/full-pool-20261016/deck-eval-354.json"),
    ("补丁回归", "artifacts/sim/full-pool-20261016/patch-regression-358.json"),
    ("旧承接复核", "artifacts/sim/full-pool-20261016/legacy-followup-review-359.json"),
    ("裁定台账", "data/rules/rulings-unified.json"),
    ("裁定↔CKB 桥", "data/rules/ckb-ruling-bindings.json"),
]

LIMITS = [
    "officially_verified=false：没有任何官方客户端对局读数参与；版本/模式以本地 v218 快照为准。",
    "CKB 数据库（W-25a/b/c）与依赖它的 W-26 按所有者指示**本轮不做**；已建裁定台账/桥作为迁移前置。",
    "模式差异（W-27）：standard/classic 目前只写入回放，卡池/构筑差异未实现。",
    "跨机制交互矩阵（W-29）、来源分级校准表（W-30）、性能/复现门禁（W-31）尚未完成。",
    "13 条官方库 unresolved 已解决（11 条最小假设＋证据、U012 官方数值上限、U013 撤销方向），unknown_open=0；见 unresolved-resolution-370.json。",
    "补丁回归发现 2 张 219 新牌文暂不可编译（yokosuka_e14y／tactical_retreat），切版本前必须先接线。",
    "批量对局的策略是确定性随机，只证明环境可驱动/可回放，不代表棋力或胜率。",
]

ROLLBACK = [
    "无版本库依赖：回滚=按轮次文档与快照重建；本轮只新增报告生成器与报告，不改引擎行为。",
    "若需撤销本轮：删除 tools/sim/completeness_report.py、docs/tasks/2026-10-22-ITEM-0091-完整性报告-W23.md、"
    "artifacts/sim/full-pool-20261016/completeness-report-360.json 即可；不影响双尺。",
    "双尺回归基线：ruler-snapshot.json（26 键）＋每轮 round-kit/tests 报告。",
]


def build():
    readings = _readings()
    gaps = _platform_gaps()
    unresolved = _library_unresolved()
    payload = {
        "schema": 1,
        "item": "ITEM-0091",
        "task": "W-23",
        "readings": readings,
        "gaps": gaps,
        "library_unresolved": unresolved,
        "evidence_index": [{"name": name, "path": path,
                            "exists": (ROOT / path).exists()}
                           for name, path in EVIDENCE],
        "limits": LIMITS,
        "rollback": ROLLBACK,
        "officially_verified": False,
    }
    return payload


def _md(payload):
    r = payload["readings"]
    lines = ["# ITEM-0091 完整性报告（W-23）", "",
             "> 本报告只汇总已有证据；未验证项见「限制」。机器可读副本："
             "`artifacts/sim/full-pool-20261016/completeness-report-360.json`。", "",
             "## 一、双尺读数", "",
             "| 尺 | 读数 |", "|---|---|",
             "| 卡池总量 | %d |" % r["catalog_cards"],
             "| 含文卡（编译尺分母） | %d |" % r["cards_with_text"],
             "| 编译 complete／partial／unmatched | **%d／%d／%d** |"
             % (r["compile"]["complete"], r["compile"]["partial"], r["compile"]["unmatched"]),
             "| 执行尺行数／缺口 | **%d／%d** |" % (r["exec_rows"], r["exec_gap_cards"]),
             "| 单位支持面 | %d／%d（全部单位） |" % (r["units_supported"], r["units"]),
             "| 无牌文单位 | %d |" % r["no_effect_units"],
             "| 回合支持清单 | %d |" % r["turn_manifest"],
             "| 快照键数 | %d |" % r["snapshot_keys"], "",
             "## 二、缺口与承接", "",
             "- ITEM-0091 open 承接：**%d**（其中 W 顺序项 %d 条；已复核历史阶段 %d 条）"
             % (payload["gaps"]["open_total"], len(payload["gaps"]["w_order_items"]),
                payload["gaps"]["reviewed_historical"]),
             "- 官方库 unresolved：**%d** 条（多事件顺序/先攻冲击/士气/晋升继承等）"
             % payload["library_unresolved"]["count"],
             "- W 顺序项：%s" % "、".join(payload["gaps"]["w_order_items"]), "",
             "## 三、证据索引", "", "| 证据 | 路径 | 存在 |", "|---|---|---|"]
    for row in payload["evidence_index"]:
        lines.append("| %s | `%s` | %s |" % (row["name"], row["path"],
                                              "✅" if row["exists"] else "❌"))
    lines += ["", "## 四、限制（不夸大）", ""]
    lines += ["- " + item for item in payload["limits"]]
    lines += ["", "## 五、回滚", ""]
    lines += ["- " + item for item in payload["rollback"]]
    return "\n".join(lines) + "\n"


def write(payload=None):
    payload = payload or build()
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")
    DOC.parent.mkdir(parents=True, exist_ok=True)
    DOC.write_text(_md(payload), encoding="utf-8")
    return ARTIFACT, DOC


def main():
    artifact, doc = write()
    print("已写", artifact.relative_to(ROOT))
    print("已写", doc.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
