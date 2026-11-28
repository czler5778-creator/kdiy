"""Synthetic memory in temporary directories; no user cases or external model calls."""
import copy,json,os,tempfile,unittest
from datetime import date,timedelta
from pathlib import Path
from engine import Catalog,InputError,recommend,ROOT
from learning import LearningStore,default_store,normalize
from understanding import analyze,enrich
from build import construct,construct_ai

C=Catalog()
SAMPLE=json.loads((ROOT/'data/quality/owner-reference-decks-2026-10-02.json').read_text(encoding='utf8'))['decks'][7]
CODE=SAMPLE['code'];DECK=C.parse(CODE)

def draft():
    return {'name':'临时测试：空手与补牌','code':CODE,'mode':'standard','goal':'保留轴与手牌流转',
            'strategy':{'summary':'测试思路：按触发来源和收益组织轴','axes':[],
                        'resource_plan':'测试补牌后核卸牌费用','win_condition':'条件终结，不保证胜率',
                        'opening':'按费用和启动条件','pitfalls':'不能把部署当晋升','corrections':'测试意见：抽牌不天然冲突空手'},
            'environment':{'as_of':date.today().isoformat(),'scope':'测试标准天梯','assessment':'测试观察：更多低费铺场',
                           'source':'合成测试，不是真实环境','sample_size':None}}

