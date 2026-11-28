"""Read-only deployed learning UI/library check; no AI or production-case write."""
import hashlib,json,urllib.request
from engine import ROOT
def run():
    rows=[]
    for route in ['/','/learning.js','/api/learning/cases','/api/learning/export','/api/config']:
        with urllib.request.urlopen('http://127.0.0.1:8767'+route,timeout=10) as r:
            raw=r.read();row={'route':route,'status':r.status,'bytes':len(raw)}
            if route=='/learning.js':assert hashlib.sha256(raw).hexdigest()==hashlib.sha256((ROOT/'tools/mvp/web/learning.js').read_bytes()).hexdigest()
            if route=='/':assert b'learning-section' in raw
            if route=='/api/learning/cases':row['case_count']=len(json.loads(raw)['cases'])
            if route=='/api/config':row['model_storage']=json.loads(raw)['model_storage'];assert row['model_storage']=='windows_user_encrypted'
            rows.append(row)
    (ROOT/'artifacts/learning/live.json').write_text(json.dumps({'result':'PASS','routes':rows,'production_user_cases_written':False,'external_model_called':False},ensure_ascii=False,indent=2),encoding='utf8')
    print('PASS live learning UI/library/export routes and retained encrypted model profiles; read-only')
if __name__=='__main__':run()
