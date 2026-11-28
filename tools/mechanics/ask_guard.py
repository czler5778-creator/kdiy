# -*- coding: utf-8 -*-
"""提问守卫：**向所有者提问前必须先查统一裁定台账**。

背景（2026-10-22 所有者指出）：同一口径被重复询问多次（R65 随机分配、动员），
根因＝裁定分散在机读库（R1–R44）与文档（R44–R67）两套编号里，没有单一查询入口。

用法（任何"需要所有者裁定/回答"的念头出现时，先跑这一条）：
    python -X utf8 tools/mechanics/ask_guard.py check "动员单位怎么结算？"
      → 命中已答：打印依据与原文，**禁止再问**（退出码 2）
      → 仅命中待答：打印待答项（退出码 3）
      → 无命中：可以问，但必须先用 add 登记为 pending（退出码 0）

其它命令：
    find <关键词>        列出相关裁定（含原文/依据）
    list                 列出全部裁定 id 与主题
    pending              列出待答问题
    add "<问题>"          登记一个新的待答问题（写入台账 pending）
    answer <id> "<原话>"  把待答问题标记为已答（写入 quote/status）
    audit                近似重复检查（同一主题两处登记时报警）
"""
import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
LEDGER = ROOT / "data" / "rules" / "rulings-unified.json"

ANSWERED = "answered"
PENDING = "pending"

# 中文按字符二元组；英文/数字按词
_TOKEN_RE = re.compile(r"[\u3400-\u9fff]|[A-Za-z0-9_]+")


def _tokens(text):
    text = (text or "").lower()
    grams = set()
    chars = [c for c in text if "\u3400" <= c <= "\u9fff"]
    for i in range(len(chars) - 1):
        grams.add(chars[i] + chars[i + 1])
    for word in re.findall(r"[a-z0-9_]+", text):
        if len(word) > 1:
            grams.add(word)
    return grams


