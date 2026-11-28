"""把 REAA ITEM-0012 知识包变成**接口驱动的施工计划**（ITEM-0091，2026-10-16）。

为什么换口径（优化）：旧交付包里我方 438 缺口的 `mechanism_symbols_hit` **实测全为空**，
逐族挑卡的收益率低且看不到"哪一次实现能同时解锁多少张"。REAA 的答复（Q8）给了两份更好的输入：

  · `knowledge/interface-registry.json`：2,870 个接口，`reusable_core`（≥2 卡复用 384）／`domain_core`（272）
    ／`used_by_10plus_cards`（124），带 bucket／family／semantics_skeleton；
  · `knowledge/per-card-interfaces.jsonl`：1,699 张卡各自调用了哪些接口（去重计数）；
  · `item0012-gap-symbol-index.json`：441 缺口的逐卡符号与**调用点**（function＋kind＋op＋pos）。

本工具把三者对我方**当前缺口集**求交，按「一次实现能解锁多少张缺口卡」排名，产出下一步施工序：
  · 每个接口：涉及我方缺口卡数、总复用卡数、bucket／family、是否有已写语义骨架、
    以及"我方是否已有对应原语"（人工首轮映射，unknown 一律算缺口）；
  · 每个接口的候选卡清单（附首个失败句，便于逐卡核对）；
  · 顶部给出建议批次（优先：域接口 ∧ 我方无原语 ∧ 涉及卡数多）。
只读；`--json/--md` 才写回执。
"""
from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BASE = ROOT / 'artifacts/item0091-reaa-client-evidence-v1'
DEFAULT_GAP = ROOT / 'artifacts/sim/compile-gap-2026-10-15/cards.json'

# 接口 → 我方对应原语/模板（人工首轮；unknown＝尚未实现）
OUR_PRIMITIVES = {
    'DamageCard': ('damage_any_unit / damage_target_in_zone', 'mapped'),
    'DamageMultipleCards': ('damage_target_in_zone / aoe_damage_all', 'mapped'),
    'ChangeAttack': ('attack_delta / self_buff / aoe_buff_friendly', 'mapped'),
    'ChangeDefense': ('defense_delta / aoe_defense_friendly', 'mapped'),
    'DestroyCard': ('destroy_by_filter / remove_unit / random_destroy_multi', 'mapped'),
    'GainKreditSlot': ('grant_cp_slot', 'mapped'),
    'LoseKreditSlot': ('lose_cp', 'mapped'),
    'DrawCardsFromDeckBySide': ('draw / draw_filtered / draw_named', 'mapped'),
    'DrawSpecificCardFromDeckBySide': ('draw_named / draw_filtered', 'partial'),
    'ChangeKreditCost': ('cost_delta / action_cost_delta', 'partial'),
    'AddCustomGameplayTag': ('grant_keyword', 'partial'),
    'CustomAbilityAdd': ('grant_ability（授予他方）', 'partial'),
    'GetTargetedCard': ('玩家自选目标通道（player_target）', 'partial'),
    'GetRandomCard': ('random_ops.effect_rng + 随机选靶', 'partial'),
    'GetCardsOnBoardBySide': ('棋盘查询（在场单位）', 'partial'),
    'GetOppositeSide': ('阵营解析（side/opp）', 'partial'),
    'GetCardFromID': ('卡池检索（add_named_*）', 'partial'),
    'DoesSideControlTheFrontline': ('前线控制判定（condition_slot.frontline_empty 邻近）', 'partial'),
    'GetTurnNumber': ('回合计数（缺原语）', 'unknown'),
    'getHasGameplayTag': ('词条判定（部分经由 attributes）', 'partial'),
    'GetAdjacentCards': ('相邻位置（position_condition 部分）', 'partial'),
    'PinUnit': ('压制/钉住（suppress_target 部分）', 'partial'),
    'DiscardCardFromHand': ('弃牌（缺原语）', 'unknown'),
    'SpawnCardInHandBySide': ('add_named_to_hand', 'mapped'),
    'SpawnCardOnBattlefield': ('add_named_to_support / add_named_to_battlefield', 'mapped'),
    'move_target_to_frontline': ('effects_zone_move', 'mapped'),
}
PLUMBING_HINTS = ('JSON_', 'PersistCustomFields', 'ShowNotification', 'ExecuteUbergraph',
                  'Add_', 'Subtract_', 'Multiply_', 'Divide_', 'Percent_', 'Greater_', 'Less_',
                  'EqualEqual', 'NotEqual', 'Boolean', 'Conv_', 'Make', 'Select', 'Array_')


