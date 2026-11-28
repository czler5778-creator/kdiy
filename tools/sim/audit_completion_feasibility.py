"""只读生成当前缺口逐卡清单和2/3小时所需吞吐；不预测未测得的吞吐。

历史分类汇总及样本不能证明逐卡分类或可执行收益。
跑：python -X utf8 tools/sim/audit_completion_feasibility.py --json <新证据路径>
"""
import argparse
import hashlib
import json
from pathlib import Path

from facts import CardFacts
import effect_lang
from receipt_execution_coverage import audit

ROOT = Path(__file__).resolve().parents[2]


def build_report():
    facts = CardFacts()
    coverage = effect_lang.coverage_multi(facts)
    execution = audit(facts)
    history_path = ROOT / 'artifacts/sim/tail-classification.json'
    raw = history_path.read_bytes()
    history = json.loads(raw)
    samples = {}
    for bucket in history['buckets']:
        for card in bucket.get('sample', []):
            samples.setdefault(card, []).append(bucket['label'])
    gaps = []
    for card_id in sorted(facts.catalog.cards):
        row = facts.get(card_id)
        text = row.get('effect') or ''
        if not text.strip():
            continue
        found = effect_lang.compile_all(text)
        unmatched = not found or all(i['name'] == 'choice' and not i['branches'] for i in found)
        if not unmatched and effect_lang.semantics_complete(text, row.get('type')):
            continue
        gaps.append({'card_id': card_id, 'name': row['name'], 'effect': text,
                     'type': row['type'], 'compiler_state': 'unmatched' if unmatched else 'partial',
                     'historical_sample_labels': samples.get(card_id, []),
                     'classification_verified': False})
    assert len(gaps) == coverage['partial'] + coverage['unmatched']
    assert len({row['card_id'] for row in gaps}) == len(gaps)
    states = execution['by_state']
    wiring_gap = sum(states.get(k, 0) for k in ('触发已归类但未接线', '触发未知',
                                               '授予已解析但无消费者（空头）'))
    return {'item': 'ITEM-0091', 'officially_verified': False,
            'compile': {k: coverage[k] for k in ('cards_with_text', 'complete', 'partial', 'unmatched')},
            'compile_gap': len(gaps), 'wiring_gap': wiring_gap,
            'wiring_known_trigger': states.get('触发已归类但未接线', 0),
            'wiring_unknown_trigger': states.get('触发未知', 0),
            'historical_classification': {
                'path': str(history_path.relative_to(ROOT)), 'sha256': hashlib.sha256(raw).hexdigest(),
                'claimed_cards': history['unmatched'],
                'bucket_sum': sum(b['cards'] for b in history['buckets']),
                'unique_sample_ids': len(samples),
                'has_full_per_card_mapping': False,
                'conclusion': '只有汇总与样本；不能证明逐张分类无遗漏或194张均可加宽'},
            'required_net_cards_per_hour': {
                str(hours): {'compiler': round(len(gaps) / hours, 2),
                             'wiring': round(wiring_gap / hours, 2)} for hours in (2, 3)},
            'rate_note': '两类卡可能重叠，不相加；速率未扣除验证/修复/来源调查时间，是必要条件而非工期预测。',
            'measured_delivery_rate': None,
            'forecast_2_to_3_hours_supported': False,
            'next_experiment': '按共享机制挑一整桶，记录开始结束时间、逐卡行为正反例和全量结果；以净完成卡数/总耗时评估吞吐，再估剩余工作。',
            'compile_gap_rows': gaps}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--json', required=True)
    args = parser.parse_args()
    report = build_report()
    Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if k != 'compile_gap_rows'}, ensure_ascii=False))


if __name__ == '__main__':
    main()
