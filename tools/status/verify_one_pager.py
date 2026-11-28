#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""REQC-0026 C3：项目现状一页纸一致性校验（只读，不修改任何文件）。

校验项（5 项）：
  1 sections    四段标题齐备且顺序为 ①→④；缺段/错序时指出缺哪段，非 0 退出
  2 coverage    四段内每条结论行必须含 docs/ 或 artifacts/ 出处；缺时打印行号
  3 forbidden   ITEM-0013 / ITEM-0016 所在行不得出现完成/通过类表述；
                lib/locale.js 所在行不得写成待修项（否定语「不列为待修项」不算违禁）
  4 lib_locale  lib/locale.js 不存在的核查说明（不存在 + 核查方式）齐备，
                且与快照 lib_locale_js.exists / pending_fix 一致
  5 numbers     模板缺口数、门禁通过数、完成项数、登记册行数与快照比对；
                不一致时打印两侧实际值

用法：
  python -X utf8 tools/status/verify_one_pager.py --root .
  python -X utf8 tools/status/verify_one_pager.py --root . \
      --doc docs/项目现状一页纸.md \
      --snapshot artifacts/status-20261123/snapshot.json

退出码：0 全绿；1 存在失败项；2 输入缺失或不可读。
本脚本只读：不创建、不修改、不删除任何文件。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SECTION_ORDER = ("①", "②", "③", "④")
SECTION_TITLES = {"①": "做完了什么", "②": "还剩什么", "③": "每项要谁出手", "④": "证据在哪"}
CITE_MARKERS = ("docs/", "artifacts/")
RISK_IDS = ("ITEM-0013", "ITEM-0016")
DONE_TOKENS = ("完成", "通过", "passed", "done", "verified", "全绿", "合格")
FIX_TOKENS = ("待修", "需修", "要修", "待办", "todo", "pending_fix")
NEG_CHARS = "不未无非勿莫"
NEG_WINDOW = 16
HEAD_RE = re.compile(r"^##\s*([①②③④])\s*(.*)$")
ANY_H2_RE = re.compile(r"^##\s+")
LOCALE_ABSENT = ("不存在", "未发现", "未找到", "无该文件", "无此文件", "0 命中", "为空", "exist=false")
LOCALE_METHOD = ("glob", "get-childitem", "select-string", "搜索", "检索", "目录检查", "find ")
GAP_RE = re.compile(r"模板缺口[^0-9\n]{0,12}(\d+)")
GATE_RE = re.compile(r"门禁[^0-9\n]{0,12}(\d+)\s*[/／]\s*(\d+)")
DONE_RE = re.compile(r"完成\s*(\d+)\s*项")
TOTAL_RE = re.compile(r"(\d+)\s*个工作项")
CHECK_NAMES = ("sections", "coverage", "forbidden", "lib_locale", "numbers")


def _inside_quotes(line: str, idx: int) -> bool:
    head = line[:idx]
    if head.count("「") > head.count("」"):
        return True
    if head.count("“") > head.count("”"):
        return True
    if head.count('"') % 2 == 1:
        return True
    return False


def _residual_hits(line: str, tokens) -> list:
    """返回未被否定语/引号包裹的违禁词命中：[(原词, 位置)]。"""
    low = line.lower()
    hits = []
    for token in tokens:
        needle = token.lower()
        start = 0
        while True:
            idx = low.find(needle, start)
            if idx < 0:
                break
            prefix = low[max(0, idx - NEG_WINDOW):idx]
            negated = any(ch in prefix for ch in NEG_CHARS) or _inside_quotes(low, idx)
            if not negated:
                hits.append((token, idx))
            start = idx + len(needle)
    return hits


def _scan_sections(lines):
    order, titles, bodies = [], {}, {}
    current = None
    for lineno, raw in enumerate(lines, 1):
        m = HEAD_RE.match(raw)
        if m:
            mark = m.group(1)
            order.append(mark)
            titles[mark] = m.group(2).strip()
            bodies.setdefault(mark, [])
            current = mark
            continue
        if ANY_H2_RE.match(raw):
            current = None
            continue
        if current is not None:
            bodies[current].append((lineno, raw))
    return order, titles, bodies


