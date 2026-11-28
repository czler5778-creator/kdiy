"""**pin 同步自动化**（W-12，续作派发清单阶段 A）：从失败报告解析 actual vs expected，一次同步计数 pin。

为什么需要它：新增模板/接通卡会牵动 5–9 条派生计数 pin（`MOVE_OK`／`turn_manifest`／
`supported`／`compile_gap` 增量／`play_and_resolve`…）。此前靠人工试错（轮 115 迭代 3 次、
轮 117 迭代 2 次，每轮 10–25 分钟）。本工具把这件事压成一条命令，并**打印每处理由**。

用法：
    python -X utf8 tools/sim/sync_failed_pins.py --report artifacts/sim/.../tests-bN.json [--apply]
    python -X utf8 tools/sim/sync_failed_pins.py --suites test_sim_x.py test_sim_y.py [--apply]
    python -X utf8 tools/sim/sync_failed_pins.py --fast --jobs 8 [--apply]
    python -X utf8 tools/sim/sync_failed_pins.py --report ... --apply --verify

输入来源（三选一）：
  · `--report`：`round_kit`／`run_suites` 写出的套件报告（`rows[].output` 含完整 unittest 输出）；
  · `--suites`：先跑指定套件（`run_suites`，默认 4 并发）再解析；
  · `--fast`：跑全部**轻套件**（`fast_pins.HEAVY` 除外）再解析。

安全边界（宁缺勿错）：
  · 只改 `tools/sim/test_sim_*.py` 里的**计数 pin**：整数常量、`EXPECTED['key']` 字典项、
    `EXPECTED_X = {...}` 整数字典、整数元组常量、`EXPECTED_*_BEFORE ± N` 派生字面量、
    以及**计数型键**后面的内联字面量；
  · 哈希／随机数／种子／记录键类 pin 默认**拒绝**（`--allow-sensitive` 才改）；
  · 单处改动超过 `--max-delta`（默认 25）默认拒绝（`--allow-large` 才改）——大跳变更像真缺陷；
  · 解析不出唯一 pin 的失败一律**不碰**（真缺陷/非计数断言），输出成 `[拒]`；
  · `--apply` 才落盘；默认 dry-run；`--verify` 落盘后重跑受影响套件。

判据：故意改一个计数后，本工具应一次把**全部相关 pin** 同步到绿，并逐处打印旧值→新值与理由；
非计数断言必须一个字节都不动。
"""
import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / 'tools' / 'sim'
sys.path.insert(0, str(SIM))

# ── 解析 unittest 失败块 ─────────────────────────────────────────────
FAIL_BLOCK = re.compile(r'^(?:FAIL|ERROR): (?P<test>[^\n]+)\n-{20,}\n(?P<body>.*?)(?=^={20,}\s*$|\Z)',
                        re.M | re.S)
TRACEBACK_FILE = re.compile(r'File "(?P<file>[^"]+)", line (?P<line>\d+), in (?P<func>\S+)')
ASSERT_LINE = re.compile(r'^(?:AssertionError|TypeError|ValueError|KeyError|AttributeError): (?P<msg>.*)$',
                         re.M)

NUM_MSG = re.compile(r'^(?P<first>\d+) != (?P<second>\d+)\s*(?::|$)')
TUPLE_MSG = re.compile(r'^\((?P<first>[\d, ]+)\) != \((?P<second>[\d, ]+)\)\s*(?::|$)')
DICT_MSG = re.compile(r'^\{(?P<first>[^{}]*)\} != \{(?P<second>[^{}]*)\}\s*(?::|$)')
PAIR = re.compile(r"'([^']+)':\s*(-?\d+)")

# ── pin 记号识别 ─────────────────────────────────────────────────────
CONST_TOKEN = re.compile(r'\b(EXPECTED_[A-Z0-9_]+)\b')
DICT_TOKEN = re.compile(r"EXPECTED\[\s*(['\"])([a-z0-9_]+)\1\s*\]")
DERIVED = re.compile(r'\b(EXPECTED_[A-Z0-9_]+)\s*([+-])\s*(\d+)\b')
INT_TOKEN = re.compile(r'(?<![\w.])(\d+)(?![\w.])')

