# -*- coding: utf-8 -*-
"""数据库与备份保留规则（ITEM-0097-ARCHIVE-RETENTION-RULES）。

问题：`artifacts/sim/upgrade-219-backup-*` 积累了 4 份、`item0017-*/before/` 3 份，没有"保留几份/何时归档"的规则，
备份会无限增长，"该删哪个"只能现场判断。

规则（见 `docs/rules/数据库与备份保留规则-423.md`）：
  · 官方卡池库：当前主库 + 最近 1 个历史版本（更早的移入 artifacts/archive/db/）；
  · 机制库：当前 + 回滚各 1 份；
  · 升级备份：保留**最近 2 次**升级的备份，其余归档；
  · ITEM-0017 前态库：保留**最新 1 份**，其余归档；
  · 原型/候选库：被引用则保留，无引用才归档。

本工具：`check` 报超限；`--archive` 把超出的移入 `artifacts/archive/db/<class>/` 并写清单（不删除）。
**引用安全**：被工作项 evidence/docs 链接/deliverables 声明引用的路径不移动（D1 的教训）。

跑：
  python -X utf8 tools/mechanics/backup_retention.py            # 检查
  python -X utf8 tools/mechanics/backup_retention.py --archive  # 归档超额部分
"""
import argparse
import json
import pathlib
import re
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / 'artifacts' / 'archive' / 'db'
LOG = ROOT / 'artifacts' / 'audit' / 'backup-retention-423.json'

CLASSES = [
    ('upgrade_backup', re.compile(r'artifacts/sim/upgrade-\d+-backup'),
     'data/mechanics/library-v218.sqlite3', 2),
    ('item0017_before', re.compile(r'artifacts/mechanics/item0017[^/]*/.*before/'),
     'data/mechanics/library-v218.sqlite3', 1),
]


def _reference_corpus():
    parts = []
    sys.path.insert(0, str(ROOT / 'collab-system' / 'platform'))
    try:
        import core
        for item in core.registry():
            for key in ('acceptance', 'clause', 'evidence', 'title'):
                parts.append(str(item.get(key) or ''))
    except Exception:                                            # noqa: BLE001
        pass
    for path in (ROOT / 'docs').rglob('*.md'):
        parts.append(path.read_text(encoding='utf-8', errors='replace'))
    manifest = ROOT / 'artifacts' / 'mechanics' / 'deliverables.json'
    if manifest.exists():
        parts.append(json.dumps(json.loads(manifest.read_text(encoding='utf-8')).get('hashes') or {}))
    return '\n'.join(parts)


def _collect():
    corpus = _reference_corpus()
    found = {}
    for name, pattern, matcher, keep in CLASSES:
        rows = []
        for path in ROOT.rglob('*.sqlite3'):
            rel = path.relative_to(ROOT).as_posix()
            if not pattern.search(rel):
                continue
            rows.append({'path': rel, 'mtime': path.stat().st_mtime, 'bytes': path.stat().st_size,
                         'referenced': rel in corpus})
        rows.sort(key=lambda row: row['mtime'], reverse=True)
        found[name] = {'keep': keep, 'rows': rows}
    return found


def check():
    found = _collect()
    problems = []
    details = {}
    for name, data in found.items():
        active = [row for row in data['rows'] if not row['path'].startswith('artifacts/archive/')]
        excess = active[data['keep']:]
        details[name] = {'total': len(active), 'keep': data['keep'],
                         'excess': [row['path'] for row in excess]}
        for row in excess:
            if row['referenced']:
                problems.append('%s: 超额文件被引用、不能归档：%s' % (name, row['path']))
            else:
                problems.append('%s: 超出保留上限（%d），待归档：%s' % (name, data['keep'], row['path']))
    return {'result': 'PASS' if not problems else 'FAIL', 'details': details, 'problems': problems}


def archive():
    found = _collect()
    moved, skipped = [], []
    for name, data in found.items():
        active = [row for row in data['rows'] if not row['path'].startswith('artifacts/archive/')]
        for row in active[data['keep']:]:
            source = ROOT / row['path']
            if row['referenced']:
                skipped.append({'path': row['path'], 'reason': '被引用'})
                continue
            target = ARCHIVE / name / source.parent.name / source.name
            if target.exists():
                skipped.append({'path': row['path'], 'reason': '目标已存在'})
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(source), str(target))
            moved.append({'from': row['path'], 'to': target.relative_to(ROOT).as_posix(),
                          'class': name})
    previous = {'moved': [], 'skipped': []}
    if LOG.exists():
        try:
            previous = json.loads(LOG.read_text(encoding='utf-8'))
        except Exception:                                        # noqa: BLE001
            previous = {'moved': [], 'skipped': []}
    moved = list(previous.get('moved') or []) + moved
    skipped = list(previous.get('skipped') or []) + skipped
    report = {'schema': 1, 'task': 'backup-retention', 'round': 423,
              'moved': moved, 'skipped': skipped,
              'note': '只移动不删除，按 from/to 可反向回滚；规则文档 docs/rules/数据库与备份保留规则-423.md'}
    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--archive', action='store_true')
    args = parser.parse_args(argv)
    if args.archive:
        report = archive()
        print(json.dumps({'moved': len(report['moved']), 'skipped': len(report['skipped']),
                          'moved_files': [row['from'] for row in report['moved']]},
                         ensure_ascii=False, indent=1))
        return 0
    result = check()
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if result['result'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
