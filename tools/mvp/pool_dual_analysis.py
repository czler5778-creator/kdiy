"""卡池全量双视角分析：每张卡"作为散件"与"作为轴的一部分"。

轴视角：用卡池级轴引擎（`axis_features`，pool-axes-v2.2、14 条轴、43 种角色）判定每张卡在每条轴里
担任什么角色（来源／收益／条件／生成组件），以及它是"来源型"还是"收益型"。
散件视角：用 `archetype.classify_stray` 判定它单张能完成什么功能、什么条件下才有价值。
结论：`primary_role`＝主要作为轴组件／主要作为散件／两者兼用（来源与收益都突出时才算兼用）。

运行：python -X utf8 tools/mvp/pool_dual_analysis.py --write
"""
import argparse
import json
import pathlib
import sys
from collections import Counter, defaultdict

ROOT = pathlib.Path(__file__).resolve().parents[2]
for sub in ('mvp', 'deck_rules', 'provenance'):
    sys.path.insert(0, str(ROOT / 'tools' / sub))

from engine import Catalog  # noqa: E402
import axis_features as af  # noqa: E402
from understanding import _roles  # noqa: E402
import archetype  # noqa: E402

# 角色分类：来源型／收益型／条件型／纯生成组件。
SOURCE_ROLES = {'enemy_discard', 'enemy_top', 'deny_draw', 'enemy_transform_resource', 'bounce',
                'deck_remove', 'battlefield_remove', 'keywords', 'keyword_grant', 'promotion_source',
                'conversion_source', 'order_source', 'self_damage_source', 'repair_source',
                'oil_modifier', 'operation_discount'}
PAYOFF_ROLES = {'bounce_payoff', 'deck_remove_payoff', 'deployment_reuse', 'friendly_payoff',
                'promotion_trigger', 'conversion_payoff', 'friendly_target', 'friendly_action_payoff',
                'self_action_payoff', 'frontline_payoff', 'high_threshold', 'spent_payoff',
                'keyword_payoff', 'order_payoff', 'wound_payoff', 'hq_damage_payoff', 'repair_payoff',
                'friendly_threshold', 'conditional_attack', 'base_attack4', 'promoted_form',
                'veteran_form', 'keyword_carrier', 'high_base', 'operating_unit', 'open_target',
                'enemy_target', 'enemy_order_counter', 'enemy_counter', 'threshold_counter',
                'movement_related'}


# "轴参与"只认有区分度的角色。以下角色几乎人人命中（`可行动单位类型` 覆盖所有单位、`可选/敌方目标文字`
# 覆盖所有指定目标的牌），把它们当轴参与会让覆盖统计失去意义——单独统计、不计入 axes。
UNIVERSAL_ROLES = {'operating_unit', 'open_target', 'enemy_target', 'friendly_target',
                   'keyword_carrier', 'high_base', 'base_attack4', 'movement_related'}
# 单轴内的"广口径角色"：光有它不算参与该轴（所有者 2026-10-06 第 8 条：要求同时有其他信号）。
BROAD_ROLES_BY_AXIS = {'order_play': {'order_source'}, 'denial': set()}
# 这些角色即使出现在"使用指令轴"里，也不代表本组在打指令路线（是"敌方用指令时"的反应）。
NOT_OWN_STRATEGY_ROLES = {'enemy_order_counter'}


