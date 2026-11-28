"""**易胜卡探测**（goal 轮 114）：unmatched 里"每个子句都能单独编译"的卡 ⇒ 只差整句复合模板。

判据：把牌文按「。」切句，逐句 `compile_effect`；全部子句都有模板（且不含触发器前缀）⇒ 候选。
产物：`artifacts/sim/full-pool-20261016/compound-candidates.json`
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))

from facts import CardFacts            # noqa: E402
from effect_lang import compile_effect  # noqa: E402

OUT = ROOT / 'artifacts/sim/full-pool-20261016/compound-candidates.json'


def clauses_of(text):
    parts = [part.strip() for part in re.split(r'[。\n]', text) if part.strip()]
    return [part + '。' for part in parts]


def main():
    facts = CardFacts()
    rows = []
    for cid in facts.catalog.cards:
        card = facts.get(cid)
        text = (card.get('effect') or '').strip()
        if not text:
            continue
        if compile_effect(text, card.get('type')) is not None:
            continue                                   # 整卡已编译 ⇒ 不是候选
        clauses = clauses_of(text)
        if len(clauses) < 2:
            continue                                   # 单句 unmatched ⇒ 不是"复合"问题
        compiled = [compile_effect(clause, card.get('type')) for clause in clauses]
        names = [(item or {}).get('name') for item in compiled]
        if any(name is None for name in names):
            continue                                   # 有子句无模板 ⇒ 不是易胜
        if any((item or {}).get('requires_target') for item in compiled):
            continue                                   # 需要选靶 ⇒ 较难（需 target 透传口径）
        rows.append({'card_id': cid, 'type': card.get('type'), 'clauses': clauses,
                     'templates': names, 'zh': text})
    payload = {'total': len(rows), 'cards': rows,
               'basis': '整卡未编译，但按「。」切句后**每句都有模板**且都不需要选靶 ⇒ 只差整句复合模板'}
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    print('易胜候选:', len(rows))
    for row in rows[:20]:
        print('%-24s %-9s %s' % (row['card_id'], row['type'], ' + '.join(row['templates'])))
    print('产物:', OUT.name)


if __name__ == '__main__':
    main()
