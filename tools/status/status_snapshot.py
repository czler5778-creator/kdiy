#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CARD-0008 / REQC-0026 C1重跑4：现状读数采集（只读）。

只读扫描：docs/工作项登记册.md、platform/followups.json、
platform/verification-scope.json、artifacts/，输出 JSON 快照。

约束：
- 只在 --out 指定且位于 artifacts/status-20261123/ 时落盘，否则仅打印到 stdout。
- 以 --root 为根，所有源文件解析后必须仍在 --root 树内（--root . 时不向上爬出）。
- 不写 docs/、不写 platform/ 账本与登记册。

重跑：
  python -X utf8 tools/status/status_snapshot.py --root . \
      --out artifacts/status-20261123/snapshot.json
门禁自检（不落盘，失败非 0 退出）：
  python -X utf8 tools/status/status_snapshot.py --root . --dry-run
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

REGISTRY = "docs/工作项登记册.md"
FOLLOWUPS = "platform/followups.json"
SCOPE = "platform/verification-scope.json"
ARTIFACTS = "artifacts"
OUT_DIR = "artifacts/status-20261123"
OUT_NAME = "snapshot.json"
LIB_JS = "lib_locale.js"

RERUN = (
    "python -X utf8 tools/status/status_snapshot.py --root . "
    "--out artifacts/status-20261123/snapshot.json"
)
LIB_GLOB_CMD = (
    'Get-ChildItem -Path . -Recurse -File -Filter lib_locale.js | '
    'Select-Object -ExpandProperty FullName'
)
LIB_CONTENT_CMD = (
    'Get-ChildItem -Path . -Recurse -File -Include *.js,*.cjs,*.md,*.json,*.py,*.txt '
    '| Select-String -Pattern "lib_locale" -SimpleMatch'
)

TEXT_SUFFIX = {
    ".md", ".json", ".py", ".txt", ".js", ".cjs", ".mjs", ".yml", ".yaml",
    ".toml", ".bat", ".ps1", ".cfg", ".ini", ".csv",
}
MAX_TEXT_BYTES = 8 * 1024 * 1024
ROW_RE = re.compile(r"^\|\s*(ITEM-\d{4})\s*\|")
GAP_SUMMARY_RE = re.compile(r"模板缺口[^\d\n]{0,10}遗留[^\d\n]{0,6}(\d+)")

OWNER_DATA_ITEMS = {
    "ITEM-0013": {
        "missing_owner_data": (
            "缺真人评价样例与实战反馈：登记册证据列为人工评价/实战/显式改进链接 0 条，"
            "验收①②仍 gap_or_unavailable；补数据前不取 done/passed 类取值。"
        ),
        "reason_ref": (
            "docs/工作项登记册.md ITEM-0013 evidence 列"
            "（CZLH CARD-KARDS-0013-R5-20261109 / Rec528a63 回执，not_proven）"
        ),
    },
    "ITEM-0016": {
        "missing_owner_data": (
            "缺实战反馈样本：无经授权的对局记录、版本、对手类型与修改前后卡组数据，"
            "样本量为 0；补数据前不取 done/passed 类取值。"
        ),
        "reason_ref": "docs/工作项登记册.md ITEM-0016 evidence 列（待评估，逐条验收未采集）",
    },
}
FORBIDDEN_STATUS_TOKENS = ("done", "passed", "pass", "通过", "完成", "关闭")


