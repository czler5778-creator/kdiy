"""Repeat the frozen DIY checks and retain raw output. No model/client calls."""
import argparse, hashlib, json, os, subprocess, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/'artifacts/diy'
NODE=Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'
COMMANDS={
 'backend':[sys.executable,'-X','utf8','tools/mvp/test_diy.py'],
 'browser':[str(NODE),'tools/mvp/test_diy_browser.cjs'],
 'engine':[sys.executable,'-X','utf8','tools/mvp/test_engine.py'],
 'models':[sys.executable,'-X','utf8','tools/mvp/test_models.py'],
 'understanding':[sys.executable,'-X','utf8','tools/mvp/test_understanding.py'],
 'build':[sys.executable,'-X','utf8','tools/mvp/test_build.py'],
 'deck-browser':[str(NODE),'tools/mvp/test_browser.cjs'],
}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--record',action='store_true');parser.parse_args()
    ART.mkdir(exist_ok=True);rows=[]
    for name,command in COMMANDS.items():
        p=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,encoding='utf8',
                         timeout=120,env={**os.environ,'PYTHONIOENCODING':'utf8','KARDS_MODEL_STORAGE':'memory'})
        (ART/(name+'.log')).write_text(p.stdout+'\n'+p.stderr,encoding='utf8')
        rows.append({'name':name,'command':command,'exit_code':p.returncode,
                     'result':'PASS' if p.returncode==0 else 'FAIL','raw_output':'artifacts/diy/'+name+'.log'})
        print(name,rows[-1]['result'],flush=True)
    files=['tools/mvp/diy.py','tools/mvp/engine.py','tools/mvp/server.py',
           'tools/mvp/web/diy.html','tools/mvp/web/diy.js','tools/mvp/web/diy.css',
           'tools/mvp/web/index.html','tools/mvp/web/style.css','tools/mvp/test_diy.py',
           'tools/mvp/test_diy_browser.cjs','tools/mvp/verify_diy.py']
    report={'result':'PASS' if all(r['result']=='PASS' for r in rows) else 'FAIL',
            'checks':rows,'hashes':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in files},
            'scope':'初步设计评审、官方事实隔离、实际本地HTTP/Edge与既有构筑回归',
            'not_checked':['对局平衡','客户端语义执行','实时最新环境','真实外部AI'],
            'formal_gates':'项目/L4门禁原始记录见artifacts/diy/project-gates.json'}
    (ART/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    return 0 if report['result']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())
