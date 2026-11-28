"""Reproduce continuation evidence; --record saves gap plans before verdict."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
import domain
from library import ROOT, ART, load, write
P=domain.PINS
from verify_sourced_rules import NEXT  # single source of truth for gap next-actions

SESSION='codex-item0017-screenshots'

# Files that are part of the evidence chain but are not deliverables of their own. The delivered
# artifacts come from manifest.hashes() -- one generated list instead of a hand-kept one.
CHAIN_FILES=[
 'tools/mechanics/verify_continuation.py','tools/mechanics/relation_boundaries.py',
 'artifacts/mechanics/relation-boundaries-v218.json','artifacts/mechanics/relation-boundaries-verification.json',
 'tools/mechanics/record_suppression.py','docs/tasks/2026-10-03-ITEM-0017-官方时序续查.md',
 'tools/mechanics/client_encyclopedia.py','artifacts/mechanics/client-encyclopedia-2026-10-04/manifest.json',
 'artifacts/mechanics/client-version-2026-10-04/manifest.json',
 'artifacts/mechanics/client-version-2026-10-04/client-version-1.60.27292.png',
 'tools/mechanics/verify_sourced_rules.py',
 'tools/mechanics/question_coverage.py','tools/mechanics/question_coverage.json',
 'artifacts/mechanics/question-coverage-verification.json','artifacts/mechanics/owner-document-coverage-audit.json',
 'artifacts/mechanics/trace-scenarios-verification.json',
 'artifacts/mechanics/timing-contracts-verification.json',
 'artifacts/mechanics/repro-checklist-verification.json',
 'tools/mechanics/record_owner_answer_t1.py','tools/mechanics/annotate_owner_report_boundaries.py',
 'tools/mechanics/render_repro_checklist.py','tools/mechanics/build_trace_scenarios.py',
 'tools/mechanics/verify_trace_scenarios.py','tools/mechanics/build_timing_contracts.py',
 'tools/mechanics/card_semantics.py','tools/mechanics/classify_differences.py',
 'tools/mechanics/review_differences.py','tools/mechanics/register_fact_source_item.py',
 'docs/tasks/2026-10-04-ITEM-0017-百科截图差异审阅.md',
 'docs/tasks/2026-10-04-ITEM-0042-0043-轨迹清单与时序契约.md',
]

def _chain_hashes():
    """Delivered artifacts (from the L4 declaration) plus the chain's own scripts."""
    sys.path.insert(0,str(ROOT/'collab-system/platform'))
    import l4 as _l4
    decl=_l4.facts.declaration(ROOT)
    out=dict(_l4.manifest.hashes(ROOT,decl,exclude=['artifacts/mechanics/deliverables.json']))
    # a report cannot hash itself: the recorded value would be invalid the moment it is written
    out.pop('artifacts/mechanics/item0017-continuation.json',None)
    for p in CHAIN_FILES:
        if (ROOT/p).exists():
            out[p]=hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
    return out

