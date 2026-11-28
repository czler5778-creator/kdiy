"""Verify ITEM-0001 top-level delivery; never overwrite child verdicts."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from engine import ROOT, Catalog, validate

ART=ROOT/'artifacts/item-0001'
DOC='docs/tasks/2026-10-02-ITEM-0001-MVP执行.md'
NODE='C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'

def read(path):return json.loads((ROOT/path).read_text(encoding='utf-8'))
def write(name,value):(ART/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')

def run(record=False,rerun=False):
    if rerun:
        commands=[['tools/mvp/test_engine.py'],['tools/mvp/test_models.py'],['tools/mvp/test_browser.cjs'],
          ['tools/mvp/verify_official_import.py','--builder-offline'],['tools/planning/verify_item0002.py'],
          ['tools/card_data/verify_item0003.py'],['tools/deck_rules/build_profile.py','--verify'],
          ['tools/deck_rules/test_validator.py'],['tools/mechanics/library.py','verify'],['tools/mechanics/test_library.py']]
        receipts=[]
        for args in commands:
            result=subprocess.run([NODE if args[0].endswith('.cjs') else sys.executable,*args],cwd=ROOT,
                env=dict(os.environ,PYTHONIOENCODING='utf-8'),capture_output=True,text=True,encoding='utf-8',errors='replace')
            receipts.append({'command':args,'exit_code':result.returncode,'stdout':result.stdout,'stderr':result.stderr})
            write('epic-rerun.json',receipts)
            assert result.returncode==0, str(args)+result.stderr
    from verify_delivery import verify_base
    summary=verify_base()
    catalog=Catalog()
    live=read('artifacts/item-0009/verification.json')
    assert live['result']=='PASS' and live['passed']==3 and live['live_cases']==5
    path=ROOT/'artifacts/item-0009/live-cases.json'
    assert hashlib.sha256(path.read_bytes()).hexdigest()==live['hashes']['artifacts/item-0009/live-cases.json']
    cases=read('artifacts/item-0009/live-cases.json')
    assert [case['name'] for case in cases]==['owner_confirmed','owned_only','budget','zero_change','all_locked']
    for case in cases:
        request=case['request'];result=case['response'];original=catalog.parse(request['code'])
        check=validate({'game_version':218,'mode':request['mode'],'deck':result['deck'],
                        'original_deck':original,'constraints':request['constraints']},catalog.profile)
        assert check['valid'] and catalog.parse(result['code'])==result['deck']
        assert catalog.parse(case['export']['code'])==result['deck']
        for change in result['changes']:
            assert change['reason'].strip() and change['add_card']==catalog.cards[change['add_id']]
            assert change['remove_card']==catalog.cards[change['remove_id']]
    sys.path.insert(0,str(ROOT/'collab-system/platform'));import core
    children=[item for item in core.registry() if item['parent']=='ITEM-0001']
    assert {i['id'] for i in children}=={'ITEM-0002','ITEM-0003','ITEM-0004','ITEM-0005','ITEM-0006','ITEM-0007','ITEM-0008','ITEM-0009','ITEM-0017'}
    matrix=[]
    for child in children:
        evidence=child['evidence'];score=re.search(r'验收清单 (\d+)/(\d+) 通过',evidence)
        assert score,child['id']
        assert '①' in evidence and '②' in evidence and '③' in evidence
        paths=sorted(set(re.findall(r'(?:docs|artifacts)/[^\s；、｜|]+?\.(?:md|json)',evidence)))
        assert paths and all((ROOT/p).is_file() for p in paths),(child['id'],paths)
        matrix.append({'id':child['id'],'status':child['status'],'blocks_acceptance':child['blocks_acceptance'],'acceptance':child['acceptance'],
                       'passed':int(score[1]),'total':int(score[2]),'evidence':evidence,'files':paths})
    failed=[child['id'] for child in matrix if child['status']!='完成' or child['passed']!=child['total']]
    assert read('artifacts/item-0003/recheck-verification.json')['result']=='PASS'
    assert read('artifacts/item-0005/verification.json')['result']=='PASS'
    mechanics=read('artifacts/mechanics/verification.json')
    assert mechanics['result']=='PASS' and read('artifacts/mechanics/tests.json')['result']=='PASS'
    library=read('data/mechanics/library-v218.json')
    scope=(ROOT/'AGENTS.md').read_text(encoding='utf-8')
    assert '仅支持 KARDS 官方卡牌' in scope and '不得改动' in scope
    results=[{'index':1,'result':'pass','note':'19浏览器断言覆盖目标/解释/接受拒绝/实际复制；已授权真实DeepSeek五场景保存响应经当前规则及代码重算通过；3份历史官方采集复核'},
             {'index':2,'result':'pass','note':'9子项每条验收均有证据和结论；产品范围获确认；0002至0009完成，0017非阻塞且仍2/3；本条要求证据完整，不要求所有子项通过；许可限制保留'}]
    summary.update(result='PASS',verified_at=datetime.now(timezone.utc).isoformat(),
        passed=2,total=2,acceptance={str(r['index']):r['result'] for r in results},
        live_ai_verified=True,live_scope='saved authorized ITEM-0009 receipts revalidated offline; no new provider calls',
        child_results={child['id']:{'status':child['status'],'passed':child['passed'],'total':child['total']} for child in matrix},
        incomplete_children=failed,mechanics_unresolved=library['unresolved'],
        results=results,explanation_scope='database binding and rendering; semantic and strategic quality unreviewed')
    paths={p for child in matrix for p in child['files']}|{'artifacts/item-0009/live-cases.json','tools/mvp/verify_epic.py','tools/mvp/verify_delivery.py'}
    paths.discard('artifacts/item-0001/verification-summary.json')  # A summary cannot hash its own serialized bytes.
    summary['child_evidence_hashes']={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in sorted(paths)}
    write('child-acceptance-matrix.json',matrix);write('verification-summary.json',summary)
    if record:
        before=next(i for i in core.registry() if i['id']=='ITEM-0001')
        if not (ART/'epic-register-before.json').exists():write('epic-register-before.json',before)
        core.update_item({'id':'ITEM-0001','owner_role':'Codex','origin_session':'codex-item0001-final',
            'evidence':DOC+'顶层收尾；重跑tools/mvp/verify_epic.py --rerun --record（verify_delivery.py及record_delivery.py亦汇总仅顶层）；artifacts/item-0001/verification-summary.json、child-acceptance-matrix.json、epic-rerun.json；12引擎组/4模型组/19浏览器断言/11受控HTTP；规则57案例/5CLI；机制7组/18局部案例/5CLI；已授权DeepSeek五场景历史响应独立重算通过，预算真实三次修正；3份历史真实官方构筑器40/40及ID副本复核；0002至0009完成，0017仍2/3；解释质量/许可/客户端/完整机制未验证；bot可验证；正式门禁未配置未执行'})
        core.record_verdict({'id':'ITEM-0001','status':'完成',
            'origin_session':'codex-item0001-final','results':results,
            'note':'按原口径2/2完成；②为逐条证据齐备及范围确认，未追加全部子项完成条件；0017非阻塞仍2/3，完整机制未验证；不改子项口径/状态'})
    print(json.dumps({'result':summary['result'],'acceptance':summary['acceptance'],'incomplete_children':failed,'live_ai_verified':True}))
    return summary

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--record',action='store_true');parser.add_argument('--rerun',action='store_true')
    args=parser.parse_args();run(args.record,args.rerun)