def check_sections(order, titles):
    problems = []
    missing = [m for m in SECTION_ORDER if m not in order]
    if missing:
        problems.append("缺段：" + "、".join("%s（%s）" % (m, SECTION_TITLES[m]) for m in missing))
    present = [m for m in order if m in SECTION_ORDER]
    expected = [m for m in SECTION_ORDER if m in present]
    if present != expected:
        problems.append("段序错误：实际=%s，应为=%s" % ("".join(present), "".join(expected)))
    dup = [m for m in SECTION_ORDER if order.count(m) > 1]
    if dup:
        problems.append("重复段：" + "、".join(dup))
    for m in SECTION_ORDER:
        if m in titles and SECTION_TITLES[m] not in titles[m]:
            problems.append("%s 标题应含「%s」，实际=「%s」" % (m, SECTION_TITLES[m], titles[m]))
    detail = "段序=%s" % ("".join(present) if present else "（无）")
    return problems, detail


def check_coverage(order, bodies):
    uncovered, total = [], 0
    for mark in order:
        for lineno, raw in bodies.get(mark, []):
            body = raw.strip()
            if not body:
                continue
            total += 1
            if not any(m in body for m in CITE_MARKERS):
                uncovered.append((lineno, body[:60]))
    problems = []
    if total == 0:
        problems.append("四段内没有任何结论行")
    for lineno, snippet in uncovered:
        problems.append("第 %d 行缺 docs/ 或 artifacts/ 出处：%s" % (lineno, snippet))
    return problems, "结论行 %d 条，全部带出处" % total if not uncovered else "结论行 %d 条" % total


def check_forbidden(lines):
    problems = []
    for lineno, raw in enumerate(lines, 1):
        if any(rid in raw for rid in RISK_IDS):
            for token, _pos in _residual_hits(raw, DONE_TOKENS):
                problems.append(
                    "第 %d 行 ITEM-0013/ITEM-0016 附近出现完成/通过类表述「%s」：%s"
                    % (lineno, token, raw.strip()[:70]))
        if "locale" in raw.lower():
            for token, _pos in _residual_hits(raw, FIX_TOKENS):
                problems.append(
                    "第 %d 行把 lib/locale.js 写成待修项（命中「%s」）：%s"
                    % (lineno, token, raw.strip()[:70]))
    return problems, "ITEM-0013/ITEM-0016 行与 locale 行均无违禁表述" if not problems else "命中 %d 处" % len(problems)


def check_lib_locale(lines, snapshot):
    problems, absent_lines, method_lines = [], [], []
    for lineno, raw in enumerate(lines, 1):
        low = raw.lower()
        if "locale" not in low:
            continue
        if any(k.lower() in low for k in LOCALE_ABSENT):
            absent_lines.append(lineno)
        if any(k.lower() in low for k in LOCALE_METHOD):
            method_lines.append(lineno)
    if not absent_lines:
        problems.append("缺 lib/locale.js「不存在」的核查结论（未见 不存在/未发现/0 命中 等表述）")
    if not method_lines:
        problems.append("缺 lib/locale.js 的核查方式（未见 glob/Get-ChildItem/搜索/检索 等表述）")
    node = snapshot.get("lib_locale_js")
    if not isinstance(node, dict):
        problems.append("快照缺 lib_locale_js 读数（两侧无法比对）")
        node = {}
    exists = node.get("exists")
    pending = node.get("pending_fix")
    if exists is not False:
        problems.append("快照 lib_locale_js.exists=%r，与「不存在」结论不一致" % (exists,))
    if pending is not False:
        problems.append("快照 lib_locale_js.pending_fix=%r，与「不列为待修项」不一致" % (pending,))
    detail = "不存在说明在第 %s 行、核查方式在第 %s 行；快照 exists=%r pending_fix=%r" % (
        absent_lines or "—", method_lines or "—", exists, pending)
    return problems, detail


def _dig(obj, path):
    cur = obj
    for key in path:
        if not isinstance(cur, dict) or key not in cur:
            return None
        cur = cur[key]
    return cur


def _scan_re(lines, regex, ngroups):
    hits = []
    for lineno, raw in enumerate(lines, 1):
        for m in regex.finditer(raw):
            hits.append((lineno, tuple(int(m.group(i)) for i in range(1, ngroups + 1))))
    return hits


def _compare_one(name, expected, hits, details):
    problems = []
    if expected is None:
        return ["%s：快照缺该读数，无法比对" % name], details
    if not hits:
        problems.append("%s：一页纸未给出该读数（快照=%s）" % (name, expected))
        return problems, details
    for lineno, values in hits:
        if values[0] != expected:
            problems.append("%s 不一致：第 %d 行=%s，快照=%s" % (name, lineno, values[0], expected))
    details.append("%s=%s（第 %s 行）" % (name, expected, "/".join(str(h[0]) for h in hits)))
    return problems, details


