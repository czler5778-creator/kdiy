"""Read-only local deployed-service probe, without external model calls."""
import json,urllib.request,urllib.error
from engine import ROOT

def run():
    base='http://127.0.0.1:8767';runs=[]
    from deck_methods import owner_sources
    samples,_=owner_sources()
    s=next(x for x in samples if x['name']=='德苏老兵')
    for route in ['/','/methods.js','/diy','/api/config']:
        with urllib.request.urlopen(base+route,timeout=10) as r:
            value=r.read();runs.append({'route':route,'status':r.status,'bytes':len(value)})
            if route=='/api/config':
                conf=json.loads(value);assert conf['model_storage']=='windows_user_encrypted'
                runs[-1]['model_storage']=conf['model_storage']
    payload={'code':s['code'],'mode':'standard','goal':'老兵轴与资源',
             'resource_state':{'budget':1,'hand':{'102_grenadier':1},'actions':[
                 {'kind':'deploy','card_id':'102_grenadier'},{'kind':'operate','card_id':'102_grenadier'}]}}
    def post(data):
        return urllib.request.urlopen(urllib.request.Request(base+'/api/deck-review',json.dumps(data).encode(),{'Content-Type':'application/json'}),timeout=15)
    with post(payload) as r:report=json.load(r)
    assert report['owner_plan']['name']=='德苏老兵'
    assert report['resource_check']['trace'][-1]['gap']=='当前预算不足'
    assert all('relations' in a for a in report['axes'])
    tutor=next(x for x in samples if x['id']=='us-uk-defensive-ramp')
    try:post({'code':tutor['code'],'mode':'standard','resource_state':{'budget':0,'deployed':{'usaaf':1}}})
    except urllib.error.HTTPError as e:assert e.code==400
    else:raise AssertionError('invalid deployed order accepted')
    (ROOT/'artifacts/deck-methods/live.json').write_text(json.dumps({'result':'PASS','routes':runs,
        'review':report,'invalid_deployed_order':400,'external_model_called':False},ensure_ascii=False,indent=2),encoding='utf8')
    print('PASS live 8767 routes, retained encrypted storage, full relation premises and resource validation')

if __name__=='__main__':run()
