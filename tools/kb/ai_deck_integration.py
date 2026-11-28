# -*- coding: utf-8 -*-
"""W-26：组卡/评卡 AI 接入（CKB 能力＋组合证据，强制证据级别）。

不调用 LLM：给出确定性的“可引用上下文/回答模板”，任何建议必须带 card_id、capability_level、
evidence_grade；无证据时明确返回。
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
KB = ROOT / "tools" / "kb"
SIM = ROOT / "tools" / "sim"
for path in (KB, SIM):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
import ai_protocol  # noqa: E402
import ckb_query  # noqa: E402
import deck_sim  # noqa: E402


def _deck_cards(code, mode):
    payload = deck_sim._parse(code, mode)
    return payload, payload["deck"]


def deck_context(code, mode="standard"):
    payload, deck = _deck_cards(code, mode)
    cards, citations, seen = [], [], set()
    for entry in deck["cards"]:
        cap = ckb_query.card_capability(entry["card_id"])
        if cap.get("status") != "ok":
            cards.append({"card_id": entry["card_id"], "count": entry["count"],
                          "capability_level": None, "evidence_grade": None})
            continue
        cards.append({
            "card_id": entry["card_id"], "count": entry["count"],
            "name": cap["card"].get("name_zh"), "roles": cap.get("roles") or [],
            "template": cap.get("template"),
            "capability_level": cap.get("capability_level"),
            "evidence_grade": cap.get("evidence_grade"),
        })
        for ev in cap.get("evidence") or []:
            key = (ev.get("path"), ev.get("sha256"))
            if key not in seen:
                seen.add(key)
                citations.append(ev)
    combos = []
    for entry in deck["cards"]:
        result = ckb_query.combos_with(entry["card_id"])
        if result.get("status") != "ok":
            continue
        for combo in result["combos"]:
            if combo["combo_id"] in [c["combo_id"] for c in combos]:
                continue
            combos.append(combo)
            for ev in result.get("evidence") or []:
                key = (ev.get("path"), ev.get("sha256"))
                if key not in seen:
                    seen.add(key)
                    citations.append(ev)
    levels = [c["capability_level"] for c in cards if c.get("capability_level")]
    return {
        "status": "ok", "op": "deck_context", "mode": mode,
        "deck": {"main": deck.get("main"), "ally": deck.get("ally"),
                 "hq": deck.get("hq"), "cards": deck["cards"]},
        "cards": cards, "combos": combos,
        "capability_level": "L3" if combos else ("L1" if levels else "L0"),
        "evidence_grade": "B" if combos else ("A" if levels else None),
        "citations": citations,
        "notes": ["卡能力来自 CKB（L 级/证据级）；组合仅当 CKB 有已验证条目时给出",
                  "不推导胜率；结构/组合证据不等同棋力"],
    }


def answer_deck_question(code, question, mode="standard"):
    answer = ai_protocol.answer_question(question)
    context = deck_context(code, mode)
    involved = [c for c in context["cards"]
                if c.get("card_id") in json.dumps(answer.get("raw") or {}, ensure_ascii=False)]
    text = answer["answer"]
    if not answer["refused"] and context["combos"]:
        text += "；本卡组包含已验证组合：%s" % "、".join(
            c["combo_id"] for c in context["combos"])
    citations = list(answer.get("citations") or []) + list(context.get("citations") or [])
    seen, merged = set(), []
    for row in citations:
        key = (row.get("path"), row.get("sha256"))
        if key not in seen:
            seen.add(key)
            merged.append(row)
    return {
        "answer": text,
        "citations": merged,
        "capability_level": answer.get("capability_level") or context.get("capability_level"),
        "evidence_grade": answer.get("evidence_grade") or context.get("evidence_grade"),
        "refused": bool(answer.get("refused")),
        "deck_cards": [{"card_id": c["card_id"], "level": c.get("capability_level"),
                        "grade": c.get("evidence_grade")} for c in context["cards"]],
        "combos": [c["combo_id"] for c in context["combos"]],
    }


def answer_deck_review(code, mode="standard", goal=""):
    context = deck_context(code, mode)
    roles = {}
    for card in context["cards"]:
        for role in card.get("roles") or []:
            roles.setdefault(role, []).append(card["card_id"])
    citations = context.get("citations") or []
    text = ("卡组结构证据：主国 %s／盟国 %s；角色分布：%s；已验证组合：%s。"
            % (context["deck"].get("main"), context["deck"].get("ally"),
               "；".join("%s=%d" % (k, len(v)) for k, v in sorted(roles.items())) or "无",
               "、".join(c["combo_id"] for c in context["combos"]) or "无"))
    if goal:
        text += "；目标：%s" % goal
    text += "。以上为 CKB 结构/组合证据（不推导胜率）。"
    return {"answer": text, "citations": citations,
            "capability_level": context.get("capability_level"),
            "evidence_grade": context.get("evidence_grade"),
            "refused": context.get("status") != "ok",
            "cards": [{"card_id": c["card_id"], "level": c.get("capability_level"),
                       "grade": c.get("evidence_grade")} for c in context["cards"]]}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--code", required=True)
    parser.add_argument("--mode", default="standard")
    parser.add_argument("--question", default="")
    args = parser.parse_args()
    if args.question:
        out = answer_deck_question(args.code, args.question, args.mode)
    else:
        out = deck_context(args.code, args.mode)
    print(json.dumps(out, ensure_ascii=False, indent=1)[:4000])