def _compare_pair(name, expected, hits, details):
    problems = []
    passed, total = expected
    if passed is None or total is None:
        return ["%s：快照缺该读数，无法比对" % name], details
    if not hits:
        problems.append("%s：一页纸未给出该读数（快照=%s/%s）" % (name, passed, total))
        return problems, details
    for lineno, values in hits:
        if values[0] != passed or values[1] != total:
            problems.append("%s 不一致：第 %d 行=%s/%s，快照=%s/%s"
                            % (name, lineno, values[0], values[1], passed, total))
    details.append("%s=%s/%s（第 %s 行）" % (name, passed, total, "/".join(str(h[0]) for h in hits)))
    return problems, details


def check_numbers(lines, snapshot):
    problems, details = [], []

    gap_expected = _dig(snapshot, ("template_gap", "count"))
    p, details = _compare_one("模板缺口", gap_expected, _scan_re(lines, GAP_RE, 1), details)
    problems += p

    gates = snapshot.get("gates") or {}
    passed, total = gates.get("passed"), gates.get("total")
    if passed is None or total is None:
        mm = re.match(r"(\d+)\D+(\d+)", str(gates.get("summary") or ""))
        if mm:
            passed, total = int(mm.group(1)), int(mm.group(2))
    p, details = _compare_pair("门禁通过数", (passed, total), _scan_re(lines, GATE_RE, 2), details)
    problems += p

    done_expected = _dig(snapshot, ("cards", "counts", "完成"))
    p, details = _compare_one("完成项数", done_expected, _scan_re(lines, DONE_RE, 1), details)
    problems += p

    rows_expected = _dig(snapshot, ("cards", "total"))
    p, details = _compare_one("登记册工作项行数", rows_expected, _scan_re(lines, TOTAL_RE, 1), details)
    problems += p

    return problems, "；".join(details)


def main(argv=None):
    parser = argparse.ArgumentParser(description="项目现状一页纸一致性校验（只读）")
    parser.add_argument("--root", default=".", help="工作区根目录，默认 .")
    parser.add_argument("--doc", default="docs/项目现状一页纸.md", help="一页纸路径")
    parser.add_argument("--snapshot", default="artifacts/status-20261123/snapshot.json", help="读数快照路径")
    args = parser.parse_args(argv)

    root = Path(args.root)
    doc_path = Path(args.doc) if Path(args.doc).is_absolute() else root / args.doc
    snap_path = Path(args.snapshot) if Path(args.snapshot).is_absolute() else root / args.snapshot

    if not doc_path.is_file():
        print("FAIL 输入缺失：%s 不存在或不可读" % doc_path)
        return 2
    if not snap_path.is_file():
        print("FAIL 输入缺失：%s 不存在或不可读" % snap_path)
        return 2

    try:
        lines = doc_path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        print("FAIL 读取失败：%s（%s）" % (doc_path, exc))
        return 2
    try:
        snapshot = json.loads(snap_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print("FAIL 快照不可解析：%s（%s）" % (snap_path, exc))
        return 2
    if not isinstance(snapshot, dict):
        print("FAIL 快照顶层不是对象：%s" % snap_path)
        return 2

    print("doc=%s" % doc_path)
    print("snapshot=%s" % snap_path)

    order, titles, bodies = _scan_sections(lines)
    total_checks = len(CHECK_NAMES)
    failures = []

    def report(idx, name, problems, detail):
        if problems:
            print("[%d/%d] %-10s FAIL" % (idx, total_checks, name))
            for item in problems:
                print("        - %s" % item)
            failures.extend("%s: %s" % (name, item) for item in problems)
        else:
            print("[%d/%d] %-10s ok   %s" % (idx, total_checks, name, detail))

    problems, detail = check_sections(order, titles)
    report(1, "sections", problems, detail)

    problems, detail = check_coverage(order, bodies)
    report(2, "coverage", problems, detail)

    problems, detail = check_forbidden(lines)
    report(3, "forbidden", problems, detail)

    problems, detail = check_lib_locale(lines, snapshot)
    report(4, "lib_locale", problems, detail)

    problems, detail = check_numbers(lines, snapshot)
    report(5, "numbers", problems, detail)

    if failures:
        print("FAIL 汇总：%d/%d 项检查通过，%d 处问题（退出码 1；未改动任何文件）"
              % (total_checks - len({f.split(":", 1)[0] for f in failures}), total_checks, len(failures)))
        return 1

    print("ok 汇总：%d/%d 项检查通过（段序 ①→④、出处覆盖、禁词、lib/locale.js 核查说明、数字一致）；"
          "只读校验，未改动任何文件" % (total_checks, total_checks))
    return 0


if __name__ == "__main__":
    sys.exit(main())
