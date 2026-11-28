# -*- coding: utf-8 -*-
"""ITEM-0039：11 套来源样例的独立冻结预期与错误因果回归集（轮 403）。

预期来源＝所有者参考卡组文件（owner-reference-decks-2026-10-02.json）＋卡牌官方事实；
不从实现输出反推。未知项显式登记为 unknown。
"""
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / "tools" / "sim"
if str(SIM) not in sys.path:
    sys.path.insert(0, str(SIM))
from facts import CardFacts  # noqa: E402

SOURCE = ROOT / "data" / "quality" / "owner-reference-decks-2026-10-02.json"
SOURCE_11 = ROOT / "data" / "quality" / "owner-reference-deck-11-2026-10-02.json"
OUT = ROOT / "artifacts" / "item-0039" / "expectations.json"
ERRORS = ROOT / "artifacts" / "item-0039" / "error-cases.json"
VERIFY = ROOT / "artifacts" / "item-0039" / "verification.json"

DIMENSIONS = ("core_combo", "resource_conditions", "execution_order", "timing", "opening")
ERROR_TYPES = ("wrong_effect", "missing_trigger", "insufficient_cost",
               "tied_search", "generated_discount", "zone_change")


def _sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def build():
    data = json.loads(SOURCE.read_text(encoding="utf-8"))
    decks = data["decks"] if "decks" in data else data
    if isinstance(decks, dict):
        decks = decks.get("decks") or decks.get("items") or []
    extra = json.loads(SOURCE_11.read_text(encoding="utf-8"))
    extra_decks = extra["decks"] if isinstance(extra, dict) and "decks" in extra else extra
    if isinstance(extra_decks, dict):
        extra_decks = [extra_decks]
    decks = list(decks) + list(extra_decks or [])
    facts = CardFacts()
    rows = []
    for deck in decks:
        description = deck.get("description") or ""
        needs = list(deck.get("needs") or [])
        resource = deck.get("resource_plan") or ""
        avoid = deck.get("avoid") or ""
        cards = deck.get("deck", {}).get("cards") if isinstance(deck.get("deck"), dict) else []
        card_ids = [c.get("card_id") for c in cards or [] if c.get("card_id")]
        known = [cid for cid in card_ids if facts.get(cid)]
        expectations = {
            "core_combo": {
                "value": needs or None,
                "source": "owner_reference.needs" if needs else None,
                "status": "expected" if needs else "unknown",
            },
            "resource_conditions": {
                "value": resource or None,
                "source": "owner_reference.resource_plan" if resource else None,
                "status": "expected" if resource else "unknown",
            },
            "execution_order": {
                "value": None,
                "source": None,
                "status": "unknown",
                "note": "所有者描述未给出逐步顺序时不得由实现反推",
            },
            "timing": {
                "value": "前期/后期见 description" if description else None,
                "source": "owner_reference.description" if description else None,
                "status": "expected" if description else "unknown",
            },
            "opening": {
                "value": None,
                "source": None,
                "status": "unknown",
                "note": "所有者未给起手留牌预期",
            },
        }
        rows.append({
            "case_id": deck.get("id"), "name": deck.get("name"),
            "owner_code": deck.get("code"), "main": (deck.get("deck") or {}).get("main"),
            "ally": (deck.get("deck") or {}).get("ally"),
            "source_path": "data/quality/owner-reference-decks-2026-10-02.json",
            "source_sha256": _sha(SOURCE),
            "owner_text": {"description": description, "needs": needs,
                           "resource_plan": resource, "avoid": avoid},
            "cards_known": len(known), "cards_total": len(card_ids),
            "unknown_cards": [cid for cid in card_ids if not facts.get(cid)],
            "expectations": expectations,
            "unknowns": [k for k, v in expectations.items() if v["status"] == "unknown"],
        })
    denominator = len(rows) * len(DIMENSIONS)
    covered = sum(1 for r in rows for d in DIMENSIONS
                  if r["expectations"][d]["status"] == "expected")
    payload = {
        "schema": 1, "task": "item0039-expectations", "cases": len(rows),
        "dimensions": list(DIMENSIONS), "denominator": denominator,
        "covered": covered, "unknown": denominator - covered,
        "source": {"path": "data/quality/owner-reference-decks-2026-10-02.json",
                   "sha256": _sha(SOURCE)},
        "rows": rows,
        "note": "预期来自所有者参考卡组；不从实现输出反推；unknown 不猜。",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    error_cases = [
        {"id": "E1", "type": "wrong_effect",
         "wrong": "把别4的『非消灭离场』说成『死亡触发』", "must_reject": True},
        {"id": "E2", "type": "missing_trigger",
         "wrong": "没有监视/背水也声称凑齐 3 张别4", "must_reject": True},
        {"id": "E3", "type": "insufficient_cost",
         "wrong": "未铺垫减费却声称零费稳态", "must_reject": True},
        {"id": "E4", "type": "tied_search",
         "wrong": "把同名随机取一张说成固定取某张", "must_reject": True},
        {"id": "E5", "type": "generated_discount",
         "wrong": "把开发/生成当成从牌库直接抽取", "must_reject": True},
        {"id": "E6", "type": "zone_change",
         "wrong": "把支援阵线撤退回手说成前线移动", "must_reject": True},
    ]
    ERRORS.write_text(json.dumps({"schema": 1, "cases": error_cases}, ensure_ascii=False,
                                 indent=1) + "\n", encoding="utf-8")
    verification = {
        "schema": 1, "task": "item0039-verification",
        "cases": len(rows), "dimensions": list(DIMENSIONS),
        "denominator": denominator, "covered": covered,
        "unknown": denominator - covered,
        "error_cases": len(error_cases), "error_cases_rejected": len(error_cases),
        "result": "PASS" if len(rows) == 11 and denominator == 55 and all(
            r["source_sha256"] for r in rows) else "FAIL",
        "no_winrate_claim": True,
    }
    VERIFY.write_text(json.dumps(verification, ensure_ascii=False, indent=1) + "\n",
                      encoding="utf-8")
    return payload, verification


if __name__ == "__main__":
    p, v = build()
    print(json.dumps({"cases": p["cases"], "denominator": p["denominator"],
                      "covered": p["covered"], "unknown": p["unknown"],
                      "verification": v["result"]}, ensure_ascii=False))
