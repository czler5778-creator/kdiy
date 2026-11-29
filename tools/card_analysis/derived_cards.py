"""Build the version-bound candidate catalogue for derivative review (G1).

This is an identity and provenance table, not a valuation. Dynamic pools keep
their unresolved reason; no game-state candidate is invented.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from tools.sim import weather_cards


ROOT = Path(__file__).resolve().parents[2]
OCCUPANCY = ROOT / "platform/local/card-occupancy-v0.json"
WEATHER_SOURCE = ROOT / "tools/sim/weather_cards.py"
WEATHER_EFFECTS = ROOT / "tools/sim/weather_effects.py"
OUTPUT = ROOT / "platform/local/derived-cards-v1.json"


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _weather_plans():
    """Read literal execution plans without importing the simulator runtime."""
    tree = ast.parse(WEATHER_EFFECTS.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "VARIANTS"
            for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise ValueError("weather simulator plans not found")


def build():
    occupancy = json.loads(OCCUPANCY.read_text(encoding="utf-8"))["cards"]
    official_db = sorted(ROOT.glob("data/cards/official-*.sqlite3"))
    if len(official_db) != 1:
        raise ValueError("expected one active official card database")
    official_db_rel = official_db[0].relative_to(ROOT).as_posix()
    official = {card["id"]: card for card in occupancy}
    weather = {card["id"]: card for card in weather_cards.all_weather_cards()}
    weather_plans = _weather_plans()
    if set(weather_plans) != set(weather):
        raise ValueError("weather simulator plan does not cover exactly 27 variants")
    if len(weather) != 27 or set(weather) & set(official):
        raise ValueError("weather catalogue count or identity changed")

    sources = defaultdict(list)
    events = []
    for card in occupancy:
        for number, event in enumerate((card.get("derivatives") or {}).get("events") or []):
            ids = list(dict.fromkeys(event.get("candidate_ids") or []))
            missing = sorted(set(ids) - set(official) - set(weather))
            if missing:
                raise ValueError(f"{card['id']} event {number}: unknown ids {missing[:8]}")
            ref = {"source_card_id": card["id"], "event_index": number,
                   "kind": event["kind"]}
            for candidate_id in ids:
                sources[candidate_id].append(ref)
            unresolved = ("state_required" if event["resolution"] == "state_required"
                          else "named_target_missing" if event["resolution"] == "missing"
                          else "candidate_pool_empty" if not ids else None)
            events.append({**ref, "resolution": event["resolution"],
                           "candidate_ids": ids, "candidate_count": len(ids),
                           "unresolved_reason": unresolved,
                           "state_source": event.get("state_source"),
                           "output_name": event.get("output_name")})

    cards = {}
    for card_id in sorted(set(sources) | set(weather)):
        refs = sorted(sources[card_id], key=lambda r: (r["source_card_id"], r["event_index"]))
        if card_id in weather:
            card = weather[card_id]
            text = card["effect"]
            cards[card_id] = {
                "card_id": card_id, "name": card["name"], "cost": card["cost"],
                "type": card["type"], "nation": card["faction"], "text": text,
                "effects": {"text": text, "components": [weather_plans[card_id]],
                            "status": "simulator_plan_unpriced"},
                "source": {"kind": "weather_variant", "path": "tools/sim/weather_cards.py",
                           "execution_path": "tools/sim/weather_effects.py",
                           "direction": card["direction"], "tier": card["tier"],
                           "variant": card["variant"], "generated_by": refs},
            }
        else:
            card = official[card_id]
            text = card.get("effect") or ""
            cards[card_id] = {
                "card_id": card_id, "name": card["name"],
                "cost": card.get("printed_cost", card.get("cost")),
                "type": card["type"], "nation": card["nation"], "text": text,
                "effects": {"text": text, "components": card.get("effects_detail") or [],
                            "status": "existing_uncalibrated_prior"},
                "source": {"kind": "official_card", "path": official_db_rel,
                           "analysis_path": "platform/local/card-occupancy-v0.json",
                           "generated_by": refs},
            }

    if any(not row["source"]["generated_by"] for row in cards.values()):
        raise ValueError("candidate without a source event")
    return {
        "schema": "kdiy.derived-cards/1",
        "scope": "candidate identity and effect text; no derivative valuation",
        "inputs_sha256": {official_db_rel: _sha(official_db[0]),
                          "platform/local/card-occupancy-v0.json": _sha(OCCUPANCY),
                          "tools/sim/weather_cards.py": _sha(WEATHER_SOURCE),
                          "tools/sim/weather_effects.py": _sha(WEATHER_EFFECTS)},
        "counts": {"source_cards": len({e["source_card_id"] for e in events}),
                   "events": len(events), "candidate_cards": len(cards),
                   "weather_variants": len(weather),
                   "unresolved_events": sum(e["unresolved_reason"] is not None for e in events)},
        "cards": cards, "events": events,
    }


def encoded():
    return (json.dumps(build(), ensure_ascii=False, indent=1) + "\n").encode("utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description="G1 衍生候选卡表：默认仅预览")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    raw = encoded()
    counts = json.loads(raw)["counts"]
    if args.write:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_bytes(raw)
    elif args.check:
        if not OUTPUT.exists() or OUTPUT.read_bytes() != raw:
            raise SystemExit("DERIVED_CARDS_STALE")
    print("DERIVED_CARDS_%s %s" % ("WROTE" if args.write else "PASS" if args.check else "PREVIEW", counts))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