def roles_of(indexed_card):
    """把 axis_features 的索引结果压成 {轴名: [角色中文名]}＋来源/收益信号数。

    只有出现**有区分度**的角色时，这张卡才算"参与该轴"。
    """
    axes, source_n, payoff_n, universal = {}, 0, 0, 0
    for axis, rows in (indexed_card or {}).items():
        labels, meaningful = [], False
        broad = BROAD_ROLES_BY_AXIS.get(axis, set())
        specific = [row for row in rows
                    if row.get('role') not in UNIVERSAL_ROLES
                    and row.get('role') not in broad
                    and row.get('role') not in NOT_OWN_STRATEGY_ROLES]
        if not specific:
            # 使用指令轴：只有"指令来源"（＝这是张指令）或"对敌方指令的反应"时，不算本组在打指令轴。
            universal += len(rows)
            continue
        for row in rows:
            role = row.get('role')
            if role == 'generated_component':
                labels.append('条件获得组件')
                meaningful = True
                continue
            if role in UNIVERSAL_ROLES or role in NOT_OWN_STRATEGY_ROLES:
                universal += 1
                continue
            if role in broad:
                labels.append(af.ROLE_NAMES.get(role, role) + '（广口径，须与其他信号并存）')
                continue
            labels.append(af.ROLE_NAMES.get(role, role))
            meaningful = True
            if role in SOURCE_ROLES:
                source_n += 1
            if role in PAYOFF_ROLES:
                payoff_n += 1
        if labels and meaningful:
            axes[af.AXES[axis][0]] = list(dict.fromkeys(labels))
    return axes, source_n, payoff_n, universal


