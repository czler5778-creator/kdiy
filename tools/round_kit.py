"""回合工具箱（ITEM-0091 过程加速器）。

**为什么需要**：本会话的实测瓶颈有三个——
  1. 台账登记原先是「PowerShell 内嵌 Python 字符串」，因 ASCII 引号/全角符号**失败过 7 次**，
     每次都白扔一整轮调用；
  2. 每轮把「改动 → py_compile → 全量套件 → 门禁 → 回执」拆成 3~4 次调用；
  3. 改坏树后的恢复靠临时命令，本会话发生过 3 次（漏 import／放宽过宽／误删代码块）。

**本工具把这三件事各压成一条命令**：
  python -X utf8 tools/round_kit.py check            # 预检＋回归＋门禁＋回执，一条命令出状态
  python -X utf8 tools/round_kit.py ledger <facts.json>   # 用 JSON 文件登记台账（零引号风险）
  python -X utf8 tools/round_kit.py snap [名字]      # 改动前快照 tools/sim（默认 latest-rollback）
  python -X utf8 tools/round_kit.py restore [名字]   # 一条命令回滚 tools/sim

用法纪律（配合既有台账纪律）：
  · 改核心前先 `snap`；`check` 里带 `--compile` 预检（默认开启），py_compile 失败立即停；
  · `ledger` 只接受 **JSON 文件**（由 write 工具写入，绕开一切引号问题）；
  · `check` 末尾打印**一行紧凑状态**，便于粘贴进台账与答复。
"""
import argparse
import ast
import hashlib
import json
import pathlib
import re
import shutil
import os
import subprocess
import sys
from types import SimpleNamespace

ROOT = pathlib.Path(__file__).resolve().parent.parent
SIM = ROOT / 'tools' / 'sim'
SNAPS = ROOT / 'artifacts' / 'sim' / 'snapshots'


def _py(*args):
    # 轮 423：kit 内所有子步骤都走临时反馈日志 + 测试标记（不写共享 learning 日志）
    env = dict(os.environ, KARDS_TEST_MODE='1',
               CKB_FEEDBACK_LOG=str(ROOT / 'artifacts' / 'sim' / 'test-runs' /
                                    ('feedback-%d.jsonl' % os.getpid())))
    return subprocess.run([sys.executable, '-X', 'utf8', *args],
                          cwd=str(ROOT), capture_output=True, text=True, env=env)


