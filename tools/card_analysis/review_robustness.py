# -*- coding: utf-8 -*-
"""Weight-perturbation stability for DeckReview.

No external match data is used. The report asks whether the structural
ordering survives plausible weight changes; it does not claim the true weights.
"""
from __future__ import annotations

import argparse
import json
import random

from . import common, deck_review

CALIBRATION = common.LOCAL / "deck-review-calibration-v2.json"
REPORT = common.ROOT / "artifacts" / "deck-review-robustness-v1.json"
BASE_WEIGHTS = {"legality": 0.15, "structure": 0.30, "synergy": 0.20,
                "consistency": 0.20, "direction": 0.15}
DIMENSIONS = ("legality", "structure", "synergy", "consistency", "direction")


def _score(dimensions, weights):
    total = 0.0
    for name in DIMENSIONS:
        value = dimensions.get(name) or 0
        score = value.get("score") if isinstance(value, dict) else value
        total += float(score or 0) * weights[name]
    return total


def _ranks(values):
    order = sorted(range(len(values)), key=lambda idx: values[idx], reverse=True)
    ranks = [0] * len(values)
    for position, idx in enumerate(order, 1):
        ranks[idx] = position
    return ranks


def _spearman(left, right):
    n = len(left)
    if n < 2:
        return 1.0
    mean = (n + 1) / 2
    cov = sum((a - mean) * (b - mean) for a, b in zip(left, right))
    var_a = sum((a - mean) ** 2 for a in left)
    var_b = sum((b - mean) ** 2 for b in right)
    if not var_a or not var_b:
        return 1.0
    return cov / (var_a * var_b) ** 0.5


def run(perturbations=64):
    product = common.read_json(CALIBRATION, {})
    cases = product.get("cases") or []
    rows = []
    for case in cases:
        result = deck_review.review({"code": case["code"], "mode": "standard",
                                     "goal": case.get("goal") or "中速"})
        grade = result.get("grade") or {}
        dimensions = grade.get("dimensions") or {}
        rows.append({
            "id": case["id"], "severity": int(case.get("severity") or 0),
            "dimensions": {name: float((dimensions.get(name) or {}).get("score") or 0)
                           for name in DIMENSIONS},
            "evidence_coverage": (result.get("summary") or {}).get("evidence_coverage"),
            "confidence": (grade.get("confidence") or "low"),
        })
    rng = random.Random(20261129)
    base_scores = [_score(row["dimensions"], BASE_WEIGHTS) for row in rows]
    base_ranks = _ranks(base_scores)
    correlations = []
    max_shifts = []
    for _ in range(perturbations):
        weights = {}
        for name in DIMENSIONS:
            weights[name] = BASE_WEIGHTS[name] * rng.uniform(0.8, 1.2)
        total = sum(weights.values())
        weights = {name: value / total for name, value in weights.items()}
        scores = [_score(row["dimensions"], weights) for row in rows]
        ranks = _ranks(scores)
        correlations.append(_spearman(base_ranks, ranks))
        max_shifts.append(max(abs(a - b) for a, b in zip(base_ranks, ranks)))
    stable = sum(1 for value in correlations if value >= 0.98)
    low_evidence = sum(1 for row in rows if (row["evidence_coverage"] or 0) < 0.4)
    return {
        "schema": "kdiy.deck-review-robustness/1",
        "source": str(CALIBRATION.relative_to(common.ROOT)).replace("\\", "/"),
        "cases": len(rows),
        "perturbations": perturbations,
        "weight_band": "±20% then normalized",
        "mean_spearman": round(sum(correlations) / len(correlations), 4),
        "min_spearman": round(min(correlations), 4),
        "stable_runs": stable,
        "stable_rate": round(stable / perturbations, 3),
        "low_evidence_cases": low_evidence,
        "limitations": [
            "只检验结构排序对权重的敏感性，不证明权重正确",
            "场景仍来自同一基准卡组的合成变异",
        ],
        "cases_detail": rows,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write-report", action="store_true")
    args = parser.parse_args()
    result = run()
    if args.write_report:
        REPORT.parent.mkdir(parents=True, exist_ok=True)
        REPORT.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({key: result[key] for key in (
        "cases", "perturbations", "mean_spearman", "min_spearman",
        "stable_rate", "low_evidence_cases", "limitations")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
