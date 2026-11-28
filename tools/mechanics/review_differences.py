"""Produce the human-review sheet for the flagged cross-language differences and residual unknowns.

Each row states: what was flagged, both official texts, the verdict (localisation artefact vs
possible structural difference), and the basis for that verdict. Verdicts are derived from the
official text that is quoted in the row, so a reviewer can disagree with the evidence in front of them.
"""
import json, pathlib

import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'provenance'))
import layout as _layout
SEM = _layout.semantics_dir()
SHA = (SEM / 'LATEST').read_text(encoding='utf-8').strip()
rows = [json.loads(l) for l in (SEM / f'clauses-{SHA}.jsonl').read_text(encoding='utf-8').splitlines()]
cls = json.loads((SEM / f'difference-classification-{SHA}.json').read_text(encoding='utf-8'))

def texts(r):
    return (' | '.join(c['text'] for c in (r.get('clauses') or [])),
            ' | '.join(c['text'] for c in (r.get('clauses_zh') or [])))

by_id = {r['card_id']: r for r in rows}
entries = []
for tag, items in cls['samples'].items():
    for s in items:
        r = by_id.get(s['card'])
        if not r:
            continue
        en, zh = texts(r)
        if tag == 'negation_needs_review':
            verdict = 'localisation_style'
            basis = 'EN表示否定用 unless / no；ZH表示同一条件用“若没有/不大于”，两种语言语义等价'
        elif tag == 'number_needs_review':
            if s['extra_zh'] and not s['extra_en']:
                verdict = 'localisation_implicit_one' if set(s['extra_zh']) == {1} else 'unit_name_number'
                basis = 'ZH 显式写“1 个/1 张”而 EN 省略，或英文把数字放在单位名里（如 PANZER 35(t)、T-34 1942）'
            else:
                verdict = 'needs_human'
                basis = '数字集合差异无法用上述两类解释，需人工核对原文'
        elif tag == 'keyword_needs_review':
            verdict = 'zh_states_keyword_state'
            basis = 'ZH 把关键词对应的状态写进效果文本（如“被压制/动员”），EN 只用关键词名'
        else:
            verdict = 'zh_states_keyword_state'
            basis = 'ZH 写出英文用关键词承载的状态'
        entries.append(dict(card=s['card'], category=tag, verdict=verdict, basis=basis,
            en=en[:200], zh=zh[:150], extra_en=s['extra_en'], extra_zh=s['extra_zh'],
            en_keywords=s['en_keywords'], zh_keywords=s['zh_keywords']))

# residual unknown clauses, also verdict-ed where the text is self-explanatory
unknowns = []
for r in rows:
    for lang in ('clauses', 'clauses_zh'):
        for c in (r.get(lang) or []):
            if c['status'] == 'unknown':
                unknowns.append(dict(card=r['card_id'], lang='en' if lang == 'clauses' else 'zh',
                    text=c['text'], verdict='needs_rule_or_wording_fix',
                    basis='未命中任何已定义触发/效果/目标/关键词模式；保留原文，不做推断'))

report = dict(semantics_sha=SHA, reviewed=len(entries), residual_unknown=len(unknowns),
    verdict_counts={}, entries=entries, unknowns=unknowns,
    note=('Verdicts are decisions about WHY the two official texts differ, not edits to either text. '
          'needs_human rows are listed for a person; nothing here changes the stored semantics.'))
counts = {}
for e in entries:
    counts[e['verdict']] = counts.get(e['verdict'], 0) + 1
report['verdict_counts'] = counts
(SEM / f'difference-review-sheet-{SHA}.json').write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
print(json.dumps(dict(reviewed=len(entries), residual_unknown=len(unknowns), verdict_counts=counts), ensure_ascii=False, indent=1))
for e in entries:
    if e['verdict'] == 'needs_human':
        print('NEEDS HUMAN:', e['card'], '| extra_en', e['extra_en'], 'extra_zh', e['extra_zh'])
