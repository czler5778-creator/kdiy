"""Classify the residual cross-language differences and finish the semantics pass.

The number/keyword差异 are inherent to localisation (EN omits implicit "1", ZH names states
that EN leaves to keywords). Instead of chasing zero, classify every residual difference so a
reviewer can see what is localisation noise and what may be a real structural difference.
"""
import collections, json, pathlib, re

import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'provenance'))
import layout as _layout
SEM = _layout.semantics_dir()
SHA = (SEM / 'LATEST').read_text(encoding='utf-8').strip()
rows = [json.loads(l) for l in (SEM / f'clauses-{SHA}.jsonl').read_text(encoding='utf-8').splitlines()]

def classify(r):
    cl = r['cross_language']
    en = ' | '.join(c['text'] for c in r['clauses'])
    zh = ' | '.join(c['text'] for c in r['clauses_zh'])
    tags = []
    if not cl['numbers_agree']:
        extra_en = [n for n in cl['extra_in_en']]
        extra_zh = [n for n in cl['extra_in_zh']]
        if set(extra_zh) <= {1} and not extra_en:
            tags.append('localisation_implicit_one')      # ZH writes "1 个", EN omits
        elif set(extra_en) <= {1} and not extra_zh:
            tags.append('localisation_implicit_one_en')
        else:
            tags.append('number_needs_review')
    if not cl['keywords_agree']:
        extra_zh = set(cl['zh_keywords']) - set(cl['en_keywords'])
        extra_en = set(cl['en_keywords']) - set(cl['zh_keywords'])
        if extra_zh and not extra_en:
            tags.append('zh_states_keyword_state')        # ZH spells the state, EN relies on the keyword
        else:
            tags.append('keyword_needs_review')
    if not cl['negation_agree']:
        tags.append('negation_needs_review')
    return tags, en, zh

out = collections.Counter()
samples = collections.defaultdict(list)
for r in rows:
    cl = r.get('cross_language')
    if not cl:
        continue
    tags, en, zh = classify(r)
    for t in tags:
        out[t] += 1
        samples[t].append(dict(card=r['card_id'], en=en[:200], zh=zh[:150],
            extra_en=cl.get('extra_in_en'), extra_zh=cl.get('extra_in_zh'),
            en_keywords=cl.get('en_keywords'), zh_keywords=cl.get('zh_keywords')))
report = dict(semantics_sha=SHA, categories=dict(out), samples=dict(samples),  # every flagged card, not a sample
    note=('Residual differences are classified, not hidden: localisation_implicit_one means the ZH text '
          'writes an explicit "1" where EN omits it; zh_states_keyword_state means the ZH text spells out a '
          'state that EN conveys through the keyword name. Items tagged *_needs_review are listed for humans '
          'and are not treated as verified differences.'))
(SEM / f'difference-classification-{SHA}.json').write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
print(json.dumps(dict(categories=dict(out)), ensure_ascii=False, indent=1))
for tag, items in samples.items():
    print('##', tag)
    for s in items[:3]:
        print('   ', s['card'], '| extra_en', s['extra_en'], 'extra_zh', s['extra_zh'])
        print('      EN:', s['en'][:90])
        print('      ZH:', s['zh'][:70])
