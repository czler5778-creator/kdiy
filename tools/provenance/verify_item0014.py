"""Re-run isolated mutation tests and real consumer assertions; optionally record verdict."""
import argparse
import copy
import json
import sys
import tempfile
from datetime import date
from unittest.mock import patch
from store import ROOT, DEFAULT, read, load, capture, difference, register, context

p=argparse.ArgumentParser(); p.add_argument('--record',action='store_true'); args=p.parse_args()
checks=[]
def check(name,condition):
    if not condition: raise AssertionError(name)
    checks.append(name)
def refused(name,call):
    try: call()
    except ValueError: checks.append(name); return
    raise AssertionError(name)
release=read(DEFAULT/'consumer.json')['release']
real=load(DEFAULT/'releases',release)
sys.path.insert(0,str(ROOT/'tools/mvp'))
from engine import Catalog, recommend, model_call, InputError
from build import construct_ai
c=Catalog()
check('real_1646_exact_snapshot',len(c.cards)==len(real['cards'])==1646)
with tempfile.TemporaryDirectory() as temporary:
    root=__import__('pathlib').Path(temporary)
    a=capture(218,{'a':{'effect':'old'},'removed':{}},'official-fixture','2026-10-02',root)
    old_bytes=(root/'releases'/f'{a}.json').read_bytes()
    b=capture(219,{'a':{'effect':'new'},'added':{}},'official-fixture','2026-10-02',root)
    d=difference(a,b,root)
    check('history_preserved',old_bytes==(root/'releases'/f'{a}.json').read_bytes())
    check('field_diff_add_remove',d['changed']['a']['effect']=={'before':'old','after':'new'} and d['added']==['added'] and d['removed']==['removed'])
    check('idempotent_snapshot',capture(218,{'a':{'effect':'old'},'removed':{}},'official-fixture','2026-10-02',root)==a)
    r={'deck':{'cards':[]},'date':'2026-10-02','game_version':219,'release':b,'mode':'standard','source':'fixture, not real evidence',
       'sample':{'count':1,'kind':'construction','description':'synthetic schema sample'}}
    ident=register(r,root)
    check('valid_metadata_eligible',context(b,'standard',date(2026,10,2),root)['references'][0]['id']==ident)
    for field in ('date','game_version','release','mode','source','sample'):
        value=copy.deepcopy(r); value[field]=None
        if field=='game_version': value['release']=None
        key=register(value,root)
        excluded=context(b,'standard',date(2026,10,2),root)['excluded_references']
        check('unknown_'+field,any(e['id']==key and 'unknown_'+field in e['flags'] for e in excluded))
    value={**r,'date':'2026-08-01'}; key=register(value,root)
    check('expired',any(e['id']==key and 'expired' in e['flags'] for e in context(b,'standard',date(2026,10,2),root)['excluded_references']))
    check('mode_exclusion',not context(b,'classic',date(2026,10,2),root)['references'])
    check('version_exclusion',not context(a,'standard',date(2026,10,2),root)['references'])
    refused('version_mismatch_rejected',lambda:register({**r,'game_version':218},root))
    refused('bad_sample_rejected',lambda:register({**r,'sample':{'count':0}},root))
    check('no_reference_no_strength',context(a,'standard',date(2026,10,2),root)['basis']=='cards_and_rules_only' and context(a,'standard',date(2026,10,2),root)['measured_win_rate'] is None)
    (root/'releases'/f'{a}.json').write_text('{}')
    refused('tamper_rejected',lambda:load(root/'releases',a))
seen=[]
def build_call(ctx):
    seen.append(ctx)
    return {'cards':ctx['seed']['cards'],'plan':'仅基于所给卡牌与规则的合成测试说明'}
built=construct_ai(c,{'main':'Germany','ally':None,'mode':'standard'},build_call)
check('build_context_provenance',seen and seen[0]['provenance']['basis']=='cards_and_rules_only')
check('build_result_provenance',built.get('provenance',{}).get('release')==release)
seen=[]
def swap_call(ctx): seen.append(ctx); return {'changes':[]}
swapped=recommend(c,{'code':built['code'],'goal':'改善前期','mode':'standard','constraints':{}},swap_call)
check('swap_context_provenance',seen and seen[0]['provenance']['references']==[])
check('swap_result_provenance',swapped['provenance']['environment_strength']=='unknown')
# Mutate an actual official node in memory: Catalog must refuse before any recommendation.
tampered=copy.deepcopy(real); first=next(iter(tampered['cards'])); tampered['cards'][first]['json']['kredits']=-1
with patch('engine.load_release',return_value=tampered): refused('consumer_effect_mismatch_rejected',Catalog)
with patch('engine.load_release',return_value={**real,'game_version':219}): refused('consumer_version_mismatch_rejected',Catalog)
folder=ROOT/'artifacts/item-0014'; folder.mkdir(parents=True,exist_ok=True)
result={'result':'PASS','checks':checks,'count':len(checks),'official_cards':len(c.cards),'release':release,
        'reference_count':len(context(release,'standard')['references']),
        'scope':'offline assertions and captured official data; fixtures isolated; no live AI or matches',
        'unverified':['实时最新数据','未来官方更新抓取','模型遵守提示的语义质量','实测胜率','正式门禁与原生分析组件']}
(folder/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
if args.record:
    sys.path.insert(0,str(ROOT/'collab-system/platform')); import core
    item=next(i for i in core.registry() if i['id']=='ITEM-0014')
    backup=folder/'register-before.json'
    if not backup.exists(): backup.write_text(json.dumps(item,ensure_ascii=False,indent=2),encoding='utf-8')
    evidence='重跑tools/provenance/verify_item0014.py --record；artifacts/item-0014/verification.json；'+str(len(checks))+'项离线断言通过；docs/tasks/2026-10-01-KARDS开发路线配置.md ITEM-0014执行；tools/provenance/README.md；bot可验证；实时最新、真实模型语义与实战未验证；正式门禁未配置未执行'
    core.update_item({'id':'ITEM-0014','owner_role':'Codex','evidence':evidence,'origin_session':'codex-item0014'})
    core.record_verdict({'id':'ITEM-0014','status':'完成','origin_session':'codex-item0014','results':[
        {'index':1,'result':'pass','note':'不可覆盖哈希快照、逐字段差异；实际消费者效果和版本不一致拒绝；新增版本不自动激活'},
        {'index':2,'result':'pass','note':'日期/版本/快照/来源/模式/样本登记；未知、超过30天、版本与模式不符显式标注并排除'},
        {'index':3,'result':'pass','note':'当前零参考；换卡和从零AI上下文/返回均记录cards_and_rules_only、环境未知和胜率null；提示禁止虚构；模型语义未验证'}],
        'note':'3/3 bot断言通过；217仅3张局部历史样本，非完整历史卡池；无真实参考或实战，不声称环境强度'})
print(json.dumps(result,ensure_ascii=False,indent=2))