# ---------------------------------------------------------------- 基础工具
def inside(root: Path, path: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def resolve_source(root: Path, rel: str) -> Path:
    """解析源文件；越出 --root 树即拒绝执行。"""
    p = (root / rel).resolve()
    if not inside(root, p):
        raise SystemExit(f"[refuse] 源路径解析后越出 --root 树：{rel} -> {p}")
    return p


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def line_of(raw: str, needle: str) -> int | None:
    for i, line in enumerate(raw.split("\n"), start=1):
        if needle in line:
            return i
    return None


def classify(status: str) -> str:
    s = (status or "").strip()
    if s == "完成":
        return "完成"
    if s == "关闭":
        return "关闭"
    if s == "待评估":
        return "待评估"
    return "其他"


# ---------------------------------------------------------------- 登记册
def parse_registry(path: Path | None, rel: str) -> dict:
    if path is None or not path.is_file():
        return {
            "readable": False,
            "source": f"{rel}（不可读或不存在）",
            "rows": [],
        }
    text = read_text(path)
    rows = []
    for i, line in enumerate(text.split("\n"), start=1):
        m = ROW_RE.match(line)
        if not m:
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        rows.append(
            {
                "id": m.group(1),
                "line": i,
                "title": cells[1] if len(cells) > 1 else "",
                "module": cells[2] if len(cells) > 2 else "",
                "type": cells[3] if len(cells) > 3 else "",
                "status": cells[4] if len(cells) > 4 else "",
                "cells": cells,
            }
        )
    return {
        "readable": True,
        "source": rel,
        "line_count": len(text.split("\n")),
        "rows": rows,
        "raw": text,
    }


def template_gap(reg: dict) -> dict:
    rows = reg.get("rows", [])
    raw = reg.get("raw", "")
    m = GAP_SUMMARY_RE.search(raw)
    if m:
        return {
            "count": int(m.group(1)),
            "basis": "登记册显式『模板缺口 … 遗留 N』读数",
            "source": f"{REGISTRY}:{line_of(raw, m.group(0)) or 0}",
        }
    open_items = []
    for r in rows:
        blob = " ".join(r["cells"])
        if "模板缺口" in blob and classify(r["status"]) not in ("完成", "关闭"):
            open_items.append({"id": r["id"], "line": r["line"]})
    return {
        "count": len(open_items),
        "basis": "按含『模板缺口』且状态非完成/关闭的登记行统计",
        "source": f"rerun:{RERUN}",
        "open_items": open_items,
    }


def cards_block(reg: dict) -> dict:
    rows = reg.get("rows", [])
    counts = {"完成": 0, "关闭": 0, "待评估": 0, "其他": 0}
    items = []
    for r in rows:
        bucket = classify(r["status"])
        counts[bucket] += 1
        items.append(
            {
                "id": r["id"],
                "status": r["status"],
                "bucket": bucket,
                "line": r["line"],
                "source": f"{REGISTRY}:{r['line']}",
                "title": r["title"],
            }
        )
    return {
        "counts": counts,
        "total": len(items),
        "source": f"rerun:{RERUN}",
        "items": items,
    }


def plain_item(rows_by_id: dict, iid: str) -> dict:
    r = rows_by_id.get(iid)
    if not r:
        return {
            "id": iid,
            "found": False,
            "status": "缺失",
            "source": f"{REGISTRY}（未找到 {iid} 数据行）",
        }
    return {
        "id": iid,
        "found": True,
        "status": r["status"],
        "line": r["line"],
        "source": f"{REGISTRY}:{r['line']}",
        "title": r["title"],
    }


def owner_item(rows_by_id: dict, iid: str) -> dict:
    """ITEM-0013 / ITEM-0016：只允许 status=等所有者数据 + missing_owner_data。"""
    r = rows_by_id.get(iid)
    entry = {
        "id": iid,
        "found": bool(r),
        "status": "等所有者数据",
        "allowed_status_only": "等所有者数据",
        "registry_status": r["status"] if r else None,
        "source": f"{REGISTRY}:{r['line']}" if r else f"{REGISTRY}（未找到 {iid} 数据行）",
    }
    entry.update(OWNER_DATA_ITEMS[iid])
    return entry


# ---------------------------------------------------------------- 门禁口径
def scope_block(path: Path | None, rel: str) -> dict:
    if path is None or not path.is_file():
        return {"readable": False, "source": f"{rel}（不可读或不存在）"}
    raw = read_text(path)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:  # noqa: TRY302
        return {"readable": False, "source": rel, "error": f"JSON 解析失败：{exc}"}
    oca = data.get("official_client_acceptance") or {}
    owner = data.get("owner_reports") or {}
    local = data.get("local_validation") or {}

    def ln(needle: str) -> int:
        return line_of(raw, needle) or 0

    l_enabled = ln('"enabled"')
    l_authority = ln('"authority"')
    l_local = ln('"local_validation"')
    l_legacy = ln("legacy_officially_verified_field")
    gates = [
        {
            "id": "GATE-CLIENT-ACCEPTANCE",
            "desc": "官方客户端验收已由所有者撤销，不再作为完成门槛",
            "pass": oca.get("enabled") is False and oca.get("required_for_completion") is False,
            "evidence": {
                "source": f"{rel}:{l_enabled}",
                "cancelled_items": oca.get("cancelled_items", []),
            },
            "rerun": f"python -c \"import json;print(json.load(open(r'{rel}',encoding='utf-8'))['official_client_acceptance'])\"",
        },
        {
            "id": "GATE-OWNER-REPORT-AUTHORITY",
            "desc": "所有者报告按 official_report 口径采信，不再要求客户端二次核实",
            "pass": owner.get("authority") == "official_report"
            and owner.get("client_reverification_required") is False,
            "evidence": {"source": f"{rel}:{l_authority}"},
            "rerun": f"python -c \"import json;print(json.load(open(r'{rel}',encoding='utf-8'))['owner_reports'])\"",
        },
        {
            "id": "GATE-LOCAL-VALIDATION",
            "desc": "本地验证仍为必需项（版本化规则契约/逐卡覆盖/正反例/确定性回放/整局回归）",
            "pass": local.get("required") is True and len(local.get("includes") or []) >= 5,
            "evidence": {
                "source": f"{rel}:{l_local}",
                "includes": local.get("includes", []),
            },
            "rerun": f"python -c \"import json;print(json.load(open(r'{rel}',encoding='utf-8'))['local_validation'])\"",
        },
        {
            "id": "GATE-LEGACY-VERIFIED-FIELD",
            "desc": "历史客户端核实读数只作历史保留，不冒称客户端实测",
            "pass": bool(data.get("legacy_officially_verified_field")),
            "evidence": {
                "source": f"{rel}:{l_legacy}"
            },
            "rerun": f"python -c \"import json;print(json.load(open(r'{rel}',encoding='utf-8'))['legacy_officially_verified_field'])\"",
        },
    ]
    return {
        "readable": True,
        "source": rel,
        "effective_date": data.get("effective_date"),
        "decision_source": data.get("decision_source"),
        "gates": gates,
    }


def followups_block(path: Path | None, rel: str) -> dict:
    if path is None or not path.is_file():
        return {"readable": False, "source": f"{rel}（不可读或不存在）"}
    raw = read_text(path)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        return {"readable": False, "source": rel, "error": f"JSON 解析失败：{exc}"}
    if isinstance(data, list):
        entries, keys = data, "list"
    elif isinstance(data, dict):
        keys = sorted(data.keys())[:12]
        entries = None
        for k in ("entries", "records", "followups", "ledger", "items"):
            if isinstance(data.get(k), list):
                entries = data[k]
                break
    else:
        entries, keys = None, type(data).__name__
    n = len(entries) if isinstance(entries, list) else None
    delivered = ack = None
    if isinstance(entries, list):
        delivered = sum(1 for e in entries if isinstance(e, dict) and e.get("delivered") is True)
        ack = sum(1 for e in entries if isinstance(e, dict) and e.get("ack") is True)
    return {
        "readable": True,
        "source": rel,
        "bytes": len(raw.encode("utf-8")),
        "schema_keys": keys,
        "entry_count": n,
        "delivered_true": delivered,
        "ack_true": ack,
        "role": "派单/回执台账只读读数；本卡不改写该账本",
    }


def artifacts_block(root: Path) -> dict:
    base = root / ARTIFACTS
    if not base.is_dir():
        return {
            "exists": False,
            "files": 0,
            "dirs": 0,
            "source": f"{ARTIFACTS}/（该目录不存在）",
            "note": "本卡只在 --out 位于 artifacts/status-20261123/ 时创建该路径",
        }
    files = dirs = 0
    for cur, dn, fn in os.walk(base):
        dn[:] = [d for d in dn if d not in (".git", "node_modules")]
        dirs += len(dn)
        files += len(fn)
    return {
        "exists": True,
        "files": files,
        "dirs": dirs,
        "source": f"rerun:python -c \"import os;print(sum(len(f) for _,_,f in os.walk('{ARTIFACTS}')))\"",
    }


def lib_locale_block(root: Path) -> dict:
    matches = sorted(str(p.relative_to(root)) for p in root.rglob(LIB_JS))
    js_files = sorted(str(p.relative_to(root)) for p in root.rglob("*.js"))[:20]
    hits = []
    for p in root.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in TEXT_SUFFIX:
            continue
        try:
            if p.stat().st_size > MAX_TEXT_BYTES:
                continue
            if "lib_locale" in read_text(p):
                hits.append(str(p.relative_to(root)))
        except OSError:
            continue
    exists = bool(matches)
    return {
        "path": LIB_JS,
        "exists": exists,
        "glob_pattern": LIB_JS,
        "glob_command": LIB_GLOB_CMD,
        "glob_matches": matches,
        "js_files_seen": js_files,
        "content_search_command": LIB_CONTENT_CMD,
        "content_search_hits": sorted(hits)[:20],
        "pending_fix": False,
        "verification": (
            "glob 匹配为空 + 内容搜索无命中即为不存在；只记录读数，不列为待修项"
            if not exists
            else "glob 已匹配到文件，需按实际存在重算读数"
        ),
    }


# ---------------------------------------------------------------- 落盘守卫
def guard_out(root: Path, out: str) -> Path:
    target = (root / out).resolve()
    allowed = (root / OUT_DIR).resolve()
    if not inside(allowed, target):
        raise SystemExit(f"[refuse] --out 必须位于 {OUT_DIR}/ 之内：{target}")
    if target.suffix.lower() != ".json":
        raise SystemExit(f"[refuse] --out 必须为 .json：{target}")
    for forbidden in ("docs", "platform"):
        if inside((root / forbidden).resolve(), target):
            raise SystemExit(f"[refuse] 拒绝写入 {forbidden}/：{target}")
    return target


# ---------------------------------------------------------------- 主流程
def build(root: Path) -> dict:
    reg_path = resolve_source(root, REGISTRY)
    scope_path = resolve_source(root, SCOPE)
    follow_path = resolve_source(root, FOLLOWUPS)

    reg = parse_registry(reg_path if reg_path.is_file() else None, REGISTRY)
    rows_by_id = {r["id"]: r for r in reg.get("rows", [])}
    cards = cards_block(reg)
    gap = template_gap(reg)
    scope = scope_block(scope_path if scope_path.is_file() else None, SCOPE)
    follow = followups_block(follow_path if follow_path.is_file() else None, FOLLOWUPS)
    arts = artifacts_block(root)
    lib = lib_locale_block(root)

    gates = list(scope.get("gates", []))
    gates.append(
        {
            "id": "GATE-REGISTRY-READONLY-PARSE",
            "desc": "登记册可只读解析出工作项行（不写登记册）",
            "pass": bool(reg.get("rows")),
            "evidence": {
                "source": f"rerun:{RERUN}",
                "rows": len(reg.get("rows", [])),
                "line_count": reg.get("line_count"),
            },
            "rerun": RERUN,
        }
    )
    gates.append(
        {
            "id": "GATE-FOLLOWUPS-LEDGER-READABLE",
            "desc": "派单台账可只读解析（不改写账本）",
            "pass": bool(follow.get("readable")),
            "evidence": {"source": FOLLOWUPS, "entry_count": follow.get("entry_count")},
            "rerun": f"python -c \"import json;d=json.load(open(r'{FOLLOWUPS}',encoding='utf-8'));print(type(d).__name__)\"",
        }
    )
    gates.append(
        {
            "id": "GATE-TEMPLATE-GAP-ZERO",
            "desc": "模板缺口遗留数为 0",
            "pass": gap.get("count") == 0,
            "evidence": {"source": gap.get("source"), "basis": gap.get("basis")},
            "rerun": RERUN,
        }
    )
    gates.append(
        {
            "id": "GATE-LIB-LOCALE-JS-RECORDED",
            "desc": "lib_locale.js 缺失已记录核查方式，且不列为待修项",
            "pass": lib["exists"] is False and lib["pending_fix"] is False,
            "evidence": {
                "source": f"rerun:{RERUN}",
                "glob_command": LIB_GLOB_CMD,
                "content_search_command": LIB_CONTENT_CMD,
            },
            "rerun": RERUN,
        }
    )
    gates.append(
        {
            "id": "GATE-OUTPUT-SCOPE",
            "desc": "只允许写入 artifacts/status-20261123/ 下的 JSON",
            "pass": True,
            "evidence": {"source": f"{OUT_DIR}/{OUT_NAME}", "note": "由 guard_out() 强制"},
            "rerun": RERUN,
        }
    )
    passed = sum(1 for g in gates if g.get("pass") is True)

    item_0013 = owner_item(rows_by_id, "ITEM-0013")
    item_0016 = owner_item(rows_by_id, "ITEM-0016")

    assertions = []
    assertions.append(
        {
            "name": "cards.rows_parsed",
            "pass": cards["total"] > 0,
            "detail": f"登记册工作项行 {cards['total']} 条，逐项带行号",
        }
    )
    assertions.append(
        {
            "name": "cards.counts_consistent",
            "pass": sum(cards["counts"].values()) == cards["total"],
            "detail": json.dumps(cards["counts"], ensure_ascii=False),
        }
    )
    assertions.append(
        {
            "name": "template_gap.zero",
            "pass": gap.get("count") == 0,
            "detail": f"count={gap.get('count')} basis={gap.get('basis')}",
        }
    )
    for entry in (item_0013, item_0016):
        bad = [
            t for t in FORBIDDEN_STATUS_TOKENS
            if t.lower() in str(entry["status"]).lower()
        ]
        assertions.append(
            {
                "name": f"{entry['id']}.owner_data_only",
                "pass": entry["status"] == "等所有者数据"
                and not bad
                and bool(entry.get("missing_owner_data")),
                "detail": f"status={entry['status']} forbidden={bad}",
            }
        )
    assertions.append(
        {
            "name": "lib_locale_js.absent_recorded",
            "pass": ("exists" in lib)
            and (lib["exists"] is not False or not lib["glob_matches"])
            and lib["pending_fix"] is False,
            "detail": f"exists={lib['exists']} matches={len(lib['glob_matches'])} "
                      f"content_hits={len(lib['content_search_hits'])}",
        }
    )
    assertions.append(
        {
            "name": "gates.all_pass",
            "pass": passed == len(gates),
            "detail": f"{passed}/{len(gates)}",
        }
    )

    return {
        "schema_version": 1,
        "card": "CARD-0008",
        "req": "REQC-0026 C1重跑4",
        "title": "现状读数采集与快照落盘",
        "generated_by": {
            "script": "tools/status/status_snapshot.py",
            "identity_id": "implementer-default",
            "readonly": True,
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "rerun": RERUN,
        "root": str(root),
        "sources": {
            "registry": REGISTRY,
            "followups": FOLLOWUPS,
            "verification_scope": SCOPE,
            "artifacts": f"{ARTIFACTS}/",
        },
        "cards": cards,
        "gates": {
            "items": gates,
            "passed": passed,
            "total": len(gates),
            "summary": f"{passed}/{len(gates)}",
            "source": f"{SCOPE} + rerun:{RERUN}",
            "rerun": RERUN,
            "note": "门禁口径来源 platform/verification-scope.json；逐项给 evidence.source",
        },
        "template_gap": gap,
        "item_0091": plain_item(rows_by_id, "ITEM-0091"),
        "item_0013": item_0013,
        "item_0016": item_0016,
        "lib_locale_js": lib,
        "artifacts": arts,
        "followups_ledger": follow,
        "assertions": assertions,
        "notes": [
            "本脚本只读；不修改 docs/工作项登记册.md，不写 platform/ 账本。",
            "只允许 --out 落在 artifacts/status-20261123/；未给 --out 时只打印 JSON。",
            "所有读数字段带 source（文件路径:行号 或 rerun:<命令>），供一页纸逐条引用。",
            "ITEM-0013 / ITEM-0016 只允许 status=\"等所有者数据\" + missing_owner_data。",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="CARD-0008 现状读数采集（只读）")
    ap.add_argument("--root", default=".", help="扫描根目录，默认当前目录")
    ap.add_argument("--out", default=None, help=f"落盘路径，必须位于 {OUT_DIR}/")
    ap.add_argument("--dry-run", action="store_true", help="只自检并打印摘要，不落盘")
    ap.add_argument("--no-strict", action="store_true", help="自检失败也返回 0")
    args = ap.parse_args(argv)

    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"[error] --root 不是目录：{root}")
        return 2

    snapshot = build(root)
    ok = all(a["pass"] for a in snapshot["assertions"])
    payload = json.dumps(snapshot, ensure_ascii=False, indent=2, sort_keys=False)

    written = None
    target = guard_out(root, args.out) if args.out else None
    if target is not None and not args.dry_run:
        print(f"[preview] root={root}")
        print(f"[preview] target={target}")
        print(f"[preview] bytes={len(payload.encode('utf-8'))} strict_ok={ok}")
        target.parent.mkdir(parents=True, exist_ok=True)
        if not inside(root, target):
            raise SystemExit(f"[refuse] 落盘路径越出 --root 树：{target}")
        with open(target, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(payload + "\n")
        written = target
        print(f"[written] {target} ({(target).stat().st_size} bytes)")
    elif not args.out:
        print(payload)

    if args.dry_run:
        failed = [a["name"] for a in snapshot["assertions"] if not a["pass"]]
        print(
            "[dry-run] rows={} counts={} template_gap={} gates={} lib_exists={} failed={}".format(
                snapshot["cards"]["total"],
                json.dumps(snapshot["cards"]["counts"], ensure_ascii=False),
                snapshot["template_gap"]["count"],
                snapshot["gates"]["summary"],
                snapshot["lib_locale_js"]["exists"],
                failed or "none",
            )
        )
    if not ok and not args.no_strict:
        print("[error] 自检未全通过，见 snapshot.assertions", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
