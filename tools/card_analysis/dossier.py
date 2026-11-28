# -*- coding: utf-8 -*-
"""可追加的卡牌深度测评档案（card dossier）。

一条卡 = 一个档案；档案里是**只追加**的 revisions：
  compile   ← 效果模板（effect_lang）
  probe     ← 真实引擎实测事件（card_probe）
  analysis  ← 卡组分析/使用记录（哪套牌、什么角色）
  ai        ← AI 深度测评（必须引用已有 revision）
  owner     ← owner 修正（最高优先级）

版本绑定：卡文 sha + 模拟器版本。任一变化 → 旧 revision 标 stale，只补受影响层。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import common

STORE = common.LOCAL / "card-dossiers.json"
SCHEMA = 1
MAX_REVISIONS = 200


def empty_store():
    return {"schema_version": SCHEMA, "sim_version": common.sim_version(), "cards": {}}


def load():
    data = common.read_json(STORE, None)
    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA:
        return empty_store()
    data.setdefault("cards", {})
    return data


def save(store):
    store["sim_version"] = common.sim_version()
    common.atomic_write_json(STORE, store)


def _content_hash(source, kind, facts, assessment):
    material = json.dumps({"source": source, "kind": kind,
                           "facts": facts, "assessment": assessment},
                          ensure_ascii=False, sort_keys=True, default=str)
    return common.sha256_text(material)


def _depth(revisions):
    live = [r for r in revisions if not r.get("stale")]
    if any(r.get("kind") == "probe" and (r.get("facts") or {}).get("ok") for r in live):
        return "L2"
    if any(r.get("kind") == "compile" for r in live):
        return "L1"
    return "L0"


def _ensure_card(store, catalog, card_id):
    meta = common.card_meta_index().get(str(card_id), {})
    facts = common.card_facts(catalog, card_id)
    record = store["cards"].get(str(card_id))
    current = {"text_sha": common.card_text_sha(catalog, card_id),
               "sim_version": common.sim_version(),
               "analysis_version": common.analysis_version()}
    if record is None:
        record = {"card_id": str(card_id), "name": facts.get("name") or meta.get("name"),
                  "version": current, "depth": "L0", "revisions": [],
                  "usage": {"analyses": 0, "last_used": None}}
        store["cards"][str(card_id)] = record
        return record, current, False
    changed = record.get("version") != current
    if changed:
        for rev in record.get("revisions", []):
            rev["stale"] = True
        record["version"] = current
        record["depth"] = _depth(record.get("revisions", []))
    return record, current, changed


def _append(store, catalog, card_id, *, source, kind, facts=None, assessment=None,
            evidence="", confidence=""):
    record_row, version, changed = _ensure_card(store, catalog, str(card_id))
    content = _content_hash(source, kind, facts, assessment)
    existing = [r for r in record_row["revisions"] if r.get("content") == content and not r.get("stale")]
    if existing:
        record_row["usage"]["last_used"] = common.now_iso()
        return {"appended": False, "revision": existing[0], "changed": changed}
    revision = {
        "rev": (record_row["revisions"][-1]["rev"] + 1) if record_row["revisions"] else 1,
        "at": common.now_iso(),
        "source": str(source),
        "kind": str(kind),
        "facts": facts or {},
        "assessment": assessment or {},
        "evidence": str(evidence or ""),
        "confidence": str(confidence or ""),
        "content": content,
        "stale": False,
    }
    record_row["revisions"].append(revision)
    if len(record_row["revisions"]) > MAX_REVISIONS:
        record_row["revisions"] = record_row["revisions"][-MAX_REVISIONS:]
    record_row["depth"] = _depth(record_row["revisions"])
    record_row["usage"]["last_used"] = common.now_iso()
    return {"appended": True, "revision": revision, "changed": changed}


def record(card_id, *, source, kind, facts=None, assessment=None,
           evidence="", confidence="", catalog=None):
    """追加一条 revision；内容相同不重复追加（只更新 usage）。"""
    catalog = catalog or common.load_catalog()
    store = load()
    result = _append(store, catalog, card_id, source=source, kind=kind, facts=facts,
                     assessment=assessment, evidence=evidence, confidence=confidence)
    save(store)
    return result


def record_many(items, catalog=None):
    """批量追加（一次读写）：items = [{card_id, source, kind, facts, ...}]。"""
    catalog = catalog or common.load_catalog()
    store = load()
    appended = 0
    for item in items:
        result = _append(store, catalog, item["card_id"], source=item.get("source"),
                         kind=item.get("kind"), facts=item.get("facts"),
                         assessment=item.get("assessment"), evidence=item.get("evidence", ""),
                         confidence=item.get("confidence", ""))
        appended += 1 if result["appended"] else 0
    save(store)
    return {"items": len(items), "appended": appended}


def get(card_id):
    return load().get("cards", {}).get(str(card_id))


def mark_used(card_id, n=1):
    store = load()
    row = store.get("cards", {}).get(str(card_id))
    if not row:
        return False
    row.setdefault("usage", {"analyses": 0, "last_used": None})
    row["usage"]["analyses"] = int(row["usage"].get("analyses") or 0) + int(n)
    row["usage"]["last_used"] = common.now_iso()
    save(store)
    return True


def summary_lines(card_id):
    """给 AI/UI 的一段摘要：模板 + 实测事件 + 覆盖状态 + 深度。"""
    row = get(card_id)
    if not row:
        return []
    lines = []
    live = [r for r in row.get("revisions", []) if not r.get("stale")]
    for rev in live:
        facts = rev.get("facts") or {}
        if rev.get("kind") == "compile":
            templates = facts.get("templates") or []
            lines.append("模板：%s（覆盖=%s）" % (
                "、".join(templates) if templates else "无", facts.get("coverage") or "?"))
        elif rev.get("kind") == "probe":
            if facts.get("ok"):
                lines.append("实测（%s）：%s" % (facts.get("scenario") or "?",
                                                facts.get("summary") or "事件已记录"))
            else:
                lines.append("实测（%s）：未执行（%s）" % (facts.get("scenario") or "?",
                                                          facts.get("reason") or "原因未知"))
    if not live:
        lines.append("档案为空或已过期（depth=%s）" % row.get("depth"))
    lines.append("深度=%s，revisions=%d" % (row.get("depth"), len(row.get("revisions", []))))
    return lines


def stale_cards(catalog=None):
    catalog = catalog or common.load_catalog()
    store = load()
    out = []
    for card_id, row in store.get("cards", {}).items():
        try:
            text_sha = common.card_text_sha(catalog, card_id)
        except KeyError:
            out.append(card_id)
            continue
        if row.get("version", {}).get("text_sha") != text_sha:
            out.append(card_id)
            continue
        if row.get("version", {}).get("analysis_version") != common.analysis_version():
            out.append(card_id)
    return out


def stats():
    store = load()
    depth = {"L0": 0, "L1": 0, "L2": 0}
    revisions = 0
    for row in store.get("cards", {}).values():
        depth[row.get("depth", "L0")] = depth.get(row.get("depth", "L0"), 0) + 1
        revisions += len(row.get("revisions", []))
    return {"cards": len(store.get("cards", {})), "depth": depth,
            "revisions": revisions, "sim_version": common.sim_version()[:12],
            "path": str(STORE)}


def main(argv=None):
    parser = argparse.ArgumentParser(description="KDIY 卡牌深度测评档案")
    parser.add_argument("--status", action="store_true", help="统计档案")
    parser.add_argument("--card", default="", help="查看一张卡的档案")
    parser.add_argument("--summary", action="store_true", help="只看摘要")
    parser.add_argument("--stale", action="store_true", help="列出过期卡")
    parser.add_argument("--refresh", action="store_true", help="重编译过期卡的 L1")
    args = parser.parse_args(argv)
    if args.card:
        row = get(args.card)
        if args.summary:
            print("\n".join(summary_lines(args.card)) or "（无档案）")
        else:
            print(json.dumps(row, ensure_ascii=False, indent=1) if row else "（无档案）")
        return 0
    if args.stale:
        print(json.dumps(stale_cards(), ensure_ascii=False))
        return 0
    if args.refresh:
        from . import compile as compile_mod
        catalog = common.load_catalog()
        cards = stale_cards(catalog)
        for card_id in cards:
            compile_mod.record_compile(card_id, catalog=catalog)
        print("REFRESH_OK refreshed=%d" % len(cards))
        return 0
    print(json.dumps(stats(), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
