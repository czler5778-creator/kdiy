import copy,json,os,tempfile,unittest
from pathlib import Path
from engine import Catalog,ROOT,recommend
from build import construct,construct_ai
from value_system import report,context
from learning import default_store
from test_engine import request,CHANGE,CODE
C=Catalog();DECK=C.parse(CODE)
class Value(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.old=os.environ.get('KARDS_LEARNING_PATH');os.environ['KARDS_LEARNING_PATH']=str(Path(self.tmp.name)/'cases.json');default_store.cache_clear()
    def tearDown(self):
        if self.old is None:os.environ.pop('KARDS_LEARNING_PATH',None)
        else:os.environ['KARDS_LEARNING_PATH']=self.old
        default_store.cache_clear();self.tmp.cleanup()
    def test_official_fact_and_no_strength_score(self):
        r=report(C,DECK,'standard');self.assertEqual(r['environment']['status'],'环境未知')
        for row in r['cards']:
            c=C.official_details(row['card_id']);self.assertEqual(row['facts']['operation_cost'],c['operation_cost']);self.assertEqual(row['facts']['effect'],c['effect'])
            self.assertNotIn('score',row);self.assertTrue(all(not C.cards[p['card_id']]['reserved'] for p in row['benchmarks']))
        self.assertIn('不重复',r['policy']);self.assertIsNone(r['marginal'])
    def test_real_changed_copies_and_lost_duties(self):
        f=json.loads((ROOT/'artifacts/item-0001/fixture-proposal.json').read_text(encoding='utf8'));r=report(C,f['deck'],'standard',before=f['original'])
        changes={c['card_id']:c['delta'] for c in r['marginal']['changes']};expected={}
        for c in f['changes']:
            expected[c['remove_id']]=expected.get(c['remove_id'],0)-c['count'];expected[c['add_id']]=expected.get(c['add_id'],0)+c['count']
        self.assertEqual(changes,{i:n for i,n in expected.items() if n});self.assertIsNone(r['marginal']['strategy_improved']);self.assertIsNone(r['marginal']['measured_win_rate'])
        self.assertTrue(all(c['before']!=c['after'] for c in r['marginal']['changes']))
    def test_recommend_context_and_hard_lock(self):
        seen=[];r=recommend(C,request(),lambda ctx:(seen.append(ctx) or copy.deepcopy(CHANGE)))
        self.assertEqual(r['status'],'proposed');self.assertEqual(seen[0]['value_framework']['version'],'value-system-v1');self.assertTrue(r['value_report']['marginal']['changes'])
        p=request();p['constraints']['max_replacements']=0;r=recommend(C,p,lambda ctx:self.fail('locked request called model'));self.assertEqual(r['status'],'no_feasible_change');self.assertIn('value_report',r)
    def test_build_seed_and_final_comparison(self):
        p={'main':DECK['main'],'ally':DECK['ally'],'mode':'standard','goal':'保持轴与资源'};seed=construct(C,p);seen=[]
        r=construct_ai(C,p,lambda ctx:(seen.append(ctx) or {'cards':seed['deck']['cards'],'plan':'受控说明'}));self.assertEqual(r['status'],'proposed');self.assertIn('value_framework',seen[0]);self.assertEqual(r['value_report']['marginal']['changes'],[])
    def test_memory_provenance_and_candidate_bound(self):
        memory={'cases':[{'id':'a'*32,'revision':2,'name':'用户案例','strategy':{'corrections':'启动要保留来源'}}],'environment_observations':[{'as_of':'2026-10-05','assessment':'用户假设','officially_verified':False}]}
        r=context(C,DECK,'standard',memory=memory,candidates=list(C.cards.values())[:40]);self.assertEqual(len(r['candidate_values']),24);self.assertEqual(r['case_refs'][0]['revision'],2);self.assertFalse(r['environment']['observations'][0]['officially_verified'])
    def test_same_deck_no_fake_improvement(self):
        r=report(C,DECK,'standard',before=DECK);self.assertEqual(r['marginal']['changes'],[]);self.assertTrue(all(n==0 for n in r['marginal']['role_deltas'].values()));self.assertIsNone(r['marginal']['strategy_improved'])
if __name__=='__main__':unittest.main()
