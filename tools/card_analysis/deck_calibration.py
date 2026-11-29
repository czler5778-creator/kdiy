# -*- coding: utf-8 -*-
"""DeckReview calibration runner.

The set is deliberately small and structural: 24 single-axis mutations of one
valid Japan/Poland deck. It measures whether the review changes when a known
structural axis is damaged. It is not a win-rate benchmark and not external
player review.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import common, deck_review

CALIBRATION = common.LOCAL / "deck-review-calibration-v2.json"
REPORT = common.ROOT / "artifacts" / "deck-review-calibration-v2.json"

BAND_ORDER = {"A": 0, "B": 1, "C": 2, "D": 3}
ISSUE_TERMS = {
    "curve": ("曲线", "费"),
    "draw": ("补牌", "资源", "抽"),
    "removal": ("解场", "去除", "移除"),
    "units": ("单位", "铺场"),
    "orders": ("指令", "法术"),
    "consistency": ("一致", "补"),
}


def band_of(letter):
    if letter in ("S", "A+", "A", "A-"):
        return "A"
    if letter in ("B+", "B", "B-"):
        return "B"
    if letter in ("C+", "C", "C-"):
        return "C"
    return "D"


def review_case(case):
    result = deck_review.review({
        "code": case["code"],
        "mode": "standard",
        "goal": case.get("goal") or "中速",
    })
    grade = result.get("grade") or {}
    actions = [item.get("action") or "" for item in result.get("top_changes") or []]
    findings = result.get("findings") or []
    text = " ".join(actions + [item.get("message") or "" for item in findings])
    expected_band = case["human_band"]
    actual_band = band_of(grade.get("letter"))
    issues = []
    for issue in case.get("human_issues") or []:
        terms = ISSUE_TERMS.get(issue)
        if not terms:
            continue
        issues.append({"issue": issue, "hit": any(term in text for term in terms)})
    return {
        "id": case["id"],
        "kind": case["kind"],
        "severity": int(case.get("severity") or 0),
        "goal": case.get("goal"),
        "expected_band": expected_band,
        "actual_letter": grade.get("letter"),
        "actual_band": actual_band,
        "score": grade.get("score"),
        "valid": bool((result.get("validation") or {}).get("valid")),
        "grade_exact": expected_band == actual_band,
        "grade_within_one": abs(BAND_ORDER[expected_band] - BAND_ORDER[actual_band]) <= 1,
        "issue_hits": issues,
        "issue_hit": all(item["hit"] for item in issues) if issues else True,
        "top_actions": actions,
        "findings": [item.get("code") for item in findings],
    }


def run():
    product = common.read_json(CALIBRATION, {})
    cases = product.get("cases") or []
    rows = [review_case(case) for case in cases]
    valid = [row for row in rows if row["valid"]]
    exact = sum(1 for row in valid if row["grade_exact"])
    within = sum(1 for row in valid if row["grade_within_one"])
    hits = sum(1 for row in valid if row["issue_hit"])
    base_rows = [row for row in valid if row["id"] == "base"]
    defect_rows = [row for row in valid if row["id"] != "base"]
    base_score = base_rows[0]["score"] if base_rows else None
    separated = sum(1 for row in defect_rows
                    if base_score is not None and row["score"] is not None
                    and base_score > row["score"])
    severity_rows = {}
    for row in valid:
        if row["severity"] > 0:
            severity_rows.setdefault(row["severity"], []).append(row["score"])
    severity_means = {str(level): round(sum(values) / len(values), 2)
                      for level, values in sorted(severity_rows.items()) if values}
    monotonic_pairs = []
    levels = sorted(severity_rows)
    for left, right in zip(levels, levels[1:]):
        monotonic_pairs.append(bool(severity_means[str(left)] >= severity_means[str(right)]))
    return {
        "schema": "kdiy.deck-review-calibration-report/2",
        "source": str(CALIBRATION.relative_to(common.ROOT)).replace("\\", "/"),
        "total": len(rows),
        "valid": len(valid),
        "exact": exact,
        "within_one": within,
        "issue_hits": hits,
        "issue_rate": round(hits / len(valid), 3) if valid else 0.0,
        "exact_rate": round(exact / len(valid), 3) if valid else 0.0,
        "within_one_rate": round(within / len(valid), 3) if valid else 0.0,
        "base_score": base_score,
        "defect_separated": separated,
        "defect_separation_rate": round(separated / len(defect_rows), 3) if defect_rows else 0.0,
        "severity_means": severity_means,
        "severity_monotonic_pairs": monotonic_pairs,
        "severity_monotonic_rate": round(sum(monotonic_pairs) / len(monotonic_pairs), 3)
                                   if monotonic_pairs else 0.0,
        "limitations": [
            "内部结构标注，不是外部棋手盲评",
            "120 副来自同一基准卡组的单轴/多轴变异，不代表全部卡组",
            "评级是结构筛查，不是胜率",
        ],
        "cases": rows,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write-report", action="store_true")
    args = parser.parse_args()
    report = run()
    if args.write_report:
        REPORT.parent.mkdir(parents=True, exist_ok=True)
        REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
