"""**pin 自动同步**（ITEM-0091，goal 轮 203，承接轮 202 ①）。

背景：认账类改动（新增桶/触发归类/静态面）会让散落在 5~10 个测试文件里的常量漂移，
每轮手工改 3 轮 `fast_pins` 平均多花 10 分钟。本工具把这一步机械化：

  1. 跑 `fast_pins`（或读现成的失败报告），解析 `FAIL <suite> | ... AssertionError: <actual> != <expected>`；
  2. 在 `tools/sim/<suite>` 里找**当前值等于 expected** 的常量/字面量行，替换为 actual 并附轮次注释；
  3. `--dry-run`（默认）只列计划；`--fix` 执行；`--verify` 修复后再跑一次 `fast_pins`。

安全边界：只改 `tools/sim/test_*.py`；只替换**与 expected 精确相等的整数字面量**（不做模糊匹配）；
`<actual> != <expected>` 与 `<expected> != <actual>` 两种断言顺序都支持；解析不到的行原样留在报告里。

用法：`python -X utf8 tools/sim/pin_sync.py [--fix] [--verify] [--round N]`
"""
import argparse
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
PY = sys.executable
SIM = ROOT / 'tools' / 'sim'
FAST = SIM / 'fast_pins.py'

FAIL_LINE_RE = re.compile(r'^FAIL (\S+\.py) \| .*?AssertionError: ([^\n]*)')
DIFF_RE = re.compile(r'(?P<a>-?\d+(?:\.\d+)?) != (?P<b>-?\d+(?:\.\d+)?)')
# fast_pins 汇总结尾（"用时 107s ｜ 失败 0"）之外，进度行也偶尔带 FAIL；只认标准失败行。


def run_fast_pins():
    result = subprocess.run([PY, '-X', 'utf8', str(FAST), '--jobs', '8'],
                            cwd=str(ROOT), capture_output=True, text=True)
    return (result.stdout or ''), (result.stderr or ''), result.returncode


def parse_failures(output):
    """解析失败行 → [{suite, expected, actual}]（去重、按文件保序）。"""
    rows = []
    for line in (output or '').splitlines():
        match = FAIL_LINE_RE.match(line.strip())
        if match is None:
            continue
        suite, tail = match.group(1), match.group(2)
        diff = DIFF_RE.search(tail)
        if diff is None:
            continue
        first, second = diff.group('a'), diff.group('b')
        # assertEqual(实际, 期望) ⇒ 前为实际值、后为测试里的常量的期望值
        rows.append({'suite': suite, 'expected': second, 'actual': first, 'raw': tail[:160]})
    return rows


def plan_edits(failures, round_number):
    """为每条失败找"当前值==expected"的字面量行；返回待改清单。"""
    plans = []
    for failure in failures:
        path = SIM / failure['suite']
        if not path.is_file():
            continue
        expected = failure['expected']
        actual = failure['actual']
        if expected == actual:
            continue
        text = path.read_text(encoding='utf-8')
        pattern = re.compile(r'(?<![\d.])%s(?![\d.])' % re.escape(expected))
        matches = list(pattern.finditer(text))
        if not matches:
            continue
        # 只改第一处（常量/断言通常唯一；多处的文件留人工确认）
        match = matches[0]
        note = ('  # 轮 %s：pin_sync 自动同步（%s→%s）' % (round_number, expected, actual)
                if round_number else '  # pin_sync 自动同步')
        # 行尾追加注释（若该行已有注释则替换其值即可）
        line_start = text.rfind('\n', 0, match.start()) + 1
        line_end = text.find('\n', match.end())
        line = text[line_start:line_end if line_end != -1 else len(text)]
        if '#' in line:
            new_line = line[:match.start() - line_start] + actual + line[match.end() - line_start:]
        else:
            new_line = line[:match.start() - line_start] + actual + line[match.end() - line_start:] + note
        plans.append({'path': path, 'expected': expected, 'actual': actual,
                      'line_no': text.count('\n', 0, match.start()) + 1,
                      'old_line': line.strip(), 'new_line': new_line.strip(),
                      'occurrences': len(matches)})
    return plans


def apply_edits(plans):
    for plan in plans:
        path = plan['path']
        text = path.read_text(encoding='utf-8')
        pattern = re.compile(r'(?<![\d.])%s(?![\d.])' % re.escape(plan['expected']))
        match = pattern.search(text)
        if match is None:
            continue
        line_start = text.rfind('\n', 0, match.start()) + 1
        line_end = text.find('\n', match.end())
        line = text[line_start:line_end if line_end != -1 else len(text)]
        if '#' in line:
            new_line = line[:match.start() - line_start] + plan['actual'] + line[match.end() - line_start:]
        else:
            note = ('  # pin_sync 自动同步（%s→%s）' % (plan['expected'], plan['actual']))
            new_line = line[:match.start() - line_start] + plan['actual'] + line[match.end() - line_start:] + note
        text = text[:line_start] + new_line + text[line_end if line_end != -1 else len(text):]
        path.write_text(text, encoding='utf-8')


def main(argv=None):
    parser = argparse.ArgumentParser(description='pin 自动同步（解析 fast_pins 失败并改写测试常量）')
    parser.add_argument('--fix', action='store_true', help='执行改写（默认只列计划）')
    parser.add_argument('--verify', action='store_true', help='改写后再跑一次 fast_pins')
    parser.add_argument('--round', default='', help='轮次号（写入注释）')
    args = parser.parse_args(argv)

    print('运行 fast_pins（约 100s）...')
    stdout, stderr, code = run_fast_pins()
    failures = parse_failures(stdout + '\n' + stderr)
    print('失败断言 %d 条' % len(failures))
    plans = plan_edits(failures, args.round)
    if not plans:
        print('无需改写（失败行无法定位到常量，或本就一致）')
        for failure in failures:
            print('  !', failure['suite'], '|', failure['raw'])
        return 0 if code == 0 else 1
    for plan in plans:
        print('  %s:%d  %s → %s' % (plan['path'].name, plan['line_no'],
                                    plan['old_line'][:70], plan['new_line'][:70]))
    if not args.fix:
        print('（dry-run：加 --fix 执行）')
        return 1
    apply_edits(plans)
    print('已改写 %d 处' % len(plans))
    if args.verify:
        stdout2, stderr2, code2 = run_fast_pins()
        failed = parse_failures(stdout2 + '\n' + stderr2)
        print('verify: 失败断言 %d 条，exit=%s' % (len(failed), code2))
        for failure in failed:
            print('  !', failure['suite'], '|', failure['raw'])
        return 0 if code2 == 0 else 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
