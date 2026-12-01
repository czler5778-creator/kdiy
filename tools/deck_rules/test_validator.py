"""Real official card fixtures + boundary/negative assertions; offline rerunnable."""
import copy
import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path
from validator import PROFILE, ROOT, load_profile, validate

OUT=ROOT/'artifacts/item-0005'
P=load_profile(); C=P['cards']; CASES=[]

def ids(faction='Germany',rarity='Standard',reserved=False,exile=None):
    return [i for i,c in C.items() if c['collectible'] and c['faction']==faction and
            c['rarity']==rarity and c['reserved']==reserved and c['exile']==exile]

def base(main='Germany',ally=None):
    selected=ids(main)[:10]; assert len(selected)==10
    return {'game_version':219,'mode':'standard','deck':{'main':main,'ally':ally,
            'hq':P['nations'][main]['hq'],
            'cards':[{'card_id':i,'count':4 if n<9 else 3} for n,i in enumerate(selected)]}}

def replace(request,new_id,count=1):
    request=copy.deepcopy(request); entries=request['deck']['cards']; remaining=count
    for entry in entries:
        removed=min(remaining,entry['count']); entry['count']-=removed; remaining-=removed
        if remaining==0: break
    assert remaining==0
    request['deck']['cards']=[e for e in entries if e['count']]+[{'card_id':new_id,'count':count}]
    return request

def check(name,request,status,code=None,profile=None):
    result=validate(request,profile)
    assert result['status']==status,(name,result)
    if code: assert code in {i['code'] for i in result['issues']},(name,result)
    assert all(i.get('path') and i.get('message') and i.get('code') for i in result['issues'])
    CASES.append({'name':name,'expected_status':status,'expected_code':code,
                  'request':copy.deepcopy(request),'fault_injected_profile':profile is not None,'result':result})
    return result

