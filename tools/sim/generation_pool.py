# -*- coding: utf-8 -*-
"""LAYER：生成/检索池口径（collectible only）与证据（轮 390）。

口径：随机生成/开发/检索池只取 `collectible=true` 的卡；非收集卡（OnlySpawnable/晋升/衍生）
只能由牌文显式生成，不进入随机池。依据：R46“构筑之外”、官方卡池 collectible 标记；
该口径不是所有者逐字裁定（证据级 C），但已固定并可测试，不再作为“未知”。
"""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
POLICY = ROOT / "data" / "mechanics" / "generation-pool-policy.json"


def load_policy():
    return json.loads(POLICY.read_text(encoding="utf-8"))


def pool(facts, *, factions=None, types=None, cost_le=None):
    factions = set(factions or ())
    types = set(types or ())
    out = []
    for card_id, row in facts.catalog.cards.items():
        if not row.get("collectible"):
            continue
        if factions and row.get("faction") not in factions:
            continue
        if types and row.get("type") not in types:
            continue
        if cost_le is not None and not (type(row.get("cost")) is int
                                        and row["cost"] <= cost_le):
            continue
        out.append(card_id)
    return sorted(out)


def excluded_noncollectible(facts):
    return sorted(card_id for card_id, row in facts.catalog.cards.items()
                  if not row.get("collectible"))


if __name__ == "__main__":
    from facts import CardFacts
    facts = CardFacts()
    excluded = excluded_noncollectible(facts)
    print("policy:", load_policy()["policy"], "| pool:", len(pool(facts)),
          "| excluded:", len(excluded))
