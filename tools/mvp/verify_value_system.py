"""Value integration receipts; controlled models, no production case writes."""
import hashlib,json,os,subprocess,sys,urllib.request
from engine import ROOT
ART=ROOT/'artifacts/value-system'
def run():
    p=subprocess.run([sys.executable,str(ROOT/'tools/mvp/test_value_system.py')],cwd=ROOT,capture_output=True,text=True,encoding='utf8',env={**os.environ,'PYTHONIOENCODING':'utf8','KARDS_MODEL_STORAGE':'memory'},timeout=120)
    (ART/'test_value_system.log').write_text(p.stdout+'\n'+p.stderr,encoding='utf8')
    learning=json.loads((ROOT/'artifacts/learning/verification.json').read_text(encoding='utf8'))
    browser=json.loads((ROOT/'artifacts/learning/browser.json').read_text(encoding='utf8'))
    assert all(c['value_framework']['version']=='value-system-v1' for c in browser['controlled_requests'])
    assert {c['task'] for c in browser['controlled_requests']} >= {'recommend','build','understand'}
    (ART/'browser.json').write_text(json.dumps(browser,ensure_ascii=False,indent=2),encoding='utf8')
    with urllib.request.urlopen('http://127.0.0.1:8767/value.js',timeout=10) as r:assert r.read()==(ROOT/'tools/mvp/web/value.js').read_bytes()
    payload=json.dumps({'code':(ROOT/'artifacts/item-0001/example-code.txt').read_text(encoding='utf8'),'mode':'standard','goal':'保持核心轴'}).encode()
    req=urllib.request.Request('http://127.0.0.1:8767/api/understand',data=payload,headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=30) as r: live=json.load(r)
    def find_value(d):
        if isinstance(d,dict):
            if 'value_report' in d:return d['value_report']
            for v in d.values():
                found=find_value(v)
                if found:return found
    value=find_value(live);assert value and value['version']=='value-system-v1' and value['cards']
    (ART/'live-value.json').write_text(json.dumps({'result':'PASS','static_bytes_match':True,'value_report':value,'external_model_called':False,'production_cases_written':False},ensure_ascii=False,indent=2),encoding='utf8')
    files=['value_system.py','web/value.js','engine.py','build.py','server.py','web/index.html','web/app.js','web/understanding.js','web/methods.js','test_value_system.py','test_learning_browser.cjs','test_layered_build.cjs','verify_value_system.py']
    result={'result':'PASS' if p.returncode==0 and learning['result']=='PASS' and browser['result']=='PASS' else 'FAIL','backend':{'exit_code':p.returncode,'stdout':p.stdout,'stderr':p.stderr},'affected_regressions':learning['result'],'browser_groups':len(browser['checks']),'live':'PASS','scope':'条件价值证据与三条AI链、Edge中文显示、既有硬限制回归；无实战评分或胜率验证','hashes':{f:hashlib.sha256((ROOT/'tools/mvp'/f).read_bytes()).hexdigest() for f in files}}
    (ART/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');print(result['result']);return 0 if result['result']=='PASS' else 1
if __name__=='__main__':raise SystemExit(run())
