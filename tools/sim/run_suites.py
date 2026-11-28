"""Isolated unittest processes with bounded concurrency and per-run evidence."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time


def source_hash(root):
    digest = hashlib.sha256()
    for path in sorted((root / "tools/sim").glob("*.py")):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def run_suites(paths, output, batch="18", jobs=1, root=None):
    if jobs not in range(1, 9):
        raise ValueError("jobs must be 1..8")
    root = Path(root or Path.cwd()).resolve()
    output = Path(output).resolve()
    paths = sorted(Path(p).resolve() for p in paths)
    if len({p.stem for p in paths}) != len(paths):
        raise ValueError("duplicate suite stems")
    before_hash = source_hash(root)
    started = time.perf_counter()

    def run(path):
        evidence = output.parent / (output.stem + "-suite-artifacts") / path.stem
        evidence.mkdir(parents=True, exist_ok=True)
        # 轮 218（性能）：**内外层并行配对**——外层 jobs 个套件进程时，内层分片并行度
        # 取 max(1, cpu//jobs)，把总进程数钉在 CPU 上限附近（此前 8×12≈96 进程抢核，
        # 实测所有对局重套件统一慢 ~2.2×）。调用方显式设置 KARDS_INNER_WORKERS 时尊重之。
        cpu = os.cpu_count() or 4
        inner_workers = os.environ.get('KARDS_INNER_WORKERS') or str(
            max(4, cpu // max(1, jobs)))
        batch_workers = os.environ.get('KARDS_BATCH_WORKERS') or str(
            max(2, cpu // max(1, jobs)))
        env = dict(os.environ, KARDS_SIM_EVIDENCE_DIR=str(evidence),
                   KARDS_INNER_WORKERS=inner_workers,
                   KARDS_BATCH_WORKERS=batch_workers)
        tick = time.perf_counter()
        p = subprocess.run([sys.executable, "-X", "utf8", str(path)], cwd=root,
                           env=env, capture_output=True, text=True, encoding="utf-8")
        text = p.stdout + p.stderr
        count = re.search(r"Ran (\d+) tests?", text)
        skip = re.search(r"skipped=(\d+)", text)
        return {"suite": path.name, "exit_code": p.returncode,
                "tests": int(count[1]) if count else None,
                "skipped": int(skip[1]) if skip else 0, "output": text,
                "wall_seconds": time.perf_counter() - tick, "evidence_dir": str(evidence)}

    with ThreadPoolExecutor(max_workers=jobs) as executor:
        rows = list(executor.map(run, paths))
    after_hash = source_hash(root)
    passed = bool(rows) and before_hash == after_hash and all(
        r["exit_code"] == 0 and r["tests"] is not None and r["tests"] > 0
        and r["skipped"] == 0 for r in rows)
    report = {"item": "ITEM-0091", "batch": batch, "jobs": jobs,
              "wall_seconds": time.perf_counter() - started,
              "source_hash": before_hash, "source_unchanged": before_hash == after_hash,
              "suites": len(rows), "tests": sum(r["tests"] or 0 for r in rows),
              "skipped": sum(r["skipped"] for r in rows), "passed": passed, "rows": rows}
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_suffix(output.suffix + ".tmp")
    temp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(output)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="artifacts/sim/batch18-tests.json")
    parser.add_argument("--batch", default="18")
    parser.add_argument("--jobs", type=int, choices=range(1, 9), default=1)
    args = parser.parse_args()
    report = run_suites(Path("tools/sim").glob("test_sim_*.py"), args.output, args.batch, args.jobs)
    print({k: v for k, v in report.items() if k != "rows"})
    for row in report["rows"]:
        if row["exit_code"] or not row["tests"] or row["skipped"]:
            print(row["suite"], row["output"][-2000:])
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