SENSITIVE = ('hash', 'sha', 'rng', 'seed', 'record_key', 'id_change')
# 计数型键（内联字面量 pin 只有命中这些键名才允许自动改，避免把"伤害=3"当计数同步掉）
COUNT_KEYS = ('count', 'total', 'rows', 'unwired', 'gap', 'manifest', 'claims', 'cards',
              'matches', 'steps', 'units', 'blocked', 'rejected', 'ok', 'split', 'buckets',
              'supported', 'unsupported', 'play_and_resolve', 'new_complete', 'seeds',
              'bodies', 'hits', 'spawned', 'condition_plan', 'mutex', 'overlap', 'deploy_head',
              'front_capable', 'move_capable', 'move_other', 'move_ok')


# ── 语句定位 ─────────────────────────────────────────────────────────
def _bracket_delta(text):
    depth = 0
    quote = None
    escaped = False
    for char in text:
        if quote:
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in '"\'':
            quote = char
        elif char in '([{':
            depth += 1
        elif char in ')]}':
            depth -= 1
    return depth


def statement_span(lines, line_no):
    """从 traceback 指向的行开始，按括号配平收集完整语句（多行 assert 的续行）。"""
    start = max(0, line_no - 1)
    depth = 0
    picked = []
    for index in range(start, min(len(lines), start + 40)):
        text = lines[index]
        picked.append(text)
        depth += _bracket_delta(text)
        if depth <= 0:
            break
    return ''.join(picked)


def _line_offset(lines, line_no):
    return sum(len(line) for line in lines[:line_no - 1])


# ── pin 取值 ─────────────────────────────────────────────────────────
def const_int(text, name):
    m = re.search(r'(?m)^\s*%s\s*=\s*(\d+)\b' % re.escape(name), text)
    return int(m.group(1)) if m else None


def const_tuple(text, name):
    m = re.search(r'(?m)^\s*%s\s*=\s*\(([\d, ]+)\)' % re.escape(name), text)
    return tuple(int(x) for x in re.findall(r'\d+', m.group(1))) if m else None


def const_dict(text, name):
    m = re.search(r'(?m)^\s*%s\s*=\s*\{(?P<body>[^{}]*)\}' % re.escape(name), text)
    if not m:
        return None
    pairs = PAIR.findall(m.group('body'))
    return {key: int(value) for key, value in pairs} if pairs else None


def dict_entry(text, key):
    m = re.search(r"(?m)^\s*['\"]%s['\"]\s*:\s*(\d+)\b" % re.escape(key), text)
    return int(m.group(1)) if m else None


def other_if(current, first, second):
    """pin 当前值必须等于 `assertEqual` 的**第二实参**（本仓惯例：pin 放第二实参）。

    Python 的失败消息是 `first != second`，所以第二实参＝pin、第一实参＝运行时值。
    若 current 已等于第一实参（说明这个 pin 已经是运行时值），返回 None——
    **不回退**：拿旧报告重放时不该把已经同步好的 pin 再改回去。
    """
    if first == second:
        return None
    if current == second:
        return first
    return None


def parse_values(message):
    """把断言消息解析成 (kind, first, second)；解析不出返回 None。"""
    m = TUPLE_MSG.match(message)
    if m:
        first = tuple(int(x) for x in re.findall(r'\d+', m.group('first')))
        second = tuple(int(x) for x in re.findall(r'\d+', m.group('second')))
        return ('tuple', first, second) if first != second else None
    m = DICT_MSG.match(message)
    if m:
        first = {key: int(value) for key, value in PAIR.findall(m.group('first'))}
        second = {key: int(value) for key, value in PAIR.findall(m.group('second'))}
        return ('dict', first, second) if first and second and first != second else None
    m = NUM_MSG.match(message)
    if m:
        return 'int', int(m.group('first')), int(m.group('second'))
    return None


