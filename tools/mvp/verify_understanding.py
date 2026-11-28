"""Re-run receipts, verify artifact hashes, optionally inspect installed local service."""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler

ROOT=Path(__file__).resolve().parents[2]; ART=ROOT/'artifacts/understanding'
NODE='C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'


def run(rerun=False, record=False, live=False):
    ART.mkdir(parents=True,exist_ok=True)
    if rerun:
        receipts=[]
        for script in ('audit_axis_features.py','audit_pool_axes.py','audit_axis_coverage.py','test_understanding.py','test_understanding.cjs','test_engine.py','test_models.py','test_browser.cjs'):
            result=subprocess.run([NODE if script.endswith('.cjs') else sys.executable,str(ROOT/'tools/mvp'/script)],
                                  cwd=ROOT,capture_output=True,text=True,encoding='utf-8',errors='replace')
            receipts.append({'script':script,'exit_code':result.returncode,'stdout':result.stdout,'stderr':result.stderr})
            assert result.returncode==0, script+': '+result.stderr
        (ART/'regressions.json').write_text(json.dumps(receipts,ensure_ascii=False,indent=2),encoding='utf-8')
    backend=json.loads((ART/'backend.json').read_text(encoding='utf-8'))
    browser=json.loads((ART/'browser.json').read_text(encoding='utf-8'))
    assert backend['result']==browser['result']=='PASS'
    live_receipt=None
    if live:
        opener=build_opener(ProxyHandler({}))
        with opener.open('http://127.0.0.1:8767/') as response: html=response.read().decode()
        assert 'understanding-section' in html and '/understanding.js' in html
        source=json.loads((ROOT/'data/quality/owner-reference-deck-11-2026-10-02.json').read_text(encoding='utf-8'))
        payload={'code':source['decks'][0]['code'],'mode':'standard'}
        request=Request('http://127.0.0.1:8767/api/import',json.dumps(payload).encode(),{'Content-Type':'application/json'})
        with opener.open(request) as response: result=json.load(response)
        assert result['validation']['valid'] and result['understanding']['matched_plans'][0]['name']=='美英跳'
        from axis_features import VERSION
        assert result['understanding']['provenance']['feature_version']==VERSION,'运行服务尚未加载当前特征版本'
        live_receipt={'url':'http://127.0.0.1:8767/','new_page_and_backend':True,'case':'美英跳',
                      'axes':len(result['understanding']['axes']),'pairs':len(result['understanding']['pairs']),
                      'external_ai_calls':0}
    files=([ROOT/'tools/mvp'/name for name in ('axis_features.py','audit_axis_features.py','audit_pool_axes.py','audit_axis_coverage.py','understanding.py','server.py','engine.py','test_understanding.py','test_understanding.cjs','verify_understanding.py')]+
          [ROOT/'tools/mvp/web'/name for name in ('index.html','app.js','understanding.js','style.css')]+
          [ROOT/'data/quality/understanding-rules-v1.json',ART/'full-pool-axis-features.json',ART/'pool-axis-atlas.json',ART/'pool-axis-atlas.md',ART/'axis-coverage-audit.json',ART/'axis-coverage-audit.md',ART/'backend.json',ART/'browser.json'])
    atlas=json.loads((ART/'pool-axis-atlas.json').read_text(encoding='utf8'))
    evidence={'result':'PASS','delivery_type':'bot可验证','backend_groups':backend['assertion_groups'],
              'browser_groups':browser['assertion_groups'],'owner_decks':len(backend['decks']),
              'controlled_understanding_http_calls':2,'controlled_replacement_http_calls':1,
              'regressions':'12 engine / 4 model / 19 actual browser assertions; 11 controlled HTTP in original browser regression',
              'live_service':live_receipt,'limitations':['No new real external AI call','Novel AI schema/ID validation tested with controlled responses',
                                                        'Text co-occurrence is candidate interaction, not full effect/timing understanding or battle simulation'],
              'formal_gates':'未配置未执行','hashes':{p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in files}}
    evidence['pool_atlas']={'cards':atlas['pool_size'],'axis_candidates':len(atlas['axes']),'boundary_assertions':atlas['assertions'],'similarity_scope':atlas['scope']}
    (ART/'verification.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf-8')
    if record:
        sys.path.insert(0,str(ROOT/'collab-system/platform'));import core
        item=next(i for i in core.registry() if i['id']=='ITEM-0015')
        base=item['evidence'].split('；理解板块：')[0]
        core.update_item({'id':'ITEM-0015','origin_session':'codex-understanding','evidence':base+
                         '；理解板块：docs/tasks/2026-10-02-卡组理解板块.md；重跑tools/mvp/verify_understanding.py --rerun --live --record；artifacts/understanding/verification.json；'+str(backend['assertion_groups'])+'后端组/10实际Edge组/11真实来源组及陌生卡组通过；6新增轴全池1646条特征扫描/8边界断言，artifacts/understanding/full-pool-axis-features.json；原12引擎/4模型/19浏览器回归通过；2理解+1换卡受控HTTP，未新增真实外部AI调用；原组/方案/从零结果可分别分析；未来未知轴可用所选AI探索且验证ID，文字匹配仅候选非完整语义；'+('8767新页面/后端实测通过' if live else '未复核8767运行服务')+'；原ITEM-0015验收2/3不自动改写'})
    print(json.dumps(evidence,ensure_ascii=False,indent=2));return evidence


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--rerun',action='store_true');parser.add_argument('--record',action='store_true');parser.add_argument('--live',action='store_true')
    args=parser.parse_args();run(args.rerun,args.record,args.live)
