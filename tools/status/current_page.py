"""Render the KDIY one-page status from the live register and data binding.

The page is a derived view. Default previews; --check is read only; --write
backs up the old page before replacing it. Workpool files are never modified.

Data facts come from `tools/provenance/layout.py` (the same single source every
other consumer uses), so an active-release pointer is reflected without a second
truth. `docs/DATA-CATALOG.md` is still consulted for the documented `official-db`
entry, but the displayed pool path is the one the binding actually resolves.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))
import layout  # noqa: E402

REGISTER = ROOT / "docs/工作项登记册.md"
PAGE = ROOT / "docs/项目现状一页纸.md"
ARCHIVE = ROOT / "docs/history/项目现状一页纸-改版前-20261126.md"


def render() -> str:
    rows = []
    for line in REGISTER.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| ITEM-"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 5:
            raise ValueError("登记册工作项格式不完整：" + line[:100])
        rows.append((cells[0], cells[1], cells[4]))
    counts = Counter(status for _, _, status in rows)
    pending = [(ident, title, status) for ident, title, status in rows
               if status not in ("完成", "关闭")]
    binding = layout.consumer()
    catalog = (ROOT / "docs/DATA-CATALOG.md").read_text(encoding="utf-8")
    match = re.search(r"\| `official-db` \| main \| `([^`]+)`", catalog)
    if not match:
        raise ValueError("DATA-CATALOG 缺少现役 official-db 入口")
    db_path = layout.database_path()
    if not db_path.is_file():
        raise ValueError("现役官方卡池库不存在：" + str(db_path))
    db_rel = db_path.relative_to(ROOT).as_posix()
    gates = (ROOT / "docs/GATES.md").read_text(encoding="utf-8")
    gate_match = re.search(r"总计 \*\*(\d+)\*\* 个门禁，通过 \*\*(\d+)\*\*", gates)
    if not gate_match:
        raise ValueError("GATES 缺少门禁汇总")
    count_text = "、".join(f"{status} {counts[status]}" for status in
                          ("完成", "待评估", "进行中", "阻塞", "关闭") if counts[status])
    pending_text = "\n".join(f"- `{ident}` {title}：**{status}**。"
                             for ident, title, status in pending) or "- 无。"
    return ("# 项目现状一页纸（派生视图）\n\n"
            "> 由 `python -X utf8 tools/status/current_page.py --write` 从登记册与现役绑定生成；"
            "`--check` 只读核对。工作项权威仍为 `docs/工作项登记册.md`，数据权威见"
            " `docs/DATA-BASELINE.md`。改版前内容保存在 `docs/history/项目现状一页纸-改版前-20261126.md`。\n\n"
            "## 当前工作项\n\n"
            f"- 共 **{len(rows)}** 项：{count_text}。\n"
            + pending_text + "\n\n"
            "待评估项需要真实人工评价或实战反馈；程序门禁不能替代这些输入。"
            "具体缺口以各工作项的验收字段和任务记录为准。\n\n"
            "## 当前数据与检查\n\n"
            f"- 现役游戏版本：**{binding['game_version']}**；绑定 release：`{binding['release']}`。\n"
            f"- 当前官方卡池：`{db_rel}`。\n"
            f"- 最近一次生成的门禁登记：**{gate_match.group(2)}/{gate_match.group(1)}**；"
            "这不是实时重跑，也不证明推荐质量或实战效果。\n"
            "- 数据入口：[数据基线](DATA-BASELINE.md) · [数据目录](DATA-CATALOG.md) · "
            "[数据种类](DATA-KINDS.md) · [核心数据链](DATA-FLOW.md) · [门禁登记](GATES.md)。\n\n"
            "## 产品与执行入口\n\n"
            "- 产品目标与范围：[项目方向](项目方向.md)；本地玩家网页在 `tools/mvp/web/`，"
            "程序服务在 `tools/mvp/`。\n"
            "- 协作工作项经 `collab-system-1366/platform/workpool_cli.py` 的修订事务维护；"
            "本页与 `platform/data.json` 均不作为第二本状态账。\n"
            "- 数据变动后按 [数据基线](DATA-BASELINE.md) 重跑巡检、生成器与门禁；"
            "任何未取得的人类评价或实战样本保持未验证。\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if args.check and args.write:
        parser.error("--check 与 --write 不能同时使用")
    candidate = render()
    if args.check:
        ok = PAGE.is_file() and PAGE.read_text(encoding="utf-8") == candidate
        print("CURRENT_PAGE_OK" if ok else "CURRENT_PAGE_STALE")
        return 0 if ok else 1
    if not args.write:
        print(candidate)
        return 0
    if not ARCHIVE.exists():
        ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(PAGE, ARCHIVE)
    fd, name = tempfile.mkstemp(prefix="current-page-", suffix=".tmp", dir=PAGE.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(candidate)
        os.replace(name, PAGE)
    finally:
        if os.path.exists(name):
            os.unlink(name)
    print("CURRENT_PAGE_WRITTEN", PAGE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
