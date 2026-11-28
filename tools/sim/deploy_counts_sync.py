"""**慢套件计数定向同步**（ITEM-0091，goal 轮 187；轮 184/186 两次教训固化）。

问题：`test_sim_deploy_action_adversarial` 的 deploy 三计数（supported／unsupported／own_blocked）
只有**跑完整套件（200~250s）**才知道；`fast_pins` 与 `ruler_snapshot` 都不覆盖它。
结果 184/186 两轮都出现"全量红 → 手改常量 → 单跑慢套件 → 二次全量"的 10 分钟级返工。

本工具做**一件事**：复用慢套件自己的模块级 `_scan_card`（不复制判定逻辑，避免两套口径）跑一遍
全卡扫描，聚合出三计数，并把 `test_sim_deploy_action_adversarial.py` 里的三个 EXPECTED 常量**就地改写**。
守恒断言：`supported + unsupported == 1010`、`unsupported - own_blocked == 51`（反制牌数）。

用法：`python -X utf8 tools/sim/deploy_counts_sync.py [--check]`
  · 默认：漂移则改写常量并打印差异；
  · `--check`：漂移则打印差异并返回 1（供预检门使用，不改文件）。
"""
import argparse
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))

UNITS_TOTAL = 1009  # 219 迁移：tactical_retreat 反制→指令（1009 单位/指令/反制总数）
COUNTER_CARDS = 50  # 219 迁移：反制 51→50
TEST_FILE = ROOT / 'tools' / 'sim' / 'test_sim_deploy_action_adversarial.py'
PATTERNS = {
    'supported_units': r'(EXPECTED_SUPPORTED_UNITS\s*=\s*)(\d+)',
    'unsupported_units': r'(EXPECTED_UNSUPPORTED_UNITS\s*=\s*)(\d+)',
    'own_blocked': r'(EXPECTED_OWN_BLOCKED\s*=\s*)(\d+)',
}


def compute():
    import parallel_cards
    from facts import CardFacts
    import test_sim_deploy_action_adversarial as adversarial

    facts = CardFacts()
    scan = parallel_cards.map_items(adversarial._scan_card, sorted(facts.catalog.cards))
    errors = [row for row in scan if isinstance(row, dict) and row.get('error')]
    if errors:
        raise SystemExit('分片扫描出现异常：%s' % errors[:3])
    supported, unsupported, own_blocked = [], [], []
    for row in scan:
        if row['type'] == 'order':
            continue
        if row['supported']:
            supported.append(row['card_id'])
        else:
            unsupported.append(row['card_id'])
        if row['ok']:
            continue
        if adversarial.GUARD_REASON_PREFIX not in row['reason']:
            continue
        if not row['supported']:
            own_blocked.append(row['card_id'])
    counts = {'supported_units': len(supported), 'unsupported_units': len(unsupported),
              'own_blocked': len(own_blocked)}
    if counts['supported_units'] + counts['unsupported_units'] != UNITS_TOTAL:
        raise SystemExit('守恒断言失败：supported+unsupported=%d != %d'
                         % (counts['supported_units'] + counts['unsupported_units'], UNITS_TOTAL))
    if counts['unsupported_units'] - counts['own_blocked'] != COUNTER_CARDS:
        raise SystemExit('守恒断言失败：unsupported-own_blocked=%d != %d（反制牌数）'
                         % (counts['unsupported_units'] - counts['own_blocked'], COUNTER_CARDS))
    return counts


def current_constants():
    text = TEST_FILE.read_text(encoding='utf-8')
    values = {}
    for name, pattern in PATTERNS.items():
        match = re.search(pattern, text)
        if match is None:
            raise SystemExit('找不到常量：%s' % name)
        values[name] = int(match.group(2))
    return values


def main(argv=None):
    parser = argparse.ArgumentParser(description='慢套件 deploy 三计数定向同步')
    parser.add_argument('--check', action='store_true', help='只检查不改文件（漂移返回 1）')
    args = parser.parse_args(argv)
    print('扫描全卡 deploy 判定（复用慢套件 _scan_card，约 1~2 分钟）...')
    counts = compute()
    old = current_constants()
    drift = {name: (old[name], value) for name, value in counts.items() if old[name] != value}
    for name, value in counts.items():
        marker = '  ← 漂移 %d→%d' % drift[name] if name in drift else ''
        print('%-18s %d%s' % (name, value, marker))
    if not drift:
        print('三计数与常量一致（无需改动）')
        return 0
    if args.check:
        print('漂移存在（--check 不改文件）')
        return 1
    text = TEST_FILE.read_text(encoding='utf-8')
    for name, (_old, value) in drift.items():
        text = re.sub(PATTERNS[name], r'\g<1>%d' % value, text, count=1)
    TEST_FILE.write_text(text, encoding='utf-8')
    print('已就地改写三常量（reason 注释请按轮次补一句说明）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
