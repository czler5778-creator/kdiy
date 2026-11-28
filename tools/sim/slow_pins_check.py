"""**慢套件常量预检**（ITEM-0091，goal 轮 193；轮 192 两次全量教训固化）。

两个慢套件（`test_sim_caliber_a_audit`／`test_sim_deploy_action_adversarial`）里各有一组**批次常量**
（`EXPECTED_BATCH_HASH`、`EXPECTED_TOTAL_STEPS`），它们只在跑完整套件（300~550s）时才会暴露漂移；
`fast_pins` 与 `ruler_snapshot` 都不覆盖。轮 192 因此跑了两次全量。

本工具**只**调用 `batch_matches.run_batch(seeds)` 重算这两组值（不跑全卡扫描、不跑套件），
与两个套件里的常量比对；`--fix` 就地改写常量（附轮次说明）。

用法：`python -X utf8 tools/sim/slow_pins_check.py [--fix]`
"""
import argparse
import ast
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))

CALIBER = ROOT / 'tools' / 'sim' / 'test_sim_caliber_a_audit.py'
DEPLOY = ROOT / 'tools' / 'sim' / 'test_sim_deploy_action_adversarial.py'


def _constants(path):
    text = path.read_text(encoding='utf-8')
    values = {}
    for key in ('EXPECTED_BATCH_HASH', 'EXPECTED_TOTAL_STEPS', 'EXPECTED_MATCHES', 'EXPECTED_SEEDS'):
        match = re.search(r'^%s\s*=\s*(.+)$' % key, text, re.M)
        if match:
            values[key] = match.group(1).strip()
    return values


def _run(seeds):
    import batch_matches as bm
    result = bm.run_batch(seeds)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description='慢套件批次常量预检')
    parser.add_argument('--fix', action='store_true', help='漂移时就地改写常量')
    args = parser.parse_args(argv)

    import batch_matches as bm  # noqa: F401  （确保可导入，早失败）

    cal = _constants(CALIBER)
    dep = _constants(DEPLOY)
    cal_seeds = eval(cal['EXPECTED_SEEDS'], {'range': range, 'tuple': tuple, 'list': list})
    dep_seeds = tuple(range(1, int(eval(dep['EXPECTED_MATCHES'], {})) + 1))

    print('caliber  seeds=%s' % (cal_seeds,))
    cal_batch = _run(cal_seeds)
    print('deploy   seeds=%d 个' % len(dep_seeds))
    dep_batch = _run(dep_seeds)

    checks = [
        ('test_sim_caliber_a_audit.py', CALIBER, cal, cal_batch),
        ('test_sim_deploy_action_adversarial.py', DEPLOY, dep, dep_batch),
    ]
    drift = []
    for name, path, constants, batch in checks:
        summary = batch.get('summary') or {}
        actual = {
            'EXPECTED_BATCH_HASH': batch.get('batch_hash'),
            'EXPECTED_TOTAL_STEPS': summary.get('total_steps'),
        }
        for key, value in actual.items():
            if key not in constants or value is None:
                continue
            expected = ast.literal_eval(constants[key])
            mark = '' if expected == value else '  ← 漂移 %s→%s' % (expected, value)
            print('%-45s %-22s %s%s' % (name, key, value, mark))
            if expected != value:
                drift.append((path, key, expected, value))
    if not drift:
        print('两组常量与实算一致')
        return 0
    if not args.fix:
        print('存在漂移（用 --fix 改写）')
        return 1
    for path, key, _old, value in drift:
        text = path.read_text(encoding='utf-8')
        if isinstance(value, str):
            literal = "'%s'" % value
        else:
            literal = str(value)
        text = re.sub(r'^%s\s*=.*$' % key,
                      ('# 轮 193：slow_pins_check 预检同步\n%s = %s' % (key, literal)),
                      text, count=1, flags=re.M)
        path.write_text(text, encoding='utf-8')
    print('已就地改写 %d 处常量' % len(drift))
    return 0


if __name__ == '__main__':
    sys.exit(main())
