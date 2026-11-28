"""**未编译子句形状频次**（goal 轮 114）：unmatched 卡里"没有模板的子句"按形状聚类，
找出"一个模板能解锁最多卡"的施工优先级。

产物：`artifacts/sim/full-pool-20261016/clause-gap-shapes.json`
用法：`python -X utf8 tools/analysis/clause_gap_shapes.py`
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))

from facts import CardFacts            # noqa: E402
from effect_lang import compile_effect  # noqa: E402

OUT = ROOT / 'artifacts/sim/full-pool-20261016/clause-gap-shapes.json'

# 形状归一化：把数字/引号内容/卡名替换成占位，保留结构
NUMBER_RE = re.compile(r'\d+')
QUOTED_RE = re.compile(r'[“"][^”"]+[”"]')
BRACKET_RE = re.compile(r'[（(][^）)]*[）)]')


def shape_of(clause):
    text = BRACKET_RE.sub('（…）', clause)
    text = QUOTED_RE.sub('「…」', text)
    text = NUMBER_RE.sub('N', text)
    return text.strip()


def clauses_of(text):
    """按「。」切句，但**引号内不切**（否则「…。」会被切成半个引号碎片，产生假形状）。"""
    parts, current, depth = [], [], 0
    for char in text:
        if char in '「“"':
            depth = 1
        elif char in '」”"':
            depth = 0
        if char == '。' and depth == 0:
            part = ''.join(current).strip()
            if part:
                parts.append(part + '。')
            current = []
            continue
        if char == '\n' and depth == 0:
            part = ''.join(current).strip()
            if part:
                parts.append(part + '。')
            current = []
            continue
        current.append(char)
    tail = ''.join(current).strip()
    if tail:
        parts.append(tail + '。')
    return parts


def main():
    facts = CardFacts()
    missing = {}            # shape -> {'cards': [...], 'examples': [...]}
    total_clauses = 0
    for cid in facts.catalog.cards:
        card = facts.get(cid)
        text = (card.get('effect') or '').strip()
        if not text or compile_effect(text, card.get('type')) is not None:
            continue
        for clause in clauses_of(text):
            total_clauses += 1
            if compile_effect(clause, card.get('type')) is not None:
                continue
            shape = shape_of(clause)
            entry = missing.setdefault(shape, {'cards': [], 'examples': []})
            if cid not in entry['cards']:
                entry['cards'].append(cid)
            if len(entry['examples']) < 3:
                entry['examples'].append(clause)
    ranked = sorted(missing.items(), key=lambda kv: -len(kv[1]['cards']))
    payload = {
        'total_missing_clauses': total_clauses,
        'distinct_shapes': len(ranked),
        'ranking': [{'shape': shape, 'cards': len(entry['cards']),
                      'card_ids': sorted(entry['cards']), 'examples': entry['examples']}
                     for shape, entry in ranked],
        'basis': ('对 unmatched 卡按「。」切句，取 `compile_effect` 为 None 的子句，做形状归一化'
                  '（数字→N、引号内容→「…」、括号内容→（…）），按**覆盖卡数**降序 ⇒ '
                  '"一个模板能解锁多少张"的直接施工优先级'),
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    print('未编译子句总数:', total_clauses, '| 不同形状:', len(ranked))
    for row in payload['ranking'][:15]:
        print('%3d 张  %s' % (row['cards'], row['shape'][:74]))
    print('产物:', OUT.name)


if __name__ == '__main__':
    main()