class ValidatorTests(unittest.TestCase):
    def test_standard_and_classic(self):
        q=base(); check('standard_39_plus_hq',q,'valid')
        q=replace(q,ids(reserved=True)[0]); q['mode']='classic'; check('classic_reserved_allowed',q,'valid')
        q['mode']='standard'; check('standard_reserved_rejected',q,'invalid','RESERVE_IN_STANDARD')
        q=base(); q['mode']='classic'; check('classic_requires_reserve_for_queue',q,'invalid','CLASSIC_QUEUE_UNAVAILABLE')
        q=base(); q['mode']='draft'; check('unsupported_mode',q,'indeterminate','UNSUPPORTED_MODE')
        q=base(); q['game_version']=217; check('stale_version',q,'indeterminate','UNSUPPORTED_VERSION')

    def test_card_count_and_duplicates(self):
        for delta in (-1,1):
            q=base(); q['deck']['cards'][-1]['count']+=delta
            check(f'count_{39+delta}',q,'invalid','DECK_SIZE')
        q=base(); item=q['deck']['cards'][0]; item['count']=2
        q['deck']['cards'].append({'card_id':item['card_id'],'count':2})
        check('duplicate_rows_aggregate_legal',q,'valid')
        q['deck']['cards'][-1]['count']=3; q['deck']['cards'][1]['count']-=1
        check('duplicate_rows_cannot_bypass_limit',q,'invalid','COPY_LIMIT')
        for rarity,cap in P['rules']['copy_limits'].items():
            target=ids(rarity=rarity)[-1]
            q=replace(base(),target,cap); check('copy_limit_boundary_'+rarity,q,'valid')
            q=replace(base(),target,cap+1); check('copy_limit_excess_'+rarity,q,'invalid','COPY_LIMIT')

    def test_nations_and_special_entities(self):
        q=base(ally='USA'); allies=ids('USA')[:4]
        for i in allies[:3]: q=replace(q,i,4)
        result=check('ally_12_allowed',q,'valid'); self.assertEqual(result['metrics']['ally_count'],12)
        q=replace(q,allies[3]); check('ally_13_rejected',q,'invalid','ALLY_LIMIT')
        q=base(); q['deck']['ally']='Germany'; check('same_main_ally',q,'invalid','SAME_NATION')
        q=base(); q['deck']['main']='Poland'; check('ally_only_cannot_be_main',q,'invalid','INVALID_MAIN')
        q=base(); q['deck']['main']={}; check('malformed_main_safe',q,'invalid','INVALID_MAIN')
        q=base(); q['deck']['hq']='Cherbourg'; check('wrong_hq',q,'invalid','HQ_MISMATCH')
        check('third_country',replace(base(),ids('USA')[0]),'invalid','WRONG_NATION')
        check('allied_elite',replace(base(ally='USA'),ids('USA','Elite')[0]),'invalid','ALLY_ELITE')
        derived=next(i for i,c in C.items() if not c['collectible'] and c['faction']=='Germany')
        check('generated_card_rejected',replace(base(),derived),'invalid','NOT_CONSTRUCTIBLE')
        # 老兵单位：基础卡可构筑（一个单位只记一次），老兵形态不可构筑。
        check('veteran_base_constructible',replace(base(),'102_grenadier'),'valid')
        check('veteran_form_rejected',replace(base(),'102_grenadier_vet'),'invalid','NOT_CONSTRUCTIBLE')
        check('unknown_card',replace(base(),'invented_card'),'invalid','UNKNOWN_CARD')
        for c in C.values():
            if c['collectible'] and not c['reserved'] and c['exile']=='Britain' and c['faction']=='Poland' and c['rarity']!='Elite': break
        ident=next(i for i,c in C.items() if c['collectible'] and not c['reserved'] and c['exile']=='Britain' and c['faction']=='Poland' and c['rarity']!='Elite')
        q=replace(base('Britain','Poland'),ident)
        r=check('exile_counts_main_before_ally',q,'valid'); self.assertEqual(r['metrics']['ally_count'],0)
        q=replace(base('Germany','Britain'),ident)
        r=check('exile_can_use_host_ally',q,'valid'); self.assertEqual(r['metrics']['ally_count'],1)
        q=replace(base('Germany','Poland'),ident); check('exile_can_use_native_ally',q,'valid')
        for count in (True,0,-1,1.5,'4'):
            q=base(); q['deck']['cards'][0]['count']=count
            check('bad_count_'+repr(count),q,'invalid','INVALID_COUNT')
        q=base(); q['constraints']={'max_swaps':1}; check('unknown_constraint_not_ignored',q,'invalid','UNKNOWN_FIELD')

    def test_locked_and_swaps(self):
        original=base(); q=replace(original,ids()[10]); q['original_deck']=original['deck']
        q['constraints']={'max_replacements':1}
        r=check('one_copy_swap',q,'valid'); self.assertEqual(r['metrics']['replacements'],1)
        q['constraints']['max_replacements']=0; check('swap_cap_exceeded',q,'invalid','REPLACEMENT_LIMIT')
        q['constraints']={'locked_cards':[original['deck']['cards'][0]['card_id']]}
        check('locked_copy_removed',q,'invalid','LOCKED_CARD_REMOVED')
        q=copy.deepcopy(original); q['original_deck']=original['deck']; q['constraints']={'max_replacements':0,'locked_cards':[original['deck']['cards'][0]['card_id']]}
        check('unchanged_locked_zero_swaps',q,'valid')
        q['constraints']['locked_cards']=['invented_card']; check('nonexistent_lock',q,'invalid','LOCK_NOT_IN_ORIGINAL')
        q=base(); q['constraints']={'max_replacements':1}; check('original_required_for_diff',q,'indeterminate','ORIGINAL_REQUIRED')
        q=base(); q['original_deck']=copy.deepcopy(q['deck']); q['deck']['ally']='USA'
        check('cannot_silently_change_nations',q,'invalid','NATION_CHANGE')
        q=base(); q['original_deck']=copy.deepcopy(q['deck']); q['original_deck']['cards'][0]['count']-=1
        check('malformed_original_cannot_fake_swaps',q,'invalid','ORIGINAL_DECK_SIZE')

    def test_inventory_and_wildcards(self):
        q=base(); inv={e['card_id']:e['count'] for e in q['deck']['cards']}
        ident=next(iter(inv)); q['constraints']={'inventory_policy':'owned_only','inventory':inv}
        check('all_owned',q,'valid')
        q['constraints']['inventory'][ident]-=1; check('missing_owned_copy',q,'invalid','NOT_OWNED')
        q['constraints']['inventory'].pop(ident); check('partial_inventory_unknown',q,'indeterminate','UNKNOWN_OWNED_COUNT')
        q['constraints']['inventory_complete']=True; check('complete_inventory_omission_is_explicit_zero',q,'invalid','NOT_OWNED')
        q['constraints']['inventory_policy']='craft'; q['constraints']['wildcards']={'Standard':4,'Limited':0,'Special':0,'Elite':0}
        r=check('craft_exact_budget',q,'valid'); self.assertEqual(r['metrics']['wildcards_required']['Standard'],4)
        self.assertEqual(r['metrics']['wildcards_remaining']['Standard'],0)
        q['constraints']['wildcards']['Standard']=3; check('wildcard_budget_exceeded',q,'invalid','WILDCARD_BUDGET_EXCEEDED')
        q['constraints']['wildcards']={'Elite':100}; check('cross_rarity_cannot_cover_unknown_budget',q,'indeterminate','UNKNOWN_WILDCARD_BUDGET')
        q['constraints'].pop('wildcards'); check('craft_budget_required',q,'indeterminate','WILDCARD_BUDGET_REQUIRED')
        q['constraints']['wildcards']={'Standard':4}; q['constraints']['inventory_complete']=False
        r=check('unknown_inventory_never_free',q,'indeterminate','UNKNOWN_OWNED_COUNT'); self.assertIsNone(r['metrics']['wildcards_required'])
        q['constraints']['inventory_complete']=True
        p=copy.deepcopy(P); p['rules']['wildcard_cost_by_rarity'].pop('Standard')
        r=check('unknown_craft_cost_never_zero',q,'indeterminate','UNKNOWN_CRAFT_COST',p); self.assertIsNone(r['metrics']['wildcards_required'])
        q['constraints']['inventory'][ident]=True; check('boolean_inventory_rejected',q,'invalid','INVALID_OWNED_COUNT')
        q=base(); q['constraints']={'inventory':{}}; check('inventory_cannot_silently_be_ignored',q,'invalid','INVENTORY_POLICY_REQUIRED')

    def test_cli_and_profile_hash(self):
        OUT.mkdir(exist_ok=True)
        good=base(); bad=replace(good,'invented_card'); unknown=copy.deepcopy(good); unknown['game_version']=999
        swapped=replace(good,ids()[10]); swapped['original_deck']=copy.deepcopy(good['deck'])
        swapped['constraints']={'max_replacements':1,'locked_cards':[good['deck']['cards'][1]['card_id']],
            'inventory_policy':'craft','inventory_complete':True,
            'inventory':{e['card_id']:e['count'] for e in good['deck']['cards']},
            'wildcards':{'Standard':1,'Limited':0,'Special':0,'Elite':0}}
        classic=replace(good,ids(reserved=True)[0]); classic['mode']='classic'
        for name,payload,status in [('valid-standard',good,0),('invalid-unknown-id',bad,1),
                                   ('unknown-version',unknown,2),('valid-one-swap',swapped,0),('valid-classic',classic,0)]:
            path=OUT/(name+'.json'); path.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
            resultpath=OUT/(name+'.result.json')
            proc=subprocess.run([sys.executable,str(ROOT/'tools/deck_rules/validate.py'),str(path),'--output',str(resultpath)],capture_output=True)
            self.assertEqual(proc.returncode,status,proc.stderr)
            self.assertEqual(json.loads(resultpath.read_text(encoding='utf-8'))['valid'],status==0)
        altered=copy.deepcopy(P); altered['rules']['ally_max']=99
        path=OUT/'tampered-profile.json'; path.write_text(json.dumps(altered),encoding='utf-8')
        with self.assertRaises(ValueError): load_profile(path)

if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(ValidatorTests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    report={'result':'PASS' if result.wasSuccessful() else 'FAIL','tests':result.testsRun,
            'asserted_cases':len(CASES),'failures':len(result.failures),'errors':len(result.errors),
            'profile_version':P['profile_version'],'catalog_version':P['catalog_version'],
            'fixture_source':'actual official card IDs; no DIY assets','cases':CASES,
            'cli_cases':5,'scope':'local assertions and CLI, no client import/gameplay or formal project gates'}
    (OUT/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    raise SystemExit(0 if result.wasSuccessful() else 1)
