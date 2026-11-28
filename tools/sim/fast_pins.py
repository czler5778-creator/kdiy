"""**快速回归**（ITEM-0091 提速，Lead 工作流）：跳过分钟级重活套件，只跑其余全部。

用途：改动代码后的**中间迭代**（每次 ~30s），确认没有把行为改坏；每轮**收尾**仍跑一次
完整 `round_kit`（含下述重活套件）。这样一轮从"3-4 次全量（~30 分钟）"降到
"若干次快速回归（秒级）＋ 1 次全量"。

被跳过的重活套件（跑完整轮时必须跑）：
  · test_sim_deploy_action_adversarial.py   逐卡 deploy（已分片并行，~152s）
  · test_sim_caliber_a_audit.py             回执全表（~120s）
  · test_sim_batch_determinism_adversarial.py（~116s）
  · test_sim_engine_shuffle_adversarial.py  （~79s）
  · 轮 423 实测另外 7 个多批对局/全池审计套件超过 180s 诊断线，列于 HEAVY

用法：
    python -X utf8 tools/sim/fast_pins.py            # 全部其余套件
    python -X utf8 tools/sim/fast_pins.py --jobs 8
"""
import argparse
import pathlib
import os
import subprocess
import sys
import tempfile
import time

SIM = pathlib.Path(__file__).resolve().parent
ROOT = SIM.parent.parent
HEAVY = ('test_sim_deploy_action_adversarial.py', 'test_sim_caliber_a_audit.py',
         'test_sim_batch_determinism_adversarial.py', 'test_sim_engine_shuffle_adversarial.py',
         'test_sim_batch_matches.py', 'test_sim_deck_eval_354.py',
         'test_sim_deploy_actions.py', 'test_sim_final_claims_audit.py',
         'test_sim_grant_consumer_audit.py', 'test_sim_legal_deck_batch_353.py',
         'test_sim_machine_move_derivation.py')
