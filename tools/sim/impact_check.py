"""**变更影响自检**（ITEM-0091，goal 轮 195；轮 194 三次全量教训固化）。

把"改了共享行为后可能漂移、但 `fast_pins` 不覆盖"的三类检查合成一条命令：

  1. `deploy_counts_sync`（慢套件 deploy 三计数——只要动了部署/主体执行就必跑）；
  2. `slow_pins_check`（两慢套件 batch 哈希/步数——只要动了会进入批次模拟的行为就必跑）；
  3. `manifest.py --write`（门禁自指环：`gates.json`／`docs/GATES.md` 改动后必须重生成交付物清单）。

按改动文件类型自动选择（`--changed` 传入变更文件路径，缺省=全跑）：

  · `used_card_face` / `deploy_*` / `effects_*` / `actions` / `combat` / `damage` / `auras` ⇒ 跑 1+2+3；
  · 仅文档/台账 ⇒ 只跑 3；
  · `test_*` 常量 ⇒ 跑 2+3。

用法：`python -X utf8 tools/sim/impact_check.py [--changed a.py b.py] [--fix]`
"""
import argparse
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
PY = sys.executable

BEHAVIOUR_PREFIXES = ('used_card_face', 'deploy_', 'effects_', 'actions', 'combat', 'damage',
                      'auras', 'passives', 'grant_', 'receipt_execution_coverage', 'keyword_scaling_aura',
                      'static_protection', 'damage_modifiers', 'naval_rules', 'timed_restriction',
                      # 轮 202（轮 201 教训）：**触发归类/静态面**也会改变 `deploy_counts_sync` 的判定口径
                      # （该扫描用 semantics 类口径决定 supported）⇒ 一并视为行为改动。
                      'effect_lang', 'static_rule_faces', 'card_rule_channels')
BATCH_PREFIXES = BEHAVIOUR_PREFIXES + ('test_',)


def _run(script, extra=()):
    print('--- %s %s' % (script, ' '.join(extra)))
    result = subprocess.run([PY, '-X', 'utf8', str(ROOT / 'tools' / script), *extra],
                            cwd=str(ROOT), capture_output=True, text=True)
    tail = [line for line in (result.stdout or '').strip().splitlines()][-6:]
    for line in tail:
        print('    ' + line)
    if result.returncode not in (0,):
        print('    ✗ exit=%s' % result.returncode)
    return result.returncode == 0


def main(argv=None):
    parser = argparse.ArgumentParser(description='变更影响自检（deploy 计数＋慢套件常量＋交付物清单）')
    parser.add_argument('--changed', nargs='*', default=[], help='本轮改动的文件路径')
    parser.add_argument('--fix', action='store_true', help='把 --fix 透传给两个同步脚本')
    args = parser.parse_args(argv)

    names = [pathlib.Path(p).name for p in args.changed]
    need_deploy = (not names) or any(name.startswith(BEHAVIOUR_PREFIXES) for name in names)
    need_batch = (not names) or any(name.startswith(BATCH_PREFIXES) for name in names)
    ok = True
    if need_deploy:
        # deploy_counts_sync 默认就改写常量（--check 才是只读）。
        ok = _run('sim/deploy_counts_sync.py') and ok
    if need_batch:
        ok = _run('sim/slow_pins_check.py', ('--fix',) if args.fix else ()) and ok
    ok = _run('mechanics/manifest.py', ('--write',)) and ok
    print('impact_check:', 'PASS' if ok else 'FAIL', '（deploy=%s batch=%s）' % (need_deploy, need_batch))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
