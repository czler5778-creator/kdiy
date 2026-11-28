"""Reproducible assertions with controlled model responses, not live AI evidence."""
import copy
import json
import unittest
from pathlib import Path
from engine import Catalog, InputError, ROOT, recommend, validate

C=Catalog()
BASE=json.loads((ROOT/'artifacts/item-0005/valid-standard.json').read_text(encoding='utf-8'))['deck']
CODE=C.export(BASE)
OLD=max(BASE['cards'],key=lambda e:C.cards[e['card_id']]['cost'])['card_id']
NEW=next(c['card_id'] for c in C.candidates(BASE,'standard',{}) if c['card_id'] not in {e['card_id'] for e in BASE['cards']} and c['rarity']=='Standard' and type(c['cost']) is int and c['cost']<=2)
CHANGE={'changes':[{'remove_id':OLD,'add_id':NEW,'count':1,
    'reason':f"用{C.cards[NEW]['cost']}费的{C.cards[NEW]['name']}替换{C.cards[OLD]['cost']}费的{C.cards[OLD]['name']}，增加低费副本；加入牌原文：{C.cards[NEW]['effect']}。这是受控测试响应，不代表真实AI评价。"}]}
def request(**kwargs):
    return {'code':CODE,'mode':'standard','goal':'改善前期','constraints':{'max_replacements':3},**kwargs}
def invoke(payload=None,response=CHANGE): return recommend(C,payload or request(),lambda _:copy.deepcopy(response))