# ── check ────────────────────────────────────────────────────────────
def cmd_check(args):
    steps = []
    # ① 预检：所有 tools/sim/*.py 必须能编译（本会话三次红树的根因都在这一步能拦住）
    compile_fail = []
    paths = sorted(SIM.glob('*.py'))
    compile_processes = 1
    # 轮 335：套件数已接近 480，一次性把全部路径放进命令行会撞 Windows 命令行长度（WinError 206）
    # ⇒ 分块预编译，任一块失败即进入逐文件诊断。
    CHUNK = 80
    preflight = SimpleNamespace(returncode=0, stdout='', stderr='')
    for _start in range(0, len(paths), CHUNK):
        _chunk = paths[_start:_start + CHUNK]
        _proc = _py('-m', 'py_compile',
                    *(str(path.relative_to(ROOT)) for path in _chunk))
        if _proc.returncode != 0:
            preflight = _proc
            break
    if preflight.returncode != 0:
        # 绿色路径一次编译全部；红色路径逐文件诊断，保留完整错误列表。
        for path in paths:
            r = _py('-m', 'py_compile', str(path.relative_to(ROOT)))
            compile_processes += 1
            if r.returncode != 0:
                compile_fail.append((path.name, (r.stderr or '').strip().splitlines()[-1:]))
        if not compile_fail:
            compile_fail.append(('batch', (preflight.stderr or '').strip().splitlines()[-1:]))
    steps.append({'step': 'py_compile', 'failed': len(compile_fail), 'processes': compile_processes})
    if compile_fail:
        for name, err in compile_fail:
            print('py_compile 失败: %s → %s' % (name, err))
        print('STATUS 预检失败：先修语法再跑后续（未执行套件）')
        return 1
    # ①.5 轮 229：**deploy 三计数自动同步**（任何执行尺状态变化都可能改变「部署支持」计数；
    # 手工漏跑会让 kit 在 `deploy_action_adversarial` 上以"计数漂移"失败并被迫重跑 —— 连续两轮如此）。
    dcount = _py('tools/sim/deploy_counts_sync.py')
    drift = [line.strip() for line in ((dcount.stdout or '') + (dcount.stderr or '')).splitlines()
             if '漂移' in line]
    steps.append({'step': 'deploy_counts_sync', 'exit': dcount.returncode,
                  'drift': drift[:6], 'synced': dcount.returncode == 0})
    if dcount.returncode != 0:
        print('STATUS 预检失败：deploy_counts_sync exit=%s（不静默跳过）' % dcount.returncode)
        return 1
    # ①.52 全池 1646 双尺门禁（含 93 张官方无效果文本卡）
    fp = _py('tools/sim/full_pool_1646.py', '--json')
    try:
        fp_payload = json.loads(fp.stdout or '{}')
    except Exception:
        fp_payload = {}
    fp_ok = fp.returncode == 0 and fp_payload.get('ok') is True
    steps.append({'step': 'full_pool_1646', 'exit': fp.returncode, 'ok': fp_ok,
                  'official_cards': fp_payload.get('official_cards'),
                  'compile': fp_payload.get('compile'),
                  'execution': {k: fp_payload.get('execution', {}).get(k)
                                for k in ('total_rows', 'needs_wiring')}})
    if not fp_ok:
        print('STATUS 全池 1646 门禁失败：双尺未达 1646/0/0（继续跑全量，最终 kit 必红）')
    # ①.55 提问门禁：向所有者提问前必须先命中已答裁定（DOC-R67 重复提问事故）
    oqg = _py('tools/mechanics/owner_question_gate.py', '--json')
    try:
        oqg_payload = json.loads(oqg.stdout or '{}')
    except Exception:
        oqg_payload = {}
    oqg_ok = oqg.returncode == 0 and oqg_payload.get('result') == 'PASS'
    steps.append({'step': 'owner_question_gate', 'exit': oqg.returncode,
                  'ok': oqg_ok, 'cases': len(oqg_payload.get('cases') or [])})
    if not oqg_ok:
        print('STATUS 提问门禁失败：拟提问命中已答裁定或回归缺失（继续跑全量，最终 kit 必红）')
    # ①.6 能力循环门禁（W-43）：spec→模拟→CKB→AI 查询→失效→重验，一条命令
    cap = _py('tools/kb/e2e_capability_cycle.py')
    cap_line = (cap.stdout or '').strip().splitlines()[-1:] or ['']
    cap_ok = cap.returncode == 0 and '"ok": true' in (cap.stdout or '')
    steps.append({'step': 'capability_cycle', 'exit': cap.returncode,
                  'ok': cap_ok, 'line': cap_line[0][:200]})
    if not cap_ok:
        print('STATUS 能力循环门禁失败：e2e exit=%s（继续跑全量以保留证据，最终 kit 必红）' % cap.returncode)
    # ② 全量回归
    r = _py('artifacts/sim/verify_batch18.py', '--output', args.suite_report, '--batch', args.batch,
            '--jobs', str(getattr(args, 'jobs', 1)))
    tail = (r.stdout or '').strip().splitlines()[-1:] or ['']
    steps.append({'step': 'suite', 'line': tail[0][:160], 'exit': r.returncode})
    # ③ 门禁
    g = _py('tools/mechanics/gates.py')
    gate_line = next((l for l in (g.stdout or '').splitlines() if l.startswith('gates:')), '')
    steps.append({'step': 'gates', 'line': gate_line.strip(), 'exit': g.returncode})
    # ④ 回执（第二把尺）摘要
    rc = _py('tools/sim/receipt_execution_coverage.py')
    receipt = {}
    keys = ('纳入统计的卡', '触发已归类但未接线', '卡片规则已接线（授予）',
            '有意拒绝（等客户端依据）', '有意拒绝（随机分配细则未核实）',
            '有意拒绝（反制未建模）', '部署已接线', '打出即结算')
    for line in ((rc.stdout or '') + (rc.stderr or '')).splitlines():
        s = line.strip()
        for key in keys:
            if key in s:
                m = re.search(r'(\d+)\s*张', s)      # 行尾形如：…：1098 张
                if m:
                    receipt[key] = m.group(1)
    steps.append({'step': 'receipt', 'summary': receipt, 'exit': rc.returncode})
    # ⑤ 一行紧凑状态（判据取自解析结果，而不是字符串匹配最后一行）
    # Human summaries are truncated; verdict must parse the complete runner output.
    suite_summary = None
    for line in (r.stdout or '').splitlines():
        try:
            candidate = ast.literal_eval(line)
        except (ValueError, SyntaxError):
            continue
        if isinstance(candidate, dict) and 'passed' in candidate:
            suite_summary = candidate
            break
    suite_ok = r.returncode == 0 and suite_summary is not None and suite_summary.get('passed') is True
    steps[1]['passed'] = suite_ok
    gate_match = re.fullmatch(r'gates:\s*(\d+)\s*\|\s*passed:\s*(\d+)\s*\|\s*result:\s*PASS', gate_line.strip())
    gates_ok = (g.returncode == 0 and gate_match is not None
                and int(gate_match[1]) > 0 and gate_match[1] == gate_match[2])
    print('STATUS | %s | %s | 回执(exit=%s) %s' % (
        tail[0][:110], gate_line.strip(), rc.returncode,
        ' '.join('%s=%s' % (k.replace('有意拒绝', '拒绝'), v) for k, v in receipt.items())))
    # ⑥ 绿色留痕：一次全绿 = 一份"最近绿色源码"快照，供下一批改前回滚
    #    （修的是本会话出现两次的过程缺陷：开工前忘 snap，改完只剩反向补丁）
    if suite_ok and gates_ok and rc.returncode == 0 and args.json:
        steps.append(_green_snapshot())
    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(steps, ensure_ascii=False, indent=2), encoding='utf-8')
        print('明细 → %s' % args.json)
    return 0 if (suite_ok and gates_ok and cap_ok and oqg_ok and fp_ok and rc.returncode == 0) else 1