def is_plumbing(name, bucket):
    return bucket == 'engine_arithmetic_or_conversion' or name.startswith(PLUMBING_HINTS)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default=str(DEFAULT_BASE))
    ap.add_argument('--gap', default=str(DEFAULT_GAP))
    ap.add_argument('--json', default='')
    ap.add_argument('--md', default='')
    args = ap.parse_args()

    base = Path(args.base)
    pkg = base / 'knowledge-package'
    report = {'tool': 'tools/analysis/reaa_interface_plan.py', 'item': 'ITEM-0091',
              'base': str(base), 'gap_source': str(args.gap),
              'consumes': ['knowledge/interface-registry.json', 'knowledge/per-card-interfaces.jsonl',
                           'item0012-gap-symbol-index.json', 'data/call-site-stats.json']}
    if not (pkg / 'knowledge/interface-registry.json').exists():
        report['verdict'] = 'package-missing'
        print(json.dumps(report, ensure_ascii=False))
        return 1

    ours = {row['card_id']: row for row in json.loads(Path(args.gap).read_text(encoding='utf-8'))['cards']}
    per_card = {}
    for line in (pkg / 'knowledge/per-card-interfaces.jsonl').read_text(encoding='utf-8').splitlines():
        if line.strip():
            row = json.loads(line)
            per_card[row.get('simulator_card_id')] = row
    registry = json.loads((pkg / 'knowledge/interface-registry.json').read_text(encoding='utf-8'))
    reg_rows = {row['interface']: row for row in (registry.get('interface_registry') or [])}
    symbol_index = {}
    symbol_path = base / 'item0012-gap-symbol-index.json'
    if symbol_path.exists():
        for row in json.loads(symbol_path.read_text(encoding='utf-8'))['cards']:
            symbol_index[row['simulator_card_id']] = row

    iface_cards = collections.defaultdict(list)
    cards_without_interfaces = []
    for cid in ours:
        entry = per_card.get(cid)
        if not entry:
            cards_without_interfaces.append(cid)
            continue
        for name in (entry.get('interfaces_called') or {}):
            if name.startswith('ExecuteUbergraph'):
                continue
            iface_cards[name].append(cid)

    rows = []
    for name, cards in iface_cards.items():
        meta = reg_rows.get(name) or {}
        bucket = meta.get('bucket') or 'unknown'
        prim, status = OUR_PRIMITIVES.get(name, ('缺原语', 'unknown'))
        rows.append({
            'interface': name, 'gap_cards': len(cards), 'card_ids': sorted(cards),
            'registry_cards_using': meta.get('cards_using'), 'call_sites': meta.get('call_sites'),
            'bucket': bucket, 'family': meta.get('family'),
            'has_written_semantics': meta.get('has_written_semantics'),
            'semantics_skeleton': meta.get('semantics_skeleton'),
            'our_primitive': prim, 'our_status': status,
            'plumbing': is_plumbing(name, bucket),
            'sample_cards': sorted(cards)[:6],
            'first_failing': {cid: (ours[cid].get('first_failing_sentence') or '')[:60] for cid in sorted(cards)[:4]},
        })
    rows.sort(key=lambda row: (-row['gap_cards'], row['interface']))

    domain_candidates = [row for row in rows if not row['plumbing'] and row['our_status'] != 'mapped']
    report.update({
        'verdict': 'pass',
        'our_gaps': len(ours),
        'cards_with_interfaces': len(ours) - len(cards_without_interfaces),
        'cards_without_interfaces': sorted(cards_without_interfaces),
        'distinct_interfaces_over_gaps': len(rows),
        'registry_counts': registry.get('counts'),
        'call_site_stats': (json.loads((pkg / 'data/call-site-stats.json').read_text(encoding='utf-8'))
                            .get('decomposition_probe') if (pkg / 'data/call-site-stats.json').exists() else None),
        'interfaces': rows,
        'top_domain_gaps': domain_candidates[:25],
        'suggested_batches': [
            {'interface': row['interface'], 'gap_cards': row['gap_cards'], 'our_status': row['our_status'],
             'our_primitive': row['our_primitive'], 'bucket': row['bucket'],
             'why': '域接口 ∧ 我方%s ∧ 可同时解锁 %d 张' % (row['our_status'], row['gap_cards']),
             'cards': row['card_ids']}
            for row in domain_candidates
            if row['gap_cards'] >= 4 and row['bucket'] == 'domain_interface'
        ][:8],
        'note': ('我方是否已有原语＝人工首轮映射；unknown/partial 一律算缺口。'
                 '接口名来自语句扫描，含非调用名称引用（对撞读数 40.4% 是下界）。'),
    })
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    if args.md:
        lines = ['# 接口驱动的施工计划（REAA ITEM-0012 知识包）', '',
                 '- 我方当前缺口 %d；取到接口的卡 %d；覆盖接口种类 %d' % (
                     report['our_gaps'], report['cards_with_interfaces'], report['distinct_interfaces_over_gaps']),
                 '- registry：%s' % json.dumps(report['registry_counts'], ensure_ascii=False),
                 '', '## 建议批次（域接口 ∧ 我方未实现/部分实现 ∧ 涉及卡数多）', '',
                 '| 接口 | 涉及我方缺口卡 | 我方现状 | 为什么 |', '| --- | --- | --- | --- |']
        for row in report['suggested_batches']:
            lines.append('| `%s` | %d | %s | %s |' % (row['interface'], row['gap_cards'], row['our_status'], row['why']))
        lines += ['', '## 我方缺口内 top25 域接口（非 plumbing）', '',
                  '| 接口 | 缺口卡 | 复用总卡 | bucket | family | 我方原语 | 骨架 |', '| --- | --- | --- | --- | --- | --- | --- |']
        for row in report['top_domain_gaps']:
            lines.append('| `%s` | %d | %s | %s | %s | %s（%s） | %s |' % (
                row['interface'], row['gap_cards'], row['registry_cards_using'], row['bucket'], row['family'],
                row['our_primitive'], row['our_status'], (row['semantics_skeleton'] or '')[:18]))
        Path(args.md).parent.mkdir(parents=True, exist_ok=True)
        Path(args.md).write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(json.dumps({'verdict': report['verdict'], 'our_gaps': report['our_gaps'],
                      'with_interfaces': report['cards_with_interfaces'],
                      'interfaces': report['distinct_interfaces_over_gaps'],
                      'suggested_batches': [(row['interface'], row['gap_cards'])
                                            for row in report['suggested_batches']]},
                     ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
