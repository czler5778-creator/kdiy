"""敏感性回执：换判据口径重跑别4 循环，报出哪些观测会翻（M2／ITEM-0083）。

跑：python -X utf8 tools/sim/receipt_sensitivity.py --write
"""
import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from interface import Simulator  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
DECK = {'cards': [{'card_id': 'beriev_be4', 'count': 3},
                  {'card_id': 'kanazawa_regiment', 'count': 1},
                  {'card_id': 'surveil', 'count': 4},
                  {'card_id': 'no_retreat', 'count': 3}]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--max-iter', type=int, default=8)
    args = parser.parse_args()
    sim = Simulator()
    scan = sim.variants_scan(DECK, 'beriev_be4', max_iter=args.max_iter)
    baseline = next(row for row in scan['rows'] if row['variant'] == 'default')
    receipt = {
        'scope': '判据敏感性扫描：只改口径、不改牌文；翻动项表示结论对该判据敏感，不得当作稳定结论',
        'deck': [row['card_id'] for row in DECK['cards']],
        'max_iter': args.max_iter,
        'baseline': {'variant': 'default', 'observed': baseline['observed'],
                     'verdict': baseline['verdict']},
        'variants': scan['rows'],
        'flips': scan['flips'],
        'stable': scan['stable'],
        'conclusion': ('结论对判据**敏感**：%s 会改变观测；其余口径不变'
                       % '、'.join(scan['flips']) if scan['flips'] else '结论对各口径均不敏感'),
    }
    print('基准（所有者口径）：', json.dumps(baseline['observed'], ensure_ascii=False))
    print()
    for row in scan['rows']:
        mark = '  ← 翻动' if row['variant'] in scan['flips'] else ''
        print('%-20s %s%s' % (row['variant'], row['variant_note'], mark))
        if row['variant'] in scan['flips']:
            for flip in scan['flips'][row['variant']]:
                print('      %s: %s → %s' % (flip['field'], flip['default'], flip['variant']))
    print()
    print(receipt['conclusion'])
    if args.write:
        target = ROOT / 'artifacts/sim/sensitivity-receipt.json'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
        print('已写', target)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
