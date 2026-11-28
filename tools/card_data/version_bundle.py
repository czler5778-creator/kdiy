"""Bind the active card, rules, mechanics, semantics and CKB files together.

Default previews the candidate; --check verifies the committed manifest;
--write replaces it atomically after all cross-version and hash checks pass.

Paths resolve through `tools/provenance/layout.py`: when `data/provenance/active.json`
names an immutable generation, the bundle is that generation's own
`data/provenance/current-bundle.json`; otherwise it is the repository's physical
bundle. `--check` additionally proves the manifest agrees with the pointer
(generation / game_version / release / bundle hash), so a half-published pointer
cannot pass as verified.

This is the readiness gate for one *version set*. It does not replace
`staged_release.py`, which builds every layer in isolation and publishes the pointer.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))
import layout  # noqa: E402

# Default manifest is the physical one; `verify()` follows the active pointer when the
# module attribute is untouched, and honours an explicit override (tests patch this).
_DEFAULT_MANIFEST = ROOT / 'data' / 'provenance' / 'current-bundle.json'
MANIFEST = _DEFAULT_MANIFEST


def read(layer: Path, rel: str) -> dict:
    return json.loads((layer / rel).read_text(encoding='utf-8'))


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def manifest_path(root=None) -> Path:
    if root is not None:
        return Path(root) / 'data' / 'provenance' / 'current-bundle.json'
    if Path(MANIFEST) != _DEFAULT_MANIFEST:
        return Path(MANIFEST)
    return layout.bundle_path()


def build(root=None) -> dict:
    """Cross-check every layer of one version set and hash its files.

    `root` names a data root (a staging tree or an immutable generation). Without it
    the active layer root is used (pointer generation, else the repository itself).
    """
    layer = Path(root) if root is not None else layout.layer_root()
    binding = read(layer, "data/provenance/consumer.json")
    version, release = binding["game_version"], binding["release"]
    release_rel = "data/provenance/releases/%s.json" % release
    release_data = read(layer, release_rel)
    report = read(layer, "artifacts/item-0003/official-verification.json")
    db_rel = report["database"].replace("\\", "/")
    profile_rel = "data/rules/kards-v%s.json" % version
    library_rel = "data/mechanics/library-v%s.json" % version
    semantics_dir = Path("data/mechanics/card-semantics-v%s" % version)
    latest = (layer / semantics_dir / "LATEST").read_text(encoding="utf-8").strip()
    summary_rel = (semantics_dir / ("summary-%s.json" % latest)).as_posix()
    profile, library = read(layer, profile_rel), read(layer, library_rel)
    summary = read(layer, summary_rel)
    ckb_meta = read(layer, "artifacts/kb/ckb-meta.json")
    coverage = read(layer, "artifacts/kb/ckb-coverage-v1.json")
    db = layer / db_rel
    db_sha = digest(db)
    checks = {
        "release_version": release_data["game_version"] == version,
        "profile_version": profile["game_version"] == version,
        "library_version": library["game_version"] == version,
        "semantics_version": summary["game_version"] == version,
        "ckb_version": ckb_meta["game_version"] == coverage["version"] == version,
        "database_id": report["version"] == profile["catalog_version"] == ckb_meta["catalog_version"],
        "database_content": db_sha == library["input_sha256"] == ckb_meta["catalog_sha256"],
        "library_database": library["input_database"].replace("\\", "/") == db_rel,
        "ckb_library": coverage["library_version"] == library["library_version"],
        "ckb_semantics": coverage["semantics_sha"] == latest,
    }
    bad = [name for name, ok in checks.items() if not ok]
    if bad:
        raise ValueError("版本包来源不一致：" + ", ".join(bad))
    files = ["data/provenance/consumer.json", release_rel, profile_rel, db_rel,
             "data/cards/official-context.json", library_rel,
             "data/mechanics/library-v%s.sqlite3" % version,
             "data/rules/rulings-unified.json", summary_rel,
             (semantics_dir / "LATEST").as_posix(),
             # 引擎/状态页用这份报告解析"现役卡池库"：它必须和库同版绑定，
             # 否则 generation 里缺了它，靠指针读数据的入口就解析不出库。
             "artifacts/item-0003/official-verification.json",
             "artifacts/kb/ckb-v1.sqlite3", "artifacts/kb/ckb-meta.json",
             "artifacts/kb/ckb-coverage-v1.json"]
    files += [p.relative_to(layer).as_posix() for p in sorted((layer / semantics_dir).glob("*"))
              if p.is_file()]
    files = sorted(set(files))
    if digest(layer / ckb_meta["ckb"]) != ckb_meta["ckb_sha256"]:
        raise ValueError("CKB 内容与元数据哈希不符")
    return {"schema": "kdiy.version_bundle/1", "game_version": version,
            "release": release, "catalog_version": report["version"],
            "library_version": library["library_version"], "semantics_version": latest,
            "files": {rel: digest(layer / rel) for rel in files}}


def verify(root=None) -> dict:
    layer = Path(root) if root is not None else layout.layer_root()
    expected = json.loads(manifest_path(root).read_text(encoding="utf-8"))
    actual = build(layer)
    if expected != actual:
        changed = [rel for rel in set(expected.get("files", {})) | set(actual["files"])
                   if expected.get("files", {}).get(rel) != actual["files"].get(rel)]
        raise ValueError("现役版本包不一致：" + ", ".join(sorted(changed)[:12]))
    if root is None:
        value = layout.pointer()
        if value is not None:
            directory = layout.active_generation()
            bundle_sha = hashlib.sha256(manifest_path(root).read_bytes()).hexdigest()
            binding = {
                "pointer_generation": value["generation"] == directory.name,
                "pointer_game_version": value["game_version"] == actual["game_version"],
                "pointer_release": value["release"] == actual["release"],
                "pointer_bundle_sha256": value["bundle_sha256"] == bundle_sha,
            }
            bad = [name for name, ok in binding.items() if not ok]
            if bad:
                raise ValueError("现役指针与版本包不一致：" + ", ".join(bad))
    return actual


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--root", default=None,
                        help="按指定数据根/ generation 目录读取（默认按现役层根）")
    args = parser.parse_args()
    if args.check and args.write:
        parser.error("--check 与 --write 不能同时使用")
    root = Path(args.root).resolve() if args.root else None
    try:
        candidate = build(root)
        if args.check:
            verify(root)
            print("VERSION_BUNDLE_OK", candidate["game_version"], len(candidate["files"]))
            return 0
        if not args.write:
            print(json.dumps({key: value for key, value in candidate.items() if key != "files"}
                             | {"file_count": len(candidate["files"])}, ensure_ascii=False, indent=2))
            return 0
        target = manifest_path(root)
        if target.is_file():
            backup = target.with_name(target.name + ".bak-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
            shutil.copy2(target, backup)
        fd, name = tempfile.mkstemp(prefix="bundle-", suffix=".tmp", dir=target.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
                json.dump(candidate, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
            os.replace(name, target)
        finally:
            if os.path.exists(name):
                os.unlink(name)
        verify(root)
        print("VERSION_BUNDLE_WRITTEN", candidate["game_version"], len(candidate["files"]))
        return 0
    except (OSError, KeyError, ValueError, TypeError) as error:
        print("VERSION_BUNDLE_FAILED", error)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
