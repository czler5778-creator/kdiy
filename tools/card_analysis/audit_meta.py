#!/usr/bin/env python3
"""Read-only audit of template classification and pricing readiness."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import defaultdict

from . import ability_model, common, compile as l1_compile, dossier, meta_effects

REVIEW_MANIFEST = ability_model.ROOT / "tools" / "card_analysis" / "meta-review-v2.json"
RETIRED_BASELINE_TEMPLATES = {
    "static_edge_hand_grant_bridge": {
        "reason": "suffix-only bridge matched eight unrelated random-destroy cards",
        "replacement": "corps_command_edge_hand_grant for corps_command; random_destroy for the eight cards",
        "evidence": "tools/sim/test_sim_effect_lang.py::Batch6CompileTests.test_random_destroy_does_not_acquire_hand_grant_bridge",
    },
}
BASELINE_TEMPLATES_TOTAL = 471
POST_BASELINE_TEMPLATES = {"turn_start_group_buff_non_french"}


def review_hashes(cards, templates):
    """Bind a review to every affected card's text, template facts and v2 semantics."""
    by_id = {card["id"]: card for card in cards}
    grouped = defaultdict(list)
    for card_id, facts in sorted(templates.items()):
        card = by_id[card_id]
        for template in facts.get("templates") or []:
            name = str(template.get("name") or "")
            if not name:
                continue
            meta = meta_effects.meta_from_template_v2(template, card)
            meta.pop("review_status", None)
            grouped[name].append({"card_id": card_id, "card_text": card.get("effect") or "",
                                  "template": template, "meta": meta})
    return {name: hashlib.sha256(json.dumps(entries, ensure_ascii=False,
                                            sort_keys=True).encode("utf-8")).hexdigest()
            for name, entries in sorted(grouped.items())}


def read_review_manifest():
    if not REVIEW_MANIFEST.exists():
        return {}
    data = json.loads(REVIEW_MANIFEST.read_text(encoding="utf-8"))
    if data.get("schema") != "kdiy.meta-review/2":
        raise ValueError("wrong meta review manifest schema")
    return data.get("reviews") or {}


def verified_review_names(current_hashes, reviews):
    return {name for name, row in reviews.items()
            if name in current_hashes and row.get("decision") == "verified"
            and row.get("sha256") == current_hashes[name]
            and row.get("reviewer") and row.get("evidence")}


def l1_compiler_drift():
    """Catch stale dossier facts even when a helper module is absent from sim_version."""
    catalog = common.load_catalog()
    stored = dossier.load().get("cards") or {}
    drift = []
    for card_id in catalog.cards:
        revisions = [row for row in stored.get(card_id, {}).get("revisions", [])
                     if row.get("kind") == "compile"]
        latest = revisions[-1].get("facts") if revisions else None
        if latest != l1_compile.compile_facts(card_id, catalog):
            drift.append(card_id)
    return drift


