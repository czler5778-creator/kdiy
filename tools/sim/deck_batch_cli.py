# -*- coding: utf-8 -*-
"""W-14：一键批量对局入口（CLI）。

用法：
    python -X utf8 tools/sim/deck_batch_cli.py --seeds 8 --max-steps 120 --out out.json

输出：JSON 报告（legal_deck_batch 全量结果）＋一行摘要；退出码 0 表示
`illegal_from_legal_list=0 且 replay_ok=matches 且 decks_valid=matches`，否则 1（如实红）。
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / "tools" / "sim"
if str(SIM) not in sys.path:
    sys.path.insert(0, str(SIM))

import legal_deck_batch as ldb  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description="合法 39 张卡组批量对局（一键）")
    parser.add_argument("--seeds", type=int, default=8)
    parser.add_argument("--max-steps", type=int, default=120)
    parser.add_argument("--main", default="Germany")
    parser.add_argument("--opp-main", default="Soviet")
    parser.add_argument("--out", default="")
    args = parser.parse_args(argv)
    report = ldb.run_batch(range(1, args.seeds + 1), main=args.main,
                           opp_main=args.opp_main, max_steps=args.max_steps)
    summary = report["summary"]
    payload = json.dumps(report, ensure_ascii=False, indent=1)
    if args.out:
        path = pathlib.Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(payload + "\n", encoding="utf-8")
        print("报告：", path)
    print(json.dumps({"summary": summary, "batch_hash": report["batch_hash"]},
                     ensure_ascii=False))
    ok = (summary["illegal_from_legal_list"] == 0
          and summary["replay_ok"] == summary["matches"]
          and summary["decks_valid"] == summary["matches"])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
