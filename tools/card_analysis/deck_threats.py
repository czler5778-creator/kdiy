# -*- coding: utf-8 -*-
"""威胁覆盖矩阵（P2，启发式）。

只根据卡文关键词 + 主角色做“有没有看见答案”的清单，
不声称规则上一定能回答某个威胁。
"""
from __future__ import annotations

import re

THREATS = {
    "ground": {"label": "地面单位", "tokens": ()},
    "air": {"label": "空军/轰炸", "tokens": ("空军", "战斗机", "轰炸机", "飞机")},
    "order": {"label": "指令/反制", "tokens": ("指令", "反制")},
    "wide": {"label": "铺场/宽场", "tokens": ("所有", "相邻", "群体", "随机")},
    "heavy": {"label": "重甲/高防", "tokens": ("重甲", "护甲", "高防")},
    "counter": {"label": "反制", "tokens": ("反制",)},
}


def _names(cards):
    return [{"card_id": card.get("card_id") or card.get("id"),
             "name": card.get("name"), "count": int(card.get("count") or 1)}
            for card in cards]


_UNIT = r"(?:单位|目标|陆军|步兵|坦克|空军)"
_DAMAGE = re.compile(r"对(?P<target>[^，,。；;]{0,36}?" + _UNIT +
                     r")[^，,。；;]{0,10}?造成(?P<amount>[^，,。；;]{0,36}?)伤害")
_CONTROL = re.compile(r"(?P<verb>消灭|压制|使|将)(?P<target>[^，,。；;]{0,36}?" + _UNIT +
                      r")(?P<tail>[^，,。；;]{0,16})")


def _unit_answer_clauses(text):
    """Find actual unit actions; a role or a combat modifier is insufficient."""
    out = []
    for clause in re.split(r"[。；;]", str(text or "")):
        for match in _DAMAGE.finditer(clause):
            target = match.group("target")
            amount = match.group("amount")
            if ("友方" in target or "本单位" in target) and "敌方" not in target:
                continue
            if "双倍" in amount or "翻倍" in amount or "至多" in amount:
                continue
            out.append(clause)
            break
        else:
            for match in _CONTROL.finditer(clause):
                target, verb, tail = match.group("target", "verb", "tail")
                if ("友方" in target or "本单位" in target) and "敌方" not in target:
                    continue
                if verb in ("使", "将") and not any(
                        action in tail for action in ("撤退", "返回手牌", "消灭", "压制")):
                    continue
                if verb in ("消灭", "压制") and tail.lstrip().startswith(("后", "时")):
                    continue
                out.append(clause)
                break
    return out


def _unit_answer(text):
    return bool(_unit_answer_clauses(text))


def build(cards):
    cards = list(cards or [])
    removal = [card for card in cards if card.get("primary_role") == "removal"
               and _unit_answer(card.get("effect"))]
    answers = {key: [] for key in THREATS}
    for card in removal:
        text = "。".join(_unit_answer_clauses(card.get("effect")))
        answers["ground"].append(card)
        for key, meta in THREATS.items():
            if key == "ground":
                continue
            if any(token in text for token in meta["tokens"]):
                answers[key].append(card)
    # 反制/干扰卡只作为“指令/反制”的候选，不冒充硬解
    for card in cards:
        if card.get("primary_role") in ("denial", "flex"):
            text = str(card.get("effect") or "")
            if any(token in text for token in ("指令", "反制")):
                answers["order"].append(card)
                answers["counter"].append(card)

    matrix = []
    for key, meta in THREATS.items():
        rows = answers[key]
        if rows:
            status = "有候选答案"
        else:
            status = "未识别"
        matrix.append({
            "threat": key,
            "label": meta["label"],
            "status": status,
            "count": sum(item.get("count") or 1 for item in rows),
            "answers": _names(rows[:5]),
        })
    return {
        "matrix": matrix,
        "confidence": "low",
        "note": "按明确单位/敌方目标动作筛候选；未做完整规则与局面合法性验证，未识别不等于无解",
    }
