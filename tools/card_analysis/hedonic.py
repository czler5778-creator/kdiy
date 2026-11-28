#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Hedonic 定价 v1：从 1646 张卡反推关键词/特效的“设计价格”。

- 单位：stats ≈ cost + type/nation + keyword + effect class → 系数反映为能力让出的身材；
- 指令/反制：cost ≈ effect class + keyword → 系数反映效果的 K 价格。
输出 platform/local/model-params.json，供 ability_model 融合。
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
DB_GLOB = "data/cards/official-*.sqlite3"
OCCUPANCY = ROOT / "platform/local/card-occupancy-v0.json"
OUT = ROOT / "platform/local/model-params.json"

UNIT_TYPES = ["infantry", "tank", "artillery", "fighter", "bomber"]
NATIONS = ["Germany", "USA", "Soviet", "Britain", "Japan", "France", "Italy", "Poland", "Finland", "Anzac", "Neutral"]
RARITIES = ["Standard", "Limited", "Special", "Elite"]


def load_cards():
    db = sorted(ROOT.glob(DB_GLOB))[0]
    con = sqlite3.connect("file:%s?mode=ro" % db.as_posix(), uri=True)
    rows = con.execute(
        "select card_id,name_zh,type,nation,deployment_cost,attack,defense,operation_cost,"
        "rarity,keywords from cards"
    ).fetchall()
    con.close()
    cards = {}
    for cid, name, ctype, nation, cost, attack, defense, op, rarity, kw in rows:
        try:
            keywords = json.loads(kw or "[]")
        except ValueError:
            keywords = []
        cards[cid] = {
            "id": cid, "type": ctype, "nation": nation, "cost": cost,
            "attack": attack or 0, "defense": defense or 0, "op": op or 0,
            "rarity": rarity, "keywords": [str(k).split(":", 1)[0] for k in keywords],
        }
    return cards


def load_occupancy():
    data = json.loads(OCCUPANCY.read_text(encoding="utf-8"))
    return {card["id"]: card for card in data.get("cards", [])}


def solve_ridge(X, y, ridge=1e-3):
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    if X.shape[0] < 3 or X.shape[1] == 0:
        return np.zeros(X.shape[1]), 0.0
    gram = X.T @ X + np.eye(X.shape[1]) * ridge
    coef = np.linalg.solve(gram, X.T @ y)
    pred = X @ coef
    ss_res = float(((y - pred) ** 2).sum())
    ss_tot = float(((y - y.mean()) ** 2).sum()) or 1.0
    return coef, 1.0 - ss_res / ss_tot


def build_matrix(cards, occupancy, rows, classes, keywords, target, is_unit):
    X = []
    y = []
    for cid in rows:
        card = cards[cid]
        occ = occupancy.get(cid) or {}
        feats = [1.0]
        if is_unit:
            feats += [float(card["cost"] or 0), float(card["cost"] or 0) ** 2, float(card["op"])]
        else:
            feats += [1.0 if card["type"] == "countermeasure" else 0.0]
        for ctype in UNIT_TYPES:
            feats.append(1.0 if card["type"] == ctype else 0.0)
        for nation in NATIONS:
            feats.append(1.0 if card["nation"] == nation else 0.0)
        kws = set(card["keywords"])
        for keyword in keywords:
            feats.append(1.0 if keyword in kws else 0.0)
        detail = occ.get("effects_detail") or []
        present = {item.get("class") for item in detail}
        for cls in classes:
            feats.append(1.0 if cls in present else 0.0)
        X.append(feats)
        if is_unit:
            y.append(float(card["attack"]) + float(card["defense"]) - 0.4 * float(card["op"]))
        else:
            y.append(float(card["cost"] or 0))
    return X, y


def main():
    cards = load_cards()
    occupancy = load_occupancy()
    base_ids = [cid for cid, occ in occupancy.items()
                if occ.get("form") == "base" and occ.get("chain_role") in ("normal", "research_base")]
    units = [cid for cid in base_ids if cards[cid]["type"] in UNIT_TYPES]
    orders = [cid for cid in base_ids if cards[cid]["type"] in ("order", "countermeasure")]
    classes = sorted({item.get("class") for occ in occupancy.values()
                      for item in (occ.get("effects_detail") or [])
                      if item.get("class") not in (None, "unknown", "text")})
    keywords = sorted({kw for cid in base_ids for kw in cards[cid]["keywords"]
                       if kw not in ("BecomesVeteran", "VeteranOf", "OnlySpawnable")})

    out = {"schema": "kdiy.model-params/1", "method": "hedonic-ols-v1",
           "units": {}, "orders": {}, "copy_limit": {"Standard": 4, "Limited": 3, "Special": 2, "Elite": 1},
           "slot_value": 1.5}

    for name, rows, is_unit in (("units", units, True), ("orders", orders, False)):
        X, y = build_matrix(cards, occupancy, rows, classes, keywords, name, is_unit)
        coef, r2 = solve_ridge(X, y)
        names = (["intercept", "cost", "cost2", "op"] if is_unit else ["intercept", "counter"])
        names += ["type:" + t for t in UNIT_TYPES] + ["nation:" + n for n in NATIONS]
        names += ["kw:" + k for k in keywords] + ["effect:" + c for c in classes]
        table = {key: round(float(value), 4) for key, value in zip(names, coef)}
        out[name] = {"n": len(rows), "r2": round(r2, 4), "coefficients": table}

    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("MODEL_PARAMS_OK units=%s r2=%s orders=%s r2=%s -> %s" % (
        out["units"]["n"], out["units"]["r2"], out["orders"]["n"], out["orders"]["r2"], OUT))


if __name__ == "__main__":
    main()
