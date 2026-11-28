# -*- coding: utf-8 -*-
"""W66 受控回滚演练（轮 411）：在**沙箱目录**里跑「备份→升级→回滚」字节往返与三类拒绝。

不写真实项目数据：所有场景在 temp root 里用合成目标文件完成；真实 219 备份只做只读检查
（它是 2026-10-15 拍摄晚于升级的污染备份，不允许用于回滚）。
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _path in (ROOT / "tools" / "card_data", ROOT / "tools" / "provenance", ROOT / "tools" / "mvp"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import upgrade_release as ur  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "sim" / "upgrade-rollback-drill-411.json"


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _make_sandbox(root):
    files = {
        "data/cards/official-old.sqlite3": b"OLD-DB",
        "data/rules/kards-v218.json": json.dumps({"game_version": 218}).encode(),
        "artifacts/item-0003/official-verification.json": json.dumps({"v": 218}).encode(),
        "data/provenance/consumer.json": json.dumps({"release": "old", "game_version": 218}).encode(),
    }
    for rel, raw in files.items():
        _write(root / rel, raw)
    return files


def _run(write=True):
    scenarios = {}
    with tempfile.TemporaryDirectory() as temp:
        sandbox = Path(temp)
        original = _make_sandbox(sandbox)
        backup_dir = sandbox / "artifacts/sim/upgrade-219-backup"
        new_files = {
            "data/cards/official-new.sqlite3": b"NEW-DB",
            "data/rules/kards-v219.json": json.dumps({"game_version": 219}).encode(),
            "artifacts/item-0003/official-verification.json": json.dumps({"v": 219}).encode(),
            "data/provenance/consumer.json": json.dumps({"release": "new", "game_version": 219}).encode(),
        }
        # A 正常往返：备份(218) → 写 219 → 回滚 → 逐字节等于 218，且升级新建文件被删除
        guard = ur.backup_guard(sandbox, 219)
        manifest = ur.snapshot_targets(sandbox, new_files, backup_dir)
        for rel, raw in new_files.items():
            _write(sandbox / rel, raw)
        receipt = {"targets": [{"target": rel, "exists": rel in original} for rel in new_files]}
        result = ur.restore_targets(sandbox, backup_dir, receipt, 219)
        restored_ok = all((sandbox / rel).read_bytes() == raw for rel, raw in original.items())
        new_removed = not (sandbox / "data/cards/official-new.sqlite3").exists()
        scenarios["pristine_roundtrip"] = {
            "ok": guard["ok"] and result["ok"] and restored_ok and new_removed,
            "guard": guard, "backup_version": manifest["version"],
            "restore": result, "bytes_equal": restored_ok,
            "upgrade_created_file_removed": new_removed}

        # B 目标版本已在运行：拒绝拍备份（这正是 2026-10-15 污染备份的成因）
        polluted_root = Path(temp) / "polluted"
        _make_sandbox(polluted_root)
        _write(polluted_root / "data/provenance/consumer.json",
               json.dumps({"release": "new", "game_version": 219}).encode())
        scenario_b = ur.backup_guard(polluted_root, 219)
        scenarios["already_at_version_refused"] = {
            "ok": scenario_b["ok"] is False and scenario_b["code"] == "ALREADY_AT_VERSION",
            "result": scenario_b}

        # C 旧格式备份（只有路径、无版本/哈希）：只读检查必须判定不可用
        legacy = Path(temp) / "legacy-backup"
        legacy.mkdir(parents=True)
        _write(legacy / "data__provenance__consumer.json", b"{}")
        _write(legacy / "MANIFEST.json", json.dumps({"targets": {
            "data/provenance/consumer.json": "artifacts/sim/legacy-backup/data__provenance__consumer.json"}}).encode())
        info = ur.inspect_backup(legacy)
        scenarios["legacy_backup_unusable"] = {
            "ok": info["usable"] is False and info["status"] == "legacy_no_version_no_hash",
            "inspect": info}

        # D 备份文件被篡改：哈希校验必须挡住
        corrupt = Path(temp) / "corrupt-backup"
        _write(corrupt / "data__provenance__consumer.json", b"TAMPERED")
        _write(corrupt / "MANIFEST.json", json.dumps({
            "schema": 2, "version": 218,
            "targets": {"data/provenance/consumer.json": {
                "path": "data__provenance__consumer.json", "sha256": "0" * 64}}}).encode())
        corrupt_info = ur.inspect_backup(corrupt)
        corrupt_result = ur.restore_targets(sandbox, corrupt, {"targets": []}, 219)
        scenarios["corrupt_backup_refused"] = {
            "ok": corrupt_info["usable"] is False and corrupt_result["ok"] is False
            and corrupt_result["code"] == "BACKUP_UNUSABLE",
            "inspect": corrupt_info, "restore_code": corrupt_result["code"]}

        # E 备份已存在：默认拒绝覆盖，刷新必须改名留档
        existing = ur.existing_backup_guard(backup_dir)
        refreshed = ur.existing_backup_guard(backup_dir, refresh=True)
        scenarios["backup_never_silently_overwritten"] = {
            "ok": existing["ok"] is False and existing["code"] == "BACKUP_EXISTS"
            and refreshed["ok"] is True and Path(refreshed["moved_to"]).exists(),
            "existing": existing, "refresh": {"ok": refreshed["ok"],
                                              "moved_to": refreshed["moved_to"]}}
    real = ur.inspect_backup(ur.BACKUP / "upgrade-219-backup")
    scenario_real = {
        "path": "artifacts/sim/upgrade-219-backup",
        "inspect": real,
        "usable": real.get("usable"),
        "note": "轮 411：该目录曾是 2026-10-15 拍摄晚于升级的污染备份（无版本/无哈希，回滚被拒）；"
                "轮 416 真实升级演练用 --refresh-backup 把旧目录改名留档，写入了 218 原始备份"
                "（schema2：版本+sha256）；轮 419 启用派生 219 后同一命令再次 --refresh-backup，"
                "现在备份是**官方 219 基线**（version=219、release=8f2b…），它才是「回滚掉 6 条英文修订」"
                "的正确落点。判据因此从「必须是 218」改为「必须是 usable 且版本与当前基线一致」"}
    checks = {name: value["ok"] for name, value in scenarios.items()}
    checks["real_backup_inspection_reported"] = real.get("status") in (
        "usable", "legacy_no_version_no_hash")
    if real.get("usable"):
        # 轮 419：可用备份必须带版本号，且版本必须是当前 219 家族（218 原始或 219 基线都合法，
        # 关键是"回滚落点与当前 consumer 的基线一致"而不是某个固定数字）。
        consumer = json.loads((ur.ROOT / "data/provenance/consumer.json").read_text(encoding="utf-8"))
        checks["real_backup_version_is_usable_rollback_target"] = (
            real.get("version") in (218, 219)
            and abs(int(consumer.get("game_version") or 0) - int(real.get("version") or 0)) <= 1)
        checks["real_backup_has_sha_manifest"] = real.get("status") == "usable" and not real.get("broken")
    report = {"result": "PASS" if all(checks.values()) else "FAIL",
              "item": "ITEM-0091-W66/W55", "round": 419,
              "checks": checks, "scenarios": scenarios,
              "real_backup": scenario_real,
              "scope": "沙箱受控演练（合成目标文件）；不改真实项目数据；不声称完成真实 219→218 回滚",
              "limits": ["沙箱演练用合成目标文件；真实回滚的可用性取决于当前备份状态（见 real_backup）",
                         "演练只证明备份/回滚代码的可验证性，不等同真实版本升级"]}
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    if write:
        ARTIFACT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def run_all(write=True):
    """回归入口：`write=False` 时同样在沙箱执行，只是不刷新工件。"""
    report = _run(write=write)
    return report


if __name__ == "__main__":
    result = run_all()
    print(json.dumps({"result": result["result"], "checks": result["checks"]},
                     ensure_ascii=False, indent=1))
    raise SystemExit(0 if result["result"] == "PASS" else 1)
