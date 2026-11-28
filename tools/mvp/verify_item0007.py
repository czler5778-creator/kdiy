"""ITEM-0007: real local HTTP adapter, controlled responses, no provider secrets."""
import argparse
import copy
import hashlib
import json
import socket
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
from engine import Catalog, ROOT, InputError, model_call, recommend
from test_engine import CHANGE, CODE, request

ART=ROOT/'artifacts/item-0007'
DOC='docs/tasks/2026-10-02-ITEM-0007-AI换卡.md'

def run(record=False, live=False):
    catalog=Catalog(); checks=[]; requests=[]; responses=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_POST(self):
            data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            requests.append(data)
            status,body=responses.pop(0)
            self.send_response(status); self.end_headers(); self.wfile.write(body)
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    profile={'url':f'http://127.0.0.1:{server.server_port}/chat/completions','model':'fixture','key':'fixture-only'}
    def envelope(value):
        return json.dumps({'choices':[{'message':{'content':value}}]}).encode()
    def http_result(queue):
        responses[:]=queue
        return recommend(catalog,request(),lambda ctx:model_call(ctx,profile))
    def preserved(result,status):
        assert result['status']==status
        assert result['deck']==catalog.parse(CODE) and result['code']==CODE
        assert result['original_validation']['valid'] and not result['accepted'] and not result['changes']
    try:
        result=http_result([(200,envelope(json.dumps(CHANGE)))])
        assert result['status']=='proposed' and result['validation']['valid']
        assert catalog.parse(result['code'])==result['deck']
        for change in result['changes']:
            assert change['add_card']==catalog.cards[change['add_id']]
        checks.append('合法HTTP候选由数据库补全并生成可往返代码')
        forged=copy.deepcopy(CHANGE);forged['changes'][0]['name']='forged'
        result=http_result([(200,envelope(json.dumps(forged))),(200,envelope(json.dumps(CHANGE)))])
        assert result['status']=='proposed' and len(result['attempts'])==2
        correction=json.loads(requests[-1]['messages'][1]['content'])['correction']
        assert correction['issues'][0]['code']=='MODEL_CONTRACT' and correction['previous']==forged
        checks.append('额外名称字段拒绝并反馈上一方案后修正成功')
        unknown=copy.deepcopy(CHANGE);unknown['changes'][0]['add_id']='unknown'
        result=http_result([(200,envelope(json.dumps(unknown)))]*3)
        preserved(result,'retry_exhausted');assert len(result['attempts'])==3
        checks.append('未知ID三次耗尽保留合法原组')
        for body in [envelope('not JSON'),b'{}',b'{"choices":[]}']:
            result=http_result([(200,body),(200,envelope(json.dumps(CHANGE)))])
            assert result['status']=='proposed' and len(result['attempts'])==2
            assert result['attempts'][0]['issues'][0]['code']=='MODEL_RESPONSE'
            correction=json.loads(requests[-1]['messages'][1]['content'])['correction']
            assert correction['previous'] is None and correction['issues'][0]['code']=='MODEL_RESPONSE'
        checks.append('非法JSON/缺响应字段/空choices反馈固定错误后成功')
        result=http_result([(200,envelope('secret raw invalid'))]*3)
        preserved(result,'retry_exhausted');assert len(result['attempts'])==3
        assert 'secret raw invalid' not in json.dumps(result)
        checks.append('非法JSON三次上限且不泄露原响应')
        result=http_result([(503,b'secret service body')]);preserved(result,'service_error')
        assert 'secret service body' not in json.dumps(result)
        checks.append('HTTP503明确失败并保留原组')
        with patch('engine.build_opener') as opener:
            opener.return_value.open.side_effect=socket.timeout('secret timeout')
            result=recommend(catalog,request(),lambda ctx:model_call(ctx,profile))
            preserved(result,'service_error');assert opener.return_value.open.call_args.kwargs['timeout']==45
            assert 'secret timeout' not in json.dumps(result)
        checks.append('适配器超时故障注入与45秒参数，保留原组')
        for constraints in [{'max_replacements':0},{'locked_cards':[e['card_id'] for e in catalog.parse(CODE)['cards']]}]:
            def never(ctx):raise AssertionError('must skip model')
            result=recommend(catalog,request(constraints=constraints),never)
            preserved(result,'no_feasible_change');assert result['proof']['code'] in ['ZERO_REPLACEMENTS','ALL_COPIES_LOCKED']
        checks.append('零上限和全锁定证明不可非零换卡且不调用模型')
        result=http_result([(200,envelope('{"changes":[]}'))]);preserved(result,'no_change')
        assert '未证明' in result['message']
        checks.append('空候选明确未证明全局无解并保留原组')
    finally:
        server.shutdown();server.server_close();thread.join()
    ART.mkdir(parents=True,exist_ok=True)
    live_report={'attempted':live,'verified':False}
    if live:
        from models import ModelStore
        try:
            store=ModelStore(ROOT/'platform/local/model-profiles.dpapi')
            profiles=store.list()
        except InputError:
            profiles=[]
            live_report['status']='configuration_unavailable'
        if profiles:
            profile=store.get(profiles[0]['id'])
            payload=json.loads((ROOT/'artifacts/item-0001/owner-confirmed-request.json').read_text(encoding='utf-8'))
            result=recommend(catalog,payload,lambda ctx:model_call(ctx,profile))
            valid=result.get('validation',{}).get('valid',False)
            roundtrip=catalog.parse(result['code'])==result['deck']
            live_report.update(model=profile['model'],status=result['status'],
                attempts=len(result.get('attempts',[])),validation_valid=valid,
                code_roundtrip=roundtrip,changes=result.get('changes',[]),code=result['code'],
                verified=result['status']=='proposed' and valid and roundtrip)
            assert profile['key'] not in json.dumps(live_report,ensure_ascii=False)
        else:
            live_report.setdefault('status','not_configured')
        (ART/'live-verification.json').write_text(json.dumps(live_report,ensure_ascii=False,indent=2),encoding='utf-8')
    complete=live_report['verified']
    evidence={'item':'ITEM-0007','date':'2026-10-02','result':'PARTIAL','assertions':'PASS',
        'checks':checks,'controlled_http_calls':len(requests),'live_ai_verified':False,
        'timeout_scope':'adapter fault injection; not a 45-second provider wait',
        'delivery_type':'bot可验证','passed':2,'total':3,'formal_gates':'未配置未执行',
        'hashes':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in ['tools/mvp/engine.py','tools/mvp/verify_item0007.py']}}
    evidence.update(result='PASS' if complete else 'PARTIAL',passed=3 if complete else 2,
        live_ai_verified=complete,live=live_report,verified_at=datetime.now(timezone.utc).isoformat())
    (ART/'verification.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf-8')
    if record:
        sys.path.insert(0,str(ROOT/'collab-system/platform'));import core
        before=next(i for i in core.registry() if i['id']=='ITEM-0007')
        backup=ART/'register-before.json'
        if not backup.exists():backup.write_text(json.dumps(before,ensure_ascii=False,indent=2),encoding='utf-8')
        core.update_item({'id':'ITEM-0007','owner_role':'Codex','origin_session':'codex-item0007',
            'evidence':DOC+'；重跑tools/mvp/verify_item0007.py --live --record；artifacts/item-0007/verification.json、live-verification.json；9专项断言、'+str(len(requests))+'受控HTTP调用通过；非法JSON反馈修正/三次上限/未知ID/HTTP503/适配器超时/0换卡与全锁定/保留原组；bot可验证；'+('真实AI合法换卡与代码往返通过' if complete else '本轮真实AI未通过或未执行')+'；解释质量未审核；正式门禁未配置未执行'})
        core.record_verdict({'id':'ITEM-0007','status':'完成' if complete else '待验证','origin_session':'codex-item0007',
            'results':[{'index':1,'result':'pass','note':'仅ID数量理由；额外名称字段拒绝；数据库补全、程序代码往返'},
                       {'index':2,'result':'pass','note':'程序校验与JSON解析失败反馈修正，最多3次；受控HTTP可重跑'},
                       {'index':3,'result':'pass' if complete else 'fail','note':'异常保留原组程序断言通过；'+('当前保存配置真实合法换卡及代码往返通过' if complete else '本轮真实AI未通过或未执行')}],
            'note':('3/3' if complete else '2/3')+'；受控异常与真实AI分别记录；解释质量未审核；无人工目视项'})
    print(json.dumps({k:evidence[k] for k in ['result','assertions','passed','total','controlled_http_calls']}))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--record',action='store_true');parser.add_argument('--live',action='store_true',help='使用首个本机保存模型配置执行真实换卡，可能产生API费用');args=parser.parse_args();run(args.record,args.live)
