# -*- coding: utf-8 -*-
"""重录雷达档位敏感性回执（ITEM-0064）。

背景：`artifacts/understanding/radar-threshold-sensitivity.json` 是 2026-10-06 的记录（218 数据时代）；
2026-10-25 升级到 219（catalog_version 679fc82d…）后，`test_radar.py` 的 13 条"回执一致性"断言全部失败
（算法/锚点/反例那 5 组仍通过）——即**回执陈旧**，不是算法坏了。

本工具做的事（全部可复核）：
  1. 用当前数据重算 `threshold_sensitivity`（baseline / raw_counts / sweeps / stability）；
  2. 与旧回执逐 deck、逐轴对比，把差异记进 `deltas_vs_previous`（含 raw_counts 变化），不掩盖；
  3. 记录 `ninth_tier_observable`：9 档 vs 8 档在 LEVEL_TIER_AXES 上真正变化的 (deck, axis)；
  4. 写回执时带上数据来源（catalog_version / catalog_sha256）与"为什么变"的说明。

跑：
  python -X utf8 tools/mvp/radar_receipt.py            # 只打印重算摘要与差异
  python -X utf8 tools/mvp/radar_receipt.py --record   # 写回执（会替换旧 baseline）
"""
import argparse
import datetime
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
for _sub in ('mvp', 'deck_rules', 'provenance'):
    if str(ROOT / _sub) not in sys.path:
        sys.path.insert(0, str(ROOT / _sub))

from engine import Catalog                       # noqa: E402
from radar import (LEVEL_TIER_AXES, LEVEL_TIERS, RESILIENCE_TIERS,  # noqa: E402
                   radar, threshold_sensitivity)

RECEIPT = ROOT / 'artifacts/understanding/radar-threshold-sensitivity.json'
PROFILE = ROOT / 'data/rules/kards-v219.json'
NINTH_TIERS = (2, 4, 6, 8)


def _profile():
    profile = json.loads(PROFILE.read_text(encoding='utf-8'))
    return {'catalog_version': profile.get('catalog_version'),
            'catalog_sha256': profile.get('catalog_sha256'),
            'game_version': profile.get('game_version')}


def _readings(catalog, deck, name, tiers=None):
    kwargs = {'tiers': tiers} if tiers else {}
    return {axis['axis']: axis['score']
            for axis in radar(catalog, deck, 'standard', label=name, **kwargs)['axes']}


def build():
    old = json.loads(RECEIPT.read_text(encoding='utf-8'))
    catalog = Catalog()
    decks = [{'name': row['name'], 'deck': catalog.parse(row['code'])} for row in old['decks']]
    fresh = threshold_sensitivity(catalog, decks)

    deltas = []
    for row in old['decks']:
        name = row['name']
        before = old.get('baseline', {}).get(name) or {}
        after = fresh['baseline'].get(name) or {}
        changed = {axis: {'old': before.get(axis), 'new': after.get(axis)}
                   for axis in after if before.get(axis) != after.get(axis)}
        raw_before = old.get('raw_counts', {}).get(name) or {}
        raw_after = fresh['raw_counts'].get(name) or {}
        raw_changed = {axis: {'old': raw_before.get(axis), 'new': raw_after.get(axis)}
                       for axis in raw_after if raw_before.get(axis) != raw_after.get(axis)}
        if changed or raw_changed:
            deltas.append({'deck': name, 'levels': changed, 'raw_counts': raw_changed})

    observable = []
    for row in decks:
        default = _readings(catalog, row['deck'], row['name'])
        relaxed = _readings(catalog, row['deck'], row['name'], NINTH_TIERS)
        for axis in LEVEL_TIER_AXES:
            if default[axis] != relaxed[axis]:
                observable.append({'deck': row['name'], 'axis': axis,
                                   'at_tiers_2_4_6_9': default[axis],
                                   'at_tiers_2_4_6_8': relaxed[axis]})

    receipt = {
        'schema_version': 2,
        'kind': old.get('kind', 'radar_threshold_sensitivity'),
        'analyzed_file': old.get('analyzed_file', 'tools/mvp/radar.py'),
        'tier_tables': {'LEVEL_TIERS': list(LEVEL_TIERS),
                        'RESILIENCE_TIERS': list(RESILIENCE_TIERS)},
        'tier_axes': old.get('tier_axes'),
        'structural_axes': old.get('structural_axes'),
        'deltas': old.get('deltas'),
        'code_notes': old.get('code_notes'),
        'scale': old.get('scale'),
        'decks': old['decks'],
        'baseline': fresh['baseline'],
        'raw_counts': fresh['raw_counts'],
        'sweeps': fresh['sweeps'],
        'stability': fresh['stability'],
        'sensitivity_summary': old.get('sensitivity_summary'),
        'equivalence_evidence': old.get('equivalence_evidence'),
        'scope': old.get('scope'),
        'recorded_at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'data_source': _profile(),
        'recorded_by': 'tools/mvp/radar_receipt.py --record',
        'deltas_vs_previous': deltas,
        'ninth_tier_observable': observable,
        'note': ('2026-10-26 重录：缓存自 2026-10-06（218 数据）；2026-10-25 升级到 219 后 '
                 'test_radar 的回执一致性断言失败（算法/锚点组仍通过），判定为回执陈旧而非算法回归。'
                 '本次用当前数据重算 baseline/raw_counts/sweeps/stability，差异逐 deck 记录在 deltas_vs_previous；'
                 'ninth_tier_observable 记录 9 档与 8 档之间真实变化，供"第 9 档是否承重"的断言使用。'
                 '重录本身不修改 radar.py 的算法与档位表。'),
        'limits': ['重录只保证"回执与当前实现一致"，不证明九轴分数本身是强度或胜率',
                   'deltas_vs_previous 逐条列出但未逐条人工裁定"每一处变化都合理"（差异来源＝219 卡池升级）',
                   '第九档承重性现在只对括号里列出的 (deck, axis) 成立；若为 0 条则说明当前数据下观察不到'],
    }
    return old, fresh, receipt


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--record', action='store_true')
    args = parser.parse_args(argv)
    old, fresh, receipt = build()
    if args.record:
        RECEIPT.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'recorded': args.record,
                      'old_decks': len(old.get('baseline') or {}),
                      'new_decks': len(fresh['baseline']),
                      'changed_decks': len(receipt['deltas_vs_previous']),
                      'ninth_tier_observable': receipt['ninth_tier_observable'],
                      'catalog_version': receipt['data_source']['catalog_version']},
                     ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
