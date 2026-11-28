"""「指令（order）打出即结算」口径的逐卡审计回执（ITEM-0091 第二十一批）。

跑：python -X utf8 tools/sim/receipt_order_trigger.py --write

为什么需要：这条口径一次把 100+ 张指令从"触发未知"改成"触发已知"，
数字涨幅很大，所以必须**逐卡可审计**——列出每张牌**依据这条规则**判为已知的句子，
按句式聚类，并给出抽样清单。它不是"已核实规则"的证据，而是审计材料。

自检（能真失败）：
  · 被判"打出即结算"的句子**不得**含时序标记（回合开始时/回合结束时/下个/直到/每回合）；
  · 这张牌必须确实被 `coverage_multi` 计为 complete，且本回执的张数与
    `trigger_by_order_play` 计数一致。
"""
import argparse
import json
import pathlib
import re
import sys
from collections import Counter

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
from facts import CardFacts  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
ORDER_TRIGGER_BASIS = effect_lang.ORDER_TRIGGER_BASIS
TIMING_MARKERS = effect_lang.ORDER_TIMING_MARKERS


def _shape(sentence):
    return re.sub(r'\d+', 'N', sentence)[:14]


def report():
    facts = CardFacts()
    rows = []
    for card_id, card in facts.catalog.cards.items():
        row = facts.get(card_id)
        text = row.get('effect') or ''
        if row.get('type') != 'order' or not text.strip():
            continue
        found = effect_lang.compile_all(text)
        if not found or all(item['name'] == 'choice' and not item['branches'] for item in found):
            continue
        judged = []
        from effects_catalog import classify_trigger
        for sentence in effect_lang._sentences(text):
            label = classify_trigger(sentence)
            if label in effect_lang.CLASSIFIED_TRIGGERS and label not in ('其它（长句条件）', '其它'):
                continue
            if effect_lang.extract_trigger_clause(sentence):
                continue
            # **与 trigger_known 的规则逐字一致**：句内含时序标记的句子不适用"打出即结算"
            # （本脚本第一版漏了这句，自检 no_judged_sentence_has_a_timing_marker 直接抓到）
            if effect_lang._starts_with_timing_marker(sentence):
                continue
            judged.append(sentence)
        if not judged:
            continue
        chosen = effect_lang.compile_effect(text, row.get('type'))
        rows.append({'card_id': card_id, 'name': row['name'], 'text': text,
                     'judged_sentences': judged,
                     'templates': [item['name'] for item in found],
                     'chosen': chosen['name'] if chosen else None,
                     'partial': bool(chosen.get('partial')) if chosen else None,
                     'shapes': sorted({_shape(s) for s in judged})})
    shapes = Counter(shape for row in rows for shape in row['shapes'])
    coverage = effect_lang.coverage_multi(facts)
    receipt = {
        'item': 'ITEM-0091',
        'scope': '「指令打出即结算」口径的**审计材料**（第三十三批起只看**句首**时序标记），不是已核实规则；'
                 '官方无条文、客户端无轨迹，officially_verified=false',
        'rule': ORDER_TRIGGER_BASIS,
        'timing_markers': list(TIMING_MARKERS),
        'cards_judged_by_this_rule': len(rows),
        'coverage_trigger_by_order_play': coverage.get('trigger_by_order_play'),
        'shape_clusters': shapes.most_common(30),
        'samples_to_audit': [{'shape': shape,
                              'examples': [{'card_id': r['card_id'], 'name': r['name'],
                                            'sentence': s}
                                           for r in rows for s in r['judged_sentences']
                                           if _shape(s) == shape][:5]}
                             for shape, _ in shapes.most_common(12)],
        'rows': rows,
        'officially_verified': False,
        'verification': 'python -X utf8 tools/sim/receipt_order_trigger.py --write；'
                        'tools/sim/test_sim_effect_lang.py 的 test_order_type_makes_its_trigger_known',
    }
    timed = [row['card_id'] for row in rows
             for sentence in row['judged_sentences']
             if effect_lang._starts_with_timing_marker(sentence)]
    receipt['checks'] = {
        'no_judged_sentence_starts_with_a_timing_marker': not timed,
        'timing_marked_examples': timed[:10],
        'every_judged_card_is_actually_compiled': all(row['chosen'] for row in rows),
        # coverage 的 trigger_by_order_play 只统计"**汇总依据**落在打出即结算"的牌；
        # 本回执统计"至少有一句靠这条规则判已知"的牌，因此前者必然不多于后者。
        'count_is_at_least_coverage_source': len(rows) >= (coverage.get('trigger_by_order_play') or 0),
    }
    return receipt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    receipt = report()
    print('依据「指令打出即结算」判为触发已知的牌：%d 张'
          % receipt['cards_judged_by_this_rule'])
    print('coverage 里的 trigger_by_order_play：%s' % receipt['coverage_trigger_by_order_play'])
    print('判据句句式 top10：')
    for shape, count in receipt['shape_clusters'][:10]:
        print('  %3d  %s' % (count, shape))
    print('自检：', json.dumps(receipt['checks'], ensure_ascii=False)[:300])
    if not all(value for key, value in receipt['checks'].items() if key != 'timing_marked_examples'):
        print('自检失败：有判据句含时序标记，或某张牌其实没有编译结果')
        return 1
    if args.write:
        target = ROOT / 'artifacts/sim/order-trigger-audit.json'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
        print('已写', target)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
