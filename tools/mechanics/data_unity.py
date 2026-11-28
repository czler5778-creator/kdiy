# -*- coding: utf-8 -*-
"""数据统一性核对（ITEM-0097 阶段 4.2 / 4.4 的算核）。

回答四问：
  1. **主库唯一**：官方卡池库有 4 个版本并存时，哪个是权威？（判据：文件名里的 catalog_version 是否等于
     `data/rules/kards-v219.json` 的 `catalog_version`）
  2. **CKB 与官方库差在哪**：CKB cards 1673 vs 官方 1646 的 27 张是什么，能不能逐条解释？
  3. **派生文件绑没绑来源**：每个派生 JSON 是否有 `generated_from`/`source_sha256` 一类绑定。
  4. **有没有工具还在读旧版本**：`library-v218` / `kards-v218` 之类的旧源引用（要区分"回滚/备份清单"
     与"声明为 source_of_truth"两种，只有后者是问题）。

跑：
  python -X utf8 tools/mechanics/data_unity.py --write    # 写 artifacts/audit/data-unity-423.json
  python -X utf8 tools/mechanics/data_unity.py            # 只打印摘要（硬检查失败 exit 1）
"""
import argparse
import hashlib
import json
import pathlib
import re
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'mechanics'))
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))
import domain  # 事实唯一来源；子句基准数从这里取，不在本文件写死
import layout as _layout  # 现役激活指针：有指针时本审计的物理口径不再是现役口径，必须显式报出
OUT = ROOT / 'artifacts' / 'audit' / 'data-unity-423.json'
PHYSICAL_CONSUMER = ROOT / 'data' / 'provenance' / 'consumer.json'

# 派生文件 → 期望的来源绑定字段（任一命中即算已绑定）
from data_catalog import binding_expectations  # noqa: E402  受检种类唯一声明处


def _physical_version():
    """本审计的对象是**物理层**（data/cards、data/mechanics、artifacts/kb）。

    有现役激活指针时，现役层在 `artifacts/releases/generations/<id>/`，本审计看不见它；
    这里读出物理绑定版本，并在 checks 里显式标记"指针与物理层不同"→ 只报事实，不冒充覆盖。
    """
    try:
        return json.loads(PHYSICAL_CONSUMER.read_text(encoding='utf-8')).get('game_version')
    except (OSError, ValueError):
        return None


def _profile():
    version = _physical_version()
    if version is None:
        version = domain.PINS.get('game_version')
    return json.loads((ROOT / 'data' / 'rules' / ('kards-v%s.json' % version)).read_text(encoding='utf-8'))


def _pointer_audit(profile):
    value = _layout.pointer()
    return {'present': value is not None,
            'generation': None if value is None else value.get('generation'),
            'active_version': None if value is None else value.get('game_version'),
            'audited_version': profile.get('game_version'),
            'same_set': value is None or value.get('game_version') == profile.get('game_version')}


def _official_db_info(path):
    con = sqlite3.connect(str(path))
    try:
        info = {'path': path.relative_to(ROOT).as_posix(),
                'bytes': path.stat().st_size,
                'cards': con.execute('SELECT count(*) FROM cards').fetchone()[0]}
        try:
            row = con.execute('SELECT version, metadata_json FROM versions').fetchone()
            meta = json.loads(row[1]) if row and row[1] else {}
            info.update({'version': row[0] if row else None,
                         'game_version_id': meta.get('game_version_id'),
                         'game_version_label': meta.get('game_version_label'),
                         'release': meta.get('release'),
                         'source': str(meta.get('source') or '')[:80]})
        except sqlite3.Error:
            info['version'] = None
        return info
    finally:
        con.close()


