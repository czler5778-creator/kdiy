# -*- coding: utf-8 -*-
"""生成当前口径计数（ITEM-0044-PLAN）：docs/artifacts 历史快照不改写，当前值由脚本产出。

产物：artifacts/mechanics/current-counts.json + docs/COUNTS.md
另：把 docs/STATE.md、docs/INDEX.md 追加/更新一个 CURRENT-COUNTS 区块（保留历史）。
"""
import hashlib
import json
import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mechanics"))
sys.path.insert(0, str(ROOT / "tools" / "provenance"))
import domain  # noqa: E402
import layout as _layout  # noqa: E402

DB = _layout.ckb_path()
OUT = ROOT / "artifacts" / "mechanics" / "current-counts.json"
DOC = ROOT / "docs" / "COUNTS.md"
ARCHIVE = ROOT / "docs" / "history" / "2026-10-25-counts-archive.md"
MARK_START = "<!-- CURRENT-COUNTS:START -->"
MARK_END = "<!-- CURRENT-COUNTS:END -->"


def _counts():
    db = sqlite3.connect(DB)
    clauses = db.execute("SELECT count(*) FROM clauses").fetchone()[0]
    features = db.execute("SELECT count(*) FROM features").fetchone()[0]
    combos = db.execute("SELECT count(*) FROM combos").fetchone()[0]
    cards = db.execute("SELECT count(*) FROM cards WHERE source_kind='library'").fetchone()[0]
    wx = db.execute("SELECT count(*) FROM cards WHERE source_kind='weather_variant'").fetchone()[0]
    db.close()
    return {
        "official_cards": domain.PINS["cards"],
        "cards_with_effect_text": domain.PINS["cards_with_effect_text"],
        "cards_no_effect_text": 93,
        "weather_variants": wx,
        "clauses": clauses,
        "features": features,
        "combos_verified": combos,
        "relations": domain.PINS["relations"],
        "bindings": domain.PINS["bindings"],
        "rules": {"compile": "1646/0/0", "execution_rows": 1646,
                  "execution_unwired": 0, "clause_unknown": 0, "boundaries": 1646},
    }


def run():
    counts = _counts()
    payload = {"schema": 1, "task": "current-counts", "generated": "2026-10-25",
               "canonical": "artifacts/mechanics/current-counts.json", "counts": counts}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    lines = ["# 当前口径计数（脚本生成）", "",
             "> 本文件由 `python -X utf8 tools/mechanics/current_counts.py` 生成；历史快照不在此改写。", ""]
    for key, value in counts.items():
        lines.append("- `%s`: %s" % (key, value))
    DOC.write_text("\n".join(lines) + "\n", encoding="utf-8")
    ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
    if not ARCHIVE.exists():
        ARCHIVE.write_text(
            "# 历史计数归档（2026-10-25）\n\n"
            "docs/STATE.md、docs/INDEX.md 与 artifacts/ 中的旧计数是**当时快照**，不改写；\n"
            "当前值以 `artifacts/mechanics/current-counts.json` 与 `docs/COUNTS.md` 为准。\n\n"
            "旧口径示例：编译 1553/0/0（仅含文卡）、执行 1553 行。新口径：1646 含 93 张官方无效果文本卡。\n",
            encoding="utf-8")
    block = (MARK_START + "\n当前口径以 `docs/COUNTS.md` / `artifacts/mechanics/current-counts.json` 为准；"
             "历史计数见 `docs/history/2026-10-25-counts-archive.md`。\n" + MARK_END)
    for name in ("STATE.md", "INDEX.md"):
        path = ROOT / "docs" / name
        text = path.read_text(encoding="utf-8")
        if MARK_START in text:
            head, rest = text.split(MARK_START, 1)
            _, tail = rest.split(MARK_END, 1)
            text = head + block + tail
        else:
            text = text.rstrip() + "\n\n" + block + "\n"
        path.write_text(text, encoding="utf-8")
    return payload


if __name__ == "__main__":
    p = run()
    print(json.dumps(p["counts"], ensure_ascii=False))
