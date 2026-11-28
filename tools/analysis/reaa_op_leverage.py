"""量一量「借客户端接口/调用点的逻辑」到底能把 ITEM-0091 提多少速（ITEM-0091，2026-10-16）。

输入（只读）：REAA ITEM-0012 知识包
  · `item0012-gap-symbol-index.json`：每条缺口卡的 `call_sites`（function＋kind＋op＋pos）——**按字节偏移排好的调用点**，
    以及 `all_symbols`／`symbol_classes`；
  · `knowledge/per-card-interfaces.jsonl`：每卡调用接口集合（去重）。
输出：
  ① 每张缺口卡的 op 集合（action／predicate 分开）与我方**原语映射覆盖度**；
  ② **按"实现这个 op 能解锁多少张卡"排名**的缺口 op 清单（unlock＝该卡的其余 op 都已映射）；
  ③ 现成结论：多少张卡**当前就该能由调用点推导**（op 全映射）——这是"接口逻辑可直接提速"的实测上界；
  ④ 与 `interface-plan` 的关系：接口是"读了什么"，op 是"做了什么"，后者更接近我方原语。

口径：op 名来自客户端字节扫描，含非调用名称引用；映射是人工首轮判断，unknown 一律算缺口（不猜语义）。
"""
from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'artifacts/item0091-reaa-client-evidence-v1'
GAP = ROOT / 'artifacts/sim/compile-gap-2026-10-15/cards.json'