def _count_key_in(span, values):
    keys = re.findall(r"\[['\"]([a-z0-9_]+)['\"]\]", span)
    if not any(any(word in key for word in COUNT_KEYS) for key in keys):
        return False
    return any(re.search(r',\s*%d\s*[,)]' % value, span) for value in values)


# ── 唯一 pin 解析 ────────────────────────────────────────────────────
def resolve(text, line_no, values):
    """在失败语句里找**唯一**计数 pin。返回 {'kind': 'skip', 'reason'} 或改动描述。"""
    lines = text.splitlines(keepends=True)
    if not (1 <= line_no <= len(lines)):
        return {'kind': 'skip', 'reason': '行号越界'}
    span = statement_span(lines, line_no)
    if not span.strip():
        return {'kind': 'skip', 'reason': '语句为空'}
    kind, first, second = values
    candidates = []
    already = False          # 该语句里的 pin 已经是运行时值（旧报告重放，不回退）
    if kind == 'int':
        for name in sorted(set(CONST_TOKEN.findall(span))):
            current = const_int(text, name)
            if current is None:
                continue
            if current == first:
                already = True
            runtime = other_if(current, first, second)
            if runtime is not None:
                candidates.append({'kind': 'const', 'token': name, 'current': current,
                                   'runtime': runtime})
        for _, key in DICT_TOKEN.findall(span):
            current = dict_entry(text, key)
            if current is None:
                continue
            if current == first:
                already = True
            runtime = other_if(current, first, second)
            if runtime is not None:
                candidates.append({'kind': 'dict', 'key': key, 'current': current,
                                   'runtime': runtime})
        for name, op, literal in DERIVED.findall(span):
            before = const_int(text, name)
            if before is None:
                continue
            literal = int(literal)
            computed = before - literal if op == '-' else before + literal
            runtime = other_if(computed, first, second)
            if runtime is None:
                continue
            candidates.append({'kind': 'derived', 'token': name, 'op': op, 'literal': literal,
                               'current': computed, 'runtime': runtime,
                               'new_literal': (before - runtime) if op == '-' else (runtime - before)})
        if not candidates and _count_key_in(span, (first, second)):
            hits = [int(token) for token in INT_TOKEN.findall(span)]
            if hits.count(second) == 1:        # pin 侧＝第二实参
                candidates.append({'kind': 'literal', 'current': second, 'runtime': first})
            elif hits.count(first) == 1:
                return {'kind': 'skip', 'reason': 'pin 已是运行时值（无需同步）'}
    elif kind == 'tuple':
        for name in sorted(set(CONST_TOKEN.findall(span))):
            current = const_tuple(text, name)
            runtime = other_if(current, first, second) if current is not None else None
            if runtime is not None:
                candidates.append({'kind': 'tuple', 'token': name, 'current': current,
                                   'runtime': runtime})
    elif kind == 'dict':
        for _, key in DICT_TOKEN.findall(span):
            current = dict_entry(text, key)
            runtime = other_if(current, first, second) if current is not None else None
            if runtime is not None:
                candidates.append({'kind': 'dict', 'key': key, 'current': current,
                                   'runtime': runtime})
        for name in sorted(set(CONST_TOKEN.findall(span))):
            current = const_dict(text, name)
            if not current:
                continue
            updates = {key: other_if(value, first.get(key), second.get(key))
                       for key, value in current.items() if key in first and key in second}
            updates = {key: value for key, value in updates.items() if value is not None}
            if updates:
                candidates.append({'kind': 'const_dict', 'token': name, 'current': current,
                                   'updates': updates})
    uniq = {}
    for candidate in candidates:
        ident = (candidate['kind'], candidate.get('token'), candidate.get('key'))
        uniq.setdefault(ident, candidate)
    candidates = list(uniq.values())
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        if already:
            return {'kind': 'skip', 'reason': 'pin 已是运行时值（旧报告重放，不回退）'}
        return {'kind': 'skip', 'reason': '无法定位唯一计数 pin（真缺陷或非计数断言）'}
    return {'kind': 'skip', 'reason': '候选不唯一：' + ', '.join(
        '%s/%s' % (c['kind'], c.get('token') or c.get('key')) for c in candidates)}