def _similarity(a, b):
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def load(path=None):
    path = pathlib.Path(path or LEDGER)
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data.get("rulings") or []
    ids = [r["id"] for r in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("裁定台账 id 重复：" + str([i for i in ids if ids.count(i) > 1]))
    return data


def search(question, ledger=None, threshold=0.18, limit=5):
    """返回命中列表：[{id, topic, status, score, kind, quote, source}]（按分数降序）。"""
    ledger = ledger or load()
    q = (question or "").strip()
    if not q:
        return []
    hits = []
    qtokens = _tokens(q)
    for row in ledger.get("rulings", []):
        blob = " ".join([row.get("topic", ""), row.get("effect", ""), row.get("quote", ""),
                         " ".join(row.get("keywords", []))])
        score = _similarity(q, blob)
        kind = "similar"
        for kw in row.get("keywords", []):
            if kw and kw.lower() in q.lower():
                # 命中的关键词越长越具体：0.85 + 长度权重（避免「随机」抢走「随机分配」）
                score = max(score, 0.85 + min(len(kw), 12) / 100.0)
                kind = "keyword"
                break
        if score >= threshold:
            hits.append({"id": row["id"], "topic": row.get("topic", ""),
                         "status": row.get("status", ANSWERED), "score": round(score, 3),
                         "kind": kind, "quote": row.get("quote", ""),
                         "source": row.get("source", "")})
    for row in ledger.get("pending", []) or []:
        score = _similarity(q, row.get("question", ""))
        if score >= threshold:
            hits.append({"id": row["id"], "topic": row.get("question", "")[:40],
                         "status": PENDING, "score": round(score, 3), "kind": "pending",
                         "quote": row.get("question", ""), "source": "pending"})
    hits.sort(key=lambda r: (-r["score"], r["id"]))
    return hits[:limit]


def classify(question, ledger=None):
    hits = search(question, ledger)
    if any(h["status"] == ANSWERED for h in hits):
        return "answered", hits
    if any(h["status"] == PENDING for h in hits):
        return "pending", hits
    return "none", hits


def _print(rows):
    for r in rows:
        print("  %-34s %-9s score=%.2f %s" % (r["id"], r["status"], r["score"], r["topic"]))
        if r.get("quote"):
            print("      原话：%s" % r["quote"][:160])


def cmd_check(args):
    verdict, hits = classify(args.question)
    print("问题：", args.question)
    if verdict == "answered":
        print("结论：**已答，禁止再问**（依据如下）")
        _print(hits)
        return 2
    if verdict == "pending":
        print("结论：已有待答项，请勿重复提问；等待所有者回答")
        _print(hits)
        return 3
    print("结论：台账无相关记录 ⇒ 可以提问；但必须先用 add 登记为 pending（一次性）")
    return 0


def cmd_find(args):
    hits = search(args.keyword)
    if not hits:
        print("无命中：", args.keyword)
        return 1
    _print(hits)
    return 0


def cmd_list(args):
    ledger = load()
    for row in ledger["rulings"]:
        print("%-36s %-9s %s" % (row["id"], row.get("status"), row.get("topic", "")))
    return 0


def cmd_pending(args):
    ledger = load()
    rows = ledger.get("pending") or []
    if not rows:
        print("无待答问题（所有已提问题都有裁定）")
        return 0
    for row in rows:
        print("%-24s %s" % (row["id"], row.get("question", "")))
    return 0


def cmd_add(args):
    ledger = load()
    pending = ledger.setdefault("pending", [])
    if any(args.question == row.get("question") for row in pending):
        print("已登记过同一问题")
        return 0
    ident = "Q-%s-%02d" % (args.date or "20261022", len(pending) + 1)
    pending.append({"id": ident, "question": args.question, "status": PENDING,
                    "asked_at": args.date or "20261022"})
    LEDGER.write_text(json.dumps(ledger, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("已登记待答：", ident, args.question)
    return 0


def cmd_answer(args):
    ledger = load()
    pending = ledger.get("pending") or []
    row = next((r for r in pending if r["id"] == args.id), None)
    if row is None:
        print("没有该待答项：", args.id)
        return 1
    ledger["rulings"].append({
        "id": "ANS-" + args.id, "aliases": [args.id], "scheme": "owner-answers",
        "date": args.date or "20261022", "topic": row["question"][:40],
        "quote": args.quote, "effect": args.quote, "scope": "", "status": ANSWERED,
        "source": "owner answer (ask_guard)", "keywords": [],
    })
    pending.remove(row)
    LEDGER.write_text(json.dumps(ledger, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("已登记裁定：ANS-" + args.id)
    return 0


def cmd_audit(args):
    ledger = load()
    rows = [r for r in ledger["rulings"] if r.get("status") == ANSWERED]
    dups = []
    for i, a in enumerate(rows):
        for b in rows[i + 1:]:
            sim = _similarity(a.get("topic", "") + a.get("effect", ""),
                              b.get("topic", "") + b.get("effect", ""))
            if sim >= 0.8:
                dups.append((round(sim, 2), a["id"], b["id"]))
    if dups:
        print("近似重复（需合并或加 aliases）：")
        for sim, a, b in dups[:20]:
            print("  %.2f %s ~ %s" % (sim, a, b))
        return 1
    print("无近似重复；裁定数：", len(rows))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="提问前守卫：先查统一裁定台账")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check", help="检查某问题是否已答（退出码 2=已答禁问/3=待答/0=可问）")
    p.add_argument("question")
    p.set_defaults(func=cmd_check)
    p = sub.add_parser("find", help="按关键词查找裁定")
    p.add_argument("keyword")
    p.set_defaults(func=cmd_find)
    p = sub.add_parser("list")
    p.set_defaults(func=cmd_list)
    p = sub.add_parser("pending")
    p.set_defaults(func=cmd_pending)
    p = sub.add_parser("add", help="登记新的待答问题")
    p.add_argument("question")
    p.add_argument("--date", default="")
    p.set_defaults(func=cmd_add)
    p = sub.add_parser("answer", help="把待答问题标记为已答")
    p.add_argument("id")
    p.add_argument("quote")
    p.add_argument("--date", default="")
    p.set_defaults(func=cmd_answer)
    p = sub.add_parser("audit", help="近似重复检查")
    p.set_defaults(func=cmd_audit)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
