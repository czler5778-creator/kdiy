"""Capture three public official articles; never infer version-218 synchronization."""
import hashlib
import json
from datetime import datetime, timezone
from urllib.request import Request, build_opener
from library import ART

URLS={
 'shock-detail':'https://www.kards.com/news/blood-iron-shock',
 'veteran-introduction':'https://www.kards.com/news/brothers-in-arms-kick-off',
 'january-2026':'https://www.kards.com/news/january-2026-update-patch-notes',
}

def run():
    opener=build_opener();receipts=[]
    for name,url in URLS.items():
        target=ART/'sources'/(name+'.html')
        with opener.open(Request(url,headers={'User-Agent':'KARDS-local-research/1.0'}),timeout=30) as response:
            data=response.read();status=response.status;final_url=response.url
        assert status==200
        target.write_bytes(data)
        receipts.append({'source':name,'url':url,'final_url':final_url,'http_status':status,
                         'captured_at':datetime.now(timezone.utc).isoformat(),
                         'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),
                         'version_218_sync_verified':False})
    (ART/'source-supplement-probe.json').write_text(json.dumps(receipts,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(receipts))

if __name__=='__main__':run()