def audit():
    db_path = sorted(ability_model.ROOT.glob(ability_model.DB_GLOB))[0]
    cards = ability_model.load_cards(db_path)
    cards_by_id = {card["id"]: card for card in cards}
    templates = ability_model.load_templates()
    current_hashes = review_hashes(cards, templates)
    reviews = read_review_manifest()
    verified_names = verified_review_names(current_hashes, reviews)
    stale_reviews = sorted(name for name in reviews if name not in verified_names)
    rows = defaultdict(lambda: {"card_ids": [], "classification": None,
                                "v2_classification": None, "v2_review_status": None})
    v2_gaps = {"quantity_null": defaultdict(list), "target_null": defaultdict(list),
               "timing_null": defaultdict(list)}
    for card in cards:
        for template in templates.get(card["id"], {}).get("templates", []):
            name = str(template.get("name") or "")
            if not name:
                continue
            row = rows[name]
            row["card_ids"].append(card["id"])
            meta = meta_effects.meta_from_template(template, card)
            if meta is None:
                row["classification"] = "unknown"
            elif row["classification"] != "unknown":
                row["classification"] = "fallback" if meta.get("fallback") else "explicit"
            v2 = meta_effects.meta_from_template_v2(template, card)
            row["v2_review_status"] = ("verified" if name in verified_names
                                        else v2["review_status"])
            for field, bucket in (("quantity", "quantity_null"),
                                  ("target", "target_null"),
                                  ("timing", "timing_null")):
                if v2[field] is None:
                    v2_gaps[bucket][name].append(card["id"])
            v2_kind = v2["classification_source"]
            if row["v2_classification"] != "unknown":
                if v2_kind == "unknown" or row["v2_classification"] is None:
                    row["v2_classification"] = v2_kind
                elif v2_kind == "fallback":
                    row["v2_classification"] = v2_kind
    counts = {kind: sum(row["classification"] == kind for row in rows.values())
              for kind in ("explicit", "fallback", "unknown")}
    v2_counts = {kind: sum(row["v2_classification"] == kind for row in rows.values())
                 for kind in ("explicit", "fallback", "unknown")}
    review_counts = {kind: sum(row["v2_review_status"] == kind for row in rows.values())
                     for kind in ("candidate", "unreviewed", "verified")}
    fallback_names = {name for name, row in rows.items()
                      if row["v2_classification"] == "fallback"}
    sim_sources = defaultdict(list)
    sim_root = ability_model.ROOT / "tools" / "sim"
    for path in sorted(sim_root.glob("*.py")):
        quoted = set(re.findall(r"['\"]([a-z][a-z0-9_]+)['\"]",
                                path.read_text(encoding="utf-8")))
        for name in quoted & fallback_names:
            sim_sources[name].append(path.name)
    model = ability_model.build()
    model_cards = model[0] if isinstance(model, tuple) else model
    unresolved = []
    for card in model_cards:
        if not card.get("unknown_templates"):
            continue
        source_card = cards_by_id[card["id"]]
        source_templates = {str(item.get("name")): item
                            for item in templates.get(card["id"], {}).get("templates", [])}
        candidate = {}
        for name in card["unknown_templates"]:
            template = source_templates.get(name)
            candidate[name] = (meta_effects.meta_from_template_v2(template, source_card)["classification_source"]
                               if template else "missing_template")
        unresolved.append({"id": card["id"], "templates": card["unknown_templates"],
                           "v2_classification": candidate,
                           "status": "unpriced_requires_main_model_rule"})
    field_gaps = {kind: {name: sorted(set(ids)) for name, ids in sorted(by_name.items())}
                  for kind, by_name in v2_gaps.items()}
    blockers = []
    if v2_counts["unknown"] > 5:
        blockers.append("unknown_templates_over_limit")
    if review_counts["verified"] != len(rows):
        blockers.append("semantic_rules_not_verified")
    if stale_reviews:
        blockers.append("stale_review_records")
    if field_gaps["target_null"]:
        blockers.append("target_semantics_incomplete")
    if field_gaps["timing_null"]:
        blockers.append("timing_semantics_incomplete")
    if unresolved:
        blockers.append("main_model_unknown_unresolved")
    compiler_drift = l1_compiler_drift()
    if compiler_drift:
        blockers.append("l1_compiler_snapshot_drift")
    still_active_retired = sorted(set(rows) & set(RETIRED_BASELINE_TEMPLATES))
    if still_active_retired:
        blockers.append("retired_template_still_active")
    post_baseline_active = sorted(set(rows) & POST_BASELINE_TEMPLATES)
    baseline_active = set(rows) - set(post_baseline_active)
    if len(baseline_active) + len(RETIRED_BASELINE_TEMPLATES) != BASELINE_TEMPLATES_TOTAL:
        blockers.append("baseline_template_accounting_drift")
    return {
        "schema": "kdiy.meta-audit/1",
        "templates_total": len(rows),
        "baseline_templates_total": BASELINE_TEMPLATES_TOTAL,
        "post_baseline_templates": post_baseline_active,
        "baseline_templates_accounted": len(baseline_active) + len(RETIRED_BASELINE_TEMPLATES),
        "retired_baseline_templates": RETIRED_BASELINE_TEMPLATES,
        "retired_template_still_active": still_active_retired,
        "counts": counts,
        "v2_counts": v2_counts,
        "v2_review_status_counts": review_counts,
        "review_manifest": str(REVIEW_MANIFEST.relative_to(ability_model.ROOT)),
        "stale_review_records": stale_reviews,
        "unknown_templates": {name: sorted(set(row["card_ids"]))
                              for name, row in sorted(rows.items())
                              if row["classification"] == "unknown"},
        "fallback_templates": sorted(name for name, row in rows.items()
                                     if row["classification"] == "fallback"),
        "v2_fallback_templates": sorted(name for name, row in rows.items()
                                        if row["v2_classification"] == "fallback"),
        "v2_fallback_sim_sources": {name: sim_sources.get(name, [])
                                    for name in sorted(fallback_names)},
        "v2_field_gaps": field_gaps,
        "main_model_unknown_cards": unresolved,
        "main_model_unknown_count": len(unresolved),
        "l1_compiler_drift_cards": compiler_drift,
        "l1_compiler_drift_count": len(compiler_drift),
        "m1_gate": {"passed": not blockers, "blockers": blockers},
    }


