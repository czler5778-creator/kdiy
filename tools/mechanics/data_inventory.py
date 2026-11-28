# -*- coding: utf-8 -*-
"""数据资产盘点（ITEM-0097 阶段 4.1）。

回答一个问题：**项目里每一份数据是什么、由谁生成、能不能再生成、哪份是权威**。
此前没有任何项目级清单（体检发现 16 个 SQLite 库、16,337 个 JSON/4.18 GB 没有任何分类说明）。

做法：
  1. 只读扫描 `data/`、`artifacts/`、`docs/`、`platform/`（跳过 `collab-system/` 与导出目录）；
  2. 分类（优先级从高到低）：`database` → `snapshot` → `backup` → `archive` → `declared_evidence`
     → `referenced_by_code` → `data_source` → `orphan_candidate`；
  3. 用代码里的字符串字面量建"被引用"索引（不读大文件内容，只按路径/文件名匹配）；
  4. 输出：`artifacts/audit/data-inventory-423.json`（汇总 + 体积 TOP + 唯一真相候选表）
     与 `artifacts/audit/data-inventory-423.csv`（逐文件全量清单，便于人看/筛选）。

跑：
  python -X utf8 tools/mechanics/data_inventory.py --write   # 写产物
  python -X utf8 tools/mechanics/data_inventory.py           # 只打印汇总
"""
import argparse
import csv
import hashlib
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT_JSON = ROOT / 'artifacts' / 'audit' / 'data-inventory-423.json'
OUT_CSV = ROOT / 'artifacts' / 'audit' / 'data-inventory-423.csv'
SCOPES = ('data', 'artifacts', 'docs', 'platform')
SKIP_PARTS = {'collab-system', 'collab-source-export', '.git', '__pycache__', 'node_modules'}
DATA_EXTS = {'.json', '.jsonl', '.md', '.txt', '.csv', '.sqlite3', '.db', '.html', '.yaml', '.yml'}

# 已知数据种类的"唯一真相候选"（存在性在运行时校验；命令是再生成方式）
PRIMARY = [
    ('官方卡池（release 权威）', 'data/provenance/releases',
     'tools/provenance/store.py::load(release_id) 读取；文件名＝文件字节 sha256'),
    ('官方卡池库（当前版本）', 'data/cards/official-<catalog_version>.sqlite3',
     'python -X utf8 tools/card_data/upgrade_release.py --release <id> --apply'),
    ('规则/模式 profile', 'data/rules/kards-v219.json',
     'python -X utf8 tools/card_data/upgrade_release.py --release <id> --apply 重建'),
    ('卡牌上下文（引擎输入）', 'data/cards/official-context.json',
     'python -X utf8 tools/card_data/upgrade_release.py --release <id> --apply 重建'),
    ('机制库（library）', 'data/mechanics/library-v219.json',
     'python -X utf8 -c "import sys;sys.path.insert(0,"tools/mechanics");import library;library.build()"'),
    ('卡句子句语义', 'data/mechanics/card-semantics-v219',
     'python -X utf8 tools/mechanics/card_semantics.py'),
    ('衍生关系', 'data/mechanics/derived-relations-v219.json',
     'python -X utf8 tools/sim/derived_relations.py'),
    ('CKB（证据/组合/角色库）', 'artifacts/kb/ckb-v1.sqlite3',
     'python -X utf8 tools/kb/build_ckb.py'),
    ('裁定台账', 'data/rules/rulings-unified.json',
     'python -X utf8 tools/mechanics/build_ruling_ledger.py'),
    ('AI 评测集', 'data/kb/ai-eval-cases.json',
     '手工维护（schema 2）；评测读数 python -X utf8 tools/kb/ai_eval_runner.py（若存在）'),
    ('玩家报告（所有者答复）', 'data/mechanics/player-reports.json',
     '归档数据，追加需来源；不改写历史条目'),
    ('交付物清单与哈希', 'artifacts/mechanics/deliverables.json',
     'python -X utf8 tools/mechanics/manifest.py --write'),
    ('当前口径计数', 'artifacts/mechanics/current-counts.json',
     'python -X utf8 tools/mechanics/current_counts.py'),
    ('两尺读数（全池）', 'artifacts/sim/full-pool-20261016/full-pool-rulers-1646.json',
     'python -X utf8 tools/sim/full_pool_rulers.py（若存在）'),
    ('轮次全量 kit 读数', 'artifacts/sim/full-pool-20261016/round-kit-b422.json',
     'python -X utf8 tools/round_kit.py check --jobs 8 --json <path> --suite-report <path> --batch <name>'),
]


