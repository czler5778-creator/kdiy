import hashlib,json,os,subprocess,sys,urllib.request
from engine import ROOT
ART=ROOT/'artifacts/tabs-ui'
NODE='C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'
def run():
    rows=[]
    for name in ['test_tabs_ui.cjs','verify_friendly_ui.py']:
        p=subprocess.run([NODE if name.endswith('.cjs') else sys.executable,str(ROOT/'tools/mvp'/name)],cwd=ROOT,capture_output=True,text=True,encoding='utf8',errors='replace',timeout=150,env={**os.environ,'PYTHONIOENCODING':'utf8','KARDS_MODEL_STORAGE':'memory'})
        (ART/(name+'.log')).write_text(p.stdout+'\n'+p.stderr,encoding='utf8');rows.append({'script':name,'exit_code':p.returncode,'stdout':p.stdout,'stderr':p.stderr});print(name,'PASS' if p.returncode==0 else 'FAIL',flush=True)
    with urllib.request.urlopen('http://127.0.0.1:8767/tabs.js',timeout=10) as r:assert r.read()==(ROOT/'tools/mvp/web/tabs.js').read_bytes()
    files=['web/tabs.js','web/index.html','web/style.css','server.py','browser_tabs.cjs','test_tabs_ui.cjs','verify_tabs_ui.py']
    result={'result':'PASS' if all(r['exit_code']==0 for r in rows) else 'FAIL','runs':rows,'deployed_tabs_bytes_match':True,'production_cases_written':False,'external_model_called':False,'hashes':{f:hashlib.sha256((ROOT/'tools/mvp'/f).read_bytes()).hexdigest() for f in files}}
    (ART/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');return 0 if result['result']=='PASS' else 1
if __name__=='__main__':raise SystemExit(run())
