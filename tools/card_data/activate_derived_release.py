# -*- coding: utf-8 -*-
"""W67 启用：把暂存派生 219 落成正式 release 文件（所有者 2026-10-25 选定 B 路线）。

口径（所有者 2026-10-25）：
  · B 路线 —— 6 条英文以**官方公告**为准落定；
  · 结论必须保留「以公告为准、客户端未核」，不得删除。

本工具只做「证明 + 落盘」，不碰 consumer.json / DB / profile：
  1. 用 **LF 字节**重序列化暂存对象，证明 `sha256(payload) == derived_id`。
     依据 `tools/provenance/store.py::load`：release 的文件名必须等于文件内容哈希，
     而暂存盘文件是 CRLF（sha 与 derived_id 不等），不能直接复制。
  2. 证明相对官方 219 只差 **6 条 en-EN**，且 base 官方文件未被改动。
  3. 写入 `data/provenance/releases/<derived_id>.json`（已存在则要求字节完全一致）。

用法：
  python -X utf8 tools/card_data/activate_derived_release.py           # 演练（默认，不写）
  python -X utf8 tools/card_data/activate_derived_release.py --apply   # 写入 release 文件
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STAGING = ROOT / "artifacts/sim/full-pool-20261016/derived-219-en-staging.json"
STAGING_VERIFICATION = ROOT / "artifacts/sim/full-pool-20261016/derived-219-en-verification.json"
RELEASES = ROOT / "data/provenance/releases"
ARTIFACT = ROOT / "artifacts/sim/full-pool-20261016/derived-219-activation.json"
OWNER_DECISION = {
    "date": "2026-10-25",
    "route": "B",
    "text": "所有者选定 B：6 条英文以官方公告为准落定，结论保留「客户端未核」",
}
REQUIRED_LIMIT = "以公告为准、客户端未核"


def payload_lf(obj) -> bytes:
    """与 stage_en_correction.py 相同的序列化口径（indent=1 + 行尾 \\n，LF）。"""
    return (json.dumps(obj, ensure_ascii=False, indent=1) + "\n").encode("utf-8")


def flat(node, prefix="") -> dict:
    out = {}
    if isinstance(node, dict):
        for key, value in node.items():
            out.update(flat(value, prefix + "/" + str(key)))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            out.update(flat(value, prefix + "/" + str(index)))
    else:
        out[prefix] = node
    return out


def build_report() -> dict:
    problems: list[str] = []
    if not STAGING.exists():
        return {"result": "FAIL", "problems": ["暂存文件不存在：%s" % STAGING]}
    staging_obj = json.loads(STAGING.read_text(encoding="utf-8"))
    payload = payload_lf(staging_obj)
    derived_id = hashlib.sha256(payload).hexdigest()

    provenance = staging_obj.get("provenance") or {}
    base_id = provenance.get("base_release_id")
    base_path = RELEASES / ("%s.json" % base_id)
    if not base_id or not base_path.exists():
        return {"result": "FAIL", "problems": ["派生 provenance 缺 base_release_id 或官方 base 不存在"]}

    base_raw = base_path.read_bytes()
    base_sha = hashlib.sha256(base_raw).hexdigest()
    if base_sha != base_id:
        problems.append("官方 base 文件内容哈希不等于其文件名（%s != %s）：base 可能已被改动" % (base_sha, base_id))
    base_obj = json.loads(base_raw.decode("utf-8"))

    if base_obj.get("game_version") != staging_obj.get("game_version"):
        problems.append("派生与官方 game_version 不一致")
    base_cards = base_obj["cards"]
    derived_cards = staging_obj["cards"]
    if set(base_cards) != set(derived_cards):
        problems.append("派生与官方卡集合不一致（added=%d removed=%d）" % (
            len(set(derived_cards) - set(base_cards)), len(set(base_cards) - set(derived_cards))))

    corrections = provenance.get("corrections") or {}
    changed = {}
    for card_id in sorted(set(base_cards) | set(derived_cards)):
        fa, fb = flat(base_cards.get(card_id, {})), flat(derived_cards.get(card_id, {}))
        diffs = {path: {"old": fa.get(path), "new": fb.get(path)}
                 for path in sorted(set(fa) | set(fb)) if fa.get(path) != fb.get(path)}
        if diffs:
            changed[card_id] = diffs

    only_six = (set(changed) == set(corrections)
                and all(set(changed[c]) == {"/json/text/en-EN"} for c in changed))
    if not only_six:
        problems.append("派生相对官方差异不止 6 条 en-EN：%s" % sorted(changed))
    # provenance.corrections.old 记的是「公告旧句」，与 base 里的实际旧句未必逐字相同
    # （例：yokosuka_e14y 公告旧句含 Blitz, Intel 2，base 实际旧句不含）。
    # 因此只以 corrections.new 为准，并要求 base 实际旧句 != 新句（确实发生了改写）。
    values_ok = only_six and all(
        changed[c]["/json/text/en-EN"]["new"] == (corrections[c] or {}).get("new")
        and changed[c]["/json/text/en-EN"]["old"] != changed[c]["/json/text/en-EN"]["new"]
        for c in changed)
    if only_six and not values_ok:
        problems.append("派生 en-EN 新句与 provenance.corrections.new 不一致，或新旧相同")

    target = RELEASES / ("%s.json" % derived_id)
    existed = target.exists()
    same_bytes = existed and target.read_bytes() == payload
    if existed and not same_bytes:
        problems.append("目标 release 文件已存在但字节不同：%s" % target.name)

    # 用平台同口径校验：文件名 == 内容哈希，且 store.load 可读。
    # 演练阶段目标文件尚不存在属预期，只有已存在时才校验。
    store_ok = None
    if not problems and existed:
        sys.path.insert(0, str(ROOT / "tools/provenance"))
        import store  # noqa: E402
        try:
            loaded = store.load(RELEASES, derived_id)
            store_ok = loaded.get("game_version") == staging_obj.get("game_version")
        except Exception as error:  # pragma: no cover - 防御
            store_ok = False
            problems.append("store.load 校验失败：%r" % (error,))

    return {
        "result": "PASS" if not problems else "FAIL",
        "task": "W67-derive-activation",
        "round": 419,
        "owner_decision": OWNER_DECISION,
        "staging": {"path": str(STAGING.relative_to(ROOT)),
                    "file_sha256": hashlib.sha256(STAGING.read_bytes()).hexdigest(),
                    "has_crlf": b"\r\n" in STAGING.read_bytes()},
        "derived": {"id": derived_id, "payload_sha256": derived_id,
                    "target_path": str(target.relative_to(ROOT)),
                    "game_version": staging_obj.get("game_version"),
                    "cards": len(derived_cards)},
        "base": {"id": base_id, "sha256": base_sha, "unchanged": base_sha == base_id,
                 "game_version": base_obj.get("game_version")},
        "diff_vs_official_219": changed,
        "diff_only_six_en_fields": only_six,
        "values_match_provenance": values_ok,
        "protected_zh_numeric_unchanged": only_six,
        "store_load_ok": store_ok,
        "target_exists": existed,
        "target_bytes_identical": same_bytes,
        "wrote": False,
        "problems": problems,
        "limits": ["6 条英文以官方公告为准；官方客户端英文未核（所有者 2026-10-25 B 路线）"],
        "required_limit_sentence": REQUIRED_LIMIT,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="真正写入 releases 目录（默认只演练）")
    args = parser.parse_args()

    report = build_report()
    if args.apply and report["result"] == "PASS" and not report["target_exists"]:
        target = ROOT / report["derived"]["target_path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload_lf(json.loads(STAGING.read_text(encoding="utf-8"))))
        report["wrote"] = True
        report["target_exists"] = target.exists()
        report["target_bytes_identical"] = target.read_bytes() == payload_lf(
            json.loads(STAGING.read_text(encoding="utf-8")))
        if hashlib.sha256(target.read_bytes()).hexdigest() != report["derived"]["id"]:
            report["result"] = "FAIL"
            report["problems"].append("写入后哈希不等于 derived_id")
        else:
            sys.path.insert(0, str(ROOT / "tools/provenance"))
            import store  # noqa: E402
            try:
                loaded = store.load(RELEASES, report["derived"]["id"])
                report["store_load_ok"] = loaded.get("game_version") == report["derived"]["game_version"]
                if not report["store_load_ok"]:
                    report["result"] = "FAIL"
                    report["problems"].append("store.load 版本不符")
            except Exception as error:
                report["store_load_ok"] = False
                report["result"] = "FAIL"
                report["problems"].append("store.load 校验失败：%r" % (error,))
    elif args.apply and report["target_exists"] and report["target_bytes_identical"]:
        report["wrote"] = False
        report["note"] = "目标已存在且字节一致，无需重写"

    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "diff_vs_official_219"},
                     ensure_ascii=False, indent=1))
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
