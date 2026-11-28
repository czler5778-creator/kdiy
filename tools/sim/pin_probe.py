"""只跑 **pin 相关测试**（轮次施工里的 11 个"旧期望"文件），用于实现后快速判断要不要改 pin。

与 `fast_pins.py` 的区别：
  · fast_pins ≈ 150–190s（全套快测）；
  · 本工具 ≈ 20–40s（只跑 pin 文件，8 并发），用于**实现后立刻**看 pin 是否需要动，
    避免每轮跑两三次 fast_pins 的往返浪费。

用法：
    python -X utf8 tools/sim/pin_probe.py          # 只报失败文件与原因
    python -X utf8 tools/sim/pin_probe.py --jobs 8
    python -X utf8 tools/sim/pin_probe.py --full   # 失败时直接打印 traceback 尾部
"""
import argparse
import concurrent.futures
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent

# 轮次施工中会被"实现改动"影响的旧期望文件（见 docs/rules/ITEM-0091-轮次提速作业法.md 第 5 节）
PIN_FILES = (
    'test_sim_machine_move_derivation.py',
    'test_sim_final_claims_audit.py',
    'test_sim_wording_wiring_adversarial.py',
    'test_sim_effect_level_diagnostic.py',
    'test_sim_card_rule_wiring.py',
    'test_sim_machine_turn_derivation.py',
    'test_sim_multi_trigger_coverage.py',
    'test_sim_effect_split.py',
    'test_sim_effects_hand_consequence.py',
    'test_sim_condition_drop_adjudication.py',
    'test_sim_turn_end_observers.py',
)


def run_one(path, full):
    # 必须在**仓库根**运行：部分 pin 测试读 artifacts/ 相对路径（cwd=tools/sim 会假红）。
    root = HERE.parents[1]
    proc = subprocess.run([sys.executable, '-X', 'utf8', str(path)],
                          cwd=str(root), capture_output=True, text=True)
    if proc.returncode == 0:
        return path.name, True, ''
    tail = (proc.stderr or proc.stdout or '').strip().splitlines()
    if not full:
        tail = [line for line in tail
                if 'AssertionError' in line or line.startswith('FAIL:')]
        tail = tail[-3:]
    else:
        tail = tail[-12:]
    return path.name, False, '\n'.join(tail)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--jobs', type=int, default=8)
    parser.add_argument('--full', action='store_true')
    args = parser.parse_args()

    files = [HERE / name for name in PIN_FILES if (HERE / name).exists()]
    missing = [name for name in PIN_FILES if not (HERE / name).exists()]
    print('pin 探针：%d 个文件%s' % (len(files), ('（缺失 %s）' % ', '.join(missing)) if missing else ''))
    failures = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for name, ok, detail in pool.map(lambda p: run_one(p, args.full), files):
            if not ok:
                failures.append((name, detail))
    if not failures:
        print('结果：全部通过（无需改 pin）')
        return 0
    print('结果：%d 个文件失败 —— 需要改 pin 或实现有回归：' % len(failures))
    for name, detail in failures:
        print('\n- %s' % name)
        for line in detail.splitlines():
            print('    ' + line.strip()[:150])
    return 1


if __name__ == '__main__':
    sys.exit(main())
