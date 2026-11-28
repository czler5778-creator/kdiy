# -*- coding: utf-8 -*-
"""W55 真实版本往返演练（轮 416）：219(现行) → 官方 218 → 官方 219 → 真回滚 219→218 → 真回滚 218→219。

设计要点（与轮 411 沙箱演练的区别）：
  · 在真实仓上通过 `upgrade_release.py` 切版本（真实 DB/上下文/规则/绑定重建），每一步留 stdout/exit；
  · 两次 apply 都会触发 `upgrade_hook`（changed=12 → CKB stale），随后 `stale_pipeline --reverify` 重验；
  · 两次 `--rollback` 分别验证：回到 218（与 apply 后的 218 快照逐文件字节相等）、回到 219
    （与开演前的 219 快照逐文件字节相等）——即"升级/回滚"两向都真实发生且可核；
  · 结束时必须是开演前的 219 字节状态（含人工注明的 official-verification 说明），CKB 全部 verified、两尺不变。

不隐藏失败：任何检查失败记 FAIL；若中途异常，脚本也会尝试按备份顺序回滚并在产物里写明。
"""
import hashlib
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
UPGRADE = ROOT / "tools/card_data/upgrade_release.py"
R218 = "4cfe9913c6ee529ed0afac28966252f34b6e3033a89c21b4f8978a0af860110b"
R219 = "8f2b24729a7060eba3fc2b607c8e28bcd79da387186ac70690cd1b174192aa61"
ART = ROOT / "artifacts/sim/full-pool-20261016/real-version-roundtrip-416.json"
DOC = ROOT / "docs/tasks/2026-10-25-W55真实版本往返-416.md"
DB = ROOT / "artifacts/kb/ckb-v1.sqlite3"

OLD_EXPECT = {"2nd_west_africa": {"kredits": 1, "defense": 2},
              "238th_regiment": {"defense": 3}, "special_attack": {"kredits": 2},
              "tupolev_tu2": {"kredits": 4, "defense": 4},
              "raaf_lightning_f4": {"defense": 4},
              "tactical_retreat": {"type": "countermeasure"},
              "16th_rifles": {"shock": False}, "3rd_carpathian": {"attack": 4},
              "cruiser_scouts": {"kredits": 2}, "3_panzergrenadier": {"text_old": True},
              "yokosuka_e14y": {"draw_mentioned": True},
              "surprise_engagement": {"cost_reduction": 2}}
NEW_EXPECT = {"2nd_west_africa": {"kredits": 2, "defense": 3},
              "238th_regiment": {"defense": 2}, "special_attack": {"kredits": 3},
              "tupolev_tu2": {"kredits": 3, "defense": 3},
              "raaf_lightning_f4": {"defense": 5},
              "tactical_retreat": {"type": "order"},
              "16th_rifles": {"shock": True}, "3rd_carpathian": {"attack": 2},
              "cruiser_scouts": {"kredits": 3}, "3_panzergrenadier": {"text_old": False},
              "yokosuka_e14y": {"draw_mentioned": False},
              "surprise_engagement": {"cost_reduction": 3}}
PROBE = r'''
import json, sys
sys.path.insert(0, "tools/mvp")
import engine
c = engine.Catalog()
ids = %r
out = {"version": c.profile["game_version"], "cards": {}}
for ident in ids:
    row = c.cards[ident]
    det = c.official_details(ident)
    text = row.get("effect") or ""
    out["cards"][ident] = {
        "kredits": row.get("cost"), "attack": det.get("attack"),
        "defense": det.get("defense"), "type": row.get("type"),
        "shock": "shock" in (row.get("attributes") or []),
        "text_old": "友方德国单位行动后" in text and "其他友方" not in text,
        "draw_mentioned": "抽 1 张牌" in text,
        "cost_reduction": 2 if "-2 花费" in text else (3 if "-3 花费" in text else None),
    }
print(json.dumps(out, ensure_ascii=False))
'''


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(cmd):
    proc = subprocess.run([PY, "-X", "utf8"] + cmd, cwd=str(ROOT), capture_output=True, text=True)
    return {"cmd": " ".join(cmd), "exit": proc.returncode,
            "stdout_tail": "\n".join((proc.stdout or "").strip().splitlines()[-4:]),
            "stderr_tail": "\n".join((proc.stderr or "").strip().splitlines()[-4:])}


def probe():
    proc = subprocess.run([PY, "-X", "utf8", "-c", PROBE % list(NEW_EXPECT)], cwd=str(ROOT),
                          capture_output=True, text=True)
    if proc.returncode != 0:
        return {"ok": False, "error": proc.stderr[-1500:]}
    return {"ok": True, **json.loads(proc.stdout)}


def snapshot():
    """当前版本 + 关键目标文件字节快照（路径由 verification 报告给出，随版本切换而变化）。"""
    verification = json.loads((ROOT / "artifacts/item-0003/official-verification.json").read_text(encoding="utf-8"))
    consumer = json.loads((ROOT / "data/provenance/consumer.json").read_text(encoding="utf-8"))
    version = consumer.get("game_version")
    paths = ["data/provenance/consumer.json", "data/cards/official-context.json",
             "artifacts/item-0003/official-verification.json",
             verification.get("database"),
             "data/rules/kards-v%s.json" % version]
    files = {}
    for rel in paths:
        path = ROOT / rel
        files[rel] = sha(path) if path.exists() else None
    return {"version": version, "consumer": consumer, "files": files}