def analyse(catalog, strays_hint=True):
    cards = catalog.cards
    raw = catalog.raw if getattr(catalog, 'raw', None) else None
    role_of = _roles(cards)
    if raw is None:
        # axis_features.features(card, raw) 需要官方原始字段；用 official_details 兜底。
        raw = {i: catalog.official_details(i) for i in cards}
    indexed = af.index_features(cards, raw)
    rows = []
    for ident, card in cards.items():
        axes, source_n, payoff_n, universal = roles_of(indexed.get(ident))
        stray = archetype.classify_stray(catalog, ident, role_of)
        axial = bool(axes)
        sub_axis_only = (stray['bucket'] == '已属子轴') and not axial and bool(stray.get('sub_axes'))
        standalone = stray['bucket'] not in ('已属子轴',)
        if axial and standalone:
            primary = '两者兼用' if (source_n and payoff_n) else '主要作为轴组件'
        elif axial:
            primary = '主要作为轴组件'
        elif sub_axis_only:
            # 有子轴方向（贴膜/走路/回手…）但没有池级轴信号：它不是"待核查"，是子轴线索。
            primary = '主要作为子轴线索'
        elif standalone:
            primary = '主要作为散件'
        else:
            primary = '待核查'
        rows.append({
            'card_id': ident, 'name': card.get('name'), 'faction': card.get('faction'),
            'type': card.get('type'), 'cost': card.get('cost'),
            'primary_role': primary,
            'as_axis': {'axes': axes, 'source_signals': source_n, 'payoff_signals': payoff_n,
                        'axes_count': len(axes), 'universal_signals': universal,
                        'note': '来源型＝提供条件；收益型＝兑现条件；兼用＝两种信号都突出；'
                                '可行动单位/目标文字等"人人都有"的角色不计入轴参与'},
            'as_stray': {'bucket': stray['bucket'], 'why_not_axis': stray['why_not_axis'],
                         'when_valuable': stray['when_valuable'],
                         'sub_axes': stray.get('sub_axes') or [],
                         'standalone_viable': standalone},
        })
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--limit', type=int, default=0, help='仅分析前 N 张（自检用）')
    args = parser.parse_args()
    catalog = Catalog()
    rows = analyse(catalog)
    if args.limit:
        rows = rows[:args.limit]
    buckets = Counter(r['as_stray']['bucket'] for r in rows)
    primary = Counter(r['primary_role'] for r in rows)
    axis_hits = Counter()
    for r in rows:
        for name in r['as_axis']['axes']:
            axis_hits[name] += 1
    only_stray = [r for r in rows if r['primary_role'] == '主要作为散件']
    report = {
        'scope': '卡池全量双视角：每张卡"作为散件"与"作为轴的一部分"',
        'engine': {'axis_features': af.VERSION, 'axes': len(af.AXES),
                   'roles': len(af.ROLE_NAMES), 'cards': len(catalog.cards)},
        'summary': {'primary_role': dict(primary.most_common()),
                    'stray_buckets': dict(buckets.most_common()),
                    'axis_coverage': dict(axis_hits.most_common())},
        'cards': rows,
    }
    # 两者兼用＝既能当轴组件、又单张就能用（构筑时的"万能手"候选，按信号数排序）。
    def form_note(ident):
        """基础形态/老兵形态会共用卡名（RAAF 海象），清单里必须标出来，否则看起来像重复条目。"""
        attrs = catalog.cards[ident].get('attributes') or []
        for attr in attrs:
            if isinstance(attr, str) and attr.startswith('VeteranOf:'):
                return '老兵形态（来自 %s）' % attr.split(':', 1)[1]
        for attr in attrs:
            if isinstance(attr, str) and attr.startswith('BecomesVeteran:'):
                return '基础形态（可升为 %s）' % attr.split(':', 1)[1]
        return ''
    universal = sorted((r for r in rows if r['primary_role'] == '两者兼用'),
                       key=lambda r: (-(r['as_axis']['source_signals'] + r['as_axis']['payoff_signals']),
                                      r['name']))
    report['universal_cards'] = [{'card_id': r['card_id'], 'name': r['name'], 'type': r['type'],
                                  'cost': r['cost'], 'form': form_note(r['card_id']),
                                  'axes': list(r['as_axis']['axes']),
                                  'source_signals': r['as_axis']['source_signals'],
                                  'payoff_signals': r['as_axis']['payoff_signals'],
                                  'stray_bucket': r['as_stray']['bucket'],
                                  'note': '既能进轴（有来源/收益信号），又单张就能用'}
                                 for r in universal]
    report['universal_scope'] = ('万能手＝来源与收益信号都突出的 %d 张；它只说明"这张卡两头都能用"，'
                                 '不代表一定进当前牌组，也不是强度排序' % len(universal))
    # 抽查校准样本：从"主要作为散件"里取 20 张，供所有者核对分类是否正确（这是唯一未人评的部分）。
    main_stray = [r for r in rows if r['primary_role'] == '主要作为散件']
    step = max(1, len(main_stray) // 20)
    sample = main_stray[::step][:20]
    report['calibration_sample'] = [{'card_id': r['card_id'], 'name': r['name'], 'type': r['type'],
                                     'cost': r['cost'], 'effect': (r['as_stray']['why_not_axis'] and
                                                                   (catalog.cards[r['card_id']].get('effect') or ''))[:110],
                                     'bucket': r['as_stray']['bucket'],
                                     'why_not_axis': r['as_stray']['why_not_axis'],
                                     'when_valuable': r['as_stray']['when_valuable'],
                                     '请核对': '分类是否正确？理由与使用条件是否符合你的理解？'}
                                    for r in sample]
    report['calibration_scope'] = ('抽查 %d／%d 张"主要作为散件"，请所有者核对分类与理由；'
                                   '确认后我把修正写进判据并重跑全池' % (len(sample), len(main_stray)))
    if args.write:
        target = ROOT / 'artifacts/understanding/pool-dual-analysis.json'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
        print('已写', target)
        calibration = ROOT / 'artifacts/understanding/stray-calibration-sample.json'
        calibration.write_text(json.dumps({'scope': report['calibration_scope'],
                                           'sample': report['calibration_sample']},
                                          ensure_ascii=False, indent=2), encoding='utf-8')
        print('已写', calibration)
    print('卡数 %d ｜ 轴引擎 %s（%d 轴 / %d 角色）' % (len(rows), af.VERSION, len(af.AXES), len(af.ROLE_NAMES)))
    print('主角色分布：', dict(primary.most_common()))
    print('散件桶分布：', dict(buckets.most_common()))
    # 轴覆盖：`使用指令轴` 这类广口径角色覆盖过半牌池，读数时要知道它区分度低。
    broad = [name for name, count in axis_hits.most_common() if count >= len(rows) * 0.3]
    print('轴覆盖（前 14）：', dict(axis_hits.most_common(14)))
    if broad:
        print('注意：以下轴覆盖 ≥30%% 牌池，属广口径（单独命中不足以证明轴参与）：%s' % '、'.join(broad))
    print('纯散件（无任何轴信号）示例：', '、'.join(r['name'] for r in only_stray[:8]) or '无')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