class Cases(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'cases.json';self.store=LearningStore(self.path)
    def tearDown(self):self.tmp.cleanup()
    def test_receipt_edit_restart_and_history(self):
        local=analyze(C,DECK);i=DECK['cards'][0]['card_id']
        ai={'summary':'受控原分析','axes':[{'name':'新轴','card_ids':[i],'description':'受控轴推断','conditions':'需要实际触发'}],'pairs':[],'phases':[],'uncertainties':['未实测']}
        local=enrich(C,local,ai,DECK);local['model']={'id':'fixture','name':'测试模型','model':'fixture'}
        seed=self.store.capture(C,CODE,'standard','测试',local)
        d=draft();d['strategy']['summary']='用户已修正的策略'
        c=self.store.save(C,{'draft':d,'analysis_id':seed['analysis_id']});r=c['revisions'][-1]
        self.assertEqual(r['analysis']['summary'],'受控原分析');self.assertEqual(r['analyzed_code'],CODE)
        reopened=LearningStore(self.path);self.assertEqual(reopened.get(c['id']),c)
        d['strategy']['corrections']='第二次意见'
        updated=reopened.save(C,{'draft':d,'case_id':c['id'],'expected_revision':1})
        self.assertEqual(len(updated['revisions']),2);self.assertEqual(updated['revisions'][0],r)
        memory=reopened.retrieve(C,DECK,'standard','手牌流转')
        self.assertEqual(memory['cases'][0]['revision'],2);self.assertEqual(memory['cases'][0]['strategy']['corrections'],'第二次意见')
        self.assertFalse(memory['environment_observations'][0]['officially_verified'])
        before=self.path.read_bytes()
        with self.assertRaises(InputError):reopened.save(C,{'draft':d,'case_id':c['id'],'expected_revision':1})
        self.assertEqual(self.path.read_bytes(),before)
        reopened.save(C,{'draft':d,'case_id':c['id'],'expected_revision':2,'active':False})
        self.assertEqual(reopened.retrieve(C,DECK,'standard')['cases'],[])
        self.assertEqual(len(reopened.get(c['id'])['revisions']),3)
    def test_environment_dates_versions_and_conflicts(self):
        for when,note in [(None,'未知日期'),((date.today()-timedelta(days=31)).isoformat(),'旧环境'),
                          ((date.today()+timedelta(days=1)).isoformat(),'未来观察'),(date.today().isoformat(),'当前自报'),
                          (date.today().isoformat(),'相反意见')]:
            d=draft();d['environment'].update(as_of=when,assessment=note)
            self.store.save(C,{'draft':d})
        m=self.store.retrieve(C,DECK,'standard')
        self.assertEqual({e['assessment'] for e in m['environment_observations']},{'当前自报','相反意见'})
        self.assertEqual(m['excluded']['old_environment'],1);self.assertEqual(m['excluded']['unknown_environment_date'],1);self.assertEqual(m['excluded']['future_environment'],1)
        self.assertEqual(self.store.retrieve(C,DECK,'classic')['cases'],[])
        package=self.store.export();package['data']['cases'][0]['id']='f'*32
        for r in package['data']['cases'][0]['revisions']:r['draft']['game_version']=217;r['draft']['release_id']='0'*64
        package['data']['cases']=package['data']['cases'][:1]
        self.store.import_package(C,package)
        self.assertEqual(self.store.retrieve(C,DECK,'standard')['excluded']['version_or_mode'],1)
    def test_roundtrip_conflict_and_invalid_atomic(self):
        c=self.store.save(C,{'draft':draft()});package=self.store.export();dest=LearningStore(Path(self.tmp.name)/'other.json')
        self.assertEqual(dest.import_package(C,package)['added'],1)
        self.assertEqual(dest.import_package(C,package)['skipped'],1)
        bad=copy.deepcopy(package);bad['data']['cases'][0]['revisions'][0]['draft']['strategy']['summary']='冲突意见'
        before=dest.path.read_bytes()
        with self.assertRaises(InputError):dest.import_package(C,bad)
        self.assertEqual(dest.path.read_bytes(),before)
        for mutation in [lambda d:d.update(code='%%bad'),lambda d:d['strategy'].update(axes=[{'name':'假轴','conditions':'假的','sources':['DIY_CARD']}]),
                         lambda d:d['environment'].update(sample_size=True),lambda d:d['environment'].update(as_of='2026-02-30')]:
            d=draft();mutation(d)
            with self.assertRaises(InputError):self.store.save(C,{'draft':d})
        self.assertEqual(len(self.store.list()['cases']),1)
        with self.assertRaises(InputError):self.store.save(C,{'draft':draft(),'analysis_id':'forged'})
        self.assertEqual(self.store.get(c['id'])['revisions'][0]['draft']['strategy']['summary'],draft()['strategy']['summary'])
    def test_contexts_retrieve_real_saved_revision(self):
        previous=os.environ.get('KARDS_LEARNING_PATH');os.environ['KARDS_LEARNING_PATH']=str(self.path);default_store.cache_clear()
        try:
            from test_engine import CODE as code,CHANGE,request
            d=draft();d['code']=code;d['strategy']['corrections']='测试记忆应进入三条AI链'
            case=default_store().save(C,{'draft':d});contexts=[]
            r=recommend(C,request(),lambda ctx:(contexts.append(ctx) or copy.deepcopy(CHANGE)))
            self.assertEqual(r['status'],'proposed');self.assertEqual(contexts[0]['learning_memory']['cases'][0]['id'],case['id'])
            base=C.parse(code);payload={'main':base['main'],'ally':base['ally'],'mode':'standard','goal':'测试记忆'}
            seed=construct(C,payload);contexts=[]
            r=construct_ai(C,payload,lambda ctx:(contexts.append(ctx) or {'cards':seed['deck']['cards'],'plan':'受控测试'}))
            self.assertEqual(r['status'],'proposed');self.assertEqual(contexts[0]['learning_memory']['cases'][0]['strategy']['corrections'],d['strategy']['corrections'])
        finally:
            if previous is None:os.environ.pop('KARDS_LEARNING_PATH',None)
            else:os.environ['KARDS_LEARNING_PATH']=previous
            default_store.cache_clear()
    def test_corrupt_store_not_overwritten(self):
        self.path.write_text('{broken',encoding='utf8');before=self.path.read_bytes()
        with self.assertRaises(InputError):self.store.save(C,{'draft':draft()})
        self.assertEqual(self.path.read_bytes(),before)
    def test_nested_corruption_rejected_without_overwrite(self):
        self.store.save(C,{'draft':draft()});good=self.path.read_bytes()
        for mutate in [lambda d:d['strategy'].update(summary=None),lambda d:d['strategy'].update(axes='bad'),lambda d:d['environment'].update(as_of='bad')]:
            data=json.loads(good);mutate(data['cases'][0]['revisions'][0]['draft']);self.path.write_text(json.dumps(data),encoding='utf8');before=self.path.read_bytes()
            with self.assertRaises(InputError):self.store.retrieve(C,DECK,'standard')
            with self.assertRaises(InputError):self.store.save(C,{'draft':draft()})
            self.assertEqual(before,self.path.read_bytes())
    def test_concurrent_store_and_schema_markers(self):
        other=LearningStore(self.path)
        with self.store.disk_lock():
            with self.assertRaises(InputError):other.save(C,{'draft':draft()})
        self.assertFalse(self.path.exists())
        self.store.save(C,{'draft':draft()})
        package=self.store.export();package['schema_version']=True;before=self.path.read_bytes()
        with self.assertRaises(InputError):self.store.import_package(C,package)
        self.assertEqual(before,self.path.read_bytes())


    # —— ITEM-0015：人工评价样例与推荐反馈记录（轮 423） ——
    def _evaluation(self):
        return {dim: {"score": 4, "note": "依据：" + dim}
                for dim in ("legality", "goal_fit", "explanation", "usability")}

    def test_evaluation_requires_four_dimensions_with_reasons(self):
        for dim in ("legality", "goal_fit", "explanation", "usability"):
            broken = self._evaluation(); broken.pop(dim)
            d = draft(); d["evaluation"] = broken
            with self.subTest(missing=dim), self.assertRaises(InputError):
                self.store.save(C, {"draft": d})
        bad = self._evaluation(); bad["legality"]["score"] = 6
        d = draft(); d["evaluation"] = bad
        with self.assertRaises(InputError):
            self.store.save(C, {"draft": d})
        empty = self._evaluation(); empty["usability"]["note"] = "  "
        d = draft(); d["evaluation"] = empty
        with self.assertRaises(InputError):
            self.store.save(C, {"draft": d})

    def test_rejection_must_carry_a_reason(self):
        d = draft(); d["decision"] = {"accepted": False, "reason": "  "}
        with self.assertRaises(InputError):
            self.store.save(C, {"draft": d})
        d = draft(); d["decision"] = {"accepted": True, "reason": ""}
        case = self.store.save(C, {"draft": d})
        self.assertEqual(case["revisions"][-1]["draft"]["decision"], {"accepted": True, "reason": ""})

    def test_evaluation_roundtrip_with_model_and_before_after_decks(self):
        d = draft()
        d["evaluation"] = self._evaluation()
        d["decision"] = {"accepted": False, "reason": "方案把条件发现当成无条件触发"}
        d["decks"] = {"before": CODE, "after": CODE}
        d["model"] = {"id": "fixture", "name": "测试模型", "model": "fixture"}
        case = self.store.save(C, {"draft": d})
        revision = LearningStore(self.path).get(case["id"])["revisions"][-1]
        self.assertEqual(revision["draft"]["evaluation"], d["evaluation"])
        self.assertEqual(revision["draft"]["decision"]["reason"], d["decision"]["reason"])
        self.assertEqual(revision["draft"]["decks"]["after"], CODE)
        self.assertEqual(revision["draft"]["model"]["model"], "fixture")
        # 程序验证与主观评价分开记录：validation / strategy_quality 是程序侧，evaluation 是主观侧
        self.assertEqual(revision["validation"], "current_official_rules_checked")
        self.assertEqual(revision["strategy_quality"], "user_reviewed_not_verified")
        self.assertIn("evaluation", revision["draft"])

    def test_legacy_case_without_evaluation_is_readable(self):
        case = self.store.save(C, {"draft": draft()})
        self.assertIsNone(case["revisions"][-1]["draft"]["evaluation"])
        self.assertIsNone(case["revisions"][-1]["draft"]["decision"])
        self.assertIsNone(case["revisions"][-1]["draft"]["decks"])
        self.assertIsNone(case["revisions"][-1]["draft"]["model"])

    def test_invalid_model_and_deck_are_refused(self):
        d = draft(); d["model"] = {"id": "x", "name": "y"}
        with self.assertRaises(InputError):
            self.store.save(C, {"draft": d})
        d = draft(); d["decks"] = {"before": "not-a-deck"}
        with self.assertRaises(InputError):
            self.store.save(C, {"draft": d})



    def test_cli_records_evaluation_into_a_new_revision(self):
        import record_evaluation
        case = self.store.save(C, {"draft": draft()})
        argv = ["--case", case["id"],
                "--legality", "4", "--legality-note", "合法但缺核心",
                "--goal-fit", "3", "--goal-fit-note", "目标满足一半",
                "--explanation", "4", "--explanation-note", "解释与轴一致",
                "--usability", "2", "--usability-note", "换牌太多难以照做",
                "--accepted", "false", "--reason", "解释对但不可用",
                "--model-id", "fixture", "--model-name", "测试模型", "--model", "fixture",
                "--store", str(self.path)]
        self.assertEqual(record_evaluation.main(argv), 0)
        revision = LearningStore(self.path).get(case["id"])["revisions"][-1]
        self.assertEqual(revision["revision"], 2)
        self.assertEqual(revision["draft"]["evaluation"]["usability"],
                         {"score": 2, "note": "换牌太多难以照做"})
        self.assertEqual(revision["draft"]["decision"],
                         {"accepted": False, "reason": "解释对但不可用"})
        self.assertEqual(revision["draft"]["model"]["model"], "fixture")

    def test_cli_requires_rejection_reason(self):
        import record_evaluation
        case = self.store.save(C, {"draft": draft()})
        argv = ["--case", case["id"],
                "--legality", "4", "--legality-note", "a",
                "--goal-fit", "3", "--goal-fit-note", "b",
                "--explanation", "4", "--explanation-note", "c",
                "--usability", "2", "--usability-note", "d",
                "--accepted", "false", "--reason", "",
                "--store", str(self.path)]
        with self.assertRaises(InputError):
            record_evaluation.main(argv)


if __name__=='__main__':unittest.main()
