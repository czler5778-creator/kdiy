"""消费 REAA ITEM-0011「客户端证据规范化交付包」的 0091 侧只读对账（ITEM-0091）。

为什么有这一条：REAA 在 2026-10-15 交付了 ITEM-0009/0010/0011——逐卡**语句级**证据包
（`statements.json` 有序语句/predicates/actions、`cards.jsonl` 逐卡事件入口与机制符号、
`gaps.jsonl` 441 缺口切片、`family-contract.json` 族契约、`verb-table.json` 动词表）。
0004 桥接（2026-10-14 冻结）只反映到那一步的结构面；本工具把**新包**接到我们**当前**的缺口集上，
给出「哪一层可施工」的可判定读数，并把包的诚实边界原样带出来。

用法（默认只读，不改任何文件；--json/--md 才写回执）：
  python -X utf8 tools/analysis/reaa_evidence_package.py --json artifacts/item0091-reaa-package-20261015/receipt.json \
      --md artifacts/item0091-reaa-package-20261015/receipt.md
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PACKAGE = Path(r'D:\项目\REAA\artifacts\item0011-kardsdiy-package')
DEFAULT_GAP = ROOT / 'artifacts/sim/compile-gap-2026-10-15/cards.json'
TIERS = ('A_graph_order_decidable', 'B_graph_readable', 'C_card_no_graph', 'D_unlocated')


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]


def load_package(package):
    manifest_path = Path(package) / 'MANIFEST.json'
    if not manifest_path.exists():
        return None
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    files = {}
    for row in manifest.get('files') or []:
        path = Path(package) / row['name']
        files[row['name']] = {
            'exists': path.exists(),
            'declared_sha256': row['sha256'], 'declared_bytes': row['bytes'],
            'actual_sha256': sha256_file(path) if path.exists() else None,
            'actual_bytes': path.stat().st_size if path.exists() else None,
        }
        files[row['name']]['match'] = (files[row['name']]['actual_sha256'] == row['sha256']
                                       and files[row['name']]['actual_bytes'] == row['bytes'])
    return {'manifest': manifest, 'files': files,
            'cards': read_jsonl(Path(package) / 'cards.jsonl'),
            'gaps': read_jsonl(Path(package) / 'gaps.jsonl'),
            'statements': json.loads((Path(package) / 'statements.json').read_text(encoding='utf-8')),
            'family_contract': json.loads((Path(package) / 'family-contract.json').read_text(encoding='utf-8')),
            'verb_table': json.loads((Path(package) / 'verb-table.json').read_text(encoding='utf-8'))}


def statement_index(statements):
    """{客户端包路径: 记录}。交付包里 `cards` 是长度 2053 的列表，键为 `base`/`package_name`。"""
    rows = statements.get('cards')
    index, shape = {}, 'unknown'
    if isinstance(rows, list):
        shape = 'list'
        for row in rows:
            if not isinstance(row, dict):
                continue
            key = row.get('base') or row.get('package_name')
            if key:
                index[key] = row
                if row.get('package_name'):
                    index.setdefault(row['package_name'], row)
    elif isinstance(rows, dict):
        shape = 'dict'
        index = {k: v for k, v in rows.items() if isinstance(v, dict)}
    return index, shape


def card_statement_facts(record):
    """把一张卡的语句记录折成可读计数 + 有序 op 序列（tier A 的实际内容）。"""
    if not record:
        return None
    functions = record.get('functions') or []
    statements = sum(int(f.get('statement_count') or 0) for f in functions if isinstance(f, dict))
    predicates = sum(len(f.get('predicates') or []) for f in functions if isinstance(f, dict))
    actions = sum(len(f.get('actions') or []) for f in functions if isinstance(f, dict))
    ops = []
    for f in functions:
        if isinstance(f, dict):
            ops.extend(f.get('order') or [])
    return {'functions': len(functions), 'statements': statements, 'predicates': predicates,
            'actions': actions, 'ops_sample': ops[:8], 'op_count': len(ops)}


def build_report(package=DEFAULT_PACKAGE, gap_path=DEFAULT_GAP):
    report = {'tool': 'tools/analysis/reaa_evidence_package.py', 'item': 'ITEM-0091',
              'package_dir': str(package), 'gap_source': str(gap_path),
              'consumes': 'REAA ITEM-0011 客户端证据规范化交付包（ITEM-0009/0010/0011）'}
    loaded = load_package(package)
    if loaded is None:
        report['verdict'] = 'package-missing'
        report['note'] = '交付包不在预期路径；本回执只报告缺失（安装/拷贝到本仓是需授权的另一步）'
        return report

    files = loaded['files']
    manifest = loaded['manifest']
    gap_rows = json.loads(Path(gap_path).read_text(encoding='utf-8'))['cards']
    ours = {row['card_id']: row for row in gap_rows}
    package_gap_ids = [row['simulator_card_id'] for row in loaded['gaps']]
    package_cards = {row['simulator_card_id']: row for row in loaded['cards']}
    index, shape = statement_index(loaded['statements'])

    tier_of, decidable, symbols_hit, statements_found, missing_kinds = {}, {}, {}, {}, {}
    facts_of, ops_by_card = {}, {}
    for cid in ours:
        row = package_cards.get(cid) or {}
        tier = row.get('evidence_tier') or 'unknown'
        tier_of[cid] = tier
        if row.get('graph_ordering_decidable'):
            decidable[cid] = True
        hits = row.get('mechanism_symbols_hit') or []
        if hits:
            symbols_hit[cid] = hits
        record = index.get(row.get('client_package') or '')
        facts = card_statement_facts(record)
        if facts:
            facts_of[cid] = facts
            statements_found[cid] = facts['statements']
            if facts['ops_sample']:
                ops_by_card[cid] = facts['ops_sample']
        kind = row.get('missing')
        if kind:
            missing_kinds.setdefault(str(kind), []).append(cid)

    per_tier = {tier: sum(1 for v in tier_of.values() if v == tier) for tier in TIERS}
    per_tier['unknown'] = sum(1 for v in tier_of.values() if v not in TIERS)
    per_bucket_by_tier = {}
    for cid, row in ours.items():
        bucket = row.get('coverage_class') or 'unknown'
        per_bucket_by_tier.setdefault(bucket, {}).setdefault(tier_of[cid], []).append(cid)

    report.update({
        'verdict': 'pass' if all(row['match'] for row in files.values()) else 'hash-mismatch',
        'package': {'package_version': manifest.get('package_version'), 'schema_version': manifest.get('schema_version'),
                    'client': manifest.get('client'), 'counts': manifest.get('counts'),
                    'generated_from': manifest.get('generated_from'),
                    'honesty': manifest.get('honesty')},
        'file_check': files,
        'cross_check': {
            'package_gaps': len(package_gap_ids),
            'our_current_gaps': len(ours),
            'in_both': len(set(package_gap_ids) & set(ours)),
            'in_package_only': sorted(set(package_gap_ids) - set(ours)),
            'in_ours_only': sorted(set(ours) - set(package_gap_ids)),
        },
        'evidence_tiers_over_our_gaps': per_tier,
        'graph_ordering_decidable': {'count': len(decidable), 'cards': sorted(decidable)},
        'cards_with_mechanism_symbols': {'count': len(symbols_hit),
                                        'sample': {cid: symbols_hit[cid] for cid in sorted(symbols_hit)[:10]}},
        'statements_available': {'shape': shape, 'count': len(statements_found),
                                 'total_statements': sum(statements_found.values()),
                                 'total_predicates': sum(v['predicates'] for v in facts_of.values()),
                                 'total_actions': sum(v['actions'] for v in facts_of.values()),
                                 'cards_missing_statements': sorted(set(ours) - set(statements_found)),
                                 'ops_sample': {cid: ops_by_card[cid] for cid in sorted(ops_by_card)[:8]}},
        'tier_a_ops': {cid: {'tier': tier_of[cid], 'ops': (facts_of.get(cid) or {}).get('ops_sample')}
                       for cid in sorted(decidable) if cid in facts_of},
        'missing_kinds': {key: {'count': len(value), 'sample': value[:8]} for key, value in sorted(missing_kinds.items())},
        'statements_stats': loaded['statements'].get('stats'),
        'statements_coverage_limit': loaded['statements'].get('coverage_limit'),
        'family_contract': {'ordering_claimed_for': loaded['family_contract'].get('ordering_claimed_for'),
                            'citation_gate': loaded['family_contract'].get('citation_gate'),
                            'families': {name: {'entry_count': len((row or {}).get('entries') or []),
                                                'tiers': sorted({(e or {}).get('tier') for e in (row or {}).get('entries') or []})}
                                         for name, row in (loaded['family_contract'].get('families') or {}).items()}},
        'verb_table': {'distinct_symbols': loaded['verb_table'].get('distinct_symbols'),
                       'class_census': loaded['verb_table'].get('class_census'),
                       'curated': sum(1 for s in (loaded['verb_table'].get('symbols') or [])
                                      if (s or {}).get('semantics_skeleton'))},
        'limits': ['结构可读 ≠ 语义已核定：语句表是有序符号与条件骨架，不是规则规格，也不是运行时验证',
                   '只有 tier=cited 的入口可作执行序引用（当前仅 BP_CardFunctions::DamageCard 21 步）',
                   '数值字段（费用/攻防）不在包内',
                   '未定位(C)/无图/未校准的卡是未知，不得当作无效果',
                   '本包绑定旧客户端 SHA（DA078F10…）；所有者已裁定新版本只改数值、规则层证据继续有效'],
        'next_step': '按 tier A（图序可判定）优先逐族接入；每族用 verb-table 对原语、用 cards.jsonl 落地事件入口、'
                     '用 statements.json 读条件与例外；无 cited 入口的族顺序显式标未知。',
    })
    return report


def render_md(report):
    lines = ['# REAA ITEM-0011 交付包 · 0091 侧对账回执', '']
    if report['verdict'] == 'package-missing':
        lines += ['- 结论：**package-missing**（%s）' % report['note'], '']
        return '\n'.join(lines) + '\n'
    cc = report['cross_check']
    lines += [
        '- 结论：**%s**（6 个文件逐个重算 sha256）' % report['verdict'],
        '- 包版本 %s／schema %s；客户端 `%s`' % (report['package']['package_version'],
                                                  report['package']['schema_version'],
                                                  (report['package']['client'] or {}).get('exe_sha256')),
        '- 包内计数：%s' % json.dumps(report['package']['counts'], ensure_ascii=False),
        '',
        '## 1. 跨仓对账（包 441 冻结缺口 ↔ 我方当前缺口）',
        '',
        '- 包内缺口 %d；我方当前缺口 %d；交集 **%d**' % (cc['package_gaps'], cc['our_current_gaps'], cc['in_both']),
        '- 包内有、我方已关：%s' % (', '.join(cc['in_package_only']) or '无'),
        '- 我方有、包内无：%s' % (', '.join(cc['in_ours_only']) or '无'),
        '',
        '## 2. 证据层（对我们当前缺口逐卡）',
        '',
        '| tier | 张数 | 含义 |',
        '| --- | --- | --- |',
        '| A_graph_order_decidable | %d | 图序可判定 |' % report['evidence_tiers_over_our_gaps']['A_graph_order_decidable'],
        '| B_graph_readable | %d | 图可读（顺序未判定） |' % report['evidence_tiers_over_our_gaps']['B_graph_readable'],
        '| C_card_no_graph | %d | 有卡无图 |' % report['evidence_tiers_over_our_gaps']['C_card_no_graph'],
        '| D_unlocated | %d | 未定位 |' % report['evidence_tiers_over_our_gaps']['D_unlocated'],
        '| unknown | %d | 包内无该卡 |' % report['evidence_tiers_over_our_gaps']['unknown'],
        '',
        '- `graph_ordering_decidable=true`：**%d** 张' % report['graph_ordering_decidable']['count'],
        '- 命中共用机制符号：**%d** 张' % report['cards_with_mechanism_symbols']['count'],
        '- 语句表可用：**%d** 张（共 %d 条语句）' % (report['statements_available']['count'],
                                                      report['statements_available']['total_statements']),
        '',
        '## 3. 语句级证据（packages 自报）',
        '',
        '```json',
        json.dumps(report['statements_stats'], ensure_ascii=False, indent=1)[:900],
        '```',
        '',
        '## 4. 引用门槛与诚实边界（包内原文，不得省略）',
        '',
    ]
    lines += ['- %s' % item for item in report['package']['honesty']]
    lines += ['- %s' % item for item in report['limits']]
    lines += ['', '## 5. 下一步', '', '- %s' % report['next_step'], '']
    return '\n'.join(lines) + '\n'


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--package', default=str(DEFAULT_PACKAGE))
    ap.add_argument('--gap', default=str(DEFAULT_GAP))
    ap.add_argument('--json', default='')
    ap.add_argument('--md', default='')
    ap.add_argument('--require-package', action='store_true')
    args = ap.parse_args()
    report = build_report(Path(args.package), Path(args.gap))
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    if args.md:
        Path(args.md).parent.mkdir(parents=True, exist_ok=True)
        Path(args.md).write_text(render_md(report), encoding='utf-8')
    if report['verdict'] == 'package-missing':
        print(json.dumps({'verdict': report['verdict'], 'note': report['note']}, ensure_ascii=False))
        return 1 if args.require_package else 0
    cc = report['cross_check']
    print(json.dumps({'verdict': report['verdict'], 'package_gaps': cc['package_gaps'],
                      'our_gaps': cc['our_current_gaps'], 'in_both': cc['in_both'],
                      'tiers': report['evidence_tiers_over_our_gaps'],
                      'ordering_decidable': report['graph_ordering_decidable']['count'],
                      'with_symbols': report['cards_with_mechanism_symbols']['count'],
                      'statements_available': report['statements_available']['count'],
                      'package_only': cc['in_package_only'], 'ours_only': cc['in_ours_only']},
                     ensure_ascii=False))
    return 0 if report['verdict'] == 'pass' else 1


if __name__ == '__main__':
    raise SystemExit(main())
