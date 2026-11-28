"""Show the known rebuild chain after an authoritative KDIY data change.

This is a focused dependency view of bindings proved by the release/profile,
library and CKB metadata. The full 40-kind inventory stays in data_catalog.py.
"""
from __future__ import annotations

import argparse
from collections import deque
from pathlib import Path

from data_catalog import CATALOG

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs/DATA-FLOW.md"
EDGES = {
    "provenance-release": ("official-db", "profile", "official-context"),
    "official-db": ("library", "card-semantics", "version-bundle"),
    "profile": ("version-bundle",),
    "official-context": ("version-bundle",),
    "library": ("derived-relations", "ckb", "version-bundle"),
    "card-semantics": ("ckb", "version-bundle"),
    "ckb": ("version-bundle",),
    "rulings": ("version-bundle",),
}


def impacted(source):
    known = {item["id"]: item for item in CATALOG}
    if source not in known:
        raise ValueError("未知数据条目：" + source)
    found = []
    queue = deque([source])
    seen = {source}
    while queue:
        current = queue.popleft()
        for child in EDGES.get(current, ()):
            if child not in known:
                raise ValueError("依赖图引用了未登记条目：" + child)
            if child not in seen:
                seen.add(child)
                found.append(child)
                queue.append(child)
    # Put the final manifest after every upstream artifact, even when it is a
    # direct child of the changed source.
    if "version-bundle" in found:
        found.remove("version-bundle")
        found.append("version-bundle")
    return found


def render():
    lines = ["# KDIY 核心数据链与更新影响（生成）", "",
             "> 由 `python -X utf8 tools/mechanics/data_impact.py --write` 生成；"
             f"权威、路径和完整 {len(CATALOG)} 类资产仍以 [数据目录](DATA-CATALOG.md) 为准。"
             "本图只列有明确来源绑定的核心链，不声称覆盖所有间接依赖。", "",
             "```mermaid", "flowchart LR"]
    for source, targets in EDGES.items():
        for target in targets:
            lines.append(f"  {source.replace('-', '_')}[\"{source}\"] --> "
                         f"{target.replace('-', '_')}[\"{target}\"]")
    lines += ["```", "", "## 变更后如何查影响", "",
              "运行 `python -X utf8 tools/mechanics/data_impact.py --changed <目录条目>`。"
              "例如 `official-db` 会列出机制库、逐卡语义、CKB 与版本包；"
              "先按各条目的再生成命令构建，再由 `tools/card_data/staged_release.py stage` 在隔离根里"
              "生成并校验全部必需层，最后 `publish` 原子发布唯一的现役激活指针"
              "（`data/provenance/active.json`），用 `version_bundle.py --check` 复核。", "",
              "## 关键界限", "",
              "- `battle-feedback` 是玩家报告，直接关联学习案例修订；它不改写官方卡池和机制库。",
              "- 版本包由 `consumer.json`、官方库、规则档、机制库、语义和 CKB 元数据互相核对后生成；"
              "有激活指针时全部消费入口读该 generation，没有指针时读仓库物理层。"
              "`stage` 期间不写现役层、不切指针；`publish` 只替换指针，旧层与旧 generation 原样保留 ⇒ 回滚是再改一次指针。",
              "- 生成文件与程序门禁只能证明声明范围内的一致性；推荐质量仍需人工评价和实战反馈。", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--changed")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if sum(bool(x) for x in (args.changed, args.write, args.check)) > 1:
        parser.error("一次只执行一种操作")
    known = {item["id"]: item for item in CATALOG}
    for source in EDGES:
        impacted(source)
    if args.changed:
        for ident in impacted(args.changed):
            print(ident + "：" + known[ident]["regenerate"])
        return 0
    candidate = render()
    if args.check:
        ok = DOC.is_file() and DOC.read_text(encoding="utf-8") == candidate
        print("DATA_FLOW_OK" if ok else "DATA_FLOW_STALE")
        return 0 if ok else 1
    if args.write:
        DOC.write_text(candidate, encoding="utf-8", newline="\n")
        print("DATA_FLOW_WRITTEN")
    else:
        print(candidate)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