# ── ledger ───────────────────────────────────────────────────────────
def cmd_ledger(args):
    payload = json.loads(pathlib.Path(args.facts).read_text(encoding='utf-8'))
    expected = payload.get('expected_revision') if isinstance(payload,dict) else None
    rows = payload.get('rows') or [payload] if isinstance(payload,dict) else payload
    sys.path.insert(0, str(ROOT / 'collab-system' / 'platform'))
    import core
    import followups
    items = core.registry()
    import workpool
    with workpool.transaction(ROOT,expected):
        for row in rows:
            followups.upsert(str(ROOT), row, items)
            print('upserted %s [%s]' % (row.get('id'), row.get('status')))
    print('共登记 %d 条（JSON 文件输入，无引号风险）' % len(rows))
    return 0


# ── snap / restore ───────────────────────────────────────────────────
def _snap_dir(name):
    return SNAPS / ('rollback-%s' % name)


def _copy_snapshot(name):
    """把当前 tools/sim 的 .py 复制成快照，返回 (目录, 文件数, sha256_16)。"""
    dest = _snap_dir(name)
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copytree(SIM, dest / 'tools-sim', dirs_exist_ok=True)
    files = sorted(p for p in (dest / 'tools-sim').glob('*.py'))
    digest = hashlib.sha256(b''.join(p.read_bytes() for p in files)).hexdigest()[:16]
    (dest / 'MANIFEST.json').write_text(json.dumps(
        {'name': name, 'files': len(files), 'sha256_16': digest}, ensure_ascii=False, indent=2),
        encoding='utf-8')
    return dest, len(files), digest


def _green_snapshot():
    """一次全绿后写最新快照 + **不可变**快照（SNAPSHOT-IMMUTABLE）。

    `latest-green` 会被下一次绿跑覆盖；另外按内容哈希保存 `green-<sha16>`，
    同名已存在则复用（内容相同），保证历史绿色状态可回滚。
    """
    dest, files, digest = _copy_snapshot('latest-green')
    immutable = SNAPS / ('green-' + digest)
    if not immutable.exists():
        shutil.copytree(dest, immutable)
    try:
        shown = str(dest.relative_to(ROOT))
        immutable_shown = str(immutable.relative_to(ROOT))
    except ValueError:                      # 测试会把 SNAPS 指到临时目录
        shown = str(dest)
        immutable_shown = str(immutable)
    return {'step': 'green_snapshot', 'path': shown,
            'immutable_path': immutable_shown,
            'files': files, 'sha256_16': digest, 'exit': 0, 'passed': True,
            'note': 'latest-green 为兜底；green-<sha16> 为不可变历史快照'}


def cmd_snap(args):
    dest, files, digest = _copy_snapshot(args.name)
    print('快照 %s：%d 个 .py，sha256_16=%s' % (dest.relative_to(ROOT), files, digest))
    return 0


def cmd_restore(args):
    src = _snap_dir(args.name) / 'tools-sim'
    if not src.exists():
        print('没有快照 %s' % src)
        return 1
    n = 0
    for path in sorted(src.glob('*.py')):
        shutil.copy2(path, SIM / path.name)
        n += 1
    print('已从 %s 回滚 %d 个文件' % (src.relative_to(ROOT), n))
    return 0


def main():
    ap = argparse.ArgumentParser(description='回合工具箱：check／ledger／snap／restore')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('check')
    p.add_argument('--json', default='')
    p.add_argument('--suite-report', default='artifacts/sim/round-kit-tests.json')
    p.add_argument('--batch', default='round-kit')
    p.add_argument('--jobs', type=int, choices=range(1, 9), default=1)
    p.set_defaults(func=cmd_check)
    p = sub.add_parser('ledger')
    p.add_argument('facts')
    p.set_defaults(func=cmd_ledger)
    p = sub.add_parser('snap')
    p.add_argument('name', nargs='?', default='latest-rollback')
    p.set_defaults(func=cmd_snap)
    p = sub.add_parser('restore')
    p.add_argument('name', nargs='?', default='latest-rollback')
    p.set_defaults(func=cmd_restore)
    args = ap.parse_args()
    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())
