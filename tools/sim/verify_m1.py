"""M1 完整复核：两套测试 + 回执生成 + 关键断言，一条命令可重跑。

跑：python -X utf8 tools/sim/verify_m1.py
"""
import json
import pathlib
import subprocess
import sys

SIM = pathlib.Path(__file__).resolve().parent
ROOT = SIM.parents[1]
PY = sys.executable


def run(script):
    print('── %s' % script)
    out = subprocess.run([PY, '-X', 'utf8', str(SIM / script)], capture_output=True, text=True,
                         encoding='utf-8', cwd=str(ROOT))
    # unittest 的摘要在 stderr 上
    blob = (out.stderr or '') + (out.stdout or '')
    tail = [line for line in blob.splitlines() if line.startswith(('Ran ', 'OK', 'FAILED'))]
    print('   %s' % (' | '.join(tail) if tail else '（无 unittest 摘要）'))
    if out.returncode != 0:
        print(blob[-1500:])
    return out.returncode


def main():
    codes = [run('test_sim_facts_state.py'), run('test_sim_actions.py')]
    print('── 回执')
    out = subprocess.run([PY, '-X', 'utf8', str(SIM / 'receipt_be4_loop.py'), '--write'],
                         capture_output=True, text=True, encoding='utf-8', cwd=str(ROOT))
    receipt = json.loads((ROOT / 'artifacts/sim/be4-loop-receipt.json').read_text(encoding='utf-8'))
    obs = receipt['observed']
    print('   首轮费用=%s 此后恒 0=%s 12 轮伤害=%s 停止原因=%s'
          % (obs['first_iteration_cost'], obs['all_zero_after_first'],
             obs['hq_damage'].get('opp'), obs['stop_reason']))
    print('   规则来源=%s' % receipt['rule_sources'])
    rows = receipt['iterations']
    print('   逐轮（费/撤退/场上/手上同名）：')
    for row in rows[:4]:
        print('     #%d %d/%d/%d/%d' % (row['iteration'], row['cost'], row['retreats'],
                                        row['support_used'], row['hand_copies']))
    print('     …（共 %d 轮）' % len(rows))
    checks = {
        '首轮 1 费': obs['first_iteration_cost'] == 1,
        '此后恒 0 费': obs['all_zero_after_first'] is True,
        '每轮恰 1 次离场': all(r['retreats'] == 1 for r in rows[1:]),
        '每轮 2 点伤害（12 轮＝22）': obs['hq_damage'].get('opp') == 22,
        '停止原因标为安全阀': obs['stop_reason'] == 'max_iter',
        '规则无未确认': receipt['rule_sources']['unconfirmed'] == 0,
        '场上恒 3 张（被贴的那张不动）': {r['support_used'] for r in rows[1:]} == {3},
    }
    print('── 关键断言')
    for name, ok in checks.items():
        print('   %s %s' % ('PASS' if ok else 'FAIL', name))
    ok = all(checks.values()) and not any(codes)
    print()
    print('M1 复核：%s（测试返回码 %s）' % ('全部通过' if ok else '**有失败项**', codes))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
