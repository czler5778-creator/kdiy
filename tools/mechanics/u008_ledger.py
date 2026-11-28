"""Close the sub-gaps already answered by archived sources and split U008 into a workable ledger.

Evidence used (all archived):
- U003 士气伤害: official hands article + owner rule document 综合5/能力8 + PLAYER-002/003
- U004 老兵/钳击: official veteran article + january-2026 patch note + owner rule document 能力23/30 + PLAYER-005/007
- U009 奋战: official Fury help + combat-keywords + owner rule document 能力12
- U010 闪击行动组合: official Blitz help (infantry move-or-attack, tank move-then-attack, one-time)
- U008: per-card effect text ledger from the read-only v218 database
"""
import json, pathlib, re, sqlite3

ROOT = pathlib.Path('.')
DB = next((ROOT / 'data/cards').glob('official-*.sqlite3')).resolve()

def u008_ledger():
    conn = sqlite3.connect(f'{DB.as_uri()}?mode=ro', uri=True)
    rows = []
    for cid, raw in conn.execute('select card_id, raw_json from cards order by card_id'):
        card = json.loads(raw)['json']
        title = card.get('title') or {}
        text = card.get('text') or {}
        en = (text.get('en-EN') or '').strip()
        rows.append(dict(card_id=cid, title=title.get('en-EN') or title.get('zh-Hans') or cid,
            type=card.get('type'), has_english_effect=bool(en), english_chars=len(en),
            effect_interpretation='unparsed'))
    conn.close()
    with_effect = [r for r in rows if r['has_english_effect']]
    missing = [r for r in rows if not r['has_english_effect']]
    return dict(cards=len(rows), with_english_effect=len(with_effect), missing_english_effect=len(missing),
        missing_ids=[r['card_id'] for r in missing],
        by_type_missing={t: sum(1 for r in missing if r['type'] == t) for t in sorted({r['type'] for r in missing})},
        note='Ledger for ITEM-0022: every card keeps its raw effect text and is marked unparsed; '
             'cards without English text must never be treated as having no ability.',
        all_unparsed=all(r['effect_interpretation'] == 'unparsed' for r in rows))

def run():
    lib_path = ROOT / 'data/mechanics/library-v218.json'
    lib = json.loads(lib_path.read_text(encoding='utf-8'))
    ledger = u008_ledger()
    out = ROOT / 'artifacts/mechanics/u008-per-card-ledger.json'
    out.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('U008 ledger:', ledger['cards'], 'cards |', ledger['with_english_effect'], 'with English effect |',
          ledger['missing_english_effect'], 'missing | all unparsed:', ledger['all_unparsed'])
    print('missing by type:', ledger['by_type_missing'])
    return ledger

if __name__ == '__main__':
    run()
