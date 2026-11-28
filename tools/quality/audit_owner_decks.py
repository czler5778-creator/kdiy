"""Audit owner reference codes without guessing their original version or mode."""
import json
import feedback as f

SOURCE = f.ROOT/'data/quality/owner-reference-decks-2026-10-02.json'
SOURCES = [SOURCE, f.ROOT/'data/quality/owner-reference-deck-11-2026-10-02.json']


def lowest_orders(catalog, deck, known_in_hand=None):
    orders=[]; unknown=[]
    for entry in deck['cards']:
        card=catalog.cards[entry['card_id']]
        count=entry['count']-(known_in_hand or {}).get(entry['card_id'],0)
        if count<0: raise ValueError('Known hand count exceeds original copies')
        if card['type']!='order' or count==0: continue
        if type(card['cost']) is not int: unknown.append(entry['card_id']); continue
        orders.append({'card_id':entry['card_id'],'name':card['name'],'count':count,'cost':card['cost']})
    minimum=min((x['cost'] for x in orders),default=None)
    candidates=[x for x in orders if x['cost']==minimum]
    return {'minimum_cost':minimum,'candidates':candidates,'unknown_costs':unknown,
            'guaranteed_war_machine':not unknown and bool(candidates) and all(x['card_id']=='the_war_machine' for x in candidates),
            'scope':'Original captured deck minus explicitly known hand copies; no shuffle, draws, cost changes or generated orders simulated; tie-selection distribution unknown'}


def run():
    catalog = f.Catalog(); rows = []
    items = [(source,item) for source in SOURCES for item in f.read(source)['decks']]
    for source,item in items:
        row = {**item, 'source_sha256':f.file_hash(source), 'source_path':source.relative_to(f.ROOT).as_posix(), 'owner_version':None, 'owner_mode':None}
        try:
            deck = catalog.parse(item['code'])
            checks = {mode:f.validate({'game_version':218,'mode':mode,'deck':deck,'constraints':{}},catalog.profile)
                      for mode in ('standard','classic')}
            row.update(deck=deck, local_checks=checks,
                       cards=[{'count':e['count'],**catalog.cards[e['card_id']]} for e in deck['cards']],
                       parse_status='pass')
            if any(e['card_id']=='2nd_west_africa' for e in deck['cards']):
                row['lowest_order_candidates']=lowest_orders(catalog,deck)
                if any(e['card_id']=='the_war_machine' for e in deck['cards']):
                    row['war_machine_one_in_hand']=lowest_orders(catalog,deck,{'the_war_machine':1})
        except ValueError as error:
            tokens = [group[i:i+2] for group in item['code'].split('|')[1].split(';') for i in range(0,len(group),2)]
            row.update(parse_status='unresolved', error=str(error),
                       unknown_import_ids=sorted(set(tokens)-set(catalog.imports)))
        rows.append(row)
    result = {'source':str(SOURCE.relative_to(f.ROOT)), 'tested_game_version':218,
              'local_release':catalog.release_id,
              'owner_version_known':False, 'owner_mode_known':False,'decks':rows,
              'scope':'Local snapshot decode/legality; not confirmation of latest mode, strategy or strength'}
    art = f.ROOT/'artifacts/item-0015'; art.mkdir(exist_ok=True)
    (art/'owner-deck-audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps([{'name':r['name'],'parse':r['parse_status'],
                      'standard':r.get('local_checks',{}).get('standard',{}).get('status'),
                      'unknown_ids':r.get('unknown_import_ids',[])} for r in rows],ensure_ascii=False,indent=2))
    return result


if __name__=='__main__': run()