def databases(profile):
    official_dir = ROOT / 'data' / 'cards'
    rows = []
    main_name = 'official-%s.sqlite3' % profile['catalog_version']
    for path in sorted(official_dir.glob('official-*.sqlite3')):
        info = _official_db_info(path)
        info['kind'] = 'official_cards'
        info['role'] = 'main' if path.name == main_name else 'superseded'
        rows.append(info)
    for path in sorted((ROOT / 'data' / 'mechanics').glob('library-v*.sqlite3')):
        con = sqlite3.connect(str(path))
        rows.append({'path': path.relative_to(ROOT).as_posix(), 'kind': 'library',
                     'bytes': path.stat().st_size,
                     'cards': con.execute('SELECT count(*) FROM cards').fetchone()[0],
                     'bindings': con.execute('SELECT count(*) FROM bindings').fetchone()[0],
                     'role': 'current' if path.name.endswith('v219.sqlite3') else 'rollback'})
        con.close()
    ckb = ROOT / 'artifacts' / 'kb' / 'ckb-v1.sqlite3'
    if ckb.exists():
        con = sqlite3.connect(str(ckb))
        rows.append({'path': ckb.relative_to(ROOT).as_posix(), 'kind': 'ckb',
                     'bytes': ckb.stat().st_size,
                     'cards': con.execute('SELECT count(*) FROM cards').fetchone()[0],
                     'clauses': con.execute('SELECT count(*) FROM clauses').fetchone()[0],
                     'combos': con.execute('SELECT count(*) FROM combos').fetchone()[0],
                     'role': 'main'})
        con.close()
    for path in sorted(ROOT.rglob('*.sqlite3')):
        rel = path.relative_to(ROOT).as_posix()
        if any(row['path'] == rel for row in rows):
            continue
        role = 'backup' if ('backup' in rel or '/before/' in rel or '-before' in rel) else 'prototype'
        rows.append({'path': rel, 'kind': 'snapshot_or_prototype', 'bytes': path.stat().st_size,
                     'role': role})
    return rows


def ckb_vs_official(profile):
    official_path = ROOT / 'data' / 'cards' / ('official-%s.sqlite3' % profile['catalog_version'])
    con = sqlite3.connect(str(official_path))
    official_ids = {row[0] for row in con.execute('SELECT card_id FROM cards')}
    con.close()
    con = sqlite3.connect(str(ROOT / 'artifacts' / 'kb' / 'ckb-v1.sqlite3'))
    rows = list(con.execute('SELECT card_id, source_kind, name_zh FROM cards'))
    kinds = {}
    for card_id, source_kind, _name in rows:
        kinds.setdefault(source_kind, 0)
        kinds[source_kind] += 1
    ckb_ids = {row[0] for row in rows}
    extra = sorted(ckb_ids - official_ids)
    missing = sorted(official_ids - ckb_ids)
    extra_rows = [{'card_id': card_id, 'source_kind': kind, 'name_zh': name}
                  for card_id, kind, name in rows if card_id in set(extra)]
    clauses_total = con.execute('SELECT count(*) FROM clauses').fetchone()[0]
    features_total = con.execute('SELECT count(*) FROM features').fetchone()[0]
    clause_of_extra = con.execute('SELECT count(*) FROM clauses WHERE card_id IN (%s)'
                                  % ','.join('?' * len(extra)), extra).fetchone()[0] if extra else 0
    feature_of_extra = con.execute('SELECT count(*) FROM features WHERE card_id IN (%s)'
                                   % ','.join('?' * len(extra)), extra).fetchone()[0] if extra else 0
    combos = con.execute('SELECT count(*) FROM combos').fetchone()[0]
    con.close()
    return {
        'official_cards': len(official_ids),
        'ckb_cards': len(ckb_ids),
        'ckb_source_kinds': kinds,
        'extra_in_ckb': extra,
        'extra_rows': extra_rows,
        'missing_from_ckb': missing,
        'clauses_total': clauses_total,
        'features_total': features_total,
        'clauses_of_extra': clause_of_extra,
        'features_of_extra': feature_of_extra,
        'combos': combos,
        'explained': (len(missing) == 0 and len(extra) == len(extra_rows)
                      and all(row['source_kind'] == 'weather_variant' for row in extra_rows)
                      and clause_of_extra == len(extra) and feature_of_extra == len(extra)
                      and clauses_total == clause_of_extra + domain.PINS['clauses']),
        'basis': ('CKB = 官方 1646 张 + 27 张 weather_variant（9 种天气 × 3 变体）；'
                  '每个天气变体在 CKB 带 1 条 clause 与 1 条 feature，故 '
                  '3952 = PINS 基础卡子句（%d）+ 27。' % domain.PINS['clauses']),
    }


