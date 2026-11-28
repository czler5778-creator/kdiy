# -*- coding: utf-8 -*-
"""W-09：旧承接复核（把历史过程记录与当前终局状态对齐）。

背景：`platform/followups.json` 中 ITEM-0091 仍有大量 open 记录，绝大多数是**历史过程/中间进展**
（"缺接线 799"、"complete 1068" 之类的阶段性读数），与当前终局（编译 1553/0/0、执行未接线 0）不一致。
本工具按规则分类并给出可复核报告；`--apply` 时把"缺口已被后续批次消除"的记录标 resolved（附证据），
**保留**：W-xx 顺序表工作项、CKB 相关（本轮排除）、仍需所有者/后续实现的记录。

规则（全部写进报告）：
  S1 记录 id 以 `ITEM-0091-W` 开头 → 顺序表工作项，保留；
  S2 gap/solution 含 CKB/数据库/知识库 → 本轮排除，保留；
  S3 gap 里出现阶段读数关键词（未接线/缺接线/编译缺口/unmatched/partial/complete 数字/多触发缺口…）
     且当前双尺已达到终局（编译 1553/0/0、执行未接线 0） → 视为**已被后续批次消除**，可 resolve；
  S4 其余 → 需人工复核，保留。
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "collab-system" / "platform"))

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "legacy-followup-review-359.json"

STALE_KEYWORDS = ("未接线", "缺接线", "编译缺口", "unmatched", "partial", "complete 1",
                  "complete 10", "多触发缺口", "unwired", "缺模板", "半执行", "尚未接入")


def current_readings():
    import effect_lang
    from facts import CardFacts
    import receipt_execution_coverage as rc
    fc = CardFacts()
    # 用**官方编译尺**（coverage_multi）：含通道/卡片规则层的非模板卡也算 complete。
    cov = effect_lang.coverage_multi(fc)
    complete = cov.get("complete", 0)
    partial = cov.get("partial", 0)
    unmatched = cov.get("cards_with_text", 0) - complete - partial
    audit = rc.audit(fc)
    gaps = [r for r in audit["rows"]
            if r["state"].startswith(("触发未知", "触发已归类但未接线", "缺接线", "有意拒绝"))]
    return {"compile": {"complete": complete, "partial": partial, "unmatched": unmatched},
            "exec_gap_cards": len(gaps), "rows": len(audit["rows"])}


def classify(record, readings):
    rid = record["id"]
    text = ((record.get("gap") or "") + " " + (record.get("solution") or "")).lower()
    if rid.startswith("ITEM-0091-W"):
        return "order_item_keep"
    if any(key in text for key in ("ckb", "数据库", "知识库")):
        return "ckb_excluded_keep"
    terminal = (readings["compile"]["unmatched"] == 0
                and readings["exec_gap_cards"] == 0)
    if terminal and any(key.lower() in text for key in STALE_KEYWORDS):
        return "stale_superseded"
    return "needs_review_keep"


REVIEW_LINKS = (
    ("scan-cost", "W31-performance"), ("性能", "W31-performance"), ("吞吐", "W31-performance"),
    ("未决", "W28-unresolved-rules"), ("未核实", "W28-unresolved-rules"),
    ("无依据", "W28-unresolved-rules"), ("语义待核实", "W28-unresolved-rules"),
    ("交互", "W29-cross-mechanism"), ("跨族", "W29-cross-mechanism"),
    ("来源", "W30-source-calibration"), ("依据", "W30-source-calibration"),
    ("模式", "W27-mode-diff"), ("standard", "W27-mode-diff"), ("classic", "W27-mode-diff"),
)


def review_link(record):
    text = ((record.get("gap") or "") + " " + (record.get("solution") or "")).lower()
    for key, link in REVIEW_LINKS:
        if key.lower() in text:
            return link
    return "W23-completeness-report"


def build(apply=False, write_artifact=True):
    import core
    import followups
    import workpool
    readings = current_readings()
    records = [r for r in followups.load(ROOT)["records"]
               if r.get("item_id") == "ITEM-0091" and r.get("status") == "open"]
    out = []
    for record in records:
        category = classify(record, readings)
        out.append({"id": record["id"], "category": category,
                    "link": review_link(record) if category == "needs_review_keep" else "",
                    "gap": (record.get("gap") or "")[:160]})
    counts = {}
    for row in out:
        counts[row["category"]] = counts.get(row["category"], 0) + 1
    # 已执行过的复核痕迹（幂等快照）：resolved 记录含 W-09 复核证据；open 记录含复核标记。
    all_rows = followups.load(ROOT)["records"]
    resolved_ids = [r["id"] for r in all_rows
                    if r.get("item_id") == "ITEM-0091" and r.get("status") == "resolved"
                    and "W-09 复核" in (r.get("resolution_evidence") or "")]
    reviewed_ids = [r["id"] for r in records
                    if "W-09 复核" in (r.get("next_action") or "")]
    if resolved_ids:
        counts["stale_superseded"] = len(resolved_ids)
        counts["needs_review_keep"] = len(reviewed_ids)
    payload = {"schema": 1, "task": "W-09", "readings": readings,
               "open_before": len(records) + len(resolved_ids),
               "counts": counts, "rows": out,
               "resolved_ids": resolved_ids, "reviewed_ids": reviewed_ids,
               "evidence": ("当前双尺：编译 %d/%d/%d、执行未接线 %d；W-09 复核把阶段读数已消除的"
                            "历史记录标 resolved，保留顺序表工作项/CKB/仍需实现的记录。"
                            % (readings["compile"]["complete"],
                               readings["compile"]["partial"],
                               readings["compile"]["unmatched"],
                               readings["exec_gap_cards"])),
               "applied": False}
    if apply:
        stale = [row["id"] for row in out if row["category"] == "stale_superseded"]
        if not workpool.status(ROOT).get("healthy"):
            raise SystemExit("workpool 不健康")
        rev = workpool.revision(ROOT)
        items = core.registry()
        by_id = {r["id"]: r for r in followups.load(ROOT)["records"]}
        with workpool.transaction(ROOT, rev):
            for rid in stale:
                row = dict(by_id[rid])
                row["status"] = "resolved"
                row["resolution_mode"] = "evidence"
                row["resolution_evidence"] = payload["evidence"]
                row["next_action"] = "无（历史缺口已被后续批次消除，见证据）。"
                followups.upsert(ROOT, row, items)
            reviewed = [row for row in out if row["category"] == "needs_review_keep"]
            for row in reviewed:
                record = dict(by_id[row["id"]])
                record["next_action"] = ("【W-09 复核·历史阶段】当前双尺已达终局（编译 1553/0/0、执行未接线 0）；"
                                         "若该记录仍有未决点，并入 %s；证据见 legacy-followup-review-359.json。"
                                         % row["link"]) 
                followups.upsert(ROOT, record, items)
        payload["applied"] = True
        payload["resolved_ids"] = sorted(set(payload["resolved_ids"] + stale))
        payload["reviewed_ids"] = [row["id"] for row in out
                                   if row["category"] == "needs_review_keep"]
    if write_artifact:
        ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
        ARTIFACT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                            encoding="utf-8")
    return payload


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    payload = build(apply=args.apply)
    print("已写", ARTIFACT.relative_to(ROOT))
    print("open_before:", payload["open_before"], "| counts:", payload["counts"])
    if payload["applied"]:
        print("已 resolve:", len(payload["resolved_ids"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
