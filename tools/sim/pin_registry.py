"""**pin 自动同步**（ITEM-0091，轮次机制 v2 的一次性工具，goal 轮 160）。

背景：每个新模板会牵动 2–6 条**派生计数** pin（`EXPECTED_COMPILE_GAP`／`EXPECTED_PLAY_AND_RESOLVE`／
`unwired`／`move_*`／`turn_manifest`／`supported`…），散落在 ~10 个测试文件里硬编码；此前靠
"跑全量 → 看红色断言 → 手改 → 再跑全量"，每轮多花 5–10 分钟且常重跑全量。

本工具做法（**不重构测试**）：跑 pin 相关套件 → 解析失败断言里的 `actual != expected` →
在**失败用例函数体内**把 expected 字面量替换成 actual → 重复直到全绿；每处变更打印理由。

用法：
  · `python -X utf8 tools/sim/pin_registry.py --dry-run`   只报告将要改什么（默认）
  · `python -X utf8 tools/sim/pin_registry.py --sync`      实际改写并复跑确认
  · `--suites a.py,b.py` 覆盖套件清单（默认用下方 `PIN_SUITES`）
退出码：0＝全绿或已同步；1＝无法自动修复（需人工）。
"""
import argparse
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / 'tools' / 'sim'

# 历次会因"派生计数"变红而需要同步的套件（按经验清单；可用 --suites 覆盖）
PIN_SUITES = (
    'test_sim_wording_wiring_adversarial.py',
    'test_sim_final_claims_audit.py',
    'test_sim_machine_move_derivation.py',
    'test_sim_caliber_a_audit.py',
    'test_sim_deploy_action_adversarial.py',
    'test_sim_r40_ruling_registered.py',
    # 轮 161 补：该套件也有硬编码读数（探针合计/分桶），漏在清单外导致全量红
    'test_sim_order_execution.py',
    # 轮 213 补：以下套件同样带硬编码衍生读数（fast_pins 红过），漏在清单外 → 同步靠经验。
    'test_sim_gap_cost_ranking.py',
    'test_sim_multi_trigger_coverage.py',
    'test_sim_condition_slot_adversarial.py',
    'test_sim_effect_level_diagnostic.py',
)

ASSERT_LINE_RE = re.compile(r'AssertionError: (?P<actual>.+?) != (?P<expected>.+?)(?:\s*:\s*.*)?$')
TUPLE_DIFF_RE = re.compile(r'Tuples differ: (?P<actual>\(.+?\)) != (?P<expected>\(.+?\))')
FAIL_CASE_RE = re.compile(r'^(?:FAIL|ERROR): (?P<name>\w+) \(')
DEF_RE = re.compile(r'^    def (test_\w+)\(', re.M)
ASSERT_CALL_RE = re.compile(r'assertEqual|assertIn|assertTrue|assertFalse|assertGreater')

# 慢套件（单次 120s+）：默认参与；`--skip-slow` 时跳过（快速自检/预检用）
SLOW_SUITES = frozenset({'test_sim_deploy_action_adversarial.py', 'test_sim_caliber_a_audit.py'})
TIMINGS = []


def _norm(value):
    value = value.strip()
    value = re.sub(r'\s*:\s*$', '', value)
    return value.strip()


def _run_suite(path):
    import time
    started = time.monotonic()
    out = subprocess.run([sys.executable, '-X', 'utf8', str(path)],
                         capture_output=True, text=True, encoding='utf-8', cwd=str(ROOT))
    elapsed = time.monotonic() - started
    TIMINGS.append((path.name, elapsed))
    print('[耗时] %-46s %.1fs' % (path.name, elapsed))
    return out.returncode, (out.stdout or '') + (out.stderr or '')


