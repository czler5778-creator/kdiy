"""Build a conservative, version-bound readiness index for the desktop review UI.

This index reports evidence readiness, not card strength. The production v0
numbers remain screening estimates until their parameters are calibrated.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from . import ability_model, audit_meta, meta_effects

ROOT = ability_model.ROOT
OUTPUT = ROOT / "platform/local/review-readiness-v1.json"
INPUTS = (
    "platform/local/card-occupancy-v0.json",
    "platform/local/card-dossiers.json",
    "tools/card_analysis/meta-review-v2.json",
    "tools/card_analysis/meta_effects.py",
    "tools/card_analysis/review_readiness.py",
    "tools/card_analysis/ability_model.py",
    "tools/sim/effect_lang.py",
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build() -> dict:
    db = sorted(ROOT.glob(ability_model.DB_GLOB))[0]
    official = ability_model.load_cards(db)
    templates = ability_model.load_templates()
    hashes = audit_meta.review_hashes(official, templates)
    reviews = audit_meta.read_review_manifest()
    verified = audit_meta.verified_review_names(hashes, reviews)
    occupancy = json.loads((ROOT / INPUTS[0]).read_text(encoding="utf-8"))
    model_cards = {card["id"]: card for card in occupancy["cards"]}
    rows = {}
    for card in official:
        card_id = card["id"]
        model = model_cards.get(card_id, {})
        findings = []
        seen = set()
        for template in templates.get(card_id, {}).get("templates", []):
            name = str(template.get("name") or "")
            if not name or name in seen:
                continue
            seen.add(name)
            meta = meta_effects.meta_from_template_v2(template, card)
            status = "verified" if name in verified else meta["review_status"]
            gaps = [key for key in ("target", "timing") if meta.get(key) is None]
            findings.append({
                "template": name,
                "classification": meta["classification_source"],
                "review_status": status,
                "field_gaps": gaps,
            })
        unknown = list(model.get("unknown_templates") or [])
        blockers = []
        if unknown:
            blockers.append("主占模有未量化模板")
        if not findings:
            blockers.append("没有已核实的模板语义")
        if any(item["review_status"] != "verified" for item in findings):
            blockers.append("模板语义尚未逐项核实")
        if any(item["classification"] != "explicit" for item in findings):
            blockers.append("机制分类含名称回退或未知项")
        if any(item["field_gaps"] for item in findings):
            blockers.append("目标或时机信息不完整")
        rows[card_id] = {
            "mechanism_status": "verified" if not blockers else "needs_review",
            "valuation_status": "screening_only",
            "reasons": blockers,
            "templates": findings,
            "source_model": occupancy.get("model"),
        }
    counts = dict(Counter(row["mechanism_status"] for row in rows.values()))
    inputs = {str(db.relative_to(ROOT)).replace("\\", "/"): _sha(db)}
    inputs.update({name: _sha(ROOT / name) for name in INPUTS})
    return {
        "schema": "kdiy.review-readiness/1",
        "cards_total": len(rows),
        "counts": counts,
        "inputs_sha256": inputs,
        "cards": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--queue", action="store_true", help="show the highest-impact unreviewed template families")
    args = parser.parse_args()
    current = build()
    if args.write:
        OUTPUT.write_bytes((json.dumps(current, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    if args.check:
        try:
            saved = json.loads(OUTPUT.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            print("REVIEW_READINESS_STALE missing_or_invalid")
            return 1
        if saved != current:
            print("REVIEW_READINESS_STALE source_or_index_changed")
            return 1
    print("REVIEW_READINESS_OK cards=%s verified=%s needs_review=%s pricing=screening_only" % (
        current["cards_total"], current["counts"].get("verified", 0),
        current["counts"].get("needs_review", 0)))
    if args.queue:
        queue = {}
        for card_id, row in current["cards"].items():
            for item in row["templates"]:
                if item["review_status"] == "verified" and not item["field_gaps"]:
                    continue
                target = queue.setdefault(item["template"], {
                    "template": item["template"], "card_ids": [],
                    "classification": item["classification"],
                    "review_status": item["review_status"],
                    "field_gaps": item["field_gaps"],
                })
                target["card_ids"].append(card_id)
        ranked = sorted(queue.values(), key=lambda row: (
            -(len(row["card_ids"]) * (2 if row["classification"] != "explicit" else 1)),
            row["template"]))
        print(json.dumps({"schema": "kdiy.review-queue/1", "templates": len(ranked),
                          "top": ranked[:30]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
