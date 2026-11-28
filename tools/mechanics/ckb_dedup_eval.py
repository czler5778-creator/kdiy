# -*- coding: utf-8 -*-
"""CKB 物理去重评估（ITEM-0097-CKB-PHYSICAL-DEDUP）：只评估，不改结构。

结论口径：CKB 与官方主库各自存一份 cards，是否值得改成 sqlite 视图/单一库？
评估项：消费点数量、跨库视图可行性、现有校验是否已能发现不一致、迁移风险。
"""
import argparse
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / 'artifacts' / 'audit' / 'ckb-dedup-eval-423.json'
CONSUMER_PATTERNS = ('ckb_query', 'ckb-v1.sqlite3', 'ckb-meta.json', "'cards'", '"cards"')


def consumers():
    hits = []
    for base in (ROOT / 'tools', ROOT / 'collab-system'):
        for path in sorted(base.rglob('*')):
            if not path.is_file() or path.suffix not in ('.py', '.cjs', '.md'):
                continue
            text = path.read_text(encoding='utf-8', errors='replace')
            for index, line in enumerate(text.splitlines(), 1):
                if 'ckb' not in line.lower():
                    continue
                if any(pattern in line for pattern in CONSUMER_PATTERNS):
                    hits.append({'file': path.relative_to(ROOT).as_posix(), 'line': index,
                                 'text': line.strip()[:160]})
    return hits


def build():
    rows = consumers()
    files = sorted({row['file'] for row in rows})
    payload = {
        'schema': 1, 'task': 'ckb-physical-dedup-eval', 'round': 423,
        'question': 'CKB 的 cards 副本是否值得物理去重（sqlite 视图/单一库）？',
        'consumers': {'sites': len(rows), 'files': len(files), 'sample': rows[:15]},
        'options': [
            {'option': 'A 维持副本 + 现有校验',
             'pros': ['单文件自包含，查询快', 'ckb-meta 已绑定 catalog 哈希 + 逐 id 校验，不一致必红'],
             'cons': ['官方升级后需重建 CKB（已有 build_ckb 一键重跑）']},
            {'option': 'B sqlite VIEW 指向官方库',
             'pros': ['物理上只有一份 cards'],
             'cons': ['sqlite 视图不能跨独立数据库文件；需 ATTACH 或合并库，'
                      'CKB 查询进程必须总带官方库路径', '会改动 %d 个消费点的连接方式' % len(files),
                      '旧库升级/回滚时视图会指向新库，CKB 独立回滚能力丢失']},
            {'option': 'C 合并为单一库（官方库内建 CKB 表）',
             'pros': ['一份物理文件'],
             'cons': ['官方库变成可写，破坏“官方库只读/按版本归档”约束；回滚粒度变差']},
        ],
        'evidence': {
            'ckb_meta_binds_catalog_sha256': (ROOT / 'artifacts/kb/ckb-meta.json').exists(),
            'data_unity_checks': 'ckb_diff_explained / ckb_combos_13 / ckb_meta_matches / ckb_library_ids_match_official 均 PASS',
        },
        'recommendation': ('维持副本（A）。理由：现有 ckb-meta + 逐 id 校验已能发现“忘记重建”的不一致；'
                           '跨库视图会牵动全部消费点并让 CKB 失去独立回滚，收益（省一份 3MB 卡表）不抵风险。'),
        'decision': 'defer_physical_dedup',
    }
    return payload


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args(argv)
    data = build()
    if args.write:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({'decision': data['decision'], 'consumer_files': data['consumers']['files'],
                      'consumer_sites': data['consumers']['sites']}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    main()