def run(record=False):
    outputs={}
    # Order matters: verify_sourced_rules.py regenerates the gap-audit ledger from the current library
    # revision, and verify_item0017.py asserts that the ledger's library_version matches. Running the
    # ledger refresher first removes a stale-version failure that depended on the previous run's order.
    for script,args in [('test_current_rules.py',[]),('verify_sourced_rules.py',[]),('verify_item0017.py',[]),
                        ('relation_boundaries.py',['verify']),('client_encyclopedia.py',['verify']),
                        ('user_rule_document.py',['verify']),
                        ('verify_trace_scenarios.py',['--record']),('build_timing_contracts.py',['--verify-only']),
                        ('render_repro_checklist.py',['--record']),
                        ('domain.py',[]),('fact_guard.py',['--json']),
                        ('tool_ownership.py',['--json','--write']),('manifest.py',['--json','--write'])]:
        result=subprocess.run([sys.executable,'-X','utf8',str(ROOT/'tools/mechanics'/script),*args],cwd=ROOT,
            env=dict(os.environ,PYTHONIOENCODING='utf-8'),capture_output=True,text=True,encoding='utf-8')
        outputs[script]=dict(exit_code=result.returncode,stdout=result.stdout,stderr=result.stderr)
        assert result.returncode==0, outputs[script]
    base=json.loads((ART/'item0017-recheck.json').read_text(encoding='utf-8'))
    relation=json.loads((ART/'relation-boundaries-verification.json').read_text(encoding='utf-8'))
    assert relation['result']=='PASS' and relation['library_version']==base['library_version']
    assert relation['source_drift_rejected'] and relation['version_drift_rejected']
    encyclopedia=json.loads((ART/'client-encyclopedia-verification.json').read_text(encoding='utf-8'))
    assert encyclopedia['captures']==7 and encyclopedia['entries']==P['help_articles'] and not encyclopedia['match_execution_verified']
    sourced=json.loads((ART/'sourced-rules-verification.json').read_text(encoding='utf-8'))
    assert sourced['result']=='PARTIAL' and sourced['passed']==2 and sourced['total']==3
    assert sourced['library_version']==base['library_version']
    assert sourced['official_sources']==P['official_sources'] and sourced['user_sources']==['user-rule-document-2026-10-04']
    assert sourced['client_sources']==['client-encyclopedia-2026-10-04'] and sourced['anchors_checked']>=81
    assert sourced['new_mechanisms']==['morale_damage','excess_damage','battlelines'] and sourced['promoted']==['kredits']
    assert len(sourced['clauses_landed'])==P['clauses_landed'] and len(sourced['unresolved'])==P['gaps']
    assert sourced['capture_rounds']['round2_help_articles']==P['help_articles']
    assert sourced['unit_type_counts']['infantry']==P['unit_type.infantry'] and sourced['unit_type_counts']['artillery']==P['unit_type.artillery']
    traces=json.loads((ART/'trace-scenarios-verification.json').read_text(encoding='utf-8'))
    trace_doc=json.loads((ART/'trace-scenarios.json').read_text(encoding='utf-8'))
    contracts_raw=json.loads((ART/'timing-contracts.json').read_text(encoding='utf-8'))
    library_raw=load()
    # Derived expectations only: an owner reply that moves a sub-item or adds a boundary must not require
    # hand-editing expected numbers here. Each assertion below compares two independent representations.
    assert traces['result']=='PASS' and traces['recorded_traces_present']==0
    assert traces['scenarios']==len(trace_doc['scenarios'])
    assert traces['gaps_covered']==traces['timing_gaps'] and traces['client_version']=='1.60.27292'
    contracts=json.loads((ART/'timing-contracts-verification.json').read_text(encoding='utf-8'))
    boundaries=contracts_raw['boundaries']
    assert contracts['result']=='PASS' and contracts['boundaries']==len(boundaries)
    assert contracts['non_timing_gaps']==sorted(contracts_raw['non_timing_gaps'])
    # coverage must account for exactly the open sub-items of the timing gaps
    open_subitems=sum(len(u.get('open_items') or []) for u in library_raw['unresolved'])
    excluded=sum(len(u.get('open_items') or []) for u in library_raw['unresolved']
                 if u['id'] in contracts_raw['non_timing_gaps'])
    assert contracts['open_subitems_covered']==open_subitems-excluded
    # source kinds are counted from the table, never asserted as literals
    assert contracts['resolvable_now']==sum(1 for b in boundaries if b['resolved'])
    assert contracts['awaiting_client_trace']==sum(
        1 for b in boundaries if b['source_kind']=='client_trace_pending')
    assert contracts['resolvable_now']==0, 'no timing boundary may be closed without an official clause'
    assert contracts['trace_scenarios_bound']==sum(1 for b in boundaries if b.get('trace'))
    checklist=json.loads((ART/'repro-checklist-verification.json').read_text(encoding='utf-8'))
    assert checklist['result']=='PASS' and checklist['scenarios']==len(trace_doc['scenarios'])
    sys.path.insert(0,str(ROOT/'tools/mechanics'))
    import render_repro_checklist as _rrc
    assert checklist['needs_with_candidates']==sum(
        1 for needs in _rrc.NEEDS.values() for _, pred in needs if pred is not None)
    assert checklist['boundaries_linked']==contracts['awaiting_client_trace']
    # the delivery manifest owns the artifact/hash list; it now lives in the L4 layer, so the chain reads
    # the project's declaration rather than a project-local registry
    sys.path.insert(0,str(ROOT/'collab-system/platform'))
    import l4 as _l4
    _decl=_l4.facts.declaration(ROOT)
    assert _l4.manifest.inspect(ROOT,_decl)[1]==[], _l4.manifest.inspect(ROOT,_decl)[1]
    manifest_hashes=_l4.manifest.hashes(ROOT,_decl,exclude=['artifacts/mechanics/deliverables.json'])
    # a record excluded because it cannot hash itself is still a declared artifact; skip it here
    _self_excluded={'artifacts/mechanics/deliverables.json'}
    for d in _l4.manifest.deliverables(_decl):
        for a in d['artifacts']:
            if a in _self_excluded:
                continue
            assert a in manifest_hashes, a
    # every gap's next action must agree between the NEXT table and its承接 record (one fact, two files)
    if record:
        import current_rules
        current_rules.save_followups(SESSION)
    followups=json.loads((ROOT/'platform/followups.json').read_text(encoding='utf-8'))
    records=followups if isinstance(followups,list) else followups.get('records') or followups.get('followups') or []
    by_gap={r.get('id'):r for r in records if isinstance(r,dict)}
    for gid, nxt in NEXT.items():
        rec=by_gap.get('ITEM-0017-'+gid)
        assert rec is not None, 'gap %s has no follow-up record' % gid
        assert rec.get('next_action')==nxt, 'gap %s next action drifted from its record' % gid
    # the owner's T1 answer must be archived and must NOT be upgraded into a rule
    tb01=next(b for b in boundaries if b['id']=='TB-01')
    assert tb01['source_kind']=='official_report' and tb01['resolved'] is False
    assert tb01['officially_verified'] is False and tb01['owner_answered']=='PLAYER-031'
    # the owner wrote "部署", not "部署效果": the record and the contract must both say so
    assert '部署效果' not in tb01['judgement'].split('所有者已答')[1].split('。')[0]
    assert any('部署效果' in u for u in tb01['unstated'])
    tb02=next(b for b in boundaries if b['id']=='TB-02')
    assert tb02['owner_answered']=='PLAYER-027' and tb02['unstated'] and tb02['resolved'] is False
    tb03=next(b for b in boundaries if b['id']=='TB-03')
    assert tb03['source_kind']=='rule_source_pending' and '不得据此外推' in tb03['judgement']
    reports=json.loads((ROOT/'data/mechanics/player-reports.json').read_text(encoding='utf-8'))['reports']
    p031=next(r for r in reports if r['id']=='PLAYER-031')
    assert p031['original_answer']=='反制部署的反制》部署》其他反制' and p031['officially_verified'] is False
    cli=[]
    for card_id,code in [('production_order',0),('108_panzergrenadier',0),('no-such-card',2)]:
        result=subprocess.run([sys.executable,'-X','utf8',str(ROOT/'tools/mechanics/relation_boundaries.py'),'card',card_id],
            capture_output=True,text=True,encoding='utf-8')
        assert result.returncode==code, result.stderr
        payload=json.loads(result.stdout)
        cli.append(dict(card_id=card_id,exit_code=result.returncode,status=payload['status']))
    report=dict(item='ITEM-0017',result='PARTIAL',verified_at=datetime.now(timezone.utc).isoformat(),
        acceptance=base['acceptance'],passed=base['passed'],total=base['total'],library_version=base['library_version'],
        counts=base['counts'],original_tests=base['tests'],relation_boundaries=relation,client_encyclopedia=encyclopedia,
        sourced_rules=sourced,outputs=outputs,relation_cli=cli,trace_scenarios=traces,timing_contracts=contracts,
        repro_checklist=checklist,formal_gates=domain.gate_summary(),client_verification=False,
        source_scope='Official v218 card snapshot plus bounded historical articles; no current-client synchronization claim',
        unresolved=base['unresolved'],hashes=_chain_hashes())
    import current_rules
    report['current_knowledge']=current_rules.verify()
    if record:
        current_rules.record_verdict(SESSION)
    write(ART/'item0017-continuation.json',report)
    # Tail order matters. Evidence is rendered by L4 (sync_workitems), the manifest then hashes the
    # resulting records, and only then may a freshness gate judge them (RULE-L4-0006).
    for script,args in [('manifest.py',['--write']),('sync_workitems.py',[]),
                        ('check_item_pointers.py',['--json'])]:
        result=subprocess.run([sys.executable,'-X','utf8',str(ROOT/'tools/mechanics'/script),*args],cwd=ROOT,
            env=dict(os.environ,PYTHONIOENCODING='utf-8'),capture_output=True,text=True,encoding='utf-8')
        outputs[script]=dict(exit_code=result.returncode,stdout=result.stdout,stderr=result.stderr)
        assert result.returncode==0, outputs[script]
    print(json.dumps(dict(result=report['result'],passed=report['passed'],total=3,relations=391,query_cases=relation['case_count'],recorded=record)))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--record',action='store_true');run(parser.parse_args().record)
