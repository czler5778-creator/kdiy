"""Public design review + actual HTTP tests; never a live balance claim."""
import copy, hashlib, json, os, threading, unittest
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from engine import Catalog, InputError, ROOT
from diy import DesignReviewer

DRAFT={'schema_version':1,'name':'独立设计测试','nation':'Germany','type':'infantry',
       'rarity':'Special','mode':'standard','cost':3,'attack':3,'defense':4,'operation_cost':1,
       'keywords':['隐蔽'],'effect':'隐蔽。揭示：消灭1个防御不大于2的随机敌方单位。',
       'intent':'渗透解场','positive_scenario':'有合格目标','negative_scenario':'无合格目标',
       'benchmark_ids':[]}

class ReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog=Catalog();cls.reviewer=DesignReviewer(cls.catalog)

    def test_unit_real_benchmarks_and_sources(self):
        r=self.reviewer.review(DRAFT)
        self.assertEqual(r['field_check'],'通过')
        self.assertTrue(r['benchmarks'])
        for b in r['benchmarks']:
            self.assertTrue(b['same_type'])
            self.assertTrue(b['card']['collectible'])
            self.assertFalse(b['card']['reserved'])
        covert=next(m for m in r['mechanisms'] if m['id']=='covert')
        self.assertTrue(covert['sources'])
        self.assertIn('不受普通指令',covert['statement'])
        self.assertTrue(any(m['id']=='reveal' for m in r['mechanisms']))

    def test_official_details_detached(self):
        card=self.catalog.official_details('1005th_rifles')
        self.assertEqual((card['cost'],card['attack'],card['defense'],card['operation_cost']),(4,5,3,1))
        card['attributes'].clear()
        self.assertIn('ambush',self.catalog.official_details('1005th_rifles')['attributes'])

    def test_orders_do_not_require_unit_fields(self):
        r=self.reviewer.review({**DRAFT,'type':'order','effect':'抽1张牌。','attack':None,'defense':None,'operation_cost':None})
        self.assertIsNone(r['heuristic']);self.assertNotIn('attack',r['draft'])
        self.assertTrue(all(b['card']['type']=='order' for b in r['benchmarks']))

    def test_countermeasure_requires_defined_timing(self):
        r=self.reviewer.review({**DRAFT,'type':'countermeasure'})
        self.assertTrue(any('激活条件' in w for w in r['warnings']))

    def test_invalid_numbers_and_schema_rejected(self):
        for change in [{'cost':True},{'attack':1.5},{'operation_cost':-1},{'defense':'4'},
                       {'cost':100},{'cost':None},{'schema_version':True},{'schema_version':2}]:
            with self.subTest(change=change),self.assertRaises(InputError):
                self.reviewer.review({**DRAFT,**change})

    def test_invalid_text_enum_and_keywords_rejected(self):
        for change in [{'effect':[]},{'name':'x'*101},{'nation':'DIY'}, {'type':'hq'},
                       {'rarity':'DIY'},{'mode':'future'}, {'nation':[]}, {'type':{}},
                       {'keywords':'隐蔽'}, {'keywords':[True]}]:
            with self.subTest(change=change),self.assertRaises(InputError):
                self.reviewer.review({**DRAFT,**change})

    def test_benchmarks_are_official_and_mode_bound(self):
        for ident in ['custom-card','1005th_rifles']:
            with self.assertRaises(InputError):self.reviewer.review({**DRAFT,'benchmark_ids':[ident]})
        r=self.reviewer.review({**DRAFT,'mode':'classic','benchmark_ids':['1005th_rifles']})
        self.assertEqual(r['benchmarks'][0]['card']['card_id'],'1005th_rifles')
        self.assertEqual(r['benchmarks'][0]['difference']['attack'],-2)

    def test_no_precedent_is_not_banned_and_zero_defense_not_banned(self):
        r=self.reviewer.review({**DRAFT,'effect':'揭示：选择1个敌方单位。','defense':0})
        self.assertEqual(r['field_check'],'通过')
        self.assertTrue(any('无先例' in w for w in r['warnings']))
        self.assertTrue(any('零防' in w for w in r['warnings']))

    def test_review_does_not_change_catalog_or_input(self):
        before=copy.deepcopy(self.catalog.cards);draft=copy.deepcopy(DRAFT)
        self.reviewer.review(draft)
        self.assertEqual(self.catalog.cards,before);self.assertEqual(draft,DRAFT)
        self.assertNotIn('独立设计测试',self.catalog.imports)
        self.assertIsNone(self.catalog.cards.get('custom-card'))

    def test_evidence_and_author_scenarios_not_promoted(self):
        r=self.reviewer.review({**DRAFT,'keywords':['隐蔽大师'],'positive_scenario':''})
        self.assertIn('正面场景',r['missing'])
        self.assertIn('尚未执行',r['scenarios']['status'])
        self.assertIn('非官方',r['heuristic']['label'])
        self.assertTrue(any('未找到' in w for w in r['warnings']))

    def test_hash_stable_and_edits_change_it(self):
        r=self.reviewer.review(DRAFT)
        self.assertEqual(r['draft_sha256'],self.reviewer.review(DRAFT)['draft_sha256'])
        self.assertNotEqual(r['draft_sha256'],self.reviewer.review({**DRAFT,'cost':4})['draft_sha256'])

class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ['KARDS_MODEL_STORAGE']='memory'
        from server import LocalServer, Handler
        cls.server=LocalServer(('127.0.0.1',0),Handler)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
        cls.base='http://127.0.0.1:'+str(cls.server.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join()

    def request(self,path,payload=None,headers=None):
        data=None if payload is None else json.dumps(payload).encode()
        return urlopen(Request(self.base+path,data=data,headers={'Content-Type':'application/json',**(headers or {})}),timeout=10)

    def test_page_assets_meta_and_review(self):
        for path in ['/diy','/diy.js','/diy.css','/api/diy/meta','/']:
            with self.request(path) as r:self.assertEqual(r.status,200)
        with self.request('/api/diy/review',{'draft':DRAFT}) as r:
            self.assertEqual(json.load(r)['field_check'],'通过')

    def test_invalid_and_cross_origin_requests(self):
        for payload in [[],{}, {'draft':{'name':'bad'}}]:
            with self.assertRaises(HTTPError) as caught:self.request('/api/diy/review',payload)
            self.assertEqual(caught.exception.code,400)
        with self.assertRaises(HTTPError) as caught:
            self.request('/api/diy/review',{'draft':DRAFT},{'Origin':'https://evil.example'})
        self.assertEqual(caught.exception.code,403)

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(__import__(__name__)))
    output={'result':'PASS' if result.wasSuccessful() else 'FAIL','test_groups':result.testsRun,
            'failures':len(result.failures),'errors':len(result.errors),'scope':'字段/证据/官方池隔离及真实本地HTTP；非平衡或客户端验收'}
    (ROOT/'artifacts/diy/backend-tests.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf8')
    raise SystemExit(0 if result.wasSuccessful() else 1)