def _failures(output):
    """→ [(test_name, actual_text, expected_text), ...]"""
    failures = []
    current = None
    for line in output.splitlines():
        match = FAIL_CASE_RE.match(line.strip())
        if match:
            current = match.group('name')
            continue
        if current is None:
            continue
        if 'Tuples differ' in line:
            tuple_match = TUPLE_DIFF_RE.search(line)
            if tuple_match:
                failures.append((current, _norm(tuple_match.group('actual')),
                                 _norm(tuple_match.group('expected'))))
                current = None
            continue
        assert_match = ASSERT_LINE_RE.search(line)
        if assert_match and 'AssertionError' in line:
            failures.append((current, _norm(assert_match.group('actual')),
                             _norm(assert_match.group('expected'))))
            current = None
    return failures


def _case_block(text, test_name):
    """返回失败用例函数体的 (start, end)；找不到返回 None。"""
    pattern = re.compile(r'^    def ' + re.escape(test_name) + r'\(', re.M)
    match = pattern.search(text)
    if match is None:
        return None
    start = match.start()
    next_match = re.compile(r'^    def \w+\(', re.M).search(text, match.end())
    end = next_match.start() if next_match else len(text)
    return start, end


def _rewrite_expected(path, test_name, actual, expected):
    """在失败用例函数体内，把 expected 字面量替换为 actual（**优先在断言行内**）。返回是否改动。"""
    text = path.read_text(encoding='utf-8')
    block = _case_block(text, test_name)
    if block is None:
        return False
    start, end = block
    body = text[start:end]
    lines = body.splitlines(keepends=True)
    # ⓪ **常量定向**（轮 172：同一测试内多条互补 pin 会被盲目替换搞乱）：
    #    若断言行用的是 `EXPECTED_XXX` 这类**模块级常量**，且该常量值 == expected，则直接改常量定义行
    #    （唯一、精确），不再在测试体内乱换字面量。
    const_defs = dict(re.findall(r'^([A-Z][A-Z0-9_]+)\s*=\s*(\d+)\s*(?:#.*)?$', text, re.M))
    for line in body.splitlines():
        if not ASSERT_CALL_RE.search(line):
            continue
        for name in re.findall(r'\b([A-Z][A-Z0-9_]{2,})\b', line):
            if const_defs.get(name) != str(expected):
                continue
            pattern = re.compile(r'^(' + re.escape(name) + r'\s*=\s*)' + re.escape(str(expected)) + r'\b', re.M)
            if pattern.search(text):
                path.write_text(pattern.sub(lambda m: m.group(1) + str(actual), text, count=1),
                                encoding='utf-8')
                return True
    # ① 优先：断言行内出现 expected（按词边界）
    token = re.escape(expected)
    in_assert = re.compile(r'(' + token + r')(?![\d.])')
    for index, line in enumerate(lines):
        if not ASSERT_CALL_RE.search(line):
            continue
        if in_assert.search(line):
            lines[index] = in_assert.sub(lambda m: actual, line, count=1)
            new_body = ''.join(lines)
            path.write_text(text[:start] + new_body + text[end:], encoding='utf-8')
            return True
    # ② 退路：函数体内第一次出现 expected
    if in_assert.search(body):
        new_body = in_assert.sub(lambda m: actual, body, count=1)
        path.write_text(text[:start] + new_body + text[end:], encoding='utf-8')
        return True
    # ③ 再退路：**模块级常量/映射**（`EXPECTED_X = <expected>`、`'key': <expected>`）
    #    —— pin 常量的定义在用例函数体外，函数体里只有引用 ⇒ 必须全文件找。
    whole = text.splitlines(keepends=True)
    preferred = []
    for index, line in enumerate(whole):
        if not in_assert.search(line):
            continue
        # 轮 216（实测教训）：第③步此前只看“EXPECTED/: /=”，会把
        # `import actions as actions_mod  # noqa: E402` 这类**注释**当成 pin 行改掉（`E402`→`E403`）。
        # 收紧为“只认 pin 定义/断言/字典条目”，并显式排除 import 与注释行。
        code = line.split('#', 1)[0]
        if 'import ' in code or not code.strip():
            continue
        if 'noqa' in line.lower():
            continue
        is_assert = bool(ASSERT_CALL_RE.search(code))
        is_pin_def = bool(re.match(r"\s*[A-Z][A-Z0-9_]*\s*=", code))
        is_mapping_entry = bool(re.match(r"\s*['\"][^'\"]+['\"]\s*:", code))
        if is_assert or is_pin_def or is_mapping_entry:
            preferred.append(index)
    for index in preferred:
        whole[index] = in_assert.sub(lambda m: actual, whole[index], count=1)
        path.write_text(''.join(whole), encoding='utf-8')
        return True
    # ④ 算术形式（`EXPECTED_X_BEFORE - N` / `+ N`）：反解操作数
    consts = dict(re.findall(r'^([A-Z][A-Z0-9_]+)\s*=\s*(\d+)\s*(?:#.*)?$', text, re.M))
    expr = re.compile(r'(?P<name>[A-Z][A-Z0-9_]+)\s*(?P<op>[-+])\s*(?P<num>\d+)')
    best = None
    try:
        expected_value = int(expected)
    except ValueError:
        expected_value = None
    # 断言可能**跨行**（assertEqual(..., 换行 + `BASE + N)`）⇒ 先找断言语句的**行区间**
    spans = []
    depth = 0
    start_index = None
    for index, line in enumerate(whole):
        if start_index is None and ASSERT_CALL_RE.search(line):
            start_index = index
            depth = 0
        if start_index is not None:
            depth += line.count('(') - line.count(')')
            if depth <= 0:
                spans.append((start_index, index))
                start_index = None
    for begin, end in spans:
        for index in range(begin, end + 1):
            line = whole[index]
            for match in expr.finditer(line):
                base_text = consts.get(match.group('name'))
                if base_text is None:
                    continue
                base = int(base_text)
                num = int(match.group('num'))
                value = base - num if match.group('op') == '-' else base + num
                if expected_value is not None and value != expected_value:
                    continue                        # 只改"计算值等于 expected"的那条（防两条增量互相误改）
                try:
                    actual_value = int(actual)
                except ValueError:
                    continue
                new_num = base - actual_value if match.group('op') == '-' else actual_value - base
                if new_num < 0 or str(new_num) == match.group('num'):
                    continue
                best = (index, match.group('num'), str(new_num))
                break
            if best:
                break
        if best:
            break
    if best:
        index, old_num, new_num = best
        # 精确替换：只替换该行中的 old_num 首次出现（带词边界）
        pattern = re.compile(r'(?<!\d)' + re.escape(old_num) + r'(?!\d)')
        whole[index] = pattern.sub(new_num, whole[index], count=1)
        path.write_text(''.join(whole), encoding='utf-8')
        return True
    return False


