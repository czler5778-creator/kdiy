"""Ten real codes and mechanism-plan/hand-flow assertions; not battle validation."""
import contextlib
import io
import json
from pathlib import Path
import feedback as f
from compile_owner_plans import run as compile_plans
from audit_owner_decks import SOURCES
from card_evaluator import Evaluator
from hand_flow import analyze
from store import context, load


def run():
    with contextlib.redirect_stdout(io.StringIO()): paths = compile_plans()
    c = f.Catalog(); audit = f.read(f.ROOT/'artifacts/item-0015/owner-deck-audit.json'); checks=[]
    count=sum(len(f.read(p)['decks']) for p in SOURCES)
    assert len(paths)==count and len({p['reference'] for p in paths})==count
    checks.append(str(count)+' distinct immutable owner reference records and open mechanism plans')
    assert all(r['parse_status']=='pass' and r['local_checks']['standard']['valid'] for r in audit['decks'])
    checks.append('All owner codes decode and pass captured v218 standard rules')
    assert all(c.parse(c.export(r['deck']))==r['deck'] for r in audit['decks'])
    checks.append('All structured decks preserve card IDs and copies through export/import')
    references = {r['id'] for r in context(c.release_id,'standard')['excluded_references']}
    assert all(p['reference'] in references for p in paths)
    assert all(load(f.ROOT/'data/provenance/references',p['reference'])['game_version'] is None for p in paths)
    checks.append('Unknown owner versions/modes/dates stay unknown and are excluded from automatic environment references')
    reports=[]
    for path,row in zip(paths,audit['decks']):
        plan = f.read(f.ROOT/path['plan']); e=Evaluator(c,plan)
        scored=e.rank([x['card_id'] for x in row['deck']['cards']], 'open-plan',row['deck'])
        assert all(x['score'] is not None and x['source']['release']==c.release_id for x in scored)
        assert any(x['interactions'] for x in scored)
        reports.append({'id':row['id'],'name':row['name'],'mechanisms':plan['mechanism_needs'],
                        'resource_plan':plan['resource_plan'],'avoid':plan['avoid'],'evaluation':scored})
    checks.append('All existing decks ranked with mechanism interactions and captured source/plan hashes')
    new=next(r for r in audit['decks'] if r['id']=='us-uk-defensive-ramp')
    pool=new['lowest_order_candidates']['candidates']
    assert {x['card_id']:x['count'] for x in pool}=={'the_war_machine':2,'usaaf':1}
    assert not new['lowest_order_candidates']['guaranteed_war_machine']
    assert {x['card_id']:x['count'] for x in new['war_machine_one_in_hand']['candidates']}=={'the_war_machine':1,'usaaf':1}
    checks.append('Second War Machine copy remains after one enters hand, but USA AF ties at two cost; tutor not guaranteed')
    small=next(x for x in reports if x['id']=='us-uk-board-ramp')
    big=next(x for x in reports if x['id']=='us-uk-defensive-ramp')
    assert small['mechanisms']!=big['mechanisms'] and 'heal' in big['mechanisms']
    checks.append('Defensive large-ramp plan distinguished from board-preserving small-ramp plan')
    empty = next(x for x in reports if x['id']=='us-au-empty-hand')
    assert all(x['hand_flow'] is None for x in empty['evaluation'])
    assert all(not any(z['dimension']=='draw_conflicts_with_empty' for z in x['components']) for x in empty['evaluation'])
    checks.append('Empty-hand plan does not apply unconditional draw penalties or invent a hand-flow trace')
    good={'initial_hand':1,'kredits':4,'events':[
        {'kind':'play','cost':1},{'kind':'empty_check'},{'kind':'draw','count':1},
        {'kind':'play','cost':1},{'kind':'empty_check'},{'kind':'draw','count':1},
        {'kind':'play','cost':1},{'kind':'empty_check'},{'kind':'draw','count':1}]}
    cycle=analyze(**good)
    assert cycle['draw_and_empty_compatible_in_trace'] and cycle['successful_declared_empty_checks']==3
    assert cycle['drawn_cards']==3 and cycle['draw_batches']==[1,1,1]
    checks.append('Rapid unloading supports three declared empty checks and three separate draw batches')
    batch=analyze(0,10,[{'kind':'draw','count':4},{'kind':'play','count':4,'cost':4},{'kind':'empty_check'}])
    assert batch['draw_and_empty_compatible_in_trace']
    checks.append('Even a large draw batch is compatible with empty hand when it can be unloaded')
    stalled=analyze(0,1,[{'kind':'draw','count':4},{'kind':'play','cost':1},{'kind':'empty_check'}])
    assert not stalled['draw_and_empty_compatible_in_trace'] and stalled['ending_hand']==3
    checks.append('Insufficient unloading leaves cards in hand; zero condition is not inferred from draw amount')
    def refused(callback):
        try: callback()
        except ValueError:return
        raise AssertionError('Expected trace refusal')
    refused(lambda:analyze(1,0,[{'kind':'play','cost':1}]))
    refused(lambda:analyze(0,3,[{'kind':'play','cost':1}]))
    refused(lambda:analyze(1,3,[{'kind':'play'}]))
    checks.append('Unavailable hand/resources and unspecified costs rejected')
    plan=f.read(f.ROOT/'data/quality/plans/owner-us-au-empty-hand.json')
    row=next(r for r in audit['decks'] if r['id']=='us-au-empty-hand')
    evaluated=Evaluator(c,plan).evaluate('7th_brigade','custom',row['deck'],hand_flow=good)
    assert evaluated['hand_flow']['draw_and_empty_compatible_in_trace']
    assert any(x['dimension']=='hand_resource_cycle' and x['value']>0 for x in evaluated['components'])
    checks.append('Declared compatible resource cycle participates in autonomous plan evaluation')
    art=f.ROOT/'artifacts/item-0015'
    (art/'owner-strategy-comparison.json').write_text(json.dumps(reports,ensure_ascii=False,indent=2),encoding='utf-8')
    (art/'hand-flow-probes.json').write_text(json.dumps({'synthetic_tests_only':True,'rapid_small_draws':cycle,
                                                        'large_draw_unloaded':batch,'stalled':stalled},ensure_ascii=False,indent=2),encoding='utf-8')
    files=([Path(__file__),Path(__file__).with_name('card_evaluator.py'),Path(__file__).with_name('compile_owner_plans.py'),
           Path(__file__).with_name('audit_owner_decks.py'),Path(__file__).with_name('hand_flow.py'),
           *SOURCES,f.ROOT/'data/quality/owner-strategy-edges.json',
           art/'owner-deck-audit.json',art/'owner-strategy-comparison.json',art/'hand-flow-probes.json']+
          [f.ROOT/p['plan'] for p in paths])
    result={'result':'PASS','assertions':checks,'assertion_count':len(checks),'owner_decks':count,
            'local_version':218,'environment_strength':'unknown','measured_win_rate':None,
            'scope':'Aggregate hand-flow feasibility and owner-strategy calibration; not actual card execution/timing or complete combat',
            'hashes':{p.relative_to(f.ROOT).as_posix():f.file_hash(p) for p in files}}
    (art/'owner-plans-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2)); return result


if __name__=='__main__':run()
