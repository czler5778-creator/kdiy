"""Verify correction without upgrading a definition interpretation to a match report."""
import json
import domain
import subprocess
import sys
from datetime import datetime, timezone
from library import ROOT, ART, load, write, digest, query

def run(record=False):
    library=load()
    audit_path=ART/'item0017-gap-audit.json'
    audit=json.loads(audit_path.read_text(encoding='utf-8'))
    audit['library_version']=library['library_version']
    gap=next(r for r in audit['gaps'] if r['id']=='U004')
    gap['continuation_note']='老兵防御重置按定义采用清除既有伤害；钳击/光环/行动计数及版本化客户端对照仍未决。不是用户实测报告。'
    write(audit_path,audit)
    outputs=[]
    for script,args in [('named_patches.py',['build']),('named_patches.py',['verify']),
                        ('user_rule_document.py',['build']),('user_rule_document.py',['verify']),
                        ('verify_continuation.py',[])]:
        result=subprocess.run([sys.executable,'-X','utf8',str(ROOT/'tools/mechanics'/script),*args],
            capture_output=True,text=True,encoding='utf-8')
        outputs.append(dict(script=script,args=args,exit_code=result.returncode,stdout=result.stdout,stderr=result.stderr))
        assert result.returncode==0,outputs[-1]
    interpretation=query('mechanism','veteran')['mechanism']['reviewed_interpretation']
    assert interpretation['defense_reset_clears_damage'] and not interpretation['client_execution_verified']
    from user_rule_document import query as text_query
    assert text_query('veteran')['entries'][0]['reviewed_interpretation']['defense_reset_clears_damage']
    assert query('interaction','pincer+veteran')['status']=='unknown'
    _P=domain.PINS
    assert len(library['cards'])==_P['cards'] and len(library['relations'])==_P['relations']
    if record:
        from user_rule_document import record as record_text
        record_text(session='codex-item0017-veteran-audit')
    report=dict(result='PASS',verified_at=datetime.now(timezone.utc).isoformat(),
        library_version=library['library_version'],defense_reset_clears_damage=True,
        evidence_level='reviewed_definition_interpretation',client_execution_verified=False,
        acceptance=dict(passed=2,total=3),remaining_U004=['钳击','光环','行动计数','版本化客户端对照'],
        outputs=outputs,recorded=record,
        hashes={str(p.relative_to(ROOT)):digest(p) for p in [ROOT/'tools/mechanics/catalog.py',
            ROOT/'tools/mechanics/user_rule_document.py',ROOT/'tools/mechanics/verify_continuation.py',
            ROOT/'tools/mechanics/verify_veteran_audit.py',ROOT/'data/mechanics/library-v218.json']})
    write(ART/'veteran-workitem-audit.json',report)
    print(json.dumps({k:v for k,v in report.items() if k not in ['outputs','hashes']},ensure_ascii=False))

if __name__=='__main__':run('--record' in sys.argv)
