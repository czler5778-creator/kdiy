# -*- coding: utf-8 -*-
"""卡组包 enabler/payoff 图（P1b，启发式）。

只读 DeckReview 已算出的卡牌摘要/主角色/卡文，不依赖 Codex 的模板内部字段。
目的：把“有多少张”升级成“这个包有没有开牌 + 收益”。
"""
from __future__ import annotations

WEATHER_FORECAST = ("预报",)
WEATHER_PAYOFF = ("天气牌", "晴天", "降雨", "风暴")


def _entry(card):
    return {"card_id": card.get("card_id") or card.get("id"),
            "name": card.get("name"), "count": int(card.get("count") or 1),
            "cost": card.get("cost")}


def _by_text(cards, tokens):
    return [card for card in cards if any(token in str(card.get("effect") or "") for token in tokens)]


def _by_primary(cards, role):
    return [card for card in cards if card.get("primary_role") == role]


def _is_ramp(card):
    """A card is a ramp enabler if it adds a command-point slot.

    ``primary_role`` is a single slot and often picks defense/draw first
    (e.g. nzans=defense, the_anzac_spirit=draw), so relying on it alone reports
    a false "ramp package incomplete". This checks the card text for an explicit
    slot gain as well.
    """
    text = str(card.get("effect") or "")
    roles = card.get("roles") or []
    return (card.get("primary_role") == "ramp"
            or "ramp" in roles
            or ("指挥点槽" in text and any(token in text for token in ("获得", "额外"))))


def _status(enablers, payoffs):
    if enablers and payoffs:
        return "完整"
    if enablers or payoffs:
        return "不完整"
    return "缺失"


def build(cards):
    cards = list(cards or [])
    graph = []

    forecast = _by_text(cards, WEATHER_FORECAST)
    payoff = _by_text(cards, WEATHER_PAYOFF)
    graph.append({
        "axis": "weather", "label": "天气/预报",
        "status": ("待估值" if forecast else "不完整" if payoff else "缺失"),
        "enablers": [_entry(card) for card in forecast],
        "payoffs": [_entry(card) for card in payoff],
        "note": "预报生成的天气牌本身有效果；具体收益需按变体、目标与使用机会核算",
    })

    buff = _by_primary(cards, "buff")
    wide = _by_primary(cards, "generation")
    graph.append({
        "axis": "buff_wide", "label": "增益/宽场",
        "status": _status(buff, wide),
        "enablers": [_entry(card) for card in buff],
        "payoffs": [_entry(card) for card in wide],
        "note": "增益需要足够单位/铺场兑现",
    })

    ramp = [card for card in cards if _is_ramp(card)]
    high = [card for card in cards if isinstance(card.get("cost"), int) and card["cost"] >= 6]
    graph.append({
        "axis": "ramp_high", "label": "跳费/高费",
        "status": _status(ramp, high),
        "enablers": [_entry(card) for card in ramp],
        "payoffs": [_entry(card) for card in high],
        "note": "跳费需要有值得提前打出的高费牌",
    })

    draw = _by_primary(cards, "draw")
    key = sorted(cards, key=lambda card: float(card.get("deck_value") or 0), reverse=True)[:4]
    graph.append({
        "axis": "draw_key", "label": "补牌/关键卡",
        "status": _status(draw, key),
        "enablers": [_entry(card) for card in draw],
        "payoffs": [_entry(card) for card in key],
        "note": "补牌需要可兑现的关键卡；不是越多越好",
    })

    research = [card for card in cards
                if float(card.get("access_tax") or 0) > 0
                or (card.get("chain_role") or "normal") != "normal"]
    graph.append({
        "axis": "research", "label": "研发/衍生",
        "status": "有额外成本" if research else "无",
        "enablers": [_entry(card) for card in research],
        "payoffs": [],
        "note": "研发链按有效费用计入额外获取成本",
    })
    return graph
