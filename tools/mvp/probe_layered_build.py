"""Explicit live probe using the sole locally configured profile; secrets never recorded."""
import json
from datetime import datetime, timezone
from engine import Catalog, ROOT, model_call
from models import ModelStore
from build import construct_ai

def run():
    models=ModelStore(ROOT/'platform/local/model-profiles.dpapi');available=models.list()
    if len(available)!=1:raise ValueError('Live probe requires a single selected profile')
    profile=models.get(available[0]['id']);c=Catalog()
    payload={'main':'Germany','ally':'Soviet','mode':'standard','style':'balanced','workflow':True,
             'core':[{'card_id':'102_grenadier','count':4},{'card_id':'panzer_iic','count':3}],
             'goal':'以第102掷弹兵团和二号坦克C型为起点建立老兵质量中速。检查晋升触发、前中后期资源及终结，说明坏上手；不把固定标签当策略，依据真实效果比较结构强弱。'}
    result=construct_ai(c,payload,lambda ctx:model_call(ctx,profile))
    record={'time':datetime.now(timezone.utc).isoformat(),'model':{k:profile[k] for k in ('id','name','model')},
            'request':payload,'result':result,'scope':'真实外部从零调用与事实契约；不证明语义、实战质量或胜率'}
    (ROOT/'artifacts/item-0012/layered-live.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'status':result['status'],'attempts':len(result.get('attempts',[])),
                      'workflow_status':result.get('workflow',{}).get('status'),'message':result.get('message')},ensure_ascii=False))

if __name__=='__main__':run()
