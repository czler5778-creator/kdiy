"""死亡牌文回执：冻结五卡子规则 ＋ 第十八批的**自身亡计子句**执行计划。

跑：python -X utf8 tools/sim/receipt_death_coverage.py --write

两个读数**必须分开**：
  · `supported_death_subrule_cards`＝第十七批以前的冻结逐牌子规则（5 张，整句精确匹配）；
  · `self_death_executable_cards`＝第十八批亡计子句分发层实际可执行的卡数。
后者仍只是"这条亡计子句可执行"，**不代表整张牌或死亡触发队列完整**：授予型、观察者型、
条件型、缩放型亡计都还在 remaining 里，逐条列出拒绝原因。
"""
import pathlib
import json
import argparse
from collections import Counter

from facts import CardFacts
from death_rules import supported_death_kind
import death_clause

ROOT = pathlib.Path(__file__).resolve().parents[2]


def report():
    facts = CardFacts()
    rows = []
    for cid, card in facts.catalog.cards.items():
        text = card.get('effect') or ''
        if '亡计' not in text:
            continue
        kind = supported_death_kind(cid, text)
        category = ('抽牌' if '抽' in text else '生成' if '加入' in text or '召唤' in text
                    else '伤害' if '伤害' in text else '面板' if '+' in text else '其他')
        plan = death_clause.death_plan(cid, text)
        refusal = plan['refusal']
        rows.append({'card_id': cid, 'name': card.get('name'), 'text': text,
                     'supported_subrule': kind,
                     'self_death_executable': plan['supported'],
                     'self_death_no_clause': plan['no_self_clause'],
                     'self_death_refusal': refusal if isinstance(refusal, str)
                                           else (refusal or {}).get('reason'),
                     'self_death_steps': plan['steps'],
                     'requires_deck_context': kind == 'draw' or any(
                         step['template'] in ('draw', 'draw_named') for step in plan['steps']),
                     'mention_category': category})
    frozen = [r for r in rows if r['supported_subrule']]
    executable = [r for r in rows if r['self_death_executable']]
    no_clause = [r for r in rows if r['self_death_no_clause']]
    refused = [r for r in rows if not r['self_death_executable'] and not r['self_death_no_clause']]
    return {'item': 'ITEM-0091',
            'batch': 18,
            'cards_mentioning_death_keyword': len(rows),
            'supported_death_subrule_cards': len(frozen),
            'self_death_executable_cards': len(executable),
            'self_death_no_clause_cards': len(no_clause),
            'self_death_refused_cards': len(refused),
            'self_death_refusal_reasons': dict(Counter(r['self_death_refusal'] for r in refused)),
            'remaining_after_self_death_execution': len(rows) - len(executable),
            'remaining_mention_cards': len(rows) - len(frozen),
            'counts_by_mention_category': dict(Counter(r['mention_category'] for r in rows)),
            'officially_verified': False,
            'full_card_implementation_proven': False,
            'scope': '提及亡计包括自身亡计、授予及观察者。supported_subrule_cards＝冻结逐牌子规则'
                     '（第十七批）；self_death_executable_cards＝第十八批自身亡计子句可执行；'
                     '两者都不是整卡实现，也不代表死亡触发队列/观察者完整',
            'evidence': 'artifacts/sim/death-clause.json（逐卡可执行/拒绝明细与自检）',
            'rows': rows}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    result = report()
    if args.write:
        (ROOT / 'artifacts/sim/death-coverage.json').write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print({k: v for k, v in result.items() if k != 'rows'})
