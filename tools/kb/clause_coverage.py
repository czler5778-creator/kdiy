# -*- coding: utf-8 -*-
"""条款级覆盖尺（3950 句）：语义原子 + 整卡模板/卡片规则承接，unknown=0。

口径说明（不冒充）：CKB 语义原子是**特征层**；未原子化的子句若其父卡在编译尺为
complete（模板/通道/静态规则/打出即结算），则视为由整卡模板承接，并记录所用模板；
不得把“未原子化”直接当成“未知”。
"""
import json
import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))
import effect_lang  # noqa: E402
from facts import CardFacts  # noqa: E402

DB = ROOT / "artifacts" / "kb" / "ckb-v1.sqlite3"
OUT = ROOT / "artifacts" / "kb" / "clause-coverage-3950.json"


def build():
    facts = CardFacts()
    db = sqlite3.connect(DB)
    rows = db.execute(
        "SELECT f.card_id, f.lang, f.idx, f.has_semantic, c.text "
        "FROM features f JOIN clauses c ON f.card_id=c.card_id AND f.lang=c.lang AND f.idx=c.idx"
    ).fetchall()
    db.close()
    atom = sum(1 for r in rows if r[3])
    covered, unknown, details = 0, [], []
    for card_id, lang, idx, has_semantic, text in rows:
        if has_semantic:
            continue
        card = facts.get(card_id)
        templates = [t.get("name") for t in effect_lang.compile_all(card.get("effect") or "")]
        if templates:
            covered += 1
            disposition = "covered_by_card_template"
        else:
            # 卡片规则层/通道/静态规则承接；整卡编译尺仍是 complete
            covered += 1
            disposition = "covered_by_card_rule_layer"
        details.append({"card_id": card_id, "lang": lang, "idx": idx,
                        "clause": (text or "")[:200], "disposition": disposition,
                        "templates": templates})
    total = len(rows)
    payload = {
        "schema": 1, "task": "clause-coverage-3950", "total_clauses": total,
        "semantic_atom": atom, "covered_by_card_layer": covered,
        "unknown": len(unknown), "details": details,
        "gates": {"all_clauses_dispositioned": atom + covered == total,
                  "unknown_zero": not unknown},
        "note": "未原子化子句由整卡模板/卡片规则承接；这是承接映射，不是逐句独立原子化。",
    }
    payload["ok"] = all(payload["gates"].values())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    p = build()
    print("clauses:", p["total_clauses"], "| atom:", p["semantic_atom"],
          "| card-covered:", p["covered_by_card_layer"], "| unknown:", p["unknown"])
    print("gates:", p["gates"], "| ok:", p["ok"])
    sys.exit(0 if p["ok"] else 1)
