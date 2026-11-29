"""Presentation contract for the existing theoretical single-card model.

The v0 points are retained for traceability. This layer prevents missing
effects and assumed quantities from appearing as complete, high-confidence
strength estimates.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
OCCUPANCY = ROOT / "platform/local/card-occupancy-v0.json"


def evaluate(record: dict) -> dict:
    legacy_unpriced = [str(item.get("template") or "") for item in
                       record.get("effects_detail") or []
                       if item.get("assumption") == "legacy_named_card_prior"]
    derivative_events = (record.get("derivatives") or {}).get("events") or []
    derivative_gaps = sorted({"derivative:" + str(item.get("kind") or "unknown")
                              for item in derivative_events
                              if item.get("resolution") in (
                                  "ambiguous_refused", "missing", "pool_or_target_not_enumerated",
                                  "state_required", "partial_pool", "delivery_conflict")
                              or item.get("kind") == "forecast"})
    unmodeled = [str(item.get("template") or "") for item in
                 record.get("effects_detail") or []
                 if item.get("unpriced")]
    unknown = sorted(set(record.get("unknown_templates") or []) |
                     set(legacy_unpriced) | set(unmodeled) | set(derivative_gaps))
    assumed = sorted({str(item.get("template") or "") for item in
                      record.get("effects_detail") or []
                      if item.get("default") or item.get("assumption")})
    inferred = sorted({str(item.get("template") or "") for item in
                       record.get("effects_detail") or []
                       if item.get("template") == "text_heuristic"})
    effect = str(record.get("effect") or "")
    priced = any((item.get("points") or 0) != 0 for item in
                 record.get("effects_detail") or [])
    flags = []
    if derivative_events:
        flags.append("derivative_output_unpriced")
    if any(item.get("resolution") == "simulator_assumption" for item in derivative_events):
        flags.append("derivative_simulator_assumption")
    if priced and any(marker in effect for marker in ("若", "如果", "每有", "除非", "随机")):
        flags.append("conditional_or_variable_trigger")
    if any("× 2 目标" in str(item.get("note") or "") for item in
           record.get("effects_detail") or []):
        flags.append("assumed_affected_targets")
    if unknown or record.get("no_l1") or record.get("access_unpriced"):
        status = "partial"
        reasons = ["当前数据不足以给出完整卡牌总价值；已计入分数仅覆盖部分组件"]
        if record.get("access_unpriced"):
            reasons.append("非构筑卡没有已确认的手牌取得路径；牌面费用不等于实际取得成本")
        if derivative_gaps:
            reasons.append("衍生候选、交付路径或预报收益未可靠定价，不能显示完整理论分数")
        if legacy_unpriced:
            reasons.append("旧版命名效果仅按通用 1.5 点占位，完整效果未定价")
    elif assumed or flags or derivative_events:
        status = "assumed"
        reasons = []
        if assumed:
            reasons.append("部分效果采用默认数量或先验值")
        if derivative_events:
            reasons.append("衍生物只按现有粗先验占模；触发、选择、交付与使用成本未校准")
        if "conditional_or_variable_trigger" in flags:
            reasons.append("条件、累计次数或随机触发的实际发生率未校准")
        if "assumed_affected_targets" in flags:
            reasons.append("群体效果按 2 个受影响目标估算，实际目标数未校准")
    else:
        status = "decomposed"
        reasons = []
    if inferred:
        reasons.append("含卡文启发式补值")
    confidence = record.get("confidence") or "low"
    if status != "decomposed":
        confidence = "low"
    total = record.get("total_points")
    interval = None
    if status != "partial" and isinstance(total, (int, float)):
        margin = {"high": 0.10, "medium": 0.20, "low": 0.35}.get(confidence, 0.35)
        interval = [round(total - abs(total) * margin, 2),
                    round(total + abs(total) * margin, 2)]
    return {
        "schema": "kdiy.theory-review/1",
        "status": status,
        "score_scope": "included_components_only" if status == "partial" else "whole_card_prior",
        "theoretical_points": None if status == "partial" else record.get("total_points"),
        "included_points": record.get("total_points"),
        "interval": interval,
        "interval_note": "按展示置信度给出的粗区间；不是统计置信区间" if interval else "",
        "band": "数据不足" if status == "partial" else record.get("band"),
        "confidence": confidence,
        "unpriced_templates": unknown,
        "assumed_templates": assumed,
        "assumption_flags": flags,
        "reasons": reasons,
        "calibrated": False,
    }


def report(cards: list[dict]) -> dict:
    rows = {card["id"]: evaluate(card) for card in cards}
    return {
        "schema": "kdiy.theory-audit/1",
        "cards_total": len(rows),
        "status_counts": dict(Counter(row["status"] for row in rows.values())),
        "uncalibrated": len(rows),
        "high_confidence_capped": sum(1 for card in cards
                                      if card.get("confidence") == "high"
                                      and rows[card["id"]]["confidence"] != "high"),
        "partial_cards": [card_id for card_id, row in rows.items() if row["status"] == "partial"],
        "assumption_cards": [card_id for card_id, row in rows.items() if row["status"] == "assumed"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    cards = json.loads(OCCUPANCY.read_text(encoding="utf-8"))["cards"]
    result = report(cards)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("THEORY_REVIEW_OK total=%s partial=%s assumed=%s decomposed=%s high_capped=%s" % (
            result["cards_total"], result["status_counts"].get("partial", 0),
            result["status_counts"].get("assumed", 0),
            result["status_counts"].get("decomposed", 0),
            result["high_confidence_capped"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