def is_sensitive(change):
    ident = str(change.get('token') or change.get('key') or '').lower()
    return any(word in ident for word in SENSITIVE)


def change_delta(change):
    if change['kind'] == 'const_dict':
        return max(abs(after - change['current'][key]) for key, after in change['updates'].items())
    if isinstance(change.get('current'), tuple):
        return max(abs(a - b) for a, b in zip(change['current'], change['runtime']))
    return abs(change['runtime'] - change['current'])


# ── 落盘（只替换 pin 记号本身）────────────────────────────────────────
def _replace_in_span(text, line_no, pattern, replacement):
    """在失败语句的 span 内做一次替换（派生/内联字面量用；span 的行号在同一次同步里稳定）。"""
    lines = text.splitlines(keepends=True)
    start = _line_offset(lines, line_no)
    span = statement_span(lines, line_no)
    segment = text[start:start + len(span)]
    substituted, hits = re.subn(pattern, replacement, segment, count=1)
    if hits != 1:
        return text, 0
    return text[:start] + substituted + text[start + len(span):], 1


def apply_change(path, change, dry_run):
    text = pathlib.Path(path).read_text(encoding='utf-8')
    kind = change['kind']
    if kind == 'const_dict':
        new_text = text
        where = change['token']
        for key, after in change['updates'].items():
            pattern = r"(['\"]%s['\"]\s*:\s*)\d+\b" % re.escape(key)
            new_text, hits = re.subn(pattern, lambda m: m.group(1) + str(after), new_text, count=1)
            if hits != 1:
                return False, '字典项 %r 未命中' % key
        if not dry_run:
            pathlib.Path(path).write_text(new_text, encoding='utf-8')
        return True, where
    runtime = change['runtime']
    if kind == 'const':
        pattern = r'(?m)^(\s*%s\s*=\s*)\d+\b' % re.escape(change['token'])
        new_text, hits = re.subn(pattern, lambda m: m.group(1) + str(runtime), text, count=1)
        where = change['token']
    elif kind == 'dict':
        pattern = r"(['\"]%s['\"]\s*:\s*)\d+\b" % re.escape(change['key'])
        new_text, hits = re.subn(pattern, lambda m: m.group(1) + str(runtime), text, count=1)
        where = "EXPECTED[%r]" % change['key']
    elif kind == 'tuple':
        pattern = r'(?m)^(\s*%s\s*=\s*)\([\d, ]+\)' % re.escape(change['token'])
        new_text, hits = re.subn(pattern, lambda m: m.group(1) + repr(tuple(runtime)), text,
                                 count=1)
        where = change['token']
    elif kind == 'derived':
        pattern = r'(\b%s\s*%s\s*)\d+\b' % (re.escape(change['token']),
                                            re.escape(change['op']))
        new_text, hits = _replace_in_span(text, change['line'], pattern,
                                          lambda m: m.group(1) + str(change['new_literal']))
        where = '%s %s %d' % (change['token'], change['op'], change['new_literal'])
    elif kind == 'literal':
        pattern = r'(?<![\w.])%d(?![\w.])' % change['current']
        new_text, hits = _replace_in_span(text, change['line'], pattern, str(runtime))
        where = '内联字面量'
    else:
        return False, '未知 pin 类型'
    if hits != 1:
        return False, '替换未命中（文件可能已被其它失败块改过）'
    if not dry_run:
        pathlib.Path(path).write_text(new_text, encoding='utf-8')
    return True, where


# ── 主流程 ───────────────────────────────────────────────────────────
def parse_failures(output):
    out = []
    for match in FAIL_BLOCK.finditer(output):
        body = match.group('body')
        traceback = TRACEBACK_FILE.findall(body)
        messages = [item.group('msg').strip() for item in ASSERT_LINE.finditer(body)]
        if not traceback or not messages:
            continue
        file, line, func = traceback[-1]
        out.append({'test': match.group('test').split(' ')[0], 'file': file,
                    'line': int(line), 'message': messages[-1], 'func': func})
    return out


