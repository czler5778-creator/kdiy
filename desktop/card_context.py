# -*- coding: utf-8 -*-
"""把卡牌档案（模板 + 实测 + 覆盖）拼成给 AI 的只读上下文。

不 import 模拟器（只读 JSON），避免拖慢会话；档案由 tools/card_analysis 维护。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "platform" / "local" / "card-dossiers.json"


def _load():
    try:
        data = json.loads(STORE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data.get("cards", {}) if isinstance(data, dict) else {}


def _live(record, kind):
    for rev in reversed((record or {}).get("revisions", [])):
        if rev.get("kind") == kind and not rev.get("stale"):
            return rev
    return None


def _lines(card_id, record):
    facts = record or {}
    name = facts.get("name") or card_id
    depth = facts.get("depth") or "L0"
    parts = ["%s（%s，深度 %s）" % (name, card_id, depth)]
    compile_rev = _live(record, "compile")
    if compile_rev:
        cf = compile_rev.get("facts") or {}
        templates = cf.get("templates") or []
        parts.append("模板=" + ("、".join(templates) if templates else "无")
                     + "（覆盖=" + str(cf.get("coverage") or "?") + "）")
    probe_rev = _live(record, "probe")
    if probe_rev:
        pf = probe_rev.get("facts") or {}
        if pf.get("ok"):
            parts.append("实测=" + str(pf.get("summary") or "有事件"))
        else:
            parts.append("实测=未执行（" + str(pf.get("reason") or "原因未知") + "）")
        missing = pf.get("not_exercised") or []
        if missing:
            parts.append("未覆盖=" + "、".join(missing))
    else:
        parts.append("实测=无（只按模板/卡文）")
    return "；".join(parts)


def digest(text, limit=6):
    """按消息里出现的卡名/id 返回档案摘要（只读、最多 limit 张）。"""
    cards = _load()
    if not cards:
        return []
    low = str(text or "").lower()
    hits = []
    for card_id, record in cards.items():
        name = str((record or {}).get("name") or "")
        if not name:
            continue
        if (len(name) >= 2 and name in text) or card_id.lower() in low:
            hits.append((len(name), card_id))
    hits.sort(reverse=True)
    out = []
    seen = set()
    for _, card_id in hits[:limit]:
        if card_id in seen:
            continue
        seen.add(card_id)
        out.append(_lines(card_id, cards[card_id]))
    return out


def prompt_block(text):
    lines = digest(text)
    if not lines:
        return ""
    return ("## 卡牌档案（模板 + 实测 + 覆盖）\n"
            + "\n".join("- " + line for line in lines)
            + "\n规则：有「实测=」的按实测说；只有模板的说明「按模板/卡文，未实测」；"
              "「未覆盖」的分支要如实说没验证，不要编造。")
