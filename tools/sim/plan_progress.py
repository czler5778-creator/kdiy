"""计划期进度/耗时台账（只读）：从 `artifacts/sim/round-clock.jsonl` 派生。

用途（所有者 2026-10-21 要求「注意记录耗时」）：每轮/累计都给**墙钟**与**卡数/小时**，
不再用"轮数"掩盖真实速率。

用法：
    python -X utf8 tools/sim/plan_progress.py            # 计划期（默认 round>=255）
    python -X utf8 tools/sim/plan_progress.py --from 253
    python -X utf8 tools/sim/plan_progress.py --json out.json
"""
import argparse
import datetime
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
LOG = ROOT / 'artifacts' / 'sim' / 'round-clock.jsonl'


def load_rounds():
    starts, rows = {}, []
    for line in LOG.read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        if item.get('event') == 'start':
            starts[int(item['round'])] = item['at']
        elif item.get('event') == 'close':
            start = starts.get(int(item['round']))
            note = item.get('note') or ''
            _matches = re.findall(r'(?:unwired|未接线)\s*(\d+)→(\d+)', note)
            delta = None
            if _matches:
                delta = int(_matches[-1][0]) - int(_matches[-1][1])
            minutes = item.get('minutes')
            if not minutes and start:
                minutes = (datetime.datetime.fromisoformat(item['at'])
                           - datetime.datetime.fromisoformat(start)).total_seconds() / 60.0
            rows.append({'round': int(item['round']), 'start': start, 'end': item['at'],
                         'minutes': minutes, 'note': note, 'credits': delta})
    rows.sort(key=lambda row: row['round'])
    return rows


def fmt(value):
    return '-' if value is None else str(value)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--from', dest='start_round', type=int, default=255)
    parser.add_argument('--json')
    args = parser.parse_args()

    rows = [row for row in load_rounds() if row['round'] >= args.start_round]
    if not rows:
        print('没有匹配的轮次记录')
        return 1
    total_minutes = sum(row['minutes'] or 0 for row in rows)
    total_credits = sum(row['credits'] or 0 for row in rows)
    first_start = rows[0]['start']
    last_end = rows[-1]['end']
    elapsed = (datetime.datetime.fromisoformat(last_end)
               - datetime.datetime.fromisoformat(first_start)).total_seconds() / 60.0
    print('轮次  起 → 止                        墙钟(分)  未接线Δ  卡/小时(墙钟)')
    for row in rows:
        rate = None
        if row['minutes'] and row['credits'] is not None:
            rate = row['credits'] / (row['minutes'] / 60.0)
        print('%-5s %s → %s  %7s  %8s  %s'
              % (row['round'], (row['start'] or '')[11:19], (row['end'] or '')[11:19],
                 fmt(round(row['minutes'] or 0, 1)), fmt(row['credits']),
                 '-' if rate is None else '%.1f' % rate))
    print()
    print('合计：%d 轮｜墙钟 %.1f 分（%.2f 小时）｜真实跨度 %.1f 分（%.2f 小时）'
          % (len(rows), total_minutes, total_minutes / 60.0, elapsed, elapsed / 60.0))
    print('认账：%d 张｜按墙钟 %.1f 张/小时｜按真实跨度 %.1f 张/小时｜墙钟覆盖 %.0f%%'
          % (total_credits,
             total_credits / max(total_minutes / 60.0, 1e-9),
             total_credits / max(elapsed / 60.0, 1e-9),
             min(100.0, total_minutes / max(elapsed, 1e-9) * 100.0)))
    if args.json:
        pathlib.Path(args.json).write_text(json.dumps({
            'rows': rows, 'total_minutes': total_minutes, 'elapsed_minutes': elapsed,
            'total_credits': total_credits}, ensure_ascii=False, indent=1), encoding='utf-8')
        print('JSON →', args.json)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
