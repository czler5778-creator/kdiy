# -*- coding: utf-8 -*-
"""裁定台账 ↔ CKB（卡片知识库）桥。

关系（回答「与 CKB 的关系」）：
  · CKB 记录**官方事实与语义**（牌文→子句原子→证据等级），回答"这张牌本来是什么/官方怎么写"；
  · 裁定台账记录**所有者对歧义口径的裁决**，回答"官方没写清、或写法有歧义时按什么算"；
  · 两者在 CKB 里是一等公民：每条解读（子句/机制绑定）必须能引用 `official_text` 或 `ruling_ref`，
    否则就是"无依据解释"（C 级证据），CKB 不得把它当已解释；
  · 本桥生成 `data/rules/ckb-ruling-bindings.json`：每条裁定 → 适用卡（或族），供 CKB 建库时直接导入
    `owner_rulings` 与 `card_ruling` 两张表；同时给 ask_guard 提供"某张卡受哪些裁定覆盖"的查询。

用法：
    python -X utf8 tools/mechanics/ckb_ruling_bridge.py --build
    python -X utf8 tools/mechanics/ckb_ruling_bridge.py --for c6n_saiun
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
LEDGER = ROOT / "data" / "rules" / "rulings-unified.json"
OUT = ROOT / "data" / "rules" / "ckb-ruling-bindings.json"
sys.path.insert(0, str(ROOT / "tools" / "sim"))


def _catalog():
    from facts import CardFacts
    return CardFacts()


# ── 裁定 → 适用卡的抽取器（按卡池事实查询，不写死名字）──────────────────────
def _mobilize_cards(fc):
    return sorted(cid for cid in fc.catalog.cards
                  if "mobilize" in fc.raw_attributes.get(cid, []))


def _random_split_cards(fc):
    return sorted(cid for cid in fc.catalog.cards
                  if "随机分配至所有敌方目标" in (fc.get(cid).get("effect") or ""))


def _air_baseline_cards(fc):
    return sorted(cid for cid in fc.catalog.cards
                  if "无法被陆军攻击" in (fc.get(cid).get("effect") or ""))


def _weather_cards(fc):
    """天气族：27 张 wx_* 变体（在 facts 里可读、但不在 v218 卡池索引里）＋卡池内「预报」卡。"""
    ids = set(cid for cid in fc.catalog.cards
              if "预报" in (fc.get(cid).get("effect") or ""))
    try:
        import weather_cards as _wc
        ids.update(getattr(_wc, "_BY_ID", {}).keys())
    except Exception:                                    # noqa: BLE001
        pass
    return sorted(ids)


def _seize_cards(fc):
    return sorted(cid for cid in fc.catalog.cards
                  if "收缴" in (fc.get(cid).get("effect") or ""))


def _develop_cards(fc):
    return sorted(cid for cid in fc.catalog.cards
                  if "研发" in (fc.get(cid).get("effect") or ""))


def _transform_cards(fc):
    return sorted(cid for cid in fc.catalog.cards
                  if "转化" in (fc.get(cid).get("effect") or ""))


EXTRACTORS = {
    "DOC-R44": _seize_cards,
    "DOC-R45": _develop_cards,
    "DOC-R49": _transform_cards,
    "DOC-R53": _weather_cards,
    "DOC-R63": _weather_cards,
    "DOC-R65": _random_split_cards,
    "DOC-R66": _mobilize_cards,
    "DOC-R67": _air_baseline_cards,
    "SP-20261022-infantry-regiment-2": lambda fc: ["infantry_regiment_2"],
    "SP-20261022-panzer-vet-base": lambda fc: ["panzer_ib_vet", "panzer_ib"],
    "DOC-R59": lambda fc: ["5th_wilno_brigade"],
    "DOC-R60": lambda fc: ["123s", "crossfire", "kokuras_sword"],
    "DOC-R64": lambda fc: ["18e_rgiment", "g4m1_betty", "second_front"],
}


def build():
    fc = _catalog()
    ledger = json.loads(LEDGER.read_text(encoding="utf-8"))
    known = set(fc.catalog.cards)
    bindings = []
    import re as _re
    for row in ledger["rulings"]:
        rid = row["id"]
        # 文档裁定 id 带主题后缀（DOC-R66-动员-mobilize）⇒ 按编号前缀取抽取器
        match = _re.match(r"DOC-R\d+", rid)
        key = match.group(0) if match else rid
        extractor = EXTRACTORS.get(key)
        cards = extractor(fc) if extractor else []
        unknown = []
        for cid in cards:
            try:
                fc.get(cid)
            except Exception:                            # noqa: BLE001
                unknown.append(cid)
        if unknown:
            raise SystemExit("裁定 %s 抽到 facts 也不认识的 id：%s" % (rid, unknown))
        bindings.append({
            "ruling_id": rid,
            "aliases": row.get("aliases", []),
            "topic": row.get("topic", ""),
            "scope_kind": "cards" if cards else "family-or-general",
            "card_ids": cards,
            "card_count": len(cards),
            "not_in_catalog": [c for c in cards if c not in known],
            "evidence_tier": "owner-ruling (R1：视为官方)",
            "quote": row.get("quote", ""),
            "source": row.get("source", ""),
        })
    payload = {
        "schema": 1,
        "item": "ITEM-0091",
        "note": ("CKB（W-25）建库时把本文件导入两表：owner_rulings(ruling_id, quote, effect, date, source) "
                 "与 card_ruling(card_id, ruling_id, scope_kind)；CKB 的每条子句解读须引用 "
                 "official_text 或 ruling_ref 之一，否则标记为无依据解释（C 级）。"),
        "source_ledger": str(LEDGER.relative_to(ROOT)),
        "bindings": bindings,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    # This file is hashed into the active CKB/version bundle. Keep its bytes
    # stable on Windows; text-mode newline conversion otherwise invalidates
    # the bundle even when no ruling changed.
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8", newline="\n")
    bound = sum(1 for b in bindings if b["card_ids"])
    print("已写 %s | 裁定 %d 条，其中 精准绑定卡 的 %d 条，共 %d 张卡次"
          % (OUT.relative_to(ROOT), len(bindings), bound,
             sum(b["card_count"] for b in bindings)))
    return payload


def load():
    return json.loads(OUT.read_text(encoding="utf-8"))


def for_card(card_id):
    return [b for b in load()["bindings"] if card_id in b.get("card_ids", [])]


def main(argv=None):
    parser = argparse.ArgumentParser(description="裁定 ↔ CKB 桥")
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--for", dest="card_id", default="")
    args = parser.parse_args(argv)
    if args.build:
        build()
    if args.card_id:
        rows = for_card(args.card_id)
        if not rows:
            print("无裁定绑定：", args.card_id)
            return 0
        for row in rows:
            print("%-32s %s" % (row["ruling_id"], row["topic"]))
            print("   原话：%s" % row.get("quote", "")[:140])
        return 0
    if not args.build and not args.card_id:
        rows = load()["bindings"]
        print("裁定绑定：%d 条（--build 重建 / --for <card_id> 查询）" % len(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
