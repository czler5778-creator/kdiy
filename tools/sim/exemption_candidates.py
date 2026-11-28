"""轮 271：**豁免候选清单生成器**（只读）——把剩余未接线卡按"为何没接/该怎么接"分档。

用途（所有者签认豁免清单的前提）：终局口径是「执行尺归零，仅豁免清单除外」，所以必须先有一份
**可核对的候选清单**：每张卡给 ①所属类别 ②证据（牌文／现有模板／实测）③下一动作或豁免理由。

用法：
    python -X utf8 tools/sim/exemption_candidates.py            # 打印汇总 + 写 JSON
    python -X utf8 tools/sim/exemption_candidates.py --json path
"""
import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / 'tools' / 'sim'
sys.path.insert(0, str(SIM))

import receipt_execution_coverage as receipt          # noqa: E402
from facts import CardFacts                            # noqa: E402

OUT = ROOT / 'artifacts' / 'sim' / 'full-pool-20261016' / 'exemption-candidates.json'

# 类别判定（按牌文关键词 → 归类；不猜，只分组）
RULES = (
    ('预报/天气（R53 未建模）', ('预报',)),
    ('转换为单位（R59/R60）', ('转换为 1 个单位', '转换为1个单位', '转换为此单位')),
    ('复制/落点（R57）', ('复制', '复制此牌', '加入你的手牌', '复制一张')),
    ('构筑之外/卡组外（R55）', ('构筑之外', '卡组之外')),
    ('唯一/并列（R56）', ('唯一',)),
    ('算作/兵种并集（R58）', ('算作',)),
    ('多子句/条件中段（需 clause 级执行）', ('若', '如果', '改为')),
    ('触发头缺失（新 head 族）', ('时，', '后，')),
    ('静态/无触发头（可批量）', ()),
)


def classify(text):
    for label, tokens in RULES:
        if tokens and any(token in text for token in tokens):
            return label
    return '静态/无触发头（可批量）'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--json')
    args = parser.parse_args()

    facts = CardFacts()
    report = receipt.audit(facts)
    rows = [row for row in report['rows'] if row['state'] == '触发已归类但未接线']
    buckets = {}
    for row in rows:
        text = (facts.get(row['card_id']).get('effect') or '').strip()
        label = classify(text)
        buckets.setdefault(label, []).append({
            'card_id': row['card_id'],
            'name': row.get('name'),
            'type': facts.get(row['card_id']).get('type'),
            'templates': row.get('templates'),
            'basis': row.get('basis'),
            'text': text})
    print('未接线总数：%d' % len(rows))
    for label in [item[0] for item in RULES]:
        cards = buckets.get(label) or []
        if cards:
            print('  %-34s %3d 张  例: %s' % (label, len(cards),
                                              '、'.join(c['card_id'] for c in cards[:5])))
    payload = {'total': len(rows),
               'buckets': {label: cards for label, cards in buckets.items()},
               'compile': {key: report.get(key) for key in
                           ('compile_complete', 'compile_partial', 'compile_unmatched')}}
    target = pathlib.Path(args.json) if args.json else OUT
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding='utf-8')
    print('JSON →', target)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
