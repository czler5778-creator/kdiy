"""ITEM-0091 全量分析：1,646 张官方卡的「编译×执行×证据×op 覆盖×阻塞」逐卡全集（2026-10-16）。

为什么：所有者要求「全量分析，完成所有卡牌的效果规则实现」。逐批挑卡前必须先把**全集**摊开——
每张卡现在处在哪一格、还差什么、由谁/哪一批负责，否则"完成所有卡"无法计量。

输入（全部只读）：
  · 卡池与当前实现：`facts.CardFacts()`（1,646 张）＋ `effect_lang.compile_all/compile_effect`（编译态）
    ＋ `receipt_execution_coverage.audit()`（执行接线态）
  · 缺口明细：`artifacts/sim/compile-gap-2026-10-15/cards.json`（当前 429 张：unmatched 419＋partial 10，含首个失败句）
  · REAA ITEM-0012 知识包：`data/cards.jsonl`（证据层）、`data/gaps.jsonl`、`knowledge/per-card-interfaces.jsonl`
    （逐卡接口调用面）、`item0012-gap-symbol-index.json`（逐卡 call_sites＝function/kind/op/pos）、`rules/statements.json`（语句级校准）
  · op→原语映射：`tools/analysis/reaa_op_leverage.py`（同一份人工首轮映射）

输出：`artifacts/sim/full-pool-20261016/analysis.json` ＋ `ANALYSIS.md`
  · 逐卡行（全 1,646 张）＋ 聚合（编译态／执行态／证据层／族×工作类）
  · **完整剩余工作全集**：每张缺口卡的工作类与点名阻塞（`work_class` / `blocked_by`）
  · **分批施工序**：按工作类×族/缺 op 聚合，按可落地张数排序
  · **距四条 L2 验收的读数**：①全卡全子句 ②整局接线 ③批量/回放 ④回归/校准（能算的算，不能算的写明口径）
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))
sys.path.insert(0, str(ROOT / 'tools' / 'analysis'))

PKG_BASE = ROOT / 'artifacts/item0091-reaa-client-evidence-v1'
GAP_CARDS = ROOT / 'artifacts/sim/compile-gap-2026-10-15/cards.json'
WIRED_HINTS = ('已接线',)


def load_knowledge():
    pkg = PKG_BASE / 'knowledge-package'
    cards = {}
    path = pkg / 'data/cards.jsonl'
    if path.exists():
        for line in path.read_text(encoding='utf-8').splitlines():
            if line.strip():
                row = json.loads(line)
                cards[row.get('simulator_card_id') or row.get('official_card_id')] = row
    per_card = {}
    path = pkg / 'knowledge/per-card-interfaces.jsonl'
    if path.exists():
        for line in path.read_text(encoding='utf-8').splitlines():
            if line.strip():
                row = json.loads(line)
                per_card[row.get('simulator_card_id')] = row
    sites = {}
    path = PKG_BASE / 'item0012-gap-symbol-index.json'
    if path.exists():
        for row in json.loads(path.read_text(encoding='utf-8'))['cards']:
            sites[row['simulator_card_id']] = row
    statements = {}
    path = pkg / 'rules/statements.json'
    if path.exists():
        for row in json.loads(path.read_text(encoding='utf-8')).get('cards') or []:
            key = row.get('base') or row.get('package_name')
            if key:
                statements[key] = row
    return {'cards': cards, 'per_card': per_card, 'sites': sites, 'statements': statements,
            'package_dir': str(pkg)}


def classify_compile(entry, text, card_type, compile_effect):
    if not (text or '').strip():
        return 'no_text', [], None
    compiled = compile_effect(text, card_type)
    if compiled is None:
        return 'unmatched', [], None
    name = compiled.get('name')
    if compiled.get('partial'):
        return 'partial', [name], compiled
    return 'complete', [name], compiled


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(ROOT / 'artifacts/sim/full-pool-20261016'))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    from effect_lang import compile_all, compile_effect, semantics_complete, trigger_known
    import receipt_execution_coverage as exec_receipt
    from facts import CardFacts
    import reaa_op_leverage as leverage

    facts = CardFacts()
    exec_rows = {row.get('card_id'): row for row in exec_receipt.audit(facts)['rows']}
    gap_rows = {row['card_id']: row for row in json.loads(GAP_CARDS.read_text(encoding='utf-8'))['cards']}
    # 编译态口径：**与 effect_lang.coverage_multi 完全同一规则**，逐卡现算（不依赖可能过期的产物）
    def receipt_class(cid, klass, text, card_type):
        if not (text or '').strip():
            return 'no_text'
        found = compile_all(text)
        if not found or all(item['name'] == 'choice' and not item['branches'] for item in found):
            return 'unmatched'
        if semantics_complete(text, card_type):
            return 'complete'
        return 'partial'
    know = load_knowledge()

    rows = []
    for cid in sorted(facts.catalog.cards):
        entry = facts.get(cid)
        text = (entry.get('effect') or '').strip()
        card_type = entry.get('type')
        klass, templates, compiled = classify_compile(entry, text, card_type, compile_effect)
        receipt_klass = receipt_class(cid, klass, text, card_type)
        exec_state = (exec_rows.get(cid) or {}).get('state')
        kcard = know['cards'].get(cid) or {}
        site = know['sites'].get(cid) or {}
        iface = know['per_card'].get(cid) or {}
        ops = collections.OrderedDict()
        for s in site.get('call_sites') or []:
            if s.get('op'):
                ops.setdefault(s['op'], s.get('kind'))
        semantic = [op for op in ops if not op.startswith(leverage.PLUMBING)]
        status = {op: leverage.OP_PRIMITIVE.get(op, ('', 'unknown'))[1] for op in semantic}
        missing = [op for op in semantic if status[op] in ('unknown', 'partial')]
        native = [op for op in semantic if status[op] == 'native']
        stmt = know['statements'].get(kcard.get('client_package') or '') or {}
        # 全卡分族（RULE-KARDS-0006）：共同触发/生命周期 × 首个效果形状
        if not text:
            own_family = '无牌文（关键词/白板）'
        else:
            known, basis = trigger_known(text, card_type)
            head = '未知触发'
            if isinstance(basis, str) and basis:
                if basis.startswith('从句'):
                    head = '从句触发'
                elif basis.startswith('分类器'):
                    head = '分类器触发'
                elif basis.startswith('指令/主动'):
                    head = '指令/主动'
                else:
                    head = basis.split('（')[0][:16]
            elif known:
                head = '已归类触发'
            own_family = '%s｜%s' % (head, templates[0] if templates else '未命中')

        # 工作类（互斥，按"离验收最近"排序）
        blockers = []
        if receipt_klass == 'no_text':
            work = 'no-text'
        elif exec_state and '有意拒绝' in str(exec_state):
            work = 'intentional-refusal'
            blockers.append('执行回执：' + str(exec_state))
        elif exec_state and '已接线' in str(exec_state) and '未接线' not in str(exec_state):
            work = 'wired-complete'
        elif receipt_klass == 'complete' and exec_state:
            work = 'complete-needs-wiring'
            blockers.append('执行接线：' + str(exec_state))
        elif receipt_klass == 'complete' and not exec_state:
            work = 'complete-untracked'
            blockers.append('执行回执未覆盖该卡（需查明触发依据或补登记）')
        elif receipt_klass in ('unmatched', 'partial'):
            if semantic and not missing:
                work = 'derivable-now'
            elif missing:
                work = 'needs-op'
                blockers.extend('op:' + op for op in missing[:6])
            else:
                work = 'no-op-evidence'
                blockers.append('调用点无语义 op（按牌文/条件推进）')
            if receipt_klass == 'partial':
                blockers.append('编译为 partial（触发未知）')
        else:
            work = 'other'

        rows.append({
            'card_id': cid, 'name': entry.get('name'), 'type': card_type, 'faction': entry.get('faction'),
            'cost': entry.get('cost'), 'compile_class': receipt_klass, 'templates': templates,
            'exec_state': exec_state, 'work_class': work, 'blocked_by': blockers,
            'own_family': own_family,
            'evidence_tier': kcard.get('evidence_tier'), 'family': kcard.get('gap_family'),
            'bucket': kcard.get('gap_bucket'), 'evidence_kind': kcard.get('gap_evidence_kind'),
            'first_failing_sentence': (gap_rows.get(cid) or {}).get('first_failing_sentence'),
            'semantic_ops': semantic, 'ops_covered': [op for op in semantic if status[op] in ('mapped', 'native')],
            'ops_missing': missing, 'ops_native': native,
            'interfaces_called': sorted(iface.get('interfaces_called') or {}),
            'statement_functions': len(stmt.get('functions') or []),
            'has_text': bool(text),
        })

    totals = {
        'cards': len(rows),
        'compile': dict(collections.Counter(row['compile_class'] for row in rows)),
        'exec_state': dict(collections.Counter(row['exec_state'] for row in rows)),
        'work_class': dict(collections.Counter(row['work_class'] for row in rows)),
        'evidence_tier': dict(collections.Counter(row['evidence_tier'] for row in rows)),
        'own_family': dict(collections.Counter(row['own_family'] for row in rows).most_common(30)),
    }
    gaps = [row for row in rows if row['work_class'] in
            ('derivable-now', 'needs-op', 'no-op-evidence', 'complete-needs-wiring',
             'complete-untracked', 'intentional-refusal', 'other')]
    by_family = collections.defaultdict(collections.Counter)
    for row in gaps:
        by_family[row['family'] or '未归类'][row['work_class']] += 1
    op_rank = collections.Counter()
    for row in gaps:
        for op in row['ops_missing']:
            op_rank[op] += 1
    batches = []
    for family, counter in sorted(by_family.items(), key=lambda kv: -sum(kv[1].values())):
        batches.append({'family': family, 'cards': sum(counter.values()),
                        'work_classes': dict(counter),
                        'derivable_now': counter.get('derivable-now', 0),
                        'needs_op': counter.get('needs-op', 0),
                        'no_op_evidence': counter.get('no-op-evidence', 0)})

    report = {
        'tool': 'tools/analysis/full_pool_analysis.py', 'item': 'ITEM-0091',
        'generated_for': 'goal-4db8e9fd（完成全部 1,646 张卡的效果规则实现）',
        'inputs': {'gap_source': str(GAP_CARDS), 'knowledge_package': know['package_dir'],
                   'execution_receipt': 'tools/sim/receipt_execution_coverage.audit()'},
        'totals': totals,
        'acceptance_distance': {
            'criterion_1_all_cards_all_clauses': {
                'cards_total': len(rows),
                'cards_with_text': totals['compile'].get('complete', 0) + totals['compile'].get('partial', 0)
                                   + totals['compile'].get('unmatched', 0),
                'compile_complete': totals['compile'].get('complete', 0),
                'compile_partial': totals['compile'].get('partial', 0),
                'compile_unmatched': totals['compile'].get('unmatched', 0),
                'no_text_cards': totals['compile'].get('no_text', 0),
                'reading': '还剩 %d 张未编译（unmatched）＋ %d 张 partial；93 张无牌文按"纯关键词/白板"口径单列'
                           % (totals['compile'].get('unmatched', 0), totals['compile'].get('partial', 0))},
            'criterion_2_full_game_wiring': {
                'by_state': totals['exec_state'],
                'reading': '编译命中但执行未接线＝%d 张（触发已归类但未接线）；有意拒绝类单列不计缺口'
                           % sum(v for k, v in totals['exec_state'].items() if k and '未接线' in k)},
            'criterion_3_batch_replay': {
                'evidence': 'artifacts/sim/batch-matches-20261008/batch-24-shuffled.json（24 局全终局／逐步回放 24/24）',
                'reading': '批量与回放已具备；规模与卡池面仍需扩大（承接）'},
            'criterion_4_regression_calibration': {
                'evidence': 'round_kit check（126 套 1832 项零跳过）＋门禁 8/8＋两把尺回执',
                'reading': '每批必须复跑；数值与 219 文本仍待官方/所有者渠道'},
        },
        'work_list': {'total': len(gaps), 'rows': gaps},
        'by_family': batches,
        'op_rank': [{'op': op, 'cards': count} for op, count in op_rank.most_common(40)],
        'all_rows': rows,
    }
    (out / 'analysis.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')

    lines = ['# ITEM-0091 全量分析（1,646 张官方卡）', '',
             '- 目标：完成全部卡牌的效果规则实现（goal-4db8e9fd）',
             '- 卡池 %d 张；编译态 %s' % (totals['cards'], json.dumps(totals['compile'], ensure_ascii=False)),
             '- 工作类分布 %s' % json.dumps(totals['work_class'], ensure_ascii=False),
             '- 证据层分布 %s' % json.dumps(totals['evidence_tier'], ensure_ascii=False), '',
             '## 距四条 L2 验收的读数', '']
    for key, value in report['acceptance_distance'].items():
        lines.append('- **%s**：%s' % (key, value.get('reading')))
        if key == 'criterion_2_full_game_wiring':
            lines.append('  - by_state：%s' % json.dumps(value['by_state'], ensure_ascii=False))
    lines += ['', '## 分批施工序（按族）', '', '| 族 | 卡数 | 可推导-现在 | 缺 op | 无 op 证据 |', '| --- | --- | --- | --- | --- |']
    for row in batches:
        lines.append('| %s | %d | %d | %d | %d |' % (row['family'], row['cards'], row['derivable_now'],
                                                     row['needs_op'], row['no_op_evidence']))
    lines += ['', '## 缺口 op 排名（前 40）', '', '| op | 缺口卡 |', '| --- | --- |']
    for row in report['op_rank']:
        lines.append('| `%s` | %d |' % (row['op'], row['cards']))
    lines += ['', '## 完整剩余工作全集（逐卡）', '',
              '见 `analysis.json` 的 `work_list.rows`（每卡：work_class／blocked_by／family／首个失败句／缺的 op）。', '']
    (out / 'ANALYSIS.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')

    print(json.dumps({'cards': totals['cards'], 'compile': totals['compile'], 'work_class': totals['work_class'],
                      'by_family_top': [(row['family'], row['cards']) for row in batches[:8]],
                      'op_top': [(row['op'], row['cards']) for row in report['op_rank'][:10]],
                      'out': str(out)}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
