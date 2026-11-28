# -*- coding: utf-8 -*-
"""ITEM-0031 验收包（三条冻结验收 → 证据/命令/哈希）；bot 行由执行方自证。"""
import hashlib
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "provenance"))
import layout as _layout  # noqa: E402

ART = ROOT / "artifacts" / "sim" / "full-pool-20261016"
OUT = ART / "item0031-acceptance.json"
DOC = ROOT / "docs" / "tasks" / "2026-10-22-ITEM-0031-验收包.md"


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _latest(pattern, base=ART):
    rows = list(base.glob(pattern))
    def key(path):
        match = re.search(r"b(\d+)", path.name)
        return (int(match.group(1)) if match else -1, path.stat().st_mtime)
    rows.sort(key=key)
    return rows[-1] if rows else None


def build():
    snapshot = ART / "ruler-snapshot.json"
    kit = _latest("round-kit-b*.json")
    tests = _latest("tests-b*.json")
    evidence = {
        "① 全卡语义/执行覆盖、机制矩阵、整局回放同版本；核心未决=0": [
            "artifacts/sim/full-pool-20261016/ruler-snapshot.json（编译 1553/0/0、执行未接线 0）",
            "artifacts/sim/full-pool-20261016/boundary-matrix-351.json（1553 行正反边界）",
            "artifacts/sim/full-pool-20261016/cross-mechanism-361.json（5 格全 consistent，含反制×亡计）",
            "artifacts/sim/full-pool-20261016/l2-completion-374.json（ITEM-0020/0021/0029 完成）",
            "artifacts/sim/full-pool-20261016/unresolved-resolution-370.json（13 条未决全部解决，unknown=0）",
        ],
        "② 版本升级保留历史、自动子句/机制差异、重跑受影响回归、旧新不混用": [
            "artifacts/sim/full-pool-20261016/upgrade-diff-219.json（v218↔v219 语义差异＋受影响回归）",
            "artifacts/sim/full-pool-20261016/patch-regression-358.json（12 卡/23 字段行为探针＋回滚 12/12）",
            "artifacts/sim/full-pool-20261016/rollback-drill-375.json（218↔219 回滚演练；DB 字节一致）",
            "data/provenance/releases/（v218 release 保留）；data/mechanics/library-v218.json",
            "artifacts/sim/full-pool-20261016/migration-219-372.json（219 绑定与证据索引）",
        ],
        "③ 运行数据索引/边界限制/回滚/可复跑；无界面批量/评价/回放；无隐藏泄漏；可追溯": [
            "artifacts/sim/full-pool-20261016/closing-index-367.json（证据索引）",
            "artifacts/sim/full-pool-20261016/legal-deck-batch-353.json（24 局、回放 24/24、decks 24）",
            "artifacts/sim/full-pool-20261016/deck-eval-354.json（同条件对照＋变体复测，不推导胜率）",
            "artifacts/sim/full-pool-20261016/hidden-info-contract-355.json（无泄漏/12 类非法零改动）",
            "artifacts/sim/full-pool-20261016/perf-gate-363.json（性能与同种子复现）",
            "artifacts/sim/full-pool-20261016/migration-219-372.json（版本/模式/种子可追溯）",
        ],
    }
    # 修正索引文件名（实际为 closure-index-367.json）
    evidence["③ 运行数据索引/边界限制/回滚/可复跑；无界面批量/评价/回放；无隐藏泄漏；可追溯"][0] = \
        "artifacts/sim/full-pool-20261016/closure-index-367.json（证据索引/验收③④缺口）"
    rows = []
    for point, items in evidence.items():
        resolved = []
        for item in items:
            path = ROOT / item.split("（")[0]
            is_file = path.is_file()
            resolved.append({"path": item, "exists": path.exists(),
                             "sha256": _sha(path) if is_file else None})
        rows.append({"point": point, "evidence": resolved,
                     "all_exist": all(row["exists"] for row in resolved)})
    payload = {
        "schema": 1, "task": "ITEM-0031-acceptance",
        "version": _layout.game_version(),
        "review_kind": "bot",
        "acceptance": rows,
        "dual_rulers": json.loads(snapshot.read_text(encoding="utf-8")),
        "kit": kit.name if kit else None,
        "suite_report": tests.name if tests else None,
        "source_hashes": {"ruler_snapshot": _sha(snapshot),
                          "kit": _sha(kit) if kit else None},
        "officially_verified": False,
    }
    return payload


def write(payload=None):
    payload = payload or build()
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    lines = ["# ITEM-0031 验收包（bot 自证）", "",
             f"> 绑定版本 **v{payload['version']}**；kit=`{payload['kit']}`；评审方式：bot（执行方按可重跑证据自证）。", ""]
    for row in payload["acceptance"]:
        lines += ["## " + row["point"], ""]
        for item in row["evidence"]:
            mark = "✅" if item["exists"] else "❌"
            lines.append(f"- {mark} {item['path']}")
        lines.append("")
    lines += ["## 219 双尺", "", "```json",
              json.dumps(payload["dual_rulers"], ensure_ascii=False, indent=1), "```"]
    DOC.parent.mkdir(parents=True, exist_ok=True)
    DOC.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return OUT, DOC


if __name__ == "__main__":
    a, d = write()
    payload = json.loads(a.read_text(encoding="utf-8"))
    print("已写", a.relative_to(ROOT), "|", d.relative_to(ROOT))
    print("all evidence exists:", all(row["all_exist"] for row in payload["acceptance"]))
    print("kit:", payload["kit"])