def collect_failures(report):
    found = []
    for row in report.get('rows') or []:
        if row.get('exit_code') == 0:
            continue
        for failure in parse_failures(row.get('output') or ''):
            found.append((row.get('suite'), failure))
    return found


def sync(report, apply=False, max_delta=25, allow_large=False, allow_sensitive=False):
    failures = collect_failures(report)
    print('失败块 %d 个（来自 %d 个失败套件）' % (
        len(failures), len({suite for suite, _ in failures})))
    changes, refusals = [], []
    seen = set()
    for suite, failure in failures:
        path = pathlib.Path(failure['file'])
        if path.suffix != '.py' or path.parent.name != 'sim':
            refusals.append((suite, failure, '不在 tools/sim 下'))
            continue
        try:
            text = path.read_text(encoding='utf-8')
        except OSError:
            refusals.append((suite, failure, '读不到文件'))
            continue
        values = parse_values(failure['message'])
        if values is None:
            refusals.append((suite, failure, '无整数/元组/字典漂移断言'))
            continue
        change = resolve(text, failure['line'], values)
        if change.get('kind') == 'skip':
            refusals.append((suite, failure, change['reason']))
            continue
        ident = (path.name, change['kind'], change.get('token'), change.get('key'))
        if ident in seen:                       # 同一 pin 在一次运行里重复失败
            continue
        seen.add(ident)
        if is_sensitive(change) and not allow_sensitive:
            refusals.append((suite, failure, '敏感 pin（hash/rng/seed），需 --allow-sensitive'))
            continue
        delta = change_delta(change)
        if delta > max_delta and not allow_large:
            refusals.append((suite, failure, '变动 %d 超过 --max-delta %d，疑似真缺陷（需 --allow-large）'
                             % (delta, max_delta)))
            continue
        change.update({'file': path, 'suite': suite, 'test': failure['test'],
                       'line': failure['line'], 'message': failure['message'], 'delta': delta})
        changes.append(change)
    for change in changes:
        ok, where = apply_change(change['file'], change, dry_run=not apply)
        tag = '[改]' if apply else '[dry]'
        if not ok:
            print(tag, '失败：', change['file'].name, change['test'], where)
            continue
        shown = change['runtime'] if 'runtime' in change else change['updates']
        print('%s %s:%d %s  %s → %r  （%s｜断言 %s）' % (
            tag, change['file'].name, change['line'], where,
            change['current'], shown, change['test'], change['message']))
    for suite, failure, reason in refusals:
        print('[拒] %s:%d %s  %s' % (pathlib.Path(failure['file']).name, failure['line'],
                                    failure['test'], reason))
    print('改动 %d 处，拒改 %d 处' % (len(changes), len(refusals)))
    return changes, refusals


def run_suites_for(args):
    import run_suites
    if args.suites:
        paths = [SIM / name for name in args.suites]
    else:
        import fast_pins
        paths = [path for path in sorted(SIM.glob('test_sim_*.py')) if path.name not in fast_pins.HEAVY]
    output = pathlib.Path(args.report_out)
    output.parent.mkdir(parents=True, exist_ok=True)
    print('运行 %d 个套件（--jobs %d）…' % (len(paths), args.jobs))
    report = run_suites.run_suites(paths, output, batch='sync-pins', jobs=args.jobs, root=ROOT)
    print('运行完成：%d 套件 / %d 失败' % (
        report['suites'], sum(1 for row in report['rows'] if row['exit_code'])))
    return report