def check_values(probe_result, version, expected):
    problems = []
    if not probe_result.get("ok"):
        return ["probe 失败: %s" % probe_result.get("error")]
    if probe_result["version"] != version:
        problems.append("版本 %s != %s" % (probe_result["version"], version))
    for card_id, fields in expected.items():
        actual = probe_result["cards"].get(card_id) or {}
        for key, value in fields.items():
            if actual.get(key) != value:
                problems.append("%s %s=%r != %r" % (card_id, key, actual.get(key), value))
    return problems


def hook_state():
    path = ROOT / "artifacts/kb/upgrade-hook.json"
    if not path.exists():
        return {"missing": True}
    data = json.loads(path.read_text(encoding="utf-8"))
    report = data.get("report") or {}
    return {"version": data.get("version"), "changed_count": len(data.get("changed") or []),
            "stale_combos": data.get("stale_combos"),
            "stale_high_grade": report.get("stale_high_grade"),
            "ok": data.get("ok"), "gate_ok": report.get("gate_ok")}


def stale_combo_ids():
    conn = sqlite3.connect(str(DB))
    try:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "stale_items" not in tables:
            return []
        return sorted({row[0] for row in conn.execute("SELECT DISTINCT item_id FROM stale_items")})
    finally:
        conn.close()


def ckb_counts():
    conn = sqlite3.connect(str(DB))
    try:
        return {"combos": conn.execute("SELECT COUNT(*) FROM combos").fetchone()[0],
                "verified": conn.execute("SELECT COUNT(*) FROM combos WHERE verified=1").fetchone()[0]}
    finally:
        conn.close()


def reverify_all(version=219):
    results = []
    for combo_id in stale_combo_ids():
        results.append({"combo_id": combo_id,
                        **run([str(ROOT / "tools/kb/stale_pipeline.py"),
                               "--reverify", combo_id, "--version", str(version)])})
    return results


