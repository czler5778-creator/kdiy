"""**一条命令收尾**（ITEM-0091 轮次机制 v2，goal 轮 160）。

替代此前每轮 6–8 次命令（台账事务、STATE/INDEX、manifest×2、gates、指针、心跳、关轮）。
用法（所有文本内容用文件传入，避免 shell 引号/长度问题）：

```
python -X utf8 tools/sim/round_close.py --round 160 --batch tool-investment \\
  --evidence-file scratch/r160/evidence.txt --tail-file scratch/r160/tail.txt \\
  --next-file scratch/r160/next.txt --doc-file scratch/r160/state.md \\
  --index-file scratch/r160/index.md --step-file scratch/r160/step.txt \\
  --note-file scratch/r160/note.txt [--clock-note-file ...] [--skip-clock]
```

步骤：①workpool 同事务（item.update evidence ＋ followup.save，gap 由 `followup_digest` 重建）
②STATE/INDEX 前插（幂等：已含该轮标记则跳过）③manifest→gates→manifest ④指针检查
⑤心跳（argv 直传）⑥`round_clock close`（可选）。
"""
import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'collab-system' / 'platform'))
sys.path.insert(0, str(ROOT / 'tools' / 'mechanics'))


def _read(path):
    return pathlib.Path(path).read_text(encoding='utf-8').strip() if path else ''


def _run(cmd, label):
    out = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', cwd=str(ROOT))
    text = ((out.stdout or '') + (out.stderr or '')).strip()
    print('[%s] exit=%s %s' % (label, out.returncode, text.splitlines()[-1][:160] if text else ''))
    return out.returncode, text


def _prepend(path, content, marker):
    if not content:
        print('[docs] %s：无内容，跳过' % path.name)
        return
    text = path.read_text(encoding='utf-8')
    if marker and marker in text:
        print('[docs] %s：已含标记 %r，跳过' % (path.name, marker))
        return
    path.write_text(content.rstrip() + '\n\n' + text, encoding='utf-8')
    print('[docs] %s：已前插 %d 字' % (path.name, len(content)))


def main(argv=None):
    parser = argparse.ArgumentParser(description='ITEM-0091 轮次收尾（v2）')
    parser.add_argument('--round', required=True)
    parser.add_argument('--batch', required=True)
    parser.add_argument('--evidence-file', required=True)
    parser.add_argument('--tail-file', required=True)
    parser.add_argument('--next-file', required=True)
    parser.add_argument('--doc-file', default='')
    parser.add_argument('--index-file', default='')
    parser.add_argument('--doc-marker', default='轮 ' + 'ROUND_MARKER')
    parser.add_argument('--step-file', default='')
    parser.add_argument('--note-file', default='')
    parser.add_argument('--clock-note-file', default='')
    parser.add_argument('--skip-clock', action='store_true')
    parser.add_argument('--dry-run', action='store_true', help='只校验文件与打印计划')
    args = parser.parse_args(argv)

    evidence = _read(args.evidence_file)
    tail = _read(args.tail_file)
    next_action = _read(args.next_file)
    doc = _read(args.doc_file)
    index = _read(args.index_file)
    step = _read(args.step_file)
    note = _read(args.note_file)
    marker = '轮 ' + args.round
    if not evidence or not tail or not next_action:
        print('缺少必需文本：evidence/tail/next 不能为空')
        return 1
    print('计划：round=%s batch=%s | evidence %d 字 | tail %d 字 | doc %d 字 | index %d 字'
          % (args.round, args.batch, len(evidence), len(tail), len(doc), len(index)))
    if args.dry_run:
        return 0

    import core
    import followup_digest
    import followups
    import workpool
    core.ROOT = ROOT

    row = [r for r in core.registry() if r['id'] == 'ITEM-0091'][0]
    old_evidence = str(row.get('evidence') or '')
    if marker in old_evidence and args.batch in old_evidence:
        print('台账：evidence 已含本轮标记，跳过 workpool 事务')
    else:
        records = followups.load(ROOT)['records']
        base = next((r for r in records if r['id'] == 'ITEM-0091-FULL-POOL-ROUTE'), None)
        if base is None:
            print('找不到承接 ITEM-0091-FULL-POOL-ROUTE')
            return 1
        updated = dict(base)
        updated['gap'] = followup_digest.build_digest(old_evidence + evidence, tail=tail, keep=30)
        updated['next_action'] = next_action
        payload = {
            'expected_revision': workpool.revision(ROOT),
            'operations': [
                {'operation': 'item.update', 'data': {'id': 'ITEM-0091', 'evidence': old_evidence + evidence}},
                {'operation': 'followup.save', 'data': {'origin_session': 'dsh-item0091-reaa-bridge-20261015',
                                                        'record': updated}},
            ],
        }
        tx = ROOT / ('artifacts/sim/full-pool-20261016/workpool-tx-b%s.json' % args.round)
        tx.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        code, _ = _run([sys.executable, '-X', 'utf8',
                        str(ROOT / 'collab-system/platform/workpool_cli.py'), 'apply', str(tx)], 'workpool')
        if code != 0:
            return code
        print('[workpool] gap_len=%d' % len(updated['gap']))

    _prepend(ROOT / 'docs/STATE.md', doc, marker)
    _prepend(ROOT / 'docs/INDEX.md', index, marker)

    for cmd, label in (
        ([sys.executable, '-X', 'utf8', str(ROOT / 'tools/mechanics/manifest.py'), '--write'], 'manifest'),
        ([sys.executable, '-X', 'utf8', str(ROOT / 'tools/mechanics/gates.py'), '--write'], 'gates'),
        ([sys.executable, '-X', 'utf8', str(ROOT / 'tools/mechanics/manifest.py'), '--write'], 'manifest2'),
        ([sys.executable, '-X', 'utf8', str(ROOT / 'tools/mechanics/check_item_pointers.py')], 'pointers'),
    ):
        _run(cmd, label)

    if step and note:
        # 心跳 `--step` 有 200 字上限：工具负责截断并提示（否则每轮都要人工改文案）
        if len(step) > 200:
            print('[heartbeat] step %d 字 > 200，自动截断（详细内容保留在 note/台账）' % len(step))
            step = step[:197] + '…'
        code, _ = _run([sys.executable, '-X', 'utf8',
                        str(ROOT / 'collab-system/platform/session.py'), 'heartbeat',
                        '--session', 'dsh-item0091-reaa-bridge-20261015', '--item', 'ITEM-0091',
                        '--state', 'working', '--step', step, '--note', note], 'heartbeat')
        if code != 0:
            return code
    if not args.skip_clock:
        clock_note = _read(args.clock_note_file) or ('round %s：%s 收尾（v2 round_close）' % (args.round, args.batch))
        _run([sys.executable, '-X', 'utf8', str(ROOT / 'tools/sim/round_clock.py'),
              'close', '--round', args.round, '--note', clock_note], 'clock')
    print('round_close 完成')
    return 0


if __name__ == '__main__':
    sys.exit(main())
