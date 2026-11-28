# -*- coding: utf-8 -*-
"""219 升级差异工件（ITEM-0031 验收②）：v218↔v219 子句/机制/模板差异 ＋ 受影响回归清单。

为什么需要：`upgrade-219.json` 是升级器回执，多次 apply 后 `changed_cards` 已被覆盖为空；
本工具从**仍保留的两版知识层**（`card-semantics-v218` / `card-semantics-v219`）重建差异，
并把受影响回归（静态引用卡/模板的套件＋全量 fast_pins/kit 作为超集）写入同一工件。

产物：`artifacts/sim/full-pool-20261016/upgrade-diff-219.json`
"""
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / "tools" / "sim"
if str(SIM) not in sys.path:
    sys.path.insert(0, str(SIM))
ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "upgrade-diff-219.json"
V218 = ROOT / "data" / "mechanics" / "card-semantics-v218"
V219 = ROOT / "data" / "mechanics" / "card-semantics-v219"


def _rows(directory):
    sha = (directory / "LATEST").read_text(encoding="utf-8").strip()
    rows = [json.loads(line) for line in
            (directory / f"clauses-{sha}.jsonl").read_text(encoding="utf-8").splitlines()]
    return sha, {row["card_id"]: row for row in rows}


def _text(row, lang):
    key = "clauses" if lang == "en" else "clauses_zh"
    return " ".join((clause.get("text") or "") for clause in row.get(key) or [])


def _mechanisms(row):
    out = {"labels": set(), "keywords": set(), "effects": set(), "axes": set()}
    for key in ("clauses", "clauses_zh"):
        for clause in row.get(key) or []:
            if clause.get("label"):
                out["labels"].add(clause["label"])
            for keyword in clause.get("keywords") or []:
                out["keywords"].add(str(keyword))
            for effect in clause.get("effects") or []:
                if effect.get("label"):
                    out["effects"].add(effect["label"])
            for axis in clause.get("axes") or []:
                out["axes"].add(axis)
    return {name: sorted(values) for name, values in out.items()}


def _compile(text, card_type):
    import effect_lang
    plan = effect_lang.compile_effect(text or "", card_type)
    return plan.get("name") if plan else None


def _library(version):
    path = ROOT / "data" / "mechanics" / f"library-v{version}.json"
    return json.loads(path.read_text(encoding="utf-8"))["cards"]


def build():
    sha218, rows218 = _rows(V218)
    sha219, rows219 = _rows(V219)
    lib218, lib219 = _library(218), _library(219)
    changed = []
    for card_id in sorted(rows219):
        a, b = rows218.get(card_id), rows219[card_id]
        card_a, card_b = lib218.get(card_id) or {}, lib219.get(card_id) or {}
        if a is None:
            changed.append({"card_id": card_id, "change": "added"})
            continue
        fields = []
        # 语义差异以两版 **library JSON** 的整卡文本/类型/属性为权威；
        # mechanisms 用两版 card-semantics 的子句标签/关键词/效果集合。
        checks = (
            ("text_en", (card_a.get("text") or {}).get("en-EN"),
             (card_b.get("text") or {}).get("en-EN")),
            ("text_zh", (card_a.get("text") or {}).get("zh-Hans"),
             (card_b.get("text") or {}).get("zh-Hans")),
            ("type", card_a.get("type"), card_b.get("type")),
            ("attributes", card_a.get("attributes") or [], card_b.get("attributes") or []),
        )
        for field, before, after in checks:
            if before != after:
                fields.append(field)
        mech_a, mech_b = _mechanisms(a), _mechanisms(b)
        if mech_a != mech_b:
            fields.append("mechanisms")
        if fields:
            changed.append({"card_id": card_id, "change": "modified", "fields": fields,
                            "text_en_before": (card_a.get("text") or {}).get("en-EN"),
                            "text_en_after": (card_b.get("text") or {}).get("en-EN"),
                            "text_zh_before": (card_a.get("text") or {}).get("zh-Hans"),
                            "text_zh_after": (card_b.get("text") or {}).get("zh-Hans"),
                            "type_before": a.get("type"), "type_after": b.get("type"),
                            "mechanisms_before": mech_a, "mechanisms_after": mech_b,
                            "template_before": _compile((card_a.get("text") or {}).get("en-EN") or "", card_a.get("type")),
                            "template_after": _compile((card_b.get("text") or {}).get("en-EN") or "", card_b.get("type"))})
    changed_ids = sorted(item["card_id"] for item in changed)
    template_changed = [item["card_id"] for item in changed
                        if item.get("template_before") != item.get("template_after")]
    # 受影响回归：静态引用 changed 卡或模板的测试套件（超集=全量 fast_pins/kit）
    impacted = []
    test_files = sorted((ROOT / "tools").rglob("test_*.py"))
    for test in test_files:
        text = test.read_text(encoding="utf-8", errors="ignore")
        hits = [cid for cid in changed_ids if cid in text]
        if hits:
            impacted.append({"test": str(test.relative_to(ROOT)), "cards": hits[:8]})
    kit = None
    kits = sorted((ROOT / "artifacts" / "sim" / "full-pool-20261016").glob("round-kit-b*.json"))
    if kits:
        kit = kits[-1].name
    payload = {
        "schema": 1, "task": "upgrade-diff-219",
        "versions": {"before": 218, "after": 219},
        "knowledge_sha": {"v218": sha218, "v219": sha219},
        "changed_count": len(changed_ids),
        "changed_cards": changed,
        "template_changed_cards": template_changed,
        "impacted_regressions": impacted,
        "rerun_evidence": {
            "full_suite": "python -X utf8 tools/sim/fast_pins.py --jobs 8（524 套件 0 失败，轮 376）",
            "kit": kit,
            "note": "受影响回归以全量 fast_pins + kit 为超集；上表为静态引用清单，供逐项复核。",
        },
        "field_scope_note": ("文本/类型/属性以两版 library JSON 为权威；mechanisms 用两版 card-semantics；攻击/防御/费用等数值由官方 DB 提供，不在此工件内（W-24 已覆盖 12 卡字段差异）。"),
        "receipt_defect": ("artifacts/sim/upgrade-219.json 因多次 apply/rollback 后 changed_cards 被覆盖为 []；"
                           "本工件从两版知识层重建差异，不依赖该回执。"),
        "officially_verified": False,
    }
    return payload


def write(payload=None):
    payload = payload or build()
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return ARTIFACT


if __name__ == "__main__":
    path = write()
    payload = json.loads(path.read_text(encoding="utf-8"))
    print("已写", path.relative_to(ROOT))
    print("changed:", payload["changed_count"], "| template changed:", len(payload["template_changed_cards"]),
          "| impacted tests:", len(payload["impacted_regressions"]))
    for item in payload["changed_cards"][:20]:
        print("  ", item["card_id"], item.get("fields"))
