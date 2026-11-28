"""L1 回填：**行动花费（operation cost）** —— 官方 sqlite 有列，但 release JSON 没有该字段。

背景（2026-10-20）：`facts.get(...)['operation_cost']` 原先**全部 1646 张为 None**
（`engine.Catalog.official_details` 读 `raw_json['operationCost']`，而官方快照 JSON 无此键）。
官方 sqlite `cards` 表**有 `operation_cost` 列**（单位卡 0–4；指令/反制为 NULL）。
本模块只读该列，供 `facts.CardFacts.get` 回填，不改 sqlite、不改 release 快照。
"""
import json
import pathlib
import sqlite3

ROOT = pathlib.Path(__file__).resolve().parents[2]
_VERIFICATION = ROOT / 'artifacts' / 'item-0003' / 'official-verification.json'
_CACHE = None


def _database_path():
    report = json.loads(_VERIFICATION.read_text(encoding='utf-8'))
    return ROOT / report['database']


def _load():
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    costs = {}
    try:
        db = _database_path()
        if db.exists():
            uri = 'file:%s?mode=ro' % db.as_posix()
            with sqlite3.connect(uri, uri=True) as con:
                for card_id, cost in con.execute('select card_id, operation_cost from cards'):
                    if cost is not None:
                        costs[card_id] = int(cost)
    except Exception:                                        # noqa: BLE001
        costs = {}
    _CACHE = costs
    return _CACHE


def cost_for(card_id):
    return _load().get(card_id)


def known_cards():
    return len(_load())