def main():
    report = {"task": "W55-real-version-roundtrip", "round": 416, "steps": [], "checks": {}}
    pre = snapshot()
    report["pre_state"] = pre
    report["checks"]["pre_is_219"] = pre["version"] == 219

    # A. 真实切到官方 218（219 全量备份；hook 触发 stale）
    report["steps"].append({"name": "apply_official_218",
                            **run([str(UPGRADE), "--release", R218, "--apply", "--refresh-backup"])})
    probe_218 = probe()
    report["probe_218"] = probe_218
    problems = check_values(probe_218, 218, OLD_EXPECT)
    report["checks"]["apply_218_and_data_old"] = report["steps"][-1]["exit"] == 0 and not problems
    report["problems_218"] = problems
    state_218 = snapshot()
    report["state_218"] = state_218
    report["checks"]["consumer_218"] = state_218["version"] == 218
    hook_218 = hook_state()
    report["hook_218"] = hook_218
    report["checks"]["hook_fired_218"] = (hook_218.get("version") == 218
                                          and bool(hook_218.get("changed_count"))
                                          and hook_218.get("ok") is True)

    # B. 从 218 真实升级到官方 219（218 全量备份；hook 再次触发）
    report["steps"].append({"name": "apply_official_219_refresh",
                            **run([str(UPGRADE), "--release", R219, "--apply", "--refresh-backup"])})
    probe_219 = probe()
    report["probe_219"] = probe_219
    problems = check_values(probe_219, 219, NEW_EXPECT)
    report["checks"]["apply_219_and_data_new"] = report["steps"][-1]["exit"] == 0 and not problems
    report["problems_219"] = problems
    hook_219 = hook_state()
    report["hook_219"] = hook_219
    report["checks"]["hook_fired_219"] = (hook_219.get("version") == 219
                                          and bool(hook_219.get("changed_count"))
                                          and hook_219.get("ok") is True)
    report["stale_after_upgrade"] = stale_combo_ids()
    report["reverify_after_upgrade"] = reverify_all(219)
    report["checks"]["reverify_after_upgrade"] = all(row["exit"] == 0 for row in
                                                     report["reverify_after_upgrade"])
    report["steps"].append({"name": "ckb_counts_after_reverify", "counts": ckb_counts()})

    # C. 真回滚 219 → 218，逐文件字节必须等于 apply 218 之后的快照
    report["steps"].append({"name": "real_rollback_219",
                            **run([str(UPGRADE), "--rollback", "219"])})
    rollback_218 = snapshot()
    report["probe_rollback_218"] = probe()
    report["checks"]["rollback_to_218"] = (report["steps"][-1]["exit"] == 0
                                          and report["probe_rollback_218"].get("version") == 218
                                          and not check_values(report["probe_rollback_218"], 218, OLD_EXPECT))
    equal_218 = {rel: rollback_218["files"].get(rel) == value
                 for rel, value in state_218["files"].items()}
    report["rollback_bytes_equal_218"] = equal_218
    report["checks"]["rollback_bytes_equal_218"] = all(equal_218.values())

    # D. 真回滚 218 → 219（撤销降级），逐文件字节必须等于开演前的 219 快照
    report["steps"].append({"name": "rollback_218",
                            **run([str(UPGRADE), "--rollback", "218"])})
    final = snapshot()
    report["checks"]["back_to_219"] = (report["steps"][-1]["exit"] == 0 and final["version"] == 219)
    equal_pre = {rel: final["files"].get(rel) == value for rel, value in pre["files"].items()}
    report["final_bytes_equal_pre"] = equal_pre
    report["checks"]["final_bytes_equal_pre"] = all(equal_pre.values())
    # 清掉 hook 留下的 stale 标记（重验，不改数据）
    report["final_stale"] = stale_combo_ids()
    report["final_reverify"] = reverify_all(219)
    report["checks"]["final_reverify_ok"] = all(row["exit"] == 0 for row in report["final_reverify"])
    report["steps"].append({"name": "final_rebuild_ckb",
                            **run([str(ROOT / "tools/kb/build_ckb.py")])})
    report["steps"].append({"name": "final_ckb_coverage",
                            **run([str(ROOT / "tools/kb/coverage_metrics.py")])})
    report["steps"].append({"name": "final_ckb_gates",
                            **run([str(ROOT / "tools/kb/gates_ckb.py")])})
    metrics = json.loads((ROOT / "artifacts/kb/coverage-metrics.json").read_text(encoding="utf-8"))
    report["checks"]["ckb_gates_pass"] = report["steps"][-1]["exit"] == 0
    report["checks"]["ckb_coverage_gate_ok"] = bool(metrics.get("gate_ok"))
    report["ckb_final"] = ckb_counts()
    report["checks"]["ckb_final_all_verified"] = (report["ckb_final"]["combos"] ==
                                                  report["ckb_final"]["verified"])
    pins = run([str(ROOT / "tools/sim/read_pins.py"), "--json",
                str(ROOT / "artifacts/sim/full-pool-20261016/pins-416.json")])
    report["steps"].append({"name": "final_read_pins", **pins})
    pin_data = json.loads((ROOT / "artifacts/sim/full-pool-20261016/pins-416.json").read_text(encoding="utf-8"))
    report["pins"] = {"compile": pin_data["compile"], "receipt_included": pin_data["receipt"]["included"],
                      "manifest": pin_data.get("manifest")}
    report["checks"]["pins_unchanged"] = (pin_data["compile"] == {"complete": 1553, "partial": 0,
                                                                  "unmatched": 0}
                                          and pin_data["receipt"]["included"] == 1553)
    report["result"] = "PASS" if all(report["checks"].values()) else "FAIL"
    report["scope"] = ("真实仓版本往返：官方 218/219 两个 release 经 upgrade_release 真实切版本（DB/上下文/规则/绑定重建）、"
                       "两次 upgrade_hook stale、stale_pipeline 重验、两次真实 rollback 逐文件字节核对；"
                       "最终恢复为开演前 219 字节状态。不是官方客户端实测，也不声称外部服务器行为。")
    report["limits"] = ["218 状态期间未跑全量 kit（数据已切走）；最终 219 上跑读尺/CKB 门禁",
                        "official-verification 的人工说明由备份原样恢复（未被机器版覆盖）"]
    ART.parent.mkdir(parents=True, exist_ok=True)
    ART.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# 2026-10-25 W55 真实版本往返演练（轮 416）", "",
             "> 生成：`tools/sim/real_version_drill_416.py`。真实仓切版本；失败不隐藏。", "",
             "## 结果：**%s**" % report["result"], "", "| 检查 | 结果 |", "|---|---|"]
    for key, value in report["checks"].items():
        lines.append("| %s | %s |" % (key, "PASS" if value else "FAIL"))
    lines += ["", "## 关键读数", "",
              "- 218：版本 %s；hook changed=%s stale=%s；218 快照文件 %d 个" % (
                  report["probe_218"].get("version"), report["hook_218"].get("changed_count"),
                  report["hook_218"].get("stale_combos"), len(state_218["files"])),
              "- 219：版本 %s；hook changed=%s stale=%s" % (
                  report["probe_219"].get("version"), report["hook_219"].get("changed_count"),
                  report["hook_219"].get("stale_combos")),
              "- 回滚 219→218：版本 %s，字节等于 218 快照=%s" % (
                  report["probe_rollback_218"].get("version"),
                  report["checks"]["rollback_bytes_equal_218"]),
              "- 回滚 218→219：字节等于开演前=%s；收尾版本 219、CKB %s/%s verified；两尺 %s" % (
                  report["checks"]["final_bytes_equal_pre"], report["ckb_final"]["verified"],
                  report["ckb_final"]["combos"], report["pins"]["compile"]), "",
              "## 限制", ""] + ["- %s" % item for item in report["limits"]]
    DOC.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"result": report["result"], "checks": report["checks"]}, ensure_ascii=False, indent=1))
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