# 客户端 op → 我方原语／模板（首轮人工映射；partial＝只覆盖一部分形态）
OP_PRIMITIVE = {
    # 伤害 / 消灭
    'DamageCard': ('damage_any_unit', 'mapped'),
    'DamageMultipleCards': ('damage_target_in_zone', 'mapped'),
    'DestroyCard': ('destroy_by_filter / random_destroy_multi / remove_unit', 'mapped'),
    'AttackCard': ('combat', 'mapped'),
    # 数值
    'ChangeAttack': ('attack_delta / self_buff / aoe_buff_friendly', 'mapped'),
    'ChangeDefense': ('defense_delta / aoe_defense_friendly', 'mapped'),
    # 引擎原生可回答的查询/谓词（我方 state/facts 已有同一信息，只是没有对模板暴露统一访问器）
    'IsUnit': ('facts.type（原生）', 'native'),
    'IsLocatedOnBoard': ('zone 判定（原生）', 'native'),
    'GetOppositeSide': ('阵营解析（原生）', 'native'),
    'GetCardsOnBoardBySide': ('board 查询（原生）', 'native'),
    'GetAllCardsOnBoard': ('board 查询（原生）', 'native'),
    'GetAllUnitsOnBoard': ('board 查询（原生）', 'native'),
    'GetLocationCardBySide': ('总部对象（原生）', 'native'),
    'GetSupportLineLocationBySide': ('总部对象（原生）', 'native'),
    'GetDeckByside': ('牌库视图（原生）', 'native'),
    'GetCardsInHandBySide': ('手牌视图（原生，含隐藏信息口径）', 'native'),
    'GetTurnNumber': ('gs.turn（原生）', 'native'),
    'getTotalAttack': ('facts.current_stats（原生）', 'native'),
    'getTotalDefense': ('facts.current_stats（原生）', 'native'),
    'getAndDecryptKredit': ('player.command_points（原生）', 'native'),
    'GetCardFromID': ('catalog 查询（原生）', 'native'),
    # 费用 / 资源
    'ChangeKreditCost': ('cost_delta / action_cost_delta', 'partial'),
    'GainKreditSlot': ('grant_cp_slot', 'mapped'),
    'getAndDecryptKredit': ('指挥点读取（我方 state 直读）', 'partial'),
    # 抽牌 / 生成
    'DrawCardsFromDeckBySide': ('draw / draw_filtered', 'mapped'),
    'DrawSpecificCardFromDeckBySide': ('draw_named / draw_filtered', 'partial'),
    'SpawnCardInHandBySide': ('add_named_to_hand', 'mapped'),
    'SpawnCardOnBattlefield': ('add_named_to_support / add_named_to_battlefield', 'mapped'),
    'SpawnCardInDeckBySide': ('洗入卡组（缺原语）', 'unknown'),
    'GiveBlitz': ('grant_keyword（闪击）', 'partial'),
    'AddCustomGameplayTag': ('grant_keyword', 'partial'),
    'CustomAbilityAdd': ('grant_ability（授予他方）', 'partial'),
    'CustomAbilityRemove': ('grant_ability（移除）', 'partial'),
    # 位置 / 区
    'PinUnit': ('suppress_target', 'partial'),
    'GetAdjacentCards': ('position_condition（部分）', 'partial'),
    'DoesSideControlTheFrontline': ('condition_slot.frontline_empty（邻近）', 'partial'),
    'GetLocationCardBySide': ('总部读取', 'partial'),
    'GetSupportLineLocationBySide': ('总部读取（支援线）', 'partial'),
    # 读取 / 过滤
    'GetTargetedCard': ('玩家自选目标通道', 'partial'),
    'GetRandomCard': ('random_ops + 随机选靶', 'partial'),
    'GetAllCards': ('全卡查询（缺原语）', 'unknown'),
    'GetAllActiveStaticCards': ('静态牌查询（缺原语）', 'unknown'),
    'GetPlayFromHandDamage': ('本回合打出的伤害统计（缺原语）', 'unknown'),
    'getHasGameplayTag': ('词条判定', 'partial'),
    'isBuffedByCard': ('被本方增益判定（缺原语）', 'unknown'),
    'getCardsBuffedByThisCard': ('本方增益清单（缺原语）', 'unknown'),
    'GetTurnNumber': ('回合计数（缺原语）', 'unknown'),
    'DiscardCardFromHand': ('弃手牌（缺原语）', 'unknown'),
    'GotchaTriggered': ('反制触发面（未建模）', 'unknown'),
    'move_target_to_frontline': ('effects_zone_move', 'mapped'),
}
# 明确视为"UE 内部/展示"的 op 前缀（不计入缺口）
PLUMBING = ('Array_', 'Make', 'Add_', 'Subtract_', 'Multiply_', 'Divide_', 'Percent_', 'Greater_',
            'Less_', 'EqualEqual', 'NotEqual', 'Boolean', 'Not_', 'And_', 'Or_', 'Conv_', 'Select',
            'K2_', 'GetDisplay', 'Print', 'Compose', 'SetTimer', 'BreakStruct', 'JSON_',
            'PersistCustomFields', 'ShowNotification', 'ExecuteUbergraph', 'IsValid', 'EnumCompare')


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default=str(BASE))
    ap.add_argument('--gap', default=str(GAP))
    ap.add_argument('--json', default='')
    ap.add_argument('--md', default='')
    args = ap.parse_args()

    base = Path(args.base)
    index_path = base / 'item0012-gap-symbol-index.json'
    report = {'tool': 'tools/analysis/reaa_op_leverage.py', 'item': 'ITEM-0091',
              'gap_source': str(args.gap), 'index': str(index_path)}
    if not index_path.exists():
        report['verdict'] = 'missing-symbol-index'
        print(json.dumps(report, ensure_ascii=False))
        return 1

    ours = {row['card_id']: row for row in json.loads(Path(args.gap).read_text(encoding='utf-8'))['cards']}
    rows = json.loads(index_path.read_text(encoding='utf-8'))['cards']
    by_id = {row['simulator_card_id']: row for row in rows}

    cards, unmapped_cards = [], collections.defaultdict(list)
    for cid in ours:
        entry = by_id.get(cid)
        if not entry:
            continue
        ops = collections.OrderedDict()
        for site in entry.get('call_sites') or []:
            op = site.get('op')
            if not op:
                continue
            ops.setdefault(op, site.get('kind'))
        actions = {op: kind for op, kind in ops.items() if kind == 'action'}
        predicates = {op: kind for op, kind in ops.items() if kind == 'predicate'}
        semantic = [op for op in ops if not op.startswith(PLUMBING)]
        status = {op: OP_PRIMITIVE.get(op, ('', 'unknown'))[1] for op in semantic}
        missing = [op for op in semantic if status[op] in ('unknown', 'partial')]
        partial = [op for op in semantic if status[op] == 'partial']
        native = [op for op in semantic if status[op] == 'native']
        record = {'card_id': cid, 'ops_total': len(ops), 'semantic_ops': semantic, 'native_ops': native,
                  'action_ops': sorted(actions), 'predicate_ops': sorted(predicates),
                  'mapped': [op for op in semantic if status[op] == 'mapped'],
                  'partial': partial, 'missing': missing,
                  'covered_by_engine': bool(semantic) and not missing}
        cards.append(record)
        for op in (missing + partial):
            unmapped_cards[op].append(cid)

    # unlock：该卡的其余 op 都已 mapped，只差这一个
    unlock = {}
    for op, ids in unmapped_cards.items():
        only = []
        for cid in ids:
            record = next(row for row in cards if row['card_id'] == cid)
            others = [x for x in (record['missing'] + record['partial']) if x != op]
            if not others:
                only.append(cid)
        unlock[op] = only

    ranked = sorted(unmapped_cards.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    report.update({
        'verdict': 'pass',
        'our_gaps': len(ours),
        'gaps_with_call_sites': len(cards),
        'cards_covered_by_engine': sum(1 for row in cards if row['covered_by_engine']),
        'cards_mapped_only': sum(1 for row in cards
                                 if row['covered_by_engine'] and not row['native_ops']),
        'cards_with_missing_ops': sum(1 for row in cards if row['missing']),
        'cards_without_semantic_ops': sum(1 for row in cards if not row['semantic_ops']),
        'cards_with_partial_ops': sum(1 for row in cards if row['partial']),
        'ranked_unmapped_ops': [
            {'op': op, 'gap_cards': len(ids), 'our_status': OP_PRIMITIVE.get(op, ('缺原语', 'unknown'))[1],
             'our_primitive': OP_PRIMITIVE.get(op, ('缺原语', 'unknown'))[0],
             'unlocks_alone': len(unlock.get(op) or []),
             'sample_cards': sorted(ids)[:6], 'unlock_cards': sorted(unlock.get(op) or [])[:6]}
            for op, ids in ranked],
        'cards': cards,
        'note': ('unlocks_alone＝其余 op 都已映射、只差这一个 op 的卡数（"实现它就能落地"的严格读数）；'
                 'op 名来自字节扫描，含非调用名称引用；映射为人工首轮判断，unknown 一律算缺口。'),
    })
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    if args.md:
        lines = ['# 客户端 op 的提速上界（op → 我方原语覆盖度）', '',
                 '- 我方缺口 %d；有调用点的卡 %d' % (report['our_gaps'], report['gaps_with_call_sites']),
                 '- **现有能力已覆盖全部 op 的卡 %d**（其中纯靠模板原语 %d、需要"原生查询暴露"的同口径读取 %d）' % (
                     report['cards_covered_by_engine'], report['cards_mapped_only'],
                     report['cards_covered_by_engine'] - report['cards_mapped_only']),
                 '- 仍有缺口 op 的卡 %d；调用点里没有语义 op 的卡 %d（＝只有 plumbing，属证据不足）' % (
                     report['cards_with_missing_ops'], report['cards_without_semantic_ops']),
                 '', '## 缺口 op 排名（按涉及缺口卡数）', '',
                 '| op | 缺口卡 | 我方现状 | 对应原语 | 实现它可单独落地 |', '| --- | --- | --- | --- | --- |']
        for row in report['ranked_unmapped_ops'][:30]:
            lines.append('| `%s` | %d | %s | %s | %d |' % (row['op'], row['gap_cards'], row['our_status'],
                                                            row['our_primitive'], row['unlocks_alone']))
        Path(args.md).parent.mkdir(parents=True, exist_ok=True)
        Path(args.md).write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(json.dumps({'our_gaps': report['our_gaps'], 'with_call_sites': report['gaps_with_call_sites'],
                      'covered_by_engine': report['cards_covered_by_engine'],
                      'mapped_only': report['cards_mapped_only'],
                      'top_ops': [(row['op'], row['gap_cards'], row['unlocks_alone'])
                                  for row in report['ranked_unmapped_ops'][:12]]},
                     ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
