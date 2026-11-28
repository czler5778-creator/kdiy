"""Contextual evaluation regressions; synthetic probes are not real card evidence."""
import copy
import json
from pathlib import Path
import feedback as f
from card_evaluator import Evaluator, RUBRIC


def run():
    c = f.Catalog(); case = f.load_case('item0009-owner_confirmed'); deck = case['before']
    evaluator = Evaluator(c); checks = []
    ids = ['1_infantry_regiment', '22_infantry_regiment', '27_fsiliers', '36_kradschtzen',
           '102_grenadier', '18_infantry_regiment', '30_infantry_regiment']
    reports = {s: evaluator.rank(ids, s, deck) for s in ('aggro', 'tempo', 'control')}
    assert evaluator.features('27_fsiliers')['attack'] == 2 and evaluator.features('27_fsiliers')['defense'] == 4
    assert evaluator.features('1_infantry_regiment')['cost'] == 1
    checks.append('Official captured stats used; two saved model fact errors cannot overwrite them')
    scores = {s: {x['card_id']: x for x in reports[s]} for s in reports}
    assert scores['aggro']['36_kradschtzen']['score'] > scores['aggro']['27_fsiliers']['score']
    assert scores['control']['27_fsiliers']['score'] > scores['control']['36_kradschtzen']['score']
    checks.append('Same deck changes relative ranking under frontline versus resource weights')
    assert all(not scores['aggro'][i]['add_slot_precheck']['eligible'] for i in ids[-3:])
    checks.append('Three owner one-cost preferences already at copy cap; ranking never authorizes extra copies')
    resource_deck = copy.deepcopy(deck)
    resource_deck['cards'] = [{'card_id':'1_infantry_regiment','count':4}, {'card_id':'102_grenadier','count':4}]
    reduced = evaluator.evaluate('27_fsiliers','control',resource_deck)
    role = lambda x, name: next(v['value'] for v in x['components'] if v['dimension'] == 'role:'+name)
    assert role(reduced,'discount') == 0 and role(scores['control']['27_fsiliers'],'discount') > 0
    checks.append('Minimum-one reduction has no benefit when the entire beneficiary pool costs one')
    no_front = {'main':'Germany','ally':None,'hq':deck['hq'], 'cards':[]}
    assert role(evaluator.evaluate('36_kradschtzen','aggro',no_front),'frontline_buff') == 0
    checks.append('No frontline beneficiary means no frontline support credit')
    custom = json.loads((f.ROOT/'data/quality/plans/order-resource-loop.json').read_text(encoding='utf-8'))
    custom_eval = Evaluator(c,custom)
    assert custom_eval.evaluate(ids[0], 'any-new-archetype',deck)['plan']['id'] == custom['id']
    checks.append('Arbitrary plan identity accepted; archetype labels are not an enum requirement')
    order_id = next(i for i, x in c.cards.items() if x['type'] == 'order' and x['collectible'])
    order = evaluator.evaluate(order_id,'control',deck)
    assert not any(x['dimension']=='body' for x in order['components'])
    checks.append('Orders do not receive fictitious attack/defense body scores')
    # Artificial text tests exercise extension only; never saved as official card records.
    synthetic = Evaluator(c,custom)
    synthetic.release = copy.deepcopy(synthetic.release)
    synthetic.release['cards'][order_id]['json'].setdefault('text', {})['en-EN'] = 'Return a random order to your hand.'
    assert 'order_recovery' in synthetic.features(order_id)['roles']
    checks.append('New user-defined effect role matched with original text evidence')
    synthetic.release['cards'][ids[0]]['json']['attack'] = None
    missing = synthetic.evaluate(ids[0],'custom',deck)
    assert missing['unknown'] and not any(x['dimension']=='body' for x in missing['components'])
    checks.append('Missing unit stat remains unknown, no zero filling')
    bad = copy.deepcopy(custom); bad['weights']['attack'] = float('nan')
    try: Evaluator(c,bad)
    except ValueError: pass
    else: raise AssertionError('NaN weight accepted')
    checks.append('Invalid plan weight rejected')
    art = f.ROOT/'artifacts/item-0015'
    (art/'strategy-comparison.json').write_text(json.dumps(reports,ensure_ascii=False,indent=2),encoding='utf-8')
    result = {'result':'PASS','assertion_count':len(checks),'assertions':checks,
              'evaluation_kind':'autonomous_heuristic_not_human',
              'scope':'Snapshot facts and contextual ranking; no exhaustive semantics, battle simulation or win rate',
              'hashes':{p.relative_to(f.ROOT).as_posix():f.file_hash(p) for p in
                        [Path(__file__), Path(__file__).with_name('card_evaluator.py'), RUBRIC, art/'strategy-comparison.json']+
                        sorted((f.ROOT/'data/quality/plans').glob('*.json'))}}
    (art/'card-evaluator-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__': run()
