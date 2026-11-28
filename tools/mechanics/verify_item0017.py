"""Re-run ITEM-0017 and record source-bounded acceptance, including open gaps."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
import domain
from library import ROOT, ART, load, query, verify, write
P=domain.PINS;F=domain.facts()

def run(record=False):
    verify()
    result=subprocess.run([sys.executable,str(ROOT/'tools/mechanics/test_library.py')],cwd=ROOT,
        env=dict(os.environ,PYTHONIOENCODING='utf-8'),capture_output=True,text=True,encoding='utf-8')
    write(ART/'item0017-test-output.json',{'exit_code':result.returncode,'stdout':result.stdout,'stderr':result.stderr})
    assert result.returncode==0,result.stderr
    library=load();tests=json.loads((ART/'tests.json').read_text(encoding='utf-8'))
    assert tests['library_version']==library['library_version'] and tests['result']=='PASS'
    supplement=json.loads((ART/'source-supplement-probe.json').read_text(encoding='utf-8'))
    assert len(supplement)==3
    for source in supplement:
        assert source['http_status']==200 and not source['version_218_sync_verified']
        assert hashlib.sha256((ART/'sources'/(source['source']+'.html')).read_bytes()).hexdigest()==source['sha256']
    audit_q=query('audit')
    # Derived from the ledger, not hard-coded: the invariant is agreement plus a non-empty open end.
    assert audit_q['gap_summary']==dict(gaps=len(library['unresolved']),
        answered_subitems=sum(len(u['answered']) for u in library['unresolved']),
        open_subitems=sum(len(u['open_items']) for u in library['unresolved']))
    assert all(u['open_items'] for u in library['unresolved'])
    assert audit_q['u008']['missing_english_effect']==F['u008_missing_english_effect'] and audit_q['u008']['all_unparsed']
    assert all(u.get('answered') and u.get('open_items') and u.get('evidence') for u in library['unresolved'])
    assert query('interaction','ambush+shock')['status']=='documented_partial'
    assert query('interaction','order+countermeasure')['status']=='documented'
    assert query('interaction','pincer+veteran')['status']=='unknown'
    assert query('mechanism','veteran')['status']=='partial'
    assert query('mechanism','blitz_deploy_mode')['status']=='documented'
    assert len(library['interactions'])==3
    assert query('interaction','artillery+bomber+damage')['status']=='official_report'
    assert query('mechanism','max_value')['status']=='official_report'
    assert query('mechanism','hq_zero_rule')['status']=='official_report'
    assert '另一方获胜' in query('mechanism','hq_zero_rule')['mechanism']['statement']
    assert query('mechanism','hq_no_full_repair')['status']=='official_report'
    assert query('mechanism','simultaneous_destruction')['status']=='official_report'
    assert query('mechanism','hq_zero_rule_non_simultaneous')['status']=='official_report'
    assert '谁的总部归零谁输' in query('mechanism','hq_zero_rule_non_simultaneous')['mechanism']['statement']
    assert '激活顺序' in query('mechanism','countermeasure')['mechanism']['limits']
    assert '无视伏击' in query('mechanism','shock')['mechanism']['statement']
    assert [p['id'] for p in query('mechanism','simultaneous_destruction')['mechanism']['player_reports']]==['PLAYER-013','PLAYER-015','PLAYER-016']
    assert 'two HIT THE DROP POINT countermeasures were activated' in library['mechanisms']['countermeasure']['evidence'][1]['anchor']
    assert '完全修复' in query('mechanism','hq_no_full_repair')['mechanism']['statement']
    assert [p['id'] for p in query('mechanism','max_value')['mechanism']['player_reports']]==['PLAYER-021']
    assert library['units']['tank']['card_count']==P['unit_type.tank'] and not library['units']['tank']['semantic_verified']
    assert query('unit','artillery')['official_type_counts']=={'artillery':P['unit_type.artillery']}
    assert query('unit','navy')['reason']=='UNKNOWN_UNIT_TYPE'
    report=next(r for r in library['player_reports'] if r['id']=='PLAYER-013')
    assert not report['officially_verified'] and report['game_version'] is None
    audit=json.loads((ART/'item0017-gap-audit.json').read_text(encoding='utf-8'))
    assert audit['library_version']==library['library_version']
    assert {r['id'] for r in audit['gaps']}=={r['id'] for r in library['unresolved']}
    for gap in audit['gaps']:
        assert gap['status']=='unresolved'
        for source in gap['reviewed_saved_sources']:
            assert source['sha256']==library['sources'][source['id']]['sha256']
    complete=library['complete_combat_semantics'] and not library['unresolved']
    clauses=[{'index':1,'result':'pass' if complete else 'fail','note':'官方帮助条目中此前列为未决的闪击步兵/坦克行动方式、伏击每轮刷新、前线控制、指令与反制检查顺序、反制退还、指令延迟已落地并挂原文锚点；五兵种约束矩阵随卡池类型计数固定；'+str(len(library['unresolved']))+'类核心时序/状态/逐卡语义问题仍未决，所有者报告按当前官方依据采用；历史13类未决以current_unresolved裁定为准'},
      {'index':2,'result':'pass','note':'218全1646卡原始效果/属性、6860关联、391衍生/老兵关系、0失联；JSON重建与SQLite逐条比对通过；全部词法绑定仍标未解释'},
      {'index':3,'result':'pass','note':str(tests['tests'])+'测试组/18局部案例/6CLI（含unit查询）通过；已说明交互限定条件，其他交互未知，来源/文件依据/未验证/回滚记录齐备'}]
    files=['tools/mechanics/library.py','tools/mechanics/catalog.py','tools/mechanics/sources.py','tools/mechanics/test_library.py',
           'tools/mechanics/probe.py','tools/mechanics/fetch_supplement.py','tools/mechanics/verify_item0017.py',
           'data/mechanics/library-v218.json','data/mechanics/library-v218.sqlite3','data/mechanics/player-reports.json',
           'artifacts/mechanics/verification.json','artifacts/mechanics/tests.json','artifacts/mechanics/source-supplement-probe.json',
           'artifacts/mechanics/item0017-gap-audit.json']
    evidence=dict(item='ITEM-0017',result='PASS' if complete else 'PARTIAL',verified_at=datetime.now(timezone.utc).isoformat(),
        library_version=library['library_version'],delivery_type='bot可验证',acceptance={str(r['index']):r['result'] for r in clauses},
        passed=3 if complete else 2,total=3,counts=library['counts'],player_reports=len(library['player_reports']),
        complete_combat_semantics=library['complete_combat_semantics'],unresolved=library['unresolved'],
        tests=tests,source_supplement=supplement,official_scope='three HTTP200 article captures; historical/local claims, no version218 synchronization or client test',
        owner_answers=[r['id'] for r in library['player_reports'] if r['id'] >= 'PLAYER-015'],
        owner_answers_evidence_level='official_report_by_owner; original provenance retained; no client reverification',
        formal_gates=domain.gate_summary(),hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in files})
    write(ART/'item0017-recheck.json',evidence);write(ART/'delivery-summary.json',evidence)
    if record:
        import current_rules
        current_rules.verify()
        current_rules.record_verdict('codex-item0017-recheck')
    print(json.dumps({'result':evidence['result'],'passed':evidence['passed'],'total':3,'tests':tests['tests'],'unknown_topics':len(library['unresolved'])}))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--record',action='store_true');args=parser.parse_args();run(args.record)