def ckb_meta_check(profile):
    """CKB 是否记录并可核对来源（ITEM-0097-CKB-SINGLE-SOURCE）。"""
    ckb = ROOT / 'artifacts' / 'kb' / 'ckb-v1.sqlite3'
    meta_path = ROOT / 'artifacts' / 'kb' / 'ckb-meta.json'
    official = ROOT / 'data' / 'cards' / ('official-%s.sqlite3' % profile['catalog_version'])
    out = {'meta_present': meta_path.exists(), 'catalog_match': False,
           'ckb_hash_match': False, 'counts_match': False,
           'kinds': None, 'kinds_match': False, 'library_ids_match_official': False}
    if not meta_path.exists():
        return out
    meta = json.loads(meta_path.read_text(encoding='utf-8'))
    out['meta_present'] = True
    out['catalog_match'] = (meta.get('catalog_version') == profile.get('catalog_version')
                            and meta.get('catalog_sha256') == profile.get('catalog_sha256'))
    out['ckb_hash_match'] = meta.get('ckb_sha256') == hashlib.sha256(ckb.read_bytes()).hexdigest()
    con = sqlite3.connect(str(ckb))
    try:
        counts = {}
        for table in meta.get('counts') or {}:
            try:
                counts[table] = con.execute('SELECT count(*) FROM %s' % table).fetchone()[0]
            except sqlite3.Error:
                counts[table] = None
        kinds = dict(con.execute('SELECT source_kind, count(*) FROM cards GROUP BY source_kind').fetchall())
        library_ids = {row[0] for row in con.execute("SELECT card_id FROM cards WHERE source_kind='library'")}
    finally:
        con.close()
    out['counts_match'] = all(counts.get(key) == value for key, value in (meta.get('counts') or {}).items())
    out['kinds'] = kinds
    out['kinds_match'] = kinds == (meta.get('cards_by_source_kind') or {})
    con = sqlite3.connect(str(official))
    try:
        official_ids = {row[0] for row in con.execute('SELECT card_id FROM cards')}
    finally:
        con.close()
    out['library_ids_match_official'] = library_ids == official_ids
    return out


def derived_bindings():
    expectations, declaration_problems = binding_expectations()
    rows, missing = [], []
    for rel, expected in expectations.items():
        path = ROOT / rel
        if not path.exists():
            rows.append({'path': rel, 'exists': False, 'binding_fields_present': [],
                         'expected': list(expected)})
            missing.append(rel)
            continue
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except ValueError:
            rows.append({'path': rel, 'exists': True, 'parsable': False,
                         'expected': list(expected), 'binding_fields_present': []})
            missing.append(rel)
            continue
        keys = list(data) if isinstance(data, dict) else []
        present = [key for key in expected if key in keys]
        rows.append({'path': rel, 'exists': True, 'parsable': True,
                     'bytes': path.stat().st_size, 'binding_fields_present': present,
                     'expected': list(expected)})
        if not present:
            missing.append(rel)
    return {'files': rows, 'unbound': missing,
            'declarations': {'count': len(expectations),
                             'problems': declaration_problems}}


def stale_sources():
    pattern = re.compile(r'(library-v218|kards-v218)')
    hits = []
    for base in (ROOT / 'tools',):
        for path in base.rglob('*.py'):
            text = path.read_text(encoding='utf-8', errors='replace')
            for index, line in enumerate(text.splitlines(), 1):
                if not pattern.search(line):
                    continue
                context = line.strip()
                category = 'source_of_truth' if re.search(r'source_of_truth|SOT|权威|truth', context) else 'reference'
                hits.append({'path': path.relative_to(ROOT).as_posix(), 'line': index,
                             'category': category, 'text': context[:160]})
    return {'hits': hits,
            'source_of_truth_hits': [hit for hit in hits if hit['category'] == 'source_of_truth']}


def retired_sqlite_count():
    """kdiy-data-retire 归档里已移走的 sqlite 数量（data/ 口径的退役项）。"""
    total = 0
    base = ROOT / 'artifacts' / 'archive'
    if not base.is_dir():
        return 0
    for manifest in base.glob('*-kdiy-data-retire/manifest.jsonl'):
        try:
            text = manifest.read_text(encoding='utf-8')
        except OSError:
            continue
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if str(row.get('path') or '').endswith('.sqlite3'):
                total += 1
    return total


