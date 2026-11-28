"""把 REAA ITEM-0011 交付包里的 **tier A（图序可判定）** 卡编成「op → 本仓原语」施工清单（ITEM-0091）。

输入：REAA 交付包（只读）＋我方当前缺口集 artifacts/sim/compile-gap-2026-10-15/cards.json。
输出：artifacts/item0091-reaa-package-20261015/tier-a-workorder.{json,md}
  ① 族 × 证据层矩阵（我方 438 缺口）；
  ② tier A 每张卡的**有序 op 序列**（来自 statements.json 的 functions[].order）与首个失败句；
  ③ op 普查（tier A 内出现频次）与**首次映射**：op → 本仓已有模板/原语 或「缺原语」；
  ④ 选定首批：tier A 卡最多的族（附该族缺的原语清单）。

口径：op 名与顺序是**客户端结构证据**，不是规则规格；映射是**人工首轮**判断，标 mapped/partial/unknown，
unknown 一律进「缺原语」清单而不得算作已能实现。

用法：
  python -X utf8 tools/analysis/reaa_tier_a_workorder.py \
      --json artifacts/item0091-reaa-package-20261015/tier-a-workorder.json \
      --md  artifacts/item0091-reaa-package-20261015/tier-a-workorder.md
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'analysis'))
import reaa_evidence_package as pkg  # noqa: E402

# UE 操作名 → 本仓候选（首轮人工映射；unknown 一律视为「缺原语」）
OP_MAP = {
    'ApplyDamageToCard': ('damage_any_unit', 'mapped'),
    'ApplyDamageToMultipleCards': ('damage_target_in_zone', 'mapped'),
    'DamageCard': ('damage_any_unit', 'mapped'),
    'AttackCard': ('combat', 'mapped'),
    'ChangeDefense': ('defense_delta / self_buff', 'mapped'),
    'ChangeAttack': ('attack_delta / self_buff', 'mapped'),
    'AddCustomGameplayTag': ('grant_keyword', 'partial'),
    'RemoveCustomGameplayTag': ('grant_keyword（移除）', 'partial'),
    'GainKreditSlot': ('grant_cp_slot', 'mapped'),
    'LoseKreditSlot': ('lose_cp（槽）', 'partial'),
    'ChangeKreditCost': ('cost_delta', 'mapped'),
    'AddKreditsTax': ('cost_delta（税）', 'partial'),
    'PayCardCost': ('cost_delta', 'partial'),
    'DrawCardsFromDeckBySide': ('draw_filtered / enemy_draw', 'mapped'),
    'DrawTopCard': ('draw', 'mapped'),
    'DrawCard': ('draw', 'mapped'),
    'AddGameplayRestriction': ('protect_flags / 限制位守卫', 'partial'),
    'SetLocation': ('zone / 阵线移动', 'partial'),
    'ConvertCard': ('缺原语：身份改写/转换', 'unknown'),
    'CustomAbilityAdd': ('缺原语：授予他方引号能力', 'unknown'),
    'GetCardFromID': ('卡池检索（内部）', 'partial'),
    'Array_Length': ('缺原语：统计量（场上/手牌计数）', 'unknown'),
    'GetCombatKeywords': ('读词条（条件侧）', 'partial'),
    'GetTurnNumber': ('回合计数（条件侧）', 'partial'),
    'IsUnit': ('条件：兵种判定', 'partial'),
    'IsLocatedOnBoard': ('条件：在场判定', 'partial'),
    'IsSideActive': ('条件：阵营判定', 'partial'),
}
PLUMBING_PREFIXES = ('Array_', 'Make', 'Add_', 'Subtract_', 'Multiply_', 'Divide_', 'Percent_',
                     'Greater_', 'Less_', 'Equal', 'Not_', 'And_', 'Or_', 'Boolean', 'Conv_',
                     'Select', 'K2_', 'GetDisplay', 'Print', 'BreakStruct', 'Compose', 'SetTimer')


def full_ops(record, limit=48):
    """一张卡的全部有序 op（去重保序，截断到 limit 以便回执可读）。"""
    if not record:
        return []
    ops, seen = [], set()
    for func in record.get('functions') or []:
        if not isinstance(func, dict):
            continue
        for op in func.get('order') or []:
            if op not in seen:
                seen.add(op)
                ops.append(op)
            if len(ops) >= limit:
                return ops
    return ops


def op_class(op):
    """plumbing（UE 内部）／condition（判定）／action（状态改变）。"""
    if op.startswith(PLUMBING_PREFIXES):
        return 'plumbing'
    if op.startswith(('Is', 'Can', 'Has', 'Get', 'Find', 'Are')):
        return 'condition'
    return 'action'


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--package', default=str(pkg.DEFAULT_PACKAGE))
    ap.add_argument('--gap', default=str(pkg.DEFAULT_GAP))
    ap.add_argument('--json', default='')
    ap.add_argument('--md', default='')
    args = ap.parse_args()

    loaded = pkg.load_package(Path(args.package))
    if loaded is None:
        print(json.dumps({'verdict': 'package-missing'}, ensure_ascii=False))
        return 1
    index, _ = pkg.statement_index(loaded['statements'])
    ours = json.loads(Path(args.gap).read_text(encoding='utf-8'))['cards']
    package_cards = {row['simulator_card_id']: row for row in loaded['cards']}
    gaps_rows = {row['simulator_card_id']: row for row in loaded['gaps']}

    per_family = collections.defaultdict(lambda: {'tiers': collections.Counter(), 'cards': []})
    op_census, op_cards = collections.Counter(), collections.defaultdict(set)
    cards_out = []
    for row in ours:
        cid = row['card_id']
        meta = package_cards.get(cid) or {}
        gap = gaps_rows.get(cid) or {}
        tier = meta.get('evidence_tier') or 'unknown'
        family = meta.get('family') or gap.get('family') or '未归类'
        facts = pkg.card_statement_facts(index.get(meta.get('client_package') or ''))
        ops = full_ops(index.get(meta.get('client_package') or ''))
        entry = {'card_id': cid, 'family': family, 'bucket': meta.get('bucket'),
                 'evidence_kind': meta.get('evidence_kind'), 'tier': tier,
                 'first_failing_sentence': row.get('first_failing_sentence'),
                 'ops': ops, 'op_count': (facts or {}).get('op_count') or len(ops),
                 'statements': (facts or {}).get('statements') or 0,
                 'predicates': (facts or {}).get('predicates') or 0,
                 'actions': (facts or {}).get('actions') or 0,
                 'client_package': meta.get('client_package')}
        per_family[family]['tiers'][tier] += 1
        if tier.startswith('A'):
            per_family[family]['cards'].append(cid)
            for op in set(entry['ops']):
                op_census[op] += 1
                op_cards[op].add(cid)
        cards_out.append(entry)

    mapped, missing = [], []
    for op, count in op_census.most_common():
        target = OP_MAP.get(op)
        record = {'op': op, 'tier_a_cards': count, 'class': op_class(op),
                  'candidate': (target or ('缺原语', 'unknown'))[0], 'status': (target or ('缺原语', 'unknown'))[1],
                  'sample_cards': sorted(op_cards[op])[:5]}
        (mapped if record['status'] == 'mapped' else missing).append(record)

    families = []
    for name, payload in per_family.items():
        a_cards = sorted(payload['cards'])
        families.append({'family': name, 'tier_counts': dict(payload['tiers']),
                         'tier_a_count': len(a_cards), 'tier_a_cards': a_cards})
    families.sort(key=lambda row: (-row['tier_a_count'], row['family']))

    batch = next((row for row in families if row['tier_a_count'] > 0), None)
    batch_detail = None
    if batch:
        cards = [c for c in cards_out if c['card_id'] in set(batch['tier_a_cards'])]
        ops = collections.Counter()
        for card in cards:
            for op in set(card['ops']):
                ops[op] += 1
        batch_detail = {'family': batch['family'], 'cards': cards,
                        'ops': [{'op': op, 'cards': count,
                                 'candidate': (OP_MAP.get(op) or ('缺原语', 'unknown'))[0],
                                 'status': (OP_MAP.get(op) or ('缺原语', 'unknown'))[1]}
                                for op, count in ops.most_common()],
                        'missing_primitives': [op for op, _ in ops.most_common()
                                               if op not in OP_MAP or OP_MAP[op][1] != 'mapped']}

    report = {'tool': 'tools/analysis/reaa_tier_a_workorder.py', 'item': 'ITEM-0091',
              'package': str(args.package), 'gap_source': str(args.gap),
              'gaps_total': len(ours),
              'tier_counts': dict(collections.Counter(row['tier'] for row in cards_out)),
              'families': families, 'op_census': [{'op': op, 'tier_a_cards': count, 'class': op_class(op),
                                                   'candidate': (OP_MAP.get(op) or ('缺原语', 'unknown'))[0],
                                                   'status': (OP_MAP.get(op) or ('缺原语', 'unknown'))[1]}
                                                  for op, count in op_census.most_common()],
              'mapped_ops': mapped, 'missing_or_partial_ops': missing,
              'first_batch': batch_detail,
              'cards': cards_out,
              'rule': 'op 名与顺序是客户端结构证据，不是规则规格；映射为人工首轮判断，unknown 一律进缺原语清单'}
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    if args.md:
        lines = ['# tier A 施工清单（op → 本仓原语）', '',
                 '- 缺口集 %d，证据层 %s' % (report['gaps_total'], json.dumps(report['tier_counts'], ensure_ascii=False)),
                 '', '## 族 × tier A 张数', '', '| 族 | tier A | tier 分布 |', '| --- | --- | --- |']
        for row in families:
            lines.append('| %s | %d | %s |' % (row['family'], row['tier_a_count'],
                                                json.dumps(row['tier_counts'], ensure_ascii=False)))
        lines += ['', '## tier A 内 op 普查（首轮映射）', '', '| op | tier A 卡数 | 类 | 候选 | 状态 |', '| --- | --- | --- | --- | --- |']
        for row in report['op_census'][:40]:
            lines.append('| %s | %d | %s | %s | %s |' % (row['op'], row['tier_a_cards'], row['class'],
                                                         row['candidate'], row['status']))
        if batch_detail:
            lines += ['', '## 首批（tier A 最多的族）：%s' % batch_detail['family'], '',
                      '| 卡 | 首个失败句 | op 数 | 语句 | 条件 | 动作 |', '| --- | --- | --- | --- | --- | --- |']
            for card in batch_detail['cards'][:60]:
                lines.append('| `%s` | %s | %d | %d | %d | %d |' % (
                    card['card_id'], (card['first_failing_sentence'] or '')[:60], card['op_count'],
                    card['statements'], card['predicates'], card['actions']))
            lines += ['', '**该族缺原语清单**：' + '、'.join(batch_detail['missing_primitives'][:30]), '']
        Path(args.md).parent.mkdir(parents=True, exist_ok=True)
        Path(args.md).write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(json.dumps({'gaps': report['gaps_total'], 'tiers': report['tier_counts'],
                      'families_top': [(row['family'], row['tier_a_count']) for row in families[:6]],
                      'first_batch': (batch_detail or {}).get('family'),
                      'first_batch_cards': len((batch_detail or {}).get('cards') or []),
                      'missing_ops': len(report['missing_or_partial_ops'])}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
