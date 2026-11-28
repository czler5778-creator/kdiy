"""Rerun method boundaries and affected public chains with raw evidence."""
import hashlib,json,os,subprocess,sys
from engine import ROOT
ART=ROOT/'artifacts/deck-methods'
NODE='C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'
def run():
    runs=[]
    for name in ['test_deck_methods.py','test_deck_scenarios.py','test_deck_methods_browser.cjs','test_strategy_build.py',
                 'test_build.py','test_engine.py','test_understanding.py','test_layered_build.py',
                 'test_layered_build.cjs','test_browser.cjs','test_diy.py','test_models.py']:
        cmd=[NODE if name.endswith('.cjs') else sys.executable,str(ROOT/'tools/mvp'/name)]
        p=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True,encoding='utf8',errors='replace',
                         timeout=120,env={**os.environ,'PYTHONIOENCODING':'utf8','KARDS_MODEL_STORAGE':'memory'})
        (ART/(name+'.log')).write_text(p.stdout+'\n'+p.stderr,encoding='utf8')
        runs.append({'script':name,'exit_code':p.returncode,'stdout':p.stdout,'stderr':p.stderr})
        print(name,'PASS' if p.returncode==0 else 'FAIL',flush=True)
    files=['deck_resources.py','deck_methods.py','analysis.py','build.py','engine.py','server.py','web/methods.js','web/app.js',
           'web/index.html','test_deck_methods.py','test_deck_scenarios.py','test_deck_methods_browser.cjs','probe_deck_methods.py','verify_deck_methods.py']
    result={'result':'PASS' if all(r['exit_code']==0 for r in runs) else 'FAIL','runs':runs,
            'method_integration_checks':[True,True,True] if all(r['exit_code']==0 for r in runs) else None,
            'item_0034_acceptance':'待独立核查；原计划完整资源/阶段轨迹不由静态核算代替',
            'scope':'结构审查、条件轴、11原组思路、错误反例、调整记录及实际Edge/本地受控AI链；未证明完整策略、实时环境或胜率',
            'external_model_called':False,'hashes':{f:hashlib.sha256((ROOT/'tools/mvp'/f).read_bytes()).hexdigest() for f in files}}
    (ART/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    return 0 if result['result']=='PASS' else 1
if __name__=='__main__':raise SystemExit(run())
