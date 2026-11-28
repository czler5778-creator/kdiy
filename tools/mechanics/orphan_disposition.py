# -*- coding: utf-8 -*-
"""孤儿数据处置表（ITEM-0097：数据大审查阶段 4.1/4.3 的收尾）。

`data_inventory` 报出的 `orphan_candidate` 是"没被代码字符串字面量引用"的文件——不等于没价值。
本工具把它们**按目录聚组**，按规则给出处置建议，供人工确认后执行：

  · `keep_archive`        —— 已在 `artifacts/archive/`，保留
  · `keep_rollback`       —— 含 backup / -before / snapshots，是回滚与前后对照证据，保留
  · `archive_after_review`—— 一次性运行产物（`artifacts/sim/<批次>/` 等），确认后可移入 archive
  · `review_keep`         —— 证据候选（`artifacts/mechanics/`、`docs/` 等），默认保留
  · `review_delete`       —— 零小临时物（< 1 KB 且无扩展名语义），确认后可删

规则只给"建议"，产物里明确写 `pending_owner_confirm`；本工具**不移动、不删除任何文件**。

跑：
  python -X utf8 tools/mechanics/data_inventory.py --write && \
  python -X utf8 tools/mechanics/orphan_disposition.py --write     # 两份产物要一起重出
  python -X utf8 tools/mechanics/orphan_disposition.py             # 打印摘要
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'mechanics'))

OUT = ROOT / 'artifacts' / 'audit' / 'orphan-disposition-423.json'
ACTIONS = ('keep_archive', 'keep_rollback', 'archive_after_review', 'review_keep', 'review_delete')

RULES = [
    ('keep_archive', lambda row: row['path'].startswith('artifacts/archive/'),
     '已在归档目录，保留'),
    ('keep_rollback', lambda row: ('backup' in row['path'] or '-before' in row['path']
                                   or '/snapshots/' in row['path'] or 'old-' in row['path']),
     '回滚/前后对照证据，保留'),
    ('archive_after_review', lambda row: row['path'].startswith('artifacts/sim/'),
     '一次性运行产物，逐批确认后可移入 artifacts/archive/'),
    ('review_keep', lambda row: row['path'].startswith(('artifacts/mechanics/', 'docs/', 'platform/')),
     '证据候选，默认保留（如需归档单独确认）'),
    ('review_delete', lambda row: row['bytes'] < 1024 and row['path'].count('/') >= 2,
     '小于 1KB 且深层的临时物，确认后可删'),
]


def action_for(row):
    for action, predicate, _why in RULES:
        if predicate(row):
            return action
    return 'review_keep'


INVENTORY = ROOT / 'artifacts' / 'audit' / 'data-inventory-423.json'


def _inventory_sha():
    if not INVENTORY.exists():
        return None
    return json.loads(INVENTORY.read_text(encoding='utf-8')).get('inventory_sha256')


def build():
    import data_inventory
    rows = [row for row in data_inventory.scan() if row['category'] == 'orphan_candidate']
    groups = {}
    for row in rows:
        parts = row['path'].split('/')
        key = '/'.join(parts[:2]) if len(parts) > 2 else row['path']
        bucket = groups.setdefault(key, {'group': key, 'files': 0, 'bytes': 0,
                                         'actions': {}, 'examples': []})
        bucket['files'] += 1
        bucket['bytes'] += row['bytes']
        action = bucket.setdefault('_action_counts', {})
        action[action_for(row)] = action.get(action_for(row), 0) + 1
        if len(bucket['examples']) < 3:
            bucket['examples'].append(row['path'])
    group_rows = []
    for key, bucket in sorted(groups.items(), key=lambda kv: -kv[1]['bytes']):
        counts = bucket.pop('_action_counts', {})
        primary = max(counts, key=counts.get) if counts else 'review_keep'
        group_rows.append({'group': key, 'files': bucket['files'], 'bytes': bucket['bytes'],
                           'action': primary, 'action_counts': counts,
                           'examples': bucket['examples']})
    totals = {'files': len(rows), 'bytes': sum(row['bytes'] for row in rows)}
    by_action = {}
    for group in group_rows:
        for action, count in group['action_counts'].items():
            by_action[action] = by_action.get(action, 0) + count
    return {
        'schema': 1, 'task': 'orphan-disposition', 'round': 423,
        # 处置表绑定"它所依据的盘点快照"：盘点重跑后本表必须重出（否则测试/复核会红）
        'inventory_sha256': _inventory_sha(),
        'result': 'PASS' if totals['files'] > 0 else 'FAIL',
        'totals': totals,
        'by_action': by_action,
        'groups': group_rows,
        'rules': [{'action': action, 'why': why} for action, _predicate, why in RULES],
        'limits': [
            '孤儿＝"未被代码字符串字面量引用"，动态拼接的路径会被误判为孤儿，必须人工确认',
            '本工具只给建议，不移动、不删除任何文件',
            '分组按路径前两段聚合，组内可能混合多种处置；执行时按文件级清单（inventory CSV）逐条走',
            'review_delete 只在"小于 1KB 且深层"时建议，删除前仍需确认不是证据',
        ],
        'next_step': ('所有者确认后按组执行：archive_after_review → 移入 artifacts/archive/；'
                      'review_delete → 删除；其余保留。执行需另开事务并更新 data_inventory。'),
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args(argv)
    data = build()
    if args.write:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({'result': data['result'], 'totals': data['totals'],
                      'by_action': data['by_action'],
                      'top_groups': [{'group': row['group'], 'files': row['files'],
                                      'MB': round(row['bytes'] / 1e6, 1),
                                      'action': row['action']} for row in data['groups'][:8]]},
                     ensure_ascii=False, indent=1))
    return 0 if data['result'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