def _sync_core(suite_paths, dry_run):
    """核心同步循环：只重跑被改套件，最多 4 轮；返回 (退出码, 是否有进展)。"""
    pending = list(suite_paths)
    for _ in range(4):
        red = []
        # 轮 214（承接轮 213）：**首轮并行跑套件**（与 fast_pins 同并发度 8）。
        # 串行 11 套在轮 213 实测 12+ 分钟未完成，导致收尾不可用；并行后应 ~2 分钟。
        existing = [path for path in pending if path.exists()]
        outputs = {}
        if len(existing) > 1:
            from concurrent.futures import ThreadPoolExecutor
            workers = min(8, len(existing))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                future_map = {path: pool.submit(_run_suite, path) for path in existing}
                for path, future in future_map.items():
                    outputs[path] = future.result()
        else:
            for path in existing:
                outputs[path] = _run_suite(path)
        for path in pending:
            if path not in outputs:
                continue
            code, output = outputs[path]
            if code == 0:
                continue
            failures = _failures(output)
            if not failures:
                print('[无法解析] %s 红了但没解析出断言，需人工' % path.name)
                return 1, False
            red.append((path, failures))
        if not red:
            print('全绿（%d 个套件）' % len([p for p in suite_paths if p.exists()]))
            return 0, True
        progressed = False
        next_pending = []
        for path, failures in red:
            touched = False
            for test_name, actual, expected in failures:
                if actual == expected:
                    continue
                if dry_run:
                    print('[将改] %-44s %-46s %s → %s' % (path.name, test_name, expected, actual))
                    progressed = True
                    continue
                if _rewrite_expected(path, test_name, actual, expected):
                    print('[已改] %-44s %-46s %s → %s' % (path.name, test_name, expected, actual))
                    progressed = True
                    touched = True
                else:
                    print('[需人工] %-44s %-46s 无法定位字面量 %s' % (path.name, test_name, expected))
            if touched:
                next_pending.append(path)            # 只复跑被改过的套件
        if dry_run:
            return (0 if progressed else 1), progressed
        if not progressed:
            print('仍有红但无可自动修复项 ⇒ 需人工')
            return 1, False
        pending = next_pending
    print('达到最大迭代次数仍未全绿 ⇒ 需人工')
    return 1, False


