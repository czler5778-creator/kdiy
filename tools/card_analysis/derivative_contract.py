# -*- coding: utf-8 -*-
"""G5.1 derivative contract audit.

Every derivative event must be representable by the model without guessing:
- known kind;
- explicit resolution;
- resolvable output candidates, or an explicit state-required refusal;
- output text OR vanilla stats (tokens may legitimately have empty text);
- forecast variants have a utility result or an explicit unpriced reason.
"""
from __future__ import annotations

from collections import Counter

from tools.card_analysis import context_value

KNOWN_KINDS = {
    "add_named", "transform", "shuffle_or_add_deck", "develop_catalog",
    "state_dependent_copy_or_develop", "forecast", "random_add",
    "develop_named_pool", "copy_self", "develop_counted", "granted_develop",
}
STATE_RESOLUTIONS = {"state_required", "ambiguous_refused", "delivery_conflict",
                     "unresolved"}
EXPLICIT_UNRESOLVED = {"missing", "unresolved"}


def _card(records, generated, card_id):
    return records.get(card_id) or generated.get(card_id) or {}


def audit(records=None, generated=None):
    if records is None or generated is None:
        records, generated = context_value.load()
    violations = []
    warnings = []
    kinds = Counter()
    for source_id, record in records.items():
        for index, event in enumerate((record.get("derivatives") or {}).get("events") or []):
            kind = event.get("kind")
            kinds[kind] += 1
            ref = {"source": source_id, "index": index, "kind": kind,
                   "output": event.get("output_name")}
            if kind not in KNOWN_KINDS:
                violations.append({**ref, "reason": "unknown_kind"})
                continue
            resolution = event.get("resolution")
            if not resolution:
                violations.append({**ref, "reason": "missing_resolution"})
                continue
            candidates = list(event.get("candidate_ids") or [])
            resolved = event.get("resolved_id")
            if kind == "forecast":
                if not candidates:
                    violations.append({**ref, "reason": "forecast_without_candidates"})
                    continue
                for candidate_id in candidates:
                    variant = generated.get(candidate_id)
                    if not variant:
                        violations.append({**ref, "reason": "forecast_candidate_missing",
                                           "candidate": candidate_id})
                        continue
                    utility = context_value.weather_utility(variant)
                    if utility.get("value") is None and not utility.get("unpriced_reason"):
                        violations.append({**ref, "reason": "forecast_utility_silent_null",
                                           "candidate": candidate_id})
                continue
            if resolution in EXPLICIT_UNRESOLVED:
                if not event.get("output_name"):
                    violations.append({**ref, "reason": "unresolved_without_output_name"})
                else:
                    warnings.append({**ref, "reason": "explicit_unresolved"})
                continue
            if resolution in STATE_RESOLUTIONS:
                if resolution == "state_required" and not candidates and not event.get("state_source"):
                    violations.append({**ref, "reason": "state_required_without_source"})
                continue
            if not candidates and not resolved:
                violations.append({**ref, "reason": "no_output_candidates"})
                continue
            output_ids = set(candidates)
            if resolved:
                output_ids.add(resolved)
            for output_id in output_ids:
                card = _card(records, generated, output_id)
                if not card:
                    violations.append({**ref, "reason": "output_card_missing",
                                       "candidate": output_id})
                    continue
                text = str(card.get("effect") or card.get("text") or "").strip()
                vanilla = card.get("attack") is not None and card.get("defense") is not None
                if not text and not vanilla:
                    violations.append({**ref, "reason": "output_without_text_or_stats",
                                       "candidate": output_id})
            if kind == "develop_named_pool" and event.get("missing_names"):
                violations.append({**ref, "reason": "named_pool_missing_names",
                                   "missing": event.get("missing_names")})
    return {"ok": not violations, "events": sum(kinds.values()),
            "kinds": dict(sorted(kinds.items())),
            "warnings": warnings, "violations": violations}


def main():
    report = audit()
    print("DERIVATIVE_CONTRACT_%s events=%d kinds=%s violations=%d"
          % ("PASS" if report["ok"] else "FAIL", report["events"],
             report["kinds"], len(report["violations"])))
    for item in report["violations"][:20]:
        print(item)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
