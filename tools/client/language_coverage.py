"""Language coverage report for the official online pool (unwraps the API node shape)."""
import json, pathlib

OUT = pathlib.Path('artifacts/client/online-cards')
LANGS = ['en-EN', 'zh-Hans', 'zh-Hant', 'de-DE', 'fr-FR', 'es-ES', 'it-IT', 'ja-JP', 'ko-KR', 'pl-PL', 'pt-BR', 'ru-RU']

def load(sha_file='LATEST'):
    sha = (OUT / sha_file).read_text().strip()
    data = json.loads((OUT / f'online-cards-{sha}.json').read_text(encoding='utf-8'))
    cards = []
    for item in data:
        card = item.get('json') if isinstance(item, dict) and isinstance(item.get('json'), dict) else item
        cards.append(card)
    return sha, cards

def main():
    sha, cards = load()
    rows, per_lang = [], {l: 0 for l in LANGS}
    for c in cards:
        text = c.get('text') or {}
        have = [l for l in LANGS if (text.get(l) or '').strip()]
        for l in have:
            per_lang[l] += 1
        rows.append(dict(id=c.get('id'), type=c.get('type'), set=c.get('set'),
                         languages_with_text=have, text_count=len(have)))
    no_english = [r for r in rows if 'en-EN' not in r['languages_with_text']]
    none_at_all = [r for r in rows if r['text_count'] == 0]
    report = dict(online_sha=sha, cards=len(rows), per_language_with_text=per_lang,
        cards_without_english=len(no_english),
        cards_without_english_but_other_language=sum(1 for r in no_english if r['text_count']),
        cards_without_any_text=len(none_at_all),
        no_english_by_type={t: sum(1 for r in no_english if r['type'] == t) for t in sorted({str(r['type']) for r in no_english})},
        no_english_sample=[dict(id=r['id'], languages=r['languages_with_text']) for r in no_english[:15]],
        cards_without_english_ids=[r['id'] for r in no_english],
        scope='Official online API per-language effect text coverage; scopes the per-card semantics gap.')
    (OUT / f'language-coverage-{sha}.json').write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=1)[:2200])

if __name__ == '__main__':
    main()
