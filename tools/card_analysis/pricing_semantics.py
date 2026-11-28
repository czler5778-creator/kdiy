"""Small source-text guards shared by the v0 price and meta-effect views.

These guards only decide whether an already recognized effect is a duplicate
or a cost benefit/drawback. They do not assign a calibrated magnitude.
"""

from __future__ import annotations

import re


COST_DELTA_TEMPLATES = frozenset({
    "cost_delta", "action_cost_delta", "hand_cost_delta", "in_hand_cost_delta",
})

_GRANTED_KEYWORDS = r"闪击|守护|烟幕|伏击|狂热|冲击|动员|收缴"


def keyword_grant_evidence(text: str) -> bool:
    """A keyword after '若具有' or '不具有' is a condition, not a grant."""
    source = str(text or "")
    for match in re.finditer(r"(?:使其具有|获得|具有)\s*(?:" + _GRANTED_KEYWORDS + r")", source):
        before = source[:match.start()].rstrip()
        if before.endswith(("若", "不")):
            continue
        return True
    return False


def _buff_value(item: dict, text: str) -> float | None:
    value = item.get("value")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    pair = re.search(r"\+(\d+)\s*[+＋]\s*(\d+)", text)
    if pair:
        return float(pair.group(1)) + float(pair.group(2))
    single = re.search(r"\+(\d+)(?!\s*[+＋])", text)
    return float(single.group(1)) if single else None


def temporary_buff_overlap(template: dict, templates: list[dict], text: str) -> str | None:
    """Return the other template if one temporary stat change was matched twice."""
    if template.get("name") != "temporary_buff" or "直到回合结束" not in text:
        return None
    # Multiple independent +A/+D clauses cannot safely be merged by value.
    if len(re.findall(r"\+\d+(?:\s*[+＋]\s*\d+)?", text)) != 1:
        return None
    value = _buff_value(template, text)
    if value is None:
        return None
    for other_name in ("self_buff", "attack_delta"):
        for other in templates:
            if other.get("name") == other_name and _buff_value(other, text) == value:
                return other_name
    return None


def cost_benefit(value: float, text: str) -> tuple[float, str] | None:
    """Signed cost change in own-value units; enemy surcharge is a benefit."""
    for clause in re.split(r"[。；;]", str(text or "")):
        segments = re.split(r"[，,]", clause)
        for index, segment in enumerate(segments):
            for match in re.finditer(r"([+-])\s*(\d+)\s*(?:行动)?花费", segment):
                if float(match.group(2)) != abs(value):
                    continue
                before = segment[:match.start()]
                # A condition mentioning the enemy is not the cost target.
                enemy = "敌方" in before and "友方" not in before
                if not enemy and "使其" in before and index:
                    previous = segments[index - 1]
                    enemy = "敌方" in previous and "友方" not in previous
                change = float(match.group(2)) * (1 if match.group(1) == "+" else -1)
                return (change if enemy else -change), ("enemy" if enemy else "own_or_friendly")
    return None