def _is_data_file(path):
    return path.suffix.lower() in DATA_EXTS


def _code_reference_index():
    """把 tools/ 与 platform 代码里的字符串字面量切成路径集合，用于"是否被引用"。

    返回 `(完整路径集合, 文件名集合)`：按文件名匹配是 O(1) 的，避免 1.6 万文件 × 5 万字面量的乘法。
    """
    paths, names = set(), set()
    for base in (ROOT / 'tools', ROOT / 'collab-system' / 'platform'):
        for path in base.rglob('*.py'):
            try:
                text = path.read_text(encoding='utf-8', errors='replace')
            except OSError:
                continue
            for literal in re.findall(r'["\']([^"\'\n]{3,200})["\']', text):
                literal = literal.replace('\\', '/')
                if '/' in literal or '.' in literal:
                    paths.add(literal)
                    names.add(literal.rsplit('/', 1)[-1])
    return paths, names


def _declared_index():
    """已被声明为交付物/证据的路径（manifest hashes + 收口报告 evidence_index）。"""
    declared = set()
    manifest = ROOT / 'artifacts' / 'mechanics' / 'deliverables.json'
    if manifest.exists():
        try:
            data = json.loads(manifest.read_text(encoding='utf-8'))
            declared.update(data.get('hashes') or {})
        except ValueError:
            pass
    for rel in ('artifacts/sim/full-pool-20261016/acceptance-readiness-413.json',
                'artifacts/sim/full-pool-20261016/closure-review-414.json'):
        path = ROOT / rel
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except ValueError:
            continue
        for row in data.get('evidence_index') or []:
            if isinstance(row, dict) and row.get('path'):
                declared.add(row['path'].replace('\\', '/'))
    return declared


def classify(rel, tokens, declared):
    paths, names = tokens
    low = rel.lower()
    if rel.endswith('.sqlite3') or rel.endswith('.db'):
        return 'database'
    if '/snapshots/' in low or '/before/' in low or '-before' in low or '/before-' in low:
        return 'snapshot'
    if 'backup' in low:
        return 'backup'
    if 'artifacts/archive/' in low:
        return 'archive'
    if rel in declared:
        return 'declared_evidence'
    name = rel.rsplit('/', 1)[-1]
    if rel in paths or name in names:
        return 'referenced_by_code'
    if rel.startswith('data/'):
        return 'data_source'
    return 'orphan_candidate'


def scan():
    tokens = _code_reference_index()
    declared = _declared_index()
    paths, names = tokens
    rows = []
    for scope in SCOPES:
        base = ROOT / scope
        if not base.exists():
            continue
        for path in base.rglob('*'):
            if not path.is_file() or not _is_data_file(path):
                continue
            rel_parts = path.relative_to(ROOT).parts
            if SKIP_PARTS & set(rel_parts):
                continue
            rel = path.relative_to(ROOT).as_posix()
            stat = path.stat()
            rows.append({'path': rel, 'ext': path.suffix.lower(), 'bytes': stat.st_size,
                         'category': classify(rel, tokens, declared),
                         'referenced_by_code': rel in paths or path.name in names})
    rows.sort(key=lambda row: row['path'])
    return rows