def report():
    profile = _profile()
    dbs = databases(profile)
    main_official = [row for row in dbs if row['kind'] == 'official_cards' and row['role'] == 'main']
    ckb_diff = ckb_vs_official(profile)
    derived = derived_bindings()
    stale = stale_sources()
    ckb_meta = ckb_meta_check(profile)
    pointer_audit = _pointer_audit(profile)
    checks = {
        'exactly_one_main_official_db': len(main_official) == 1,
        'main_db_cards_match_pins': bool(main_official) and main_official[0]['cards'] == 1646,
        'ckb_diff_explained': ckb_diff['explained'],
        'ckb_combos_13': ckb_diff['combos'] == 13,
        'derived_files_present': all(row['exists'] for row in derived['files']),
        'no_unbound_derived': not derived['unbound'],
        'derived_expectations_declared': (not derived['declarations']['problems']
                                          and derived['declarations']['count'] >= 12),
        'no_source_of_truth_on_v218': not stale['source_of_truth_hits'],
        'ckb_meta_matches': (ckb_meta['meta_present'] and ckb_meta['catalog_match']
                             and ckb_meta['ckb_hash_match'] and ckb_meta['counts_match']
                             and ckb_meta['kinds_match']),
        'ckb_library_ids_match_official': ckb_meta['library_ids_match_official'],
        # data/ 口径的现役库 = 6 个（1 官方卡库 + 2 library + 3 份已退役副本的前身），
        # 减去 kdiy-data-retire 归档里真正移走的 sqlite 数。workspace/artifacts 快照
        # 不算现役库，否则会被历史副本干扰（2026-11-25 归档后应为 3）。
        'sqlite_count_16': len([row for row in dbs if row['path'].startswith('data/')]) == (
            6 - retired_sqlite_count()),
        'one_current_per_kind': (len([row for row in dbs if row['kind'] == 'official_cards' and row['role'] == 'main']) == 1
                                 and len([row for row in dbs if row['kind'] == 'library' and row['role'] == 'current']) == 1
                                 and len([row for row in dbs if row['kind'] == 'ckb']) == 1),
        # 有现役激活指针且指向别的层集时，物理层不再是现役层 —— 本审计如实报红，
        # 避免"物理文件看着一致"被当成"现役版本一致"。
        'active_pointer_is_physical_set': pointer_audit['same_set'],
    }
    return {'schema': 1, 'task': 'data-unity', 'round': 423,
            'result': 'PASS' if all(checks.values()) else 'FAIL',
            'checks': checks,
            'active_pointer': pointer_audit,
            'main_official_db': main_official[0]['path'] if main_official else None,
            'databases': dbs,
            'ckb_vs_official': ckb_diff,
            'derived_bindings': derived,
            'stale_sources': stale,
            'derived_expectations': derived['declarations'],
            'ckb_meta': ckb_meta,
            'limits': [
                '只核对"来源/版本/集合/绑定"，不判断卡牌语义或效果实现是否正确（那由 ITEM-0091 的两把尺管）',
                'CKB 的 weather_variant 解释基于 CKB 自己的 source_kind 字段；未独立核对 27 张的规则文本',
                '派生绑定只看文件里是否出现期望字段，不验证哈希值是否真的等于当前源（下一步做深核）',
                '"旧版本引用"按行内关键词分类（reference / source_of_truth），可能误判，需人工复核',
            ]}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args(argv)
    data = report()
    if args.write:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({'result': data['result'], 'checks': data['checks'],
                      'main_official_db': data['main_official_db'],
                      'db_roles': {row['path'].split('/')[-1][:26]: row['role'] for row in data['databases']},
                      'ckb_diff': {'official': data['ckb_vs_official']['official_cards'],
                                   'ckb': data['ckb_vs_official']['ckb_cards'],
                                   'extra': len(data['ckb_vs_official']['extra_in_ckb']),
                                   'kinds': data['ckb_vs_official']['ckb_source_kinds'],
                                   'explained': data['ckb_vs_official']['explained']},
                      'unbound_derived': data['derived_bindings']['unbound'],
                      'stale_source_of_truth': [hit['path'] + ':' + str(hit['line'])
                                                for hit in data['stale_sources']['source_of_truth_hits']]},
                     ensure_ascii=False, indent=1))
    return 0 if data['result'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
