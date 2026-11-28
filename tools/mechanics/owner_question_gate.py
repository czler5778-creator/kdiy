# -*- coding: utf-8 -*-
"""提问门禁：拟向所有者提问前，必须先在 ask_guard 命令中命中已答裁定。

回归数据：data/rules/owner-question-regressions.json
运行：python -X utf8 tools/mechanics/owner_question_gate.py [--json]
退出码：0=全部命中；1=有回归未命中（禁止向所有者提问，先读裁定）。
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mechanics"))
import ask_guard  # noqa: E402

REGRESSIONS = ROOT / "data" / "rules" / "owner-question-regressions.json"


def run():
    data = json.loads(REGRESSIONS.read_text(encoding="utf-8"))
    ledger = ask_guard.load()
    rows = []
    for case in data["questions"]:
        if case.get("status") != "answered":
            continue
        hits = ask_guard.search(case["question"], ledger=ledger, threshold=0.08, limit=12)
        answered_ids = {h["id"] for h in hits if h["status"] == "answered"}
        missing = [expected for expected in case["expected_answered"]
                   if expected not in answered_ids]
        rows.append({"id": case["id"], "question": case["question"],
                     "expected": case["expected_answered"],
                     "matched": sorted(answered_ids),
                     "missing": missing, "ok": not missing})
    return {"schema": 1, "task": "owner-question-gate",
            "result": "PASS" if all(r["ok"] for r in rows) else "FAIL",
            "cases": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    payload = run()
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=1))
    else:
        print("owner_question_gate:", payload["result"])
        for row in payload["cases"]:
            print("  %-16s %s  expected=%s" % (row["id"], "OK" if row["ok"] else "FAIL",
                                               ",".join(row["expected"])))
            if row["missing"]:
                print("    未命中:", ",".join(row["missing"]))
    sys.exit(0 if payload["result"] == "PASS" else 1)
