"""轮次墙钟记录器（ITEM-0091，诚实计时）。

为什么需要它：此前我用**机器时间**（fast_pins／read_pins／round_kit 的耗时）描述"一轮要多久"，
实测差了一个数量级——产物 mtime 显示真实轮次墙钟是 **20-35 分钟**，而机器时间只占 ~5 分钟。
差值来自：助手侧每步的推理/往返延迟、被阻塞的长命令、以及多轮 pin 修正循环。

用法（Lead 每轮开头与收口各调一次）：
    python -X utf8 tools/sim/round_clock.py start --round 30
    python -X utf8 tools/sim/round_clock.py close --round 30 --note "…"
    python -X utf8 tools/sim/round_clock.py report        # 全部轮次的墙钟
日志：artifacts/sim/round-clock.jsonl（append-only，逐轮一行）
"""
import argparse
import datetime
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
LOG = ROOT / 'artifacts' / 'sim' / 'round-clock.jsonl'


def _append(payload):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open('a', encoding='utf-8') as handle:
        handle.write(json.dumps(payload, ensure_ascii=False) + '\n')


def _load():
    if not LOG.exists():
        return []
    return [json.loads(line) for line in LOG.read_text(encoding='utf-8').splitlines() if line.strip()]


def _now():
    return datetime.datetime.now()


def cmd_start(args):
    _append({'event': 'start', 'round': args.round, 'at': _now().isoformat(timespec='seconds')})
    print('round %s start recorded' % args.round)


def cmd_close(args):
    records = _load()
    start = None
    for row in reversed(records):
        if row.get('event') == 'start' and row.get('round') == args.round:
            start = row
            break
    if start is None:
        raise SystemExit('没有 round %s 的 start 记录' % args.round)
    began = datetime.datetime.fromisoformat(start['at'])
    ended = _now()
    minutes = (ended - began).total_seconds() / 60.0
    _append({'event': 'close', 'round': args.round, 'at': ended.isoformat(timespec='seconds'),
             'wall_minutes': round(minutes, 1), 'note': args.note})
    print('round %s 墙钟 %.1f 分钟' % (args.round, minutes))


def cmd_report(_args):
    records = _load()
    starts = {row['round']: row['at'] for row in records if row.get('event') == 'start'}
    for row in records:
        if row.get('event') != 'close':
            continue
        began = datetime.datetime.fromisoformat(starts.get(row['round'], row['at']))
        ended = datetime.datetime.fromisoformat(row['at'])
        print('round %-3s %s → %s  %6.1f 分钟  %s'
              % (row['round'], began.strftime('%H:%M:%S'), ended.strftime('%H:%M:%S'),
                 row.get('wall_minutes') or (ended - began).total_seconds() / 60.0,
                 row.get('note') or ''))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('start', 'close', 'report'))
    parser.add_argument('--round', default='')
    parser.add_argument('--note', default='')
    args = parser.parse_args()
    if args.action == 'start':
        cmd_start(args)
    elif args.action == 'close':
        cmd_close(args)
    else:
        cmd_report(args)


if __name__ == '__main__':
    main()