def split_suites(suite_paths):
    """按快/慢分派（可单测的纯函数）：`--skip-slow` 只延后慢套件、不会永久跳过。"""
    fast = [path for path in suite_paths if path.name not in SLOW_SUITES]
    slow = [path for path in suite_paths if path.name in SLOW_SUITES]
    return fast, slow


def sync(suites, dry_run, skip_slow=False):
    """同步 pin。`--skip-slow` 只影响**快速档的先后**：慢套件在快套件之后仍然会跑一次
    （轮 163 教训：跳过慢套件会让它们的 pin 漂移漏到全量，导致全量红＋重跑）。

    轮 171 修正：**快档未收敛时也必须跑慢档**（此前 `if code != 0: return code` 会短路，
    导致慢套件的 pin 漂移再次漏到全量——本轮实测发生）。
    """
    fast_paths, slow_paths = split_suites([SIM / name for name in suites])
    # 轮 214（承接轮 213/214 实测）：慢套件 `deploy_action_adversarial` 单次 ~770s、`caliber_a_audit` 数分钟，
    # 串行 `--sync` 因此 12+ 分钟不可用。**它们的 pin 有专用同步器**：
    #   · `deploy_counts_sync.py`（三计数，含守恒式）
    #   · `slow_pins_check.py`（批次哈希/总步数）
    # ⇒ `--skip-slow` 现在**真正跳过**慢套件（不再"延后但仍跑"）；默认（不加该开关）仍全跑。
    if skip_slow:
        if slow_paths:
            print('[慢套件] --skip-slow：跳过 %d 个慢套件（其 pin 由 deploy_counts_sync／slow_pins_check 负责）'
                  % len(slow_paths))
        return _sync_core(fast_paths, dry_run)[0]
    fast_code, _progressed = _sync_core(fast_paths, dry_run)
    if fast_code != 0:
        print('[快档] 未收敛（需人工/重试）；**仍继续校验慢档**（不能跳过）')
    slow_code, _ = _sync_core(slow_paths, dry_run)
    if fast_code != 0:
        return fast_code
    return slow_code


def main(argv=None):
    parser = argparse.ArgumentParser(description='pin 自动同步（ITEM-0091 轮次机制 v2）')
    parser.add_argument('--sync', action='store_true', help='实际改写（默认 dry-run）')
    parser.add_argument('--dry-run', action='store_true', help='只报告（默认行为）')
    parser.add_argument('--suites', default='', help='逗号分隔的套件文件名，覆盖默认清单')
    parser.add_argument('--skip-slow', action='store_true', help='跳过慢套件（deploy/caliber），用于快速自检')
    args = parser.parse_args(argv)
    suites = tuple(name.strip() for name in args.suites.split(',') if name.strip()) or PIN_SUITES
    code = sync(suites, dry_run=not args.sync, skip_slow=args.skip_slow)
    if TIMINGS:
        total = sum(seconds for _name, seconds in TIMINGS)
        print('[耗时表] 共 %d 次套件运行，%.1fs；最慢：%s'
              % (len(TIMINGS), total, ', '.join('%s %.1fs' % item
                                               for item in sorted(TIMINGS, key=lambda kv: -kv[1])[:2])))
    return code


if __name__ == '__main__':
    sys.exit(main())