def summary(rows):
    by_category, by_ext, by_top = {}, {}, {}
    total_bytes = sum(row['bytes'] for row in rows)
    for row in rows:
        cat = by_category.setdefault(row['category'], {'count': 0, 'bytes': 0})
        cat['count'] += 1
        cat['bytes'] += row['bytes']
        ext = by_ext.setdefault(row['ext'], {'count': 0, 'bytes': 0})
        ext['count'] += 1
        ext['bytes'] += row['bytes']
        top = '/'.join(row['path'].split('/')[:3])
        bucket = by_top.setdefault(top, {'count': 0, 'bytes': 0})
        bucket['count'] += 1
        bucket['bytes'] += row['bytes']
    return {'files': len(rows), 'bytes': total_bytes,
            'by_category': {k: v for k, v in sorted(by_category.items())},
            'by_ext': {k: v for k, v in sorted(by_ext.items())},
            'top_dirs': dict(sorted(by_top.items(), key=lambda kv: -kv[1]['bytes'])[:30]),
            'top_files': [{'path': row['path'], 'bytes': row['bytes'],
                           'category': row['category']}
                          for row in sorted(rows, key=lambda r: -r['bytes'])[:40]]}


def inventory(rows=None):
    rows = rows if rows is not None else scan()
    base = summary(rows)
    primary = []
    for kind, path, regenerate in PRIMARY:
        rel = path.replace('\\', '/')
        if '<' in rel:
            parent = ROOT / rel.rsplit('/', 1)[0]
            exists = parent.exists()
            resolved = None
            if exists and rel.endswith('.sqlite3'):
                matches = sorted(parent.glob(rel.rsplit('/', 1)[-1].replace('<catalog_version>', '*')))
                resolved = matches[0].as_posix() if matches else None
        else:
            exists = (ROOT / rel).exists()
            resolved = rel if exists else None
        primary.append({'kind': kind, 'path': rel, 'exists': exists,
                        'resolved': resolved, 'regenerate': regenerate})
    rows_hash = hashlib.sha256(json.dumps(
        [[row['path'], row['bytes'], row['category']] for row in rows],
        ensure_ascii=False).encode('utf-8')).hexdigest()
    checks = {
        'files_inventoried': len(rows) > 0,
        'total_bytes_positive': base['bytes'] > 0,
        'databases_classified': base['by_category'].get('database', {}).get('count', 0) >= 10,
        'no_unclassified': all(row['category'] for row in rows),
        'primary_candidates_resolve': all(row['exists'] for row in primary
                                          if '<' not in row['path']),
        'has_inventory_sha256': len(rows_hash) == 64,
    }
    return {
        'schema': 1, 'task': 'data-inventory', 'round': 423,
        'result': 'PASS' if all(checks.values()) else 'FAIL',
        'checks': checks,
        'scopes': list(SCOPES),
        'inventory_sha256': rows_hash,
        'summary': base,
        'primary_candidates': primary,
        'limits': [
            '只按扩展名扫描数据类文件；不读大文件内容，因此不判断数据语义正确性',
            '"被代码引用"按字符串字面量匹配，可能漏掉动态拼接的路径（漏掉的会落 orphan_candidate，需人工复核）',
            '快照/备份/归档按路径关键词判定，不判断其内容是否仍被需要',
            'csv 是全量清单；json 只放汇总、TOP 与唯一真相候选表',
        ],
    }


def write_artifacts(report, rows):
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['path', 'ext', 'bytes', 'category', 'referenced_by_code'])
        for row in rows:
            writer.writerow([row['path'], row['ext'], row['bytes'], row['category'],
                             row['referenced_by_code']])
    return OUT_JSON, OUT_CSV


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args(argv)
    rows = scan()
    report = inventory(rows)
    if args.write:
        write_artifacts(report, rows)
    print(json.dumps({'result': report['result'], 'checks': report['checks'],
                      'summary': {'files': report['summary']['files'],
                                  'bytes': report['summary']['bytes'],
                                  'by_category': report['summary']['by_category']},
                      'primary_missing': [row['kind'] for row in report['primary_candidates']
                                          if not row['exists']]},
                     ensure_ascii=False, indent=1))
    return 0 if report['result'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
