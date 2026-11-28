# -*- coding: utf-8 -*-
"""孤儿数上限门禁的数据源（ITEM-0097 P4.3 D4）。

读 `artifacts/audit/data-inventory-423.json` 的 orphan_candidate 计数，写/校验
`artifacts/audit/orphan-ceiling.json`：**上限只降不升**，归档使数量下降后执行 --write 下调；
若当前孤儿数超过上限 → workspace_guard 的 `orphan_ceiling` 检查会红。

跑：
  python -X utf8 tools/mechanics/orphan_ceiling.py --write   # 按当前计数下调上限（需数量 <= 旧上限）
  python -X utf8 tools/mechanics/orphan_ceiling.py           # 校验（超限 exit 1）
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
INVENTORY = ROOT / 'artifacts' / 'audit' / 'data-inventory-423.json'
CEILING = ROOT / 'artifacts' / 'audit' / 'orphan-ceiling.json'
RAISE_REASON = [None]


def current_count():
    if not INVENTORY.exists():
        return None
    data = json.loads(INVENTORY.read_text(encoding='utf-8'))
    return (data.get('summary', {}).get('by_category', {}).get('orphan_candidate') or {}).get('count')


def load():
    return json.loads(CEILING.read_text(encoding='utf-8')) if CEILING.exists() else None


def write():
    count = current_count()
    if count is None:
        raise SystemExit('缺少盘点产物：先跑 data_inventory.py --write')
    old = load()
    if old and count > old['ceiling']:
        # 只降不升；确需上调必须显式 --raise 且写明理由（留 history，可审计）
        if not RAISE_REASON[0]:
            raise SystemExit('当前孤儿 %d 超过旧上限 %d：先处置再下调，不允许放宽'
                             '（确需上调用 --write --raise "原因"）'
                             % (count, old['ceiling']))
    payload = {'schema': 1, 'task': 'orphan-ceiling', 'round': 423,
               'baseline_count': count, 'ceiling': count,
               'rule': (old or {}).get('rule') or '孤儿数不得超过上限；只降不升',
               'history': (old or {}).get('history') or []}
    payload['history'].append({'round': 423, 'after': count, 'action': 'orphan_ceiling --write',
                               'raise_reason': RAISE_REASON[0]})
    CEILING.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    return payload


def check():
    count = current_count()
    data = load()
    if count is None or data is None:
        return {'result': 'FAIL', 'problems': ['缺少盘点产物或上限文件']}
    problems = []
    if count > data['ceiling']:
        problems.append('孤儿数 %d 超过上限 %d（新增孤儿要么登记进 data_catalog，要么处置后下调）'
                        % (count, data['ceiling']))
    return {'result': 'PASS' if not problems else 'FAIL',
            'current': count, 'ceiling': data['ceiling'], 'problems': problems}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--raise-reason', dest='raise_reason', default='')
    args = parser.parse_args(argv)
    if args.write:
        RAISE_REASON[0] = args.raise_reason or None
        payload = write()
        print(json.dumps({'written': True, 'ceiling': payload['ceiling']}, ensure_ascii=False))
        return 0
    result = check()
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if result['result'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