class Cases(unittest.TestCase):
    def test_roundtrip(self):
        for path in ['valid-standard.json','valid-classic.json']:
            deck=json.loads((ROOT/'artifacts/item-0005'/path).read_text(encoding='utf-8'))['deck']
            self.assertEqual(C.parse(C.export(deck)),{**deck,'cards':sorted(deck['cards'],key=lambda e:e['card_id'])})
            if path=='valid-classic.json':
                out=ROOT/'artifacts/item-0001';out.mkdir(exist_ok=True)
                (out/'classic-code.txt').write_text(C.export(deck),encoding='utf-8')
        self.assertEqual(C.parse('说明\n'+CODE+'\n更多说明'),C.parse(CODE))
    def test_bad_codes(self):
        for code in ['',CODE+'\n'+CODE,CODE+'x','%%1a|zz;;;','%%1a|a;;;','%%1a|;;;','%%81|;;;']:
            with self.subTest(code=code),self.assertRaises(InputError): C.parse(code)
    def test_proposal(self):
        result=invoke(); self.assertEqual(result['status'],'proposed')
        self.assertTrue(result['validation']['valid']); self.assertFalse(result['accepted'])
        self.assertEqual(C.parse(result['code']),result['deck']); self.assertEqual(result['changes'][0]['add_card']['effect'],C.cards[NEW]['effect'])
    def test_locks_limit(self):
        for constraints in [{'locked_cards':[OLD]},{'max_replacements':0}]:
            result=invoke(request(constraints=constraints))
            self.assertEqual(result['status'],'no_feasible_change' if 'max_replacements' in constraints else 'retry_exhausted'); self.assertEqual(result['deck'],C.parse(CODE))
            self.assertEqual(len(result['attempts']),0 if 'max_replacements' in constraints else 3)
    def test_inventory_budget(self):
        inventory={e['card_id']:e['count'] for e in BASE['cards']}
        for policy in ['owned_only','craft']:
            constraints={'inventory_policy':policy,'inventory':inventory,'inventory_complete':True,
                'wildcards':{'Standard':0,'Limited':0,'Special':0,'Elite':0}}
            if policy=='owned_only': constraints.pop('wildcards')
            self.assertEqual(invoke(request(constraints=constraints))['status'],'retry_exhausted')
        constraints={'inventory_policy':'craft','inventory':inventory,'inventory_complete':True,
            'wildcards':{'Standard':1,'Limited':0,'Special':0,'Elite':0}}
        result=invoke(request(constraints=constraints)); self.assertEqual(result['status'],'proposed')
        self.assertEqual(result['validation']['metrics']['wildcards_required']['Standard'],1)
    def test_schema_retry(self):
        bad=[None,{'changes':'bad'},{'changes':[{'remove_id':OLD,'add_id':'unknown','count':1,'reason':'x'}]},
             {'changes':[{'remove_id':OLD,'add_id':NEW,'count':True,'reason':'x'}]}]
        for response in bad:
            result=invoke(response=response); self.assertEqual(result['status'],'retry_exhausted')
        calls=[]
        def call(context):
            calls.append(copy.deepcopy(context)); return bad[2] if len(calls)==1 else copy.deepcopy(CHANGE)
        result=recommend(C,request(),call); self.assertEqual(result['status'],'proposed')
        self.assertIn('correction',calls[1]); self.assertEqual(len(result['attempts']),2)
    def test_errors_preserve(self):
        for error in [TimeoutError('secret'),OSError('secret')]:
            def fail(context): raise error
            result=recommend(C,request(),fail); self.assertEqual(result['status'],'service_error')
            self.assertEqual(result['deck'],C.parse(CODE)); self.assertNotIn('secret',result['message'])
        self.assertEqual(invoke(response={'changes':[]})['status'],'no_change')
        self.assertEqual(invoke(request(constraints={'inventory_policy':'craft'}))['status'],'rejected')
    def test_diagnosis_and_candidates(self):
        diag=C.diagnose(BASE); self.assertEqual(sum(diag['curve'].values()),39)
        self.assertTrue(all(0<=p['probability']<=1 for p in diag['opening_probabilities']))
        for mode in ['standard','classic']:
            self.assertTrue(all(c['collectible'] and (mode!='standard' or not c['reserved']) for c in C.candidates(BASE,mode,{})))
    def test_no_change_proof_skips_model(self):
        def never(context): self.fail('Impossible-change proof must not call model')
        for constraints in [{'max_replacements':0},{'locked_cards':[e['card_id'] for e in BASE['cards']]}]:
            result=recommend(C,request(constraints=constraints),never)
            self.assertEqual(result['status'],'no_feasible_change');self.assertTrue(result['validation']['valid'])
            self.assertEqual(result['code'],CODE);self.assertIn(result['proof']['code'],['ZERO_REPLACEMENTS','ALL_COPIES_LOCKED'])
    def test_advice_and_traceable_diagnosis(self):
        result=invoke();diag=result['diagnosis']
        self.assertTrue(diag['issues']);self.assertTrue(all(i['source'] and i['evidence'] is not None for i in diag['issues']))
        self.assertEqual(sum(e['count'] for e in diag['facts']['early_cards']),diag['facts']['early_count'])
        for key in ['opening','play']:
            for suggestion in result['advice'][key]:
                self.assertIn(suggestion['card_id'],{e['card_id'] for e in result['deck']['cards']})
                self.assertEqual(suggestion['effect'],C.cards[suggestion['card_id']]['effect'])
        self.assertTrue(result['candidate_reasons'])
        self.assertTrue(all(r['effect']==C.cards[r['card_id']]['effect'] for r in result['candidate_reasons']))
    def test_owned_alternatives_full_validation(self):
        inventory={e['card_id']:e['count'] for e in BASE['cards']}
        constraints={'inventory_policy':'craft','inventory':inventory,'inventory_complete':True,'max_replacements':3,
                     'wildcards':{'Standard':1,'Limited':0,'Special':0,'Elite':0}}
        result=invoke(request(constraints=constraints));self.assertEqual(result['status'],'proposed')
        group=result['alternatives']['items'][0];self.assertEqual(group['missing_card']['card_id'],NEW)
        self.assertTrue(group['options'])
        for option in group['options']:
            self.assertTrue(option['validation']['valid']);self.assertEqual(C.parse(option['code']),option['deck'])
            self.assertEqual(option['validation']['metrics']['missing_cards'],{})
            # 轮 421：卡池已迁 219；`validate` 要求 game_version 与现行 profile 一致，旧的 218 会整条判无效（迁移遗漏）。
        self.assertTrue(validate({'game_version':219,'mode':'standard','deck':option['deck'],'original_deck':BASE,'constraints':constraints})['valid'])
    def test_owner_confirmed_example(self):
        constraints={'max_replacements':3,'locked_cards':['102_grenadier']}
        payload=request(constraints=constraints,goal='最多换3张，保留核心，改善前期构筑')
        result=invoke(payload)
        self.assertEqual(result['status'],'proposed');self.assertLessEqual(result['validation']['metrics']['replacements'],3)
        self.assertEqual(next(e['count'] for e in result['deck']['cards'] if e['card_id']=='102_grenadier'),4)
        self.assertGreater(result['goal_comparison']['early_count_delta'],0)
        self.assertLess(result['goal_comparison']['mean_cost_delta'],0)
        out=ROOT/'artifacts/item-0001';out.mkdir(exist_ok=True)
        (out/'owner-confirmed-request.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
        (out/'owner-confirmed-fixture-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')

if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(Cases)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    out=ROOT/'artifacts/item-0001'; out.mkdir(exist_ok=True)
    (out/'example-code.txt').write_text(CODE,encoding='utf-8')
    (out/'fixture-proposal.json').write_text(json.dumps(invoke(),ensure_ascii=False,indent=2),encoding='utf-8')
    (out/'engine-tests.json').write_text(json.dumps({'result':'PASS' if result.wasSuccessful() else 'FAIL',
        'test_groups':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),
        'scope':'controlled model fixtures; not real model or client acceptance'},indent=2),encoding='utf-8')
    raise SystemExit(0 if result.wasSuccessful() else 1)
