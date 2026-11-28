# -*- coding: utf-8 -*-
"""219 官方无效果文本卡（93 张）：分类、证据与边界契约。

官方 raw.text 在 12 种语言下均为空 ⇒ 该卡没有效果文本；但仍须作为可执行单位入册
（数值/类型/属性/部署与战斗规则），不得从双尺中跳过。
"""
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
LIBRARY = ROOT / "data" / "mechanics" / "library-v219.json"


def _sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def load():
    lib = json.loads(LIBRARY.read_text(encoding="utf-8"))
    rows = []
    for card_id, card in lib["cards"].items():
        raw = card.get("raw") or {}
        text = raw.get("text") or {}
        if isinstance(text, dict) and any(str(v).strip() for v in text.values()):
            continue
        rows.append({
            "card_id": card_id,
            "name": (card.get("name") or {}).get("zh-Hans")
                    or (card.get("name") or {}).get("en-EN"),
            "type": card.get("type"),
            "attack": raw.get("attack"),
            "defense": raw.get("defense"),
            "kredits": raw.get("kredits"),
            "operation_cost": raw.get("operationCost"),
            "attributes": list(raw.get("attributes") or []),
            "set": raw.get("set"),
            "collectible": card.get("collectible"),
            "evidence": {"path": str(LIBRARY.relative_to(ROOT)),
                         "sha256": _sha(LIBRARY),
                         "field": "raw.text == {} (all 12 languages)"},
            "classification": "official_no_effect_text",
            "capability_level": "L1",
            "boundary": {
                "positive": "作为普通单位按数值/属性部署、移动、攻击；无任何触发效果",
                "negative": "不进入效果/触发/光环/亡计通道；不得被计为 unmatched 或未实现",
            },
        })
    return rows


if __name__ == "__main__":
    rows = load()
    print("vanilla cards:", len(rows))
    print("sample:", json.dumps(rows[:2], ensure_ascii=False)[:500])
    sys.exit(0 if len(rows) == 93 else 1)