# 轮 423（ITEM-0096-UNTRACKED-VERIFIERS）：tools/mvp 下这些验证器此前**从不在常跑集合**，
# 雷达回执陈旧 20 天没人发现就是这么来的。全部离线可跑，纳入快速回归（--only-heavy 时不跑）。
EXTRA_SUITES = (
    'tools/mvp/test_radar.py',
    'tools/mvp/test_collection.py',
    'tools/mvp/test_learning.py',
    'tools/mvp/test_corrections.py',
    'tools/mvp/verify_understanding.py',
    'tools/mvp/verify_strategy_build.py',
    'tools/mvp/verify_layered_build.py',
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--jobs', type=int, default=8)
    parser.add_argument('--only-heavy', action='store_true', help='只跑被跳过的重活套件')
    parser.add_argument('--suite-timeout-seconds', type=int, default=300,
                        help='单套件最长秒数；超时计失败并继续其它套件')
    args = parser.parse_args()

    suites = sorted(SIM.glob('test_sim_*.py'))
    if args.only_heavy:
        suites = [path for path in suites if path.name in HEAVY]
    else:
        suites = [path for path in suites if path.name not in HEAVY]
        suites += [ROOT / rel for rel in EXTRA_SUITES if (ROOT / rel).exists()]
    # 轮 423：tools/mvp 的验证器读**共享产物**（item-0040 回执、understanding 回执等），
    # 与并行套件同时跑会出现"独立跑 PASS、并行跑 FAIL"的竞态（实测 verify_strategy_build）。
    # 因此 EXTRA_SUITES 在主并行批之后**串行**跑。
    extra_paths = {ROOT / rel for rel in EXTRA_SUITES}
    serial = [path for path in suites if path in extra_paths]
    suites = [path for path in suites if path not in extra_paths]
    print('套件数', len(suites) + len(serial), '（并行 %d ＋ 串行 %d）｜并发 %d'
          % (len(suites), len(serial), args.jobs))

    failures = []
    start = time.time()
    procs = []
    running = []
    queue = list(suites)
    completed = 0
    total = len(suites) + len(serial)
    while queue or running:
        while queue and len(running) < args.jobs:
            path = queue.pop(0)
            # 输出写**临时文件**：用 PIPE 而只在末尾读，子进程写满管道缓冲会死锁（实测挂住 20+ 分钟）
            handle = tempfile.NamedTemporaryFile('w+', suffix='.log', delete=False,
                                                 encoding='utf-8')
            # 轮 423：测试/门禁运行统一走**临时反馈日志**并标 KARDS_TEST_MODE，
            # 避免像 2026-10-26 那样把探针/测试写进共享 learning 日志。
            suite_env = dict(os.environ, KARDS_TEST_MODE='1',
                             CKB_FEEDBACK_LOG=str(pathlib.Path(handle.name + '.jsonl')))
            proc = subprocess.Popen([sys.executable, '-X', 'utf8', str(path)],
                                    cwd=str(SIM.parent.parent), stdout=handle,
                                    stderr=subprocess.STDOUT, text=True, env=suite_env)
            running.append((path, proc, handle, time.monotonic()))
        for item in list(running):
            path, proc, handle, launched = item
            timed_out = False
            if proc.poll() is None:
                if time.monotonic() - launched <= args.suite_timeout_seconds:
                    continue
                proc.kill()
                proc.wait()
                timed_out = True
            handle.flush()
            handle.close()
            output = pathlib.Path(handle.name).read_text(encoding='utf-8', errors='replace')
            pathlib.Path(handle.name).unlink(missing_ok=True)
            running.remove(item)
            completed += 1
            if completed % 25 == 0 or timed_out:
                print('进度 %d/%d ｜ 最近 %s%s' % (
                    completed, total, path.name, ' TIMEOUT' if timed_out else ''), flush=True)
            if proc.returncode != 0 or timed_out:
                tail = [line for line in output.splitlines()
                        if 'FAIL' in line or 'Error' in line][-3:]
                if timed_out:
                    tail.append('TIMEOUT after %ds' % args.suite_timeout_seconds)
                failures.append((path.name, tail))
        if running:
            time.sleep(0.01)
    # 串行阶段：共享产物验证器一个一个跑，避免竞态
    for path in serial:
        handle = tempfile.NamedTemporaryFile('w+', suffix='.log', delete=False, encoding='utf-8')
        suite_env = dict(os.environ, KARDS_TEST_MODE='1',
                         CKB_FEEDBACK_LOG=str(pathlib.Path(handle.name + '.jsonl')))
        timed_out = False
        try:
            proc = subprocess.run([sys.executable, '-X', 'utf8', str(path)],
                                  cwd=str(SIM.parent.parent), stdout=handle,
                                  stderr=subprocess.STDOUT, text=True, env=suite_env,
                                  timeout=args.suite_timeout_seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
        handle.flush(); handle.close()
        output = pathlib.Path(handle.name).read_text(encoding='utf-8', errors='replace')
        pathlib.Path(handle.name).unlink(missing_ok=True)
        completed += 1
        print('进度 %d/%d ｜ 最近 %s%s' % (
            completed, total, path.name, ' TIMEOUT' if timed_out else ''), flush=True)
        if timed_out or proc.returncode != 0:
            tail = [line for line in output.splitlines() if 'FAIL' in line or 'Error' in line][-3:]
            if timed_out:
                tail.append('TIMEOUT after %ds' % args.suite_timeout_seconds)
            failures.append((path.name, tail))
    elapsed = time.time() - start
    print('用时 %.0fs ｜ 失败 %d' % (elapsed, len(failures)))
    for name, tail in failures:
        print(' FAIL', name, '|', ' / '.join(tail)[:200])
    return 1 if failures else 0


if __name__ == '__main__':
    raise SystemExit(main())