def main():
    parser = argparse.ArgumentParser(description='pin 同步自动化（W-12）')
    parser.add_argument('--report', default='', help='已生成的套件报告 JSON')
    parser.add_argument('--suites', nargs='*', default=None, help='先跑这些套件再同步')
    parser.add_argument('--fast', action='store_true', help='先跑全部轻套件再同步')
    parser.add_argument('--report-out', default='artifacts/sim/full-pool-20261016/sync-pins-run.json')
    parser.add_argument('--jobs', type=int, choices=range(1, 9), default=4)
    parser.add_argument('--apply', action='store_true', help='落盘（默认 dry-run）')
    parser.add_argument('--verify', action='store_true', help='落盘后重跑受影响的套件')
    parser.add_argument('--max-delta', type=int, default=25)
    parser.add_argument('--allow-large', action='store_true')
    parser.add_argument('--allow-sensitive', action='store_true')
    parser.add_argument('--max-passes', type=int, default=3,
                        help='固定点循环上限：复跑仍失败时继续解析新报告（默认 3）')
    parser.add_argument('--json', default='', help='把改动/拒改写进 JSON 证据')
    args = parser.parse_args()
    if args.report:
        report = json.loads(pathlib.Path(args.report).read_text(encoding='utf-8'))
    elif args.suites is not None or args.fast:
        report = run_suites_for(args)
    else:
        raise SystemExit('需要 --report／--suites／--fast 之一')
    changes, refusals = sync(report, apply=args.apply, max_delta=args.max_delta,
                             allow_large=args.allow_large,
                             allow_sensitive=args.allow_sensitive)
    all_changes, all_refusals = list(changes), list(refusals)
    if not args.apply:
        if args.json:
            _write_evidence(args.json, all_changes, all_refusals)
        return 0
    # ── 固定点循环（轮 120 dogfood 发现）：unittest 一个测试方法在**第一条失败断言**处就中止，
    # 所以"一串相关 pin"会在同一次报告里只暴露最靠前的那条。`--verify` 复跑后若还有失败，
    # 就继续解析新报告再改，直到全绿或无 pin 可改（`--max-passes` 限界）。这才是"一次同步到绿"。
    passes = 0
    verified_green = False
    while args.verify and passes < args.max_passes:
        affected = sorted({change['suite'] for change in all_changes})
        if not affected:
            break
        passes += 1
        args.suites = affected
        args.report_out = str(pathlib.Path(args.report_out).with_name(
            'sync-pins-verify-%d.json' % passes))
        verify_report = run_suites_for(args)
        bad = [row['suite'] for row in verify_report['rows'] if row['exit_code']]
        if not bad:
            verified_green = True
            print('复跑 %d 个受影响套件：全绿（第 %d 轮固定点收敛）' % (len(affected), passes))
            break
        print('第 %d 轮复跑仍失败 %d 套件，继续解析新报告：' % (passes, len(bad)))
        more, more_refusals = sync(verify_report, apply=True, max_delta=args.max_delta,
                                   allow_large=args.allow_large,
                                   allow_sensitive=args.allow_sensitive)
        all_changes += more
        all_refusals += more_refusals
        if not more:
            print('无 pin 可改（真缺陷或非计数断言），停止固定点循环')
            break
    if args.json:
        _write_evidence(args.json, all_changes, all_refusals)
    if args.verify and not verified_green and passes >= args.max_passes:
        print('警告：%d 轮内未收敛（--max-passes %d），请人工复核剩余失败'
              % (passes, args.max_passes))
    # 仍被拒的失败如果属于"真缺陷候选"，如实以非零退出提示人工复核
    unresolved = [item for item in all_refusals if '真缺陷' in item[2] or '不唯一' in item[2]]
    return 1 if unresolved or (args.verify and not verified_green) else 0


def _write_evidence(path, changes, refusals):
    pathlib.Path(path).write_text(json.dumps({
        'changes': [{key: (str(value) if isinstance(value, pathlib.Path) else value)
                     for key, value in change.items()} for change in changes],
        'refusals': [{'suite': suite, 'file': failure['file'], 'line': failure['line'],
                      'test': failure['test'], 'reason': reason}
                     for suite, failure, reason in refusals],
    }, ensure_ascii=False, indent=2), encoding='utf-8')
    print('证据 →', path)


if __name__ == '__main__':
    raise SystemExit(main())
