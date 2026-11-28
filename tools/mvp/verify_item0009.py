"""ITEM-0009 receipts: regressions plus live HTTP import/recommend/export."""
import argparse
import copy
import hashlib
import json
import subprocess
import sys
import threading
from datetime import datetime, timezone
from urllib.request import Request, build_opener, ProxyHandler
from urllib.parse import urlsplit
from engine import ROOT, Catalog, validate

ART = ROOT/'artifacts/item-0009'
DOC = 'docs/tasks/2026-10-02-ITEM-0009-端到端验收.md'
NODE = 'C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'

def run(live=False, record=False):
    ART.mkdir(parents=True, exist_ok=True)
    receipts=[]
    for script, args in [('test_engine.py',[]),('test_models.py',[]),
                         ('test_browser.cjs',[]),('verify_official_import.py',['--builder-offline']),
                         ('verify_delivery.py',[])]:
        process=subprocess.run([NODE if script.endswith('.cjs') else sys.executable,
            str(ROOT/'tools/mvp'/script),*args],cwd=ROOT,capture_output=True,text=True,encoding='utf-8',errors='replace')
        receipts.append({'script':script,'args':args,'exit_code':process.returncode,
                         'stdout':process.stdout,'stderr':process.stderr})
        assert process.returncode==0, script+': '+process.stderr
    import verify_item0007
    verify_item0007.ART=ART/'adapter'
    verify_item0007.run()
    adapter=json.loads((verify_item0007.ART/'verification.json').read_text(encoding='utf-8'))
    assert len(adapter['checks'])==9 and adapter['controlled_http_calls']==17
    (ART/'regressions.json').write_text(json.dumps(receipts,ensure_ascii=False,indent=2),encoding='utf-8')
    cases=[]
    if live:
        import server
        service=server.LocalServer(('127.0.0.1',0),server.Handler)
        thread=threading.Thread(target=service.serve_forever,daemon=True);thread.start()
        opener=build_opener(ProxyHandler({}))
        def post(path,payload):
            req=Request(f'http://127.0.0.1:{service.server_port}/api/'+path,
                json.dumps(payload).encode(),{'Content-Type':'application/json'})
            with opener.open(req,timeout=160) as response:return json.load(response)
        try:
            profiles=[p for p in server.MODELS.list() if 'deepseek' in p['model'].lower()
                      and urlsplit(p['url']).hostname=='api.deepseek.com']
            assert profiles, 'No saved official DeepSeek configuration in authorized scope'
            owner=json.loads((ROOT/'artifacts/item-0001/owner-confirmed-request.json').read_text(encoding='utf-8'))
            catalog=Catalog();original=catalog.parse(owner['code'])
            inventory={e['card_id']:e['count'] for e in original['cards']}
            owned={cid:4 for cid in catalog.cards}
            variants=[('owner_confirmed',{}),('owned_only',{'inventory_policy':'owned_only','inventory':owned,'inventory_complete':True}),
                      ('budget',{'inventory_policy':'craft','inventory':inventory,'inventory_complete':True,
                                 'wildcards':{'Standard':1,'Limited':0,'Special':0,'Elite':0}}),
                      ('zero_change',{'max_replacements':0}),
                      ('all_locked',{'locked_cards':[e['card_id'] for e in original['cards']]})]
            for name,extra in variants:
                payload=copy.deepcopy(owner);payload['constraints'].update(extra);payload['model_id']=profiles[0]['id']
                imported=post('import',payload);assert imported['validation']['valid']
                result=post('recommend',payload)
                proof=name in ('zero_change','all_locked')
                assert result['status']==('no_feasible_change' if proof else 'proposed'), (name,result['status'])
                check=validate({'game_version':218,'mode':payload['mode'],'deck':result['deck'],
                    'original_deck':original,'constraints':payload['constraints']},catalog.profile)
                assert check['valid'] and check['metrics']['replacements']<=payload['constraints']['max_replacements']
                assert next(e['count'] for e in result['deck']['cards'] if e['card_id']=='102_grenadier')==4
                for change in result['changes']:
                    assert change['reason'].strip() and change['add_card']==catalog.cards[change['add_id']]
                    assert change['remove_card']==catalog.cards[change['remove_id']]
                if proof:assert not result['attempts'] and result['deck']==original and result['proof']
                export=post('export',{'game_version':218,'mode':payload['mode'],'deck':result['deck'],
                    'original_deck':original,'constraints':payload['constraints']})
                again=post('import',{**payload,'code':export['code'],'constraints':{}})
                assert again['validation']['valid'] and again['deck']==result['deck']
                cases.append({'name':name,'request':payload,'response':result,'export':export,
                              'independent_validation':check,'roundtrip':True,'result':'PASS'})
                # Flush each successful receipt even if a later provider call fails.
                (ART/'live-cases.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2),encoding='utf-8')
        finally:
            service.shutdown();service.server_close();thread.join()
    complete=live and len(cases)==5
    evidence={'item':'ITEM-0009','verified_at':datetime.now(timezone.utc).isoformat(),
        'result':'PASS' if complete else 'PARTIAL','passed':3 if complete else 2,'total':3,
        'delivery_type':'bot可验证','live_ai_verified':complete,'live_cases':len(cases),
        'regressions':'12 engine groups / 4 model groups / 19 browser assertions / 11 controlled browser HTTP calls / 9 adapter assertions',
        'official_scope':'3 saved real official builder captures rechecked; no new online or client test',
        'explanation_scope':'real card ID/name/effect binding and nonempty model reason; semantic quality not reviewed',
        'formal_gates':'未配置未执行','hashes':{str(p.relative_to(ROOT)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in [ART/'regressions.json',ART/'adapter/verification.json',ROOT/'tools/mvp/verify_item0009.py',ROOT/'artifacts/item-0001/owner-confirmed-request.json']+([ART/'live-cases.json'] if complete else [])}}
    (ART/'verification.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf-8')
    if record:
        sys.path.insert(0,str(ROOT/'collab-system/platform'));import core
        before=next(i for i in core.registry() if i['id']=='ITEM-0009')
        backup=ART/'register-before.json'
        if not backup.exists():backup.write_text(json.dumps(before,ensure_ascii=False,indent=2),encoding='utf-8')
        core.update_item({'id':'ITEM-0009','owner_role':'Codex','origin_session':'codex-item0009',
            'evidence':DOC+'；重跑tools/mvp/verify_item0009.py --live --record；artifacts/item-0009/verification.json、regressions.json、live-cases.json；'+
            ('真实DeepSeek HTTP导入/换卡/独立校验/导出再导入5例通过；最多3张/核心4副本/自有库存/1张Standard预算/0换卡及全锁定证明' if complete else '仅回归，真实流程未完成')+
            '；12引擎组/4模型组/19浏览器断言/11受控HTTP调用；9适配断言；3份历史官方构筑器采集复核；理由真实卡牌绑定，语义质量未审；bot可验证；正式门禁未配置未执行'})
        core.record_verdict({'id':'ITEM-0009','status':'完成' if complete else '待验证','origin_session':'codex-item0009',
            'results':[{'index':1,'result':'pass' if complete else 'fail','note':'真实HTTP五场景通过' if complete else '未执行真实AI'},
                       {'index':2,'result':'pass','note':'独立规则/代码往返/数据库绑定；受控修正失败页面可见；官方历史采集复核'},
                       {'index':3,'result':'pass','note':'沿用用户确认德国样例；可重跑脚本、运行及限制和回滚记录'}],
            'note':'真实AI正常流程与受控异常分级；解释语义质量、许可、客户端与完整机制未验证；不自动改写顶层'})
    print(json.dumps(evidence,ensure_ascii=False))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--live',action='store_true');parser.add_argument('--record',action='store_true')
    args=parser.parse_args();run(args.live,args.record)
