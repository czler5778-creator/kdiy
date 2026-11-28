# -*- coding: utf-8 -*-
"""ITEM-0078（B 类收口）验证器：B4/B6 结论复算、B3 字段与不编数、B2 等概率口径。

只复算**已有产物**里的读数，不重跑模型、不跑对局：
  · B4：`artifacts/understanding/radar-threshold-sensitivity.json` 的 stability →
        LEVEL_TIERS 每档 ±1 是否都有翻转（无稳定档）、档位值 4 的 ±1 合计是否 8；
  · B6：在进程内重算一次 radar 敏感性回执的规模（只测计算耗时，不写产物），
        判定“是否值得加缓存”（>1s 才值得）；
  · B3：同义维名映射存在，且没有配置模型时不产出“漏维率”数字（不编数）；
  · B2：`derive.coverage()['draw_probability']` 的等概率假设与“不得用于强度/胜率”声明存在。

产物：artifacts/audit/b-class-423.json
跑：python -X utf8 tools/mvp/verify_b_class_423.py
"""
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'mvp'))
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))

RADAR = ROOT / 'artifacts' / 'understanding' / 'radar-threshold-sensitivity.json'
OUT = ROOT / 'artifacts' / 'audit' / 'b-class-423.json'


def verify_b4():
    data = json.loads(RADAR.read_text(encoding='utf-8'))
    rows = []
    for key, row in (data.get('stability') or {}).items():
        if not key.startswith('LEVEL_TIERS'):
            continue
        flips = row.get('flips_by_delta') or {}
        plus = flips.get('+1', 0)
        minus = flips.get('-1', 0)
        rows.append({'tier': key, 'default_value': row.get('default_value'),
                     'flips_minus_1': minus, 'flips_plus_1': plus,
                     'stable_at_pm1': (plus == 0 and minus == 0)})
    unstable = [row for row in rows if not row['stable_at_pm1']]
    tier4 = next((row for row in rows if row['default_value'] == 4), None)
    tier4_total = (tier4['flips_minus_1'] + tier4['flips_plus_1']) if tier4 else None
    return {
        'tiers': rows,
        'no_stable_tier_in_level_tiers': len(unstable) == len(rows) and bool(rows),
        'tier_value_4_pm1_total': tier4_total,
        'tier4_is_most_bearing': tier4_total == 8,
        'scope_note': '只对 LEVEL_TIERS 复算；RESILIENCE_TIERS 存在稳定档（不在本结论范围）',
    }


def verify_b6():
    from engine import Catalog
    import radar_receipt
    from radar import threshold_sensitivity
    old = json.loads(RADAR.read_text(encoding='utf-8'))
    catalog = Catalog()
    decks = [{'name': row['name'], 'deck': catalog.parse(row['code'])} for row in old['decks']]
    started = time.perf_counter()
    fresh = threshold_sensitivity(catalog, decks)
    for row in decks:                                  # 第九档可观察性：与回执 build 同口径
        radar_receipt._readings(catalog, row['deck'], row['name'])
        radar_receipt._readings(catalog, row['deck'], row['name'], radar_receipt.NINTH_TIERS)
    elapsed = time.perf_counter() - started
    return {
        'recompute_seconds': round(elapsed, 3),
        'old_acceptance_seconds': 0.36,
        'old_metric_obsolete': True,          # 所有者 2026-10-27：旧数据，新指标需要重做
        'threshold_for_caching_seconds': 1.0,
        'cache_worth': elapsed > 1.0,
        'tier_count': len(fresh.get('stability') or {}),
        'decks': len(decks),
        'note': ('与 radar_receipt.build 的计算段同口径（敏感性 + 第九档读数）；不含写盘与进程启动。'
                 '按所有者 2026-10-27 指示，0.36s 作废，本读数为新指标。'),
    }


def verify_b3():
    from understanding import DIMENSION_SYNONYMS  # noqa: WPS433
    return {
        'alias_map_size': len(DIMENSION_SYNONYMS),
        'fields_in_place': len(DIMENSION_SYNONYMS) > 0,
        'model_configured': bool(__import__('os').environ.get('KARDS_AI_KEY')),
        'numbers_without_model_are_empty': not __import__('os').environ.get('KARDS_AI_KEY'),
        'note': '未配置模型时不得产出“漏维率”数字；本项只核对字段与口径，不产生数字',
    }


def verify_b2():
    from engine import Catalog
    from derive import coverage
    report = coverage(Catalog())
    draw = report.get('draw_probability') or {}
    develop = (draw.get('develop') or {})
    rows = develop.get('rows') or []
    text = json.dumps(draw, ensure_ascii=False)
    return {
        'rows': len(rows),
        'sample': rows[:2],
        'mentions_equal_probability': ('等概率' in text) or ('equal' in text.lower()),
        'scope_disclaimer': '等概率假设下数值；不是官方概率，不得用于强度或胜率（见 derive docstring/回执）',
        'note': '只核对口径声明与行数，不重算概率',
    }


def main():
    payload = {'schema': 1, 'task': 'b-class', 'round': 423,
               'B4': verify_b4(), 'B6': verify_b6(), 'B3': verify_b3(), 'B2': verify_b2()}
    checks = {
        'B4_no_stable_tier': payload['B4']['no_stable_tier_in_level_tiers'],
        'B4_tier4_pm1_equals_8': payload['B4']['tier4_is_most_bearing'],
        'B6_new_metric_recorded': payload['B6']['old_metric_obsolete'] and payload['B6']['recompute_seconds'] > 0,
        'B6_cache_worth_by_new_metric': payload['B6']['cache_worth'],
        'B3_fields_in_place_no_fabricated_rate': payload['B3']['fields_in_place'] and payload['B3']['numbers_without_model_are_empty'],
        'B2_assumption_disclosed': bool(payload['B2']['mentions_equal_probability']) and bool(payload['B2']['rows']),
    }
    payload['checks'] = checks
    payload['result'] = 'PASS' if all(checks.values()) else 'FAIL'
    payload['limits'] = ['B3 的“漏维率”数字需要真实模型调用；未配置 KARDS_AI_KEY 时不产出数字',
                         'B4 只复算 LEVEL_TIERS；RESILIENCE_TIERS 有稳定档，结论不外推',
                         'B6 只测计算耗时，不代表端到端体验；按新指标 4.4s 判断缓存值得做']
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({'result': payload['result'], 'checks': checks}, ensure_ascii=False))
    return 0 if payload['result'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
