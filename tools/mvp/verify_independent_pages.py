"""Independent page workflows and affected chains, scoped receipts."""
import hashlib,json,os,subprocess,sys,urllib.request
from engine import ROOT
ART=ROOT/'artifacts/independent-pages'
NODE='C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'
def run():
    rows=[]
    for name in ['test_independent_pages.cjs','verify_learning.py','verify_deck_methods.py','verify_tabs_ui.py','verify_value_system.py','probe_independent_pages.cjs']:
        p=subprocess.run([NODE if name.endswith('.cjs') else sys.executable,str(ROOT/'tools/mvp'/name)],cwd=ROOT,capture_output=True,text=True,encoding='utf8',errors='replace',timeout=240,env={**os.environ,'PYTHONIOENCODING':'utf8','KARDS_MODEL_STORAGE':'memory'})
        (ART/(name+'.log')).write_text(p.stdout+'\n'+p.stderr,encoding='utf8');rows.append({'script':name,'exit_code':p.returncode,'stdout':p.stdout,'stderr':p.stderr});print(name,'PASS' if p.returncode==0 else 'FAIL',flush=True)
    for file in ['index.html','tabs.js','understanding.js','methods.js','learning.js','app.js','friendly.js']:
        route='/' if file=='index.html' else '/'+file
        with urllib.request.urlopen('http://127.0.0.1:8767'+route,timeout=10) as r:assert r.read()==(ROOT/'tools/mvp/web'/file).read_bytes()
    files=['server.py','web/index.html','web/app.js','web/understanding.js','web/methods.js','web/learning.js','web/friendly.js','web/tabs.js','browser_tabs.cjs','test_independent_pages.cjs','probe_independent_pages.cjs','verify_independent_pages.py']
    result={'result':'PASS' if all(r['exit_code']==0 for r in rows) else 'FAIL','runs':rows,'live_static_bytes_match':True,'scope':'独立URL与本页输入/分析/人工案例/结构/收藏成本，跨页快照与隔离；回归不证明实战策略','production_cases_written':False,'external_model_called':False,'hashes':{f:hashlib.sha256((ROOT/'tools/mvp'/f).read_bytes()).hexdigest() for f in files}}
    (ART/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');return 0 if result['result']=='PASS' else 1
if __name__=='__main__':raise SystemExit(run())
