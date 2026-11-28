"""Controlled A/B: are the AI 修改建议 actually aimed at the deck's main axis and its gaps?

Runs the real provider over the same decks and the same context, changing only the
instruction variant, then scores each suggestion mechanically against program facts
(deck_plan main-axis cards, deck roles, detected gaps). No human judgement is claimed.

Power warning (measured 2026-10-06): each deck yields only 2-5 suggestions and the model
is stochastic, so a single run cannot separate two prompt variants — repeated runs of the
same variant moved gap_address_rate between 0.22 and 0.83. Treat this as a screening tool
for catching a variant that collapses (e.g. returns no suggestions), not as proof that one
wording is better. A real comparison needs many repetitions per variant or human review.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/mvp'))
sys.path.insert(0, str(ROOT / 'tools/deck_rules'))
sys.path.insert(0, str(ROOT / 'tools/provenance'))

from engine import Catalog, validate  # noqa: E402
from models import ModelStore  # noqa: E402
from understanding import analyze  # noqa: E402
from learning import default_store  # noqa: E402
from value_system import context as value_context  # noqa: E402

# Variant names are the ONLY difference between runs; the context is identical.
VARIANTS = {
    'baseline': None,
    'axis_explicit': ('每条建议必须点名它服务的主轴卡牌（用card_id或卡名），并明确写出这条改动是'
                      '"强化主轴"还是"改变主轴"；与主轴无关的单卡调整最多给一条，且必须说明为什么不服务于主轴。'),
    'coupled': ('每条建议都要同时说清三件事，缺一件就不要给：①它动的是哪张已经在这套牌里的牌（给出card_id或卡名）；'
                '②它对应local.strategy.assessment四维里的哪一个缺口或风险；③这条改动是"强化主轴"还是"改变主轴"。'
                '建议最多6条，按对主轴的影响从大到小排列；只说"考虑增加解场"这种没有具体卡位的建议不要给。'),
}
GAP_PATTERNS = {
    '解场': ('解场', '回手', '压制'),
    '资源': ('补牌', '抽牌', '续航', '生成'),
    '启动': ('启动', '来源', '上手', '依赖'),
    '未归轴': ('未归', '无轴', '无关'),
    '曲线': ('费用', '曲线', '卡手', '卸牌'),
}


def post(context, profile, suffix, local, deck, catalog):
    """One real enriched call through the shipped engine, changing only the instruction suffix."""
    from engine import model_call
    from understanding import refine

    def call(ctx, prof, reminder=None):
        return model_call(ctx, prof, reminder=reminder, instruction_suffix=suffix)
    return refine(catalog, local, context, profile, call, deck)


def score(report, deck_facts):
    """Mechanical scoring: does each suggestion point at main-axis cards and named gaps?"""
    plan = report.get('strategy') or {}
    main_cards = set(deck_facts['main_cards'])
    axis_sources = set(deck_facts['sources'])
    axis_payoffs = set(deck_facts['payoffs'])
    gaps = {name for name, hit in deck_facts['gaps'].items() if hit}
    rows = []
    for suggestion in (report.get('ai') or {}).get('suggestions') or []:
        targets = {t['card_id'] for t in suggestion.get('targets') or []}
        text = ' '.join(str(suggestion.get(k) or '') for k in ('action', 'reason', 'expected', 'uncertainty'))
        gap_hits = sorted(name for name, words in GAP_PATTERNS.items() if any(w in text for w in words))
        rows.append({'action': str(suggestion.get('action'))[:80],
                     'targets': sorted(targets),
                     'touches_main_axis': bool(targets & (main_cards | axis_sources | axis_payoffs)),
                     'names_main_axis': bool(targets & main_cards) or any(
                         str(deck_facts['names'].get(i, '')) and str(deck_facts['names'][i]) in text for i in main_cards),
                     'gap_categories': gap_hits,
                     'addresses_detected_gap': bool(set(gap_hits) & gaps),
                     'states_axis_effect': bool(re.search('强化主轴|改变主轴|主轴', text))})
    total = len(rows) or 1
    return {'suggestions': len(rows),
            'axis_reference_rate': round(sum(r['touches_main_axis'] for r in rows) / total, 3),
            'names_main_axis_rate': round(sum(r['names_main_axis'] for r in rows) / total, 3),
            'gap_address_rate': round(sum(r['addresses_detected_gap'] for r in rows) / total, 3),
            'states_axis_effect_rate': round(sum(r['states_axis_effect'] for r in rows) / total, 3),
            'per_suggestion': rows}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--variants', default='baseline,axis_explicit')
    parser.add_argument('--decks', default='德芬车,日波自炸,苏澳控')
    parser.add_argument('--out', default=str(ROOT / 'artifacts/understanding/prompt-ab.json'))
    args = parser.parse_args()
    store = ModelStore(ROOT / 'platform/local/model-profiles.dpapi')
    profile = store.get(store.list()[0]['id'])
    audit = json.loads((ROOT / 'artifacts/item-0015/owner-deck-audit.json').read_text(encoding='utf-8'))
    catalog = Catalog()
    report = {'model': profile['model'], 'variants': {}, 'scope':
              '同一卡组、同一上下文，仅改提示词；评分由程序按主轴卡牌与已测缺口机械判定，不含人评'}
    for name in args.variants.split(','):
        report['variants'][name] = []
    for deck_name in args.decks.split(','):
        row = next(r for r in audit['decks'] if r['name'] == deck_name)
        deck = row['deck']
        check = validate({'game_version': 218, 'mode': 'standard', 'deck': deck, 'constraints': {}}, catalog.profile)
        local = analyze(catalog, deck, 'standard', '给出整体评价与修改建议')
        memory = default_store().retrieve(catalog, deck, 'standard', '给出整体评价与修改建议')
        context = {'task': 'understand', 'goal': '给出整体评价与修改建议', 'mode': 'standard', 'game_version': 218,
                   'cards': [{'count': e['count'], **catalog.cards[e['card_id']]} for e in deck['cards']],
                   'local': local, 'learning_memory': memory}
        context['value_framework'] = value_context(catalog, deck, 'standard', '给出整体评价与修改建议', memory=memory)
        context['deck_plan'] = local['strategy']
        for card in context['cards']:
            facts = catalog.official_details(card['card_id'])
            card.update({key: facts[key] for key in ('attack', 'defense', 'operation_cost')})
        main_name = local['strategy']['main_axis']
        main_axis = next((a for a in local['axes'] if a['name'] == main_name), None)
        facts = {'main_cards': [c['card_id'] for c in (main_axis or {}).get('core', [])],
                 'sources': [c['card_id'] for c in (main_axis or {}).get('support', [])],
                 'payoffs': [c['card_id'] for c in (main_axis or {}).get('core', [])],
                 'names': {c['card_id']: c['name'] for c in catalog.cards.values()},
                 'gaps': {dimension['dimension'].replace('互动与解场准备', '解场').replace('资源与续航', '资源')
                          .replace('启动与主轴可靠性', '启动'): dimension['level'] in ('文本未覆盖', '需要补一侧', '依赖起手', '单轴结构')
                          for dimension in local['strategy']['assessment']['dimensions']}}
        facts['gaps']['未归轴'] = bool(local['strategy']['bridge']['cards'])
        facts['gaps']['曲线'] = local['strategy']['curve']['high_ge5'] >= 4
        for variant in args.variants.split(','):
            started = time.time()
            try:
                result = post(context, profile, VARIANTS[variant], local, deck, catalog)
                entry = {'deck': deck_name, 'variant': variant, 'valid': check['valid'],
                         'ai_keys': sorted((result.get('ai') or {})),
                         'raw_suggestions': len((result.get('ai') or {}).get('suggestions') or []),
                         'latency_s': round(time.time() - started, 2), **score(result, facts)}
            except Exception as error:
                entry = {'deck': deck_name, 'variant': variant, 'error': type(error).__name__ + ': ' + str(error)[:200]}
            report['variants'][variant].append(entry)
            print(json.dumps({k: v for k, v in entry.items() if k != 'per_suggestion'}, ensure_ascii=False))
    summary = {}
    for variant, rows in report['variants'].items():
        ok = [r for r in rows if 'suggestions' in r]
        summary[variant] = {metric: round(sum(r[metric] for r in ok) / len(ok), 3) if ok else None
                            for metric in ('axis_reference_rate', 'names_main_axis_rate', 'gap_address_rate',
                                           'states_axis_effect_rate')}
        summary[variant]['decks_scored'] = len(ok)
    report['summary'] = summary
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print('written:', out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