def catalog():
    """Reviewable per-template/per-variant snapshot; never changes live model data."""
    db_path = sorted(ability_model.ROOT.glob(ability_model.DB_GLOB))[0]
    cards = {card["id"]: card for card in ability_model.load_cards(db_path)}
    templates = ability_model.load_templates()
    grouped = defaultdict(dict)
    for card_id, facts in sorted(templates.items()):
        card = cards[card_id]
        for template in facts.get("templates") or []:
            name = str(template.get("name") or "")
            if not name:
                continue
            meta = meta_effects.meta_from_template_v2(template, card)
            meta.pop("card_id")
            signature = json.dumps(meta, ensure_ascii=False, sort_keys=True)
            variants = grouped[name]
            if signature not in variants:
                variants[signature] = {"meta": meta, "card_ids": [],
                                       "example_text": card.get("effect") or "",
                                       "example_assumption": template.get("assumption") or ""}
            variants[signature]["card_ids"].append(card_id)
    return {
        "schema": "kdiy.meta-catalog-candidate/2",
        "official_db_sha256": hashlib.sha256(db_path.read_bytes()).hexdigest(),
        "dossier_sha256": hashlib.sha256(ability_model.DOSSIER.read_bytes()).hexdigest(),
        "templates_total": len(grouped),
        "retired_baseline_templates": RETIRED_BASELINE_TEMPLATES,
        "templates": [{"name": name, "variants": list(grouped[name].values())}
                      for name in sorted(grouped)],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--catalog", action="store_true",
                        help="print staged v2 semantic catalog instead of audit")
    parser.add_argument("--check", action="store_true",
                        help="exit nonzero unless M1 acceptance conditions are met")
    parser.add_argument("--review-hashes", action="store_true",
                        help="print hashes that bind semantic reviews to current inputs")
    parser.add_argument("--template", help="limit --review-hashes to one template name")
    args = parser.parse_args(argv)
    if args.review_hashes:
        db_path = sorted(ability_model.ROOT.glob(ability_model.DB_GLOB))[0]
        hashes = review_hashes(ability_model.load_cards(db_path),
                               ability_model.load_templates())
        if args.template:
            print(hashes[args.template])
        else:
            print(json.dumps(hashes, ensure_ascii=False, indent=2))
        return 0
    if args.catalog:
        print(json.dumps(catalog(), ensure_ascii=False, indent=2))
        return 0
    report = audit()
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print("templates={templates_total} explicit={explicit} fallback={fallback} "
              "unknown={unknown} main_model_unknown_cards={main_model_unknown_count}".format(
                  **report, **report["counts"]))
        print("v2 explicit={explicit} fallback={fallback} unknown={unknown}".format(
            **report["v2_counts"]))
        for name, card_ids in report["unknown_templates"].items():
            print("UNKNOWN", name, len(card_ids))
    if args.check:
        print("M1_GATE_OK" if report["m1_gate"]["passed"] else
              "M1_GATE_NOT_READY " + ",".join(report["m1_gate"]["blockers"]))
        return 0 if report["m1_gate"]["passed"] else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
