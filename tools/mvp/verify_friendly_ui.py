"""Natural input/Chinese UI with actual Edge; temporary cases only."""
import hashlib,json,os,subprocess,sys,urllib.request
from engine import ROOT
ART=ROOT/'artifacts/friendly-ui'
NODE='C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'
def run():
    rows=[]
    for name in ['test_friendly_ui.py','test_friendly_ui.cjs','test_collection.cjs','test_build_browser.cjs']:
        p=subprocess.run([NODE if name.endswith('.cjs') else sys.executable,str(ROOT/'tools/mvp'/name)],cwd=ROOT,capture_output=True,text=True,encoding='utf8',errors='replace',timeout=120,env={**os.environ,'PYTHONIOENCODING':'utf8','KARDS_MODEL_STORAGE':'memory'})
        (ART/(name+'.log')).write_text(p.stdout+'\n'+p.stderr,encoding='utf8');rows.append({'script':name,'exit_code':p.returncode,'stdout':p.stdout,'stderr':p.stderr});print(name,'PASS' if p.returncode==0 else 'FAIL',flush=True)
    live=[]
    for route in ['/','/friendly.js','/api/ui/catalog','/api/config']:
        with urllib.request.urlopen('http://127.0.0.1:8767'+route,timeout=10) as r:
            raw=r.read();entry={'route':route,'status':r.status}
            if route=='/friendly.js':assert raw==(ROOT/'tools/mvp/web/friendly.js').read_bytes()
            if route=='/api/ui/catalog':
                nations=json.loads(raw)['nations'];assert next(n for n in nations if n['value']=='Anzac')['name']=='澳新军团';entry['nation_count']=len(nations)
            if route=='/api/config':assert json.loads(raw)['model_storage']=='windows_user_encrypted';entry['model_storage']='windows_user_encrypted'
            live.append(entry)
    (ART/'live.json').write_text(json.dumps({'result':'PASS','routes':live,'production_cases_written':False,'external_model_called':False},ensure_ascii=False,indent=2),encoding='utf8')
    files=['friendly_ui.py','web/friendly.js','web/index.html','web/style.css','web/app.js','web/methods.js','web/learning.js','server.py','test_friendly_ui.py','test_friendly_ui.cjs','verify_friendly_ui.py']
    result={'result':'PASS' if all(r['exit_code']==0 for r in rows) else 'FAIL','runs':rows,'live':live,'scope':'中文国家/澳新实际构筑、自然语言硬约束/轴/资源、收藏备份及布局；不证明模型策略或实战胜率','external_model_called':False,'production_cases_written':False,'hashes':{f:hashlib.sha256((ROOT/'tools/mvp'/f).read_bytes()).hexdigest() for f in files}}
    (ART/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');return 0 if result['result']=='PASS' else 1
if __name__=='__main__':raise SystemExit(run())
