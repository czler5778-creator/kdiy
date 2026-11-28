"""Rerun public layered-build checks and record ITEM-0012 without inflating quality."""
import argparse
import hashlib
import json
import subprocess
import sys
from engine import ROOT

def run(record=False):
    receipts=[]
    node='C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'
    for name in ['test_layered_build.py','test_layered_build.cjs','verify_item0012.py','test_engine.py','test_models.py','test_understanding.py']:
        completed=subprocess.run([node if name.endswith('.cjs') else sys.executable,str(ROOT/'tools/mvp'/name)],
                                 cwd=ROOT,capture_output=True,text=True,encoding='utf-8',errors='replace')
        receipts.append({'script':name,'exit_code':completed.returncode,'stdout':completed.stdout,'stderr':completed.stderr})
        if completed.returncode:raise AssertionError(name+': '+completed.stderr)
    art=ROOT/'artifacts/item-0012'
    files=['build_workflow.py','build.py','engine.py','server.py','test_layered_build.py','test_layered_build.cjs','verify_layered_build.py','probe_layered_build.py','web/app.js','web/index.html']
    browser=json.loads((art/'layered-browser.json').read_text(encoding='utf-8'))
    result={'result':'PASS','delivery_type':'bot可验证','layered_backend_groups':8,'layered_browser_groups':len(browser['checks']),
            'resource_assertions':121,'original_build_assertions':64,'original_browser_assertions':13,
            'acceptance':[True,True,False],'scope':'Layer decisions, card IDs, exact fact premises, errors, export and browser; not full strategy semantics',
            'live_ai_status':'真实模型样本由 tools/mvp/strategy_e2e.py --send 采集（artifacts/item-0040/live-send.json、live-verify.json）；本脚本自身不发送',
            'strategy_quality_verified':False,'formal_gates':'未配置未执行','runs':receipts,
            'hashes':{p:hashlib.sha256((ROOT/'tools/mvp'/p).read_bytes()).hexdigest() for p in files}}
    (art/'layered-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    if record:
        sys.path.insert(0,str(ROOT/'collab-system/platform'));import core
        item=next(x for x in core.registry() if x['id']=='ITEM-0012')
        (art/'layered-register-before.json').write_text(json.dumps(item,ensure_ascii=False,indent=2),encoding='utf-8')
        base=item['evidence'].split('；五层构筑：')[0]
        core.update_item({'id':'ITEM-0012','origin_session':'codex-item0012-layered','evidence':base+
                         '；五层构筑：docs/tasks/2026-10-03-ITEM-0012-分层构筑.md；重跑tools/mvp/verify_layered_build.py --record；artifacts/item-0012/layered-verification.json；8后端/'+str(len(browser['checks']))+'实际Edge组及121专项/64构筑/13原浏览器回归；五层及上手情形/原文事实绑定，非完整策略语义；本轮真实外部调用审批拒绝待授权；验收仍2/3'})
        core.record_verdict({'id':'ITEM-0012','status':'待验证','origin_session':'codex-item0012-layered',
                            'results':[{'index':1,'result':'pass','note':'国家、风格、目标、核心、收藏和预算输入回归通过'},
                                       {'index':2,'result':'pass','note':'相同完整规则校验和兼容代码本地往返/网页通过'},
                                       {'index':3,'result':'fail','note':'分层路线/资源/起手的记录与原文事实、替代与冲突证据通过；真实从零模型及完整策略质量未验'}],
                            'note':'2/3；事实前提核对不是策略因果或胜率证明；仅更新0012'})
    print(json.dumps({k:v for k,v in result.items() if k not in ('runs','hashes')},ensure_ascii=False))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--record',action='store_true');run(parser.parse_args().record)
