"""Keep user-authored rule text separate from screenshots and official v218 semantics."""
import argparse
import json
import re
from collections import Counter
from datetime import datetime, timezone
import domain
from library import ROOT, ART, digest, write
from client_encyclopedia import load_entries

SOURCE = ROOT/'data/mechanics/用户游戏词条规则-2026-10-04.md'
INDEX = ROOT/'data/mechanics/user-rule-document.json'

def normalize(text):
    return re.sub(r'\s+', '', text).rstrip('。')

def construct():
    screenshots = load_entries()
    names = {normalize(e['name']): e for e in screenshots}
    aliases = {'压制（被压制）': '压制'}
    entries = []
    section = None
    for line in SOURCE.read_text(encoding='utf-8').splitlines():
        if line.startswith('## '): section = line[3:]
        match = re.fullmatch(r'(\d+)\. \*\*(.*?)\*\* (.*)', line)
        if not match: continue
        number, name, text = match.groups()
        reference = names[normalize(aliases.get(name, name))]
        comparison = 'same_after_whitespace_terminal_period' if normalize(text) == normalize(reference['text']) else 'wording_difference'
        entries.append(dict(id='USER-TEXT-'+reference['mechanisms'][0], mechanism=reference['mechanisms'][0],
            section=section, number=int(number), name=name, text=text,
            screenshot_entry=reference['id'], screenshot_text=reference['text'], comparison=comparison,
            evidence_level='user_supplied_rule_document', client_version=None,
            version_218_sync_verified=False, observed_match=False))
        if reference['mechanisms'][0]=='veteran':
            entries[-1]['reviewed_interpretation']=dict(defense_reset_clears_damage=True,
                statement='晋升后防御力重置为老兵形态数值，晋升前既有伤害清除。',
                evidence_level='reviewed_definition_interpretation',client_execution_verified=False,
                limits='不延伸到光环、钳击和行动计数；不将助手推论记成用户实测报告。')
    return dict(schema_version=1, received_date='2026-10-04',
        source=str(SOURCE.relative_to(ROOT)), source_sha256=digest(SOURCE),
        provenance='User pasted document in this chat; original game/client version not supplied.',
        screenshot_manifest_sha256=digest(ART/'client-encyclopedia-2026-10-04/manifest.json'),
        entries=entries, complete_combat_semantics=False)

def query(key):
    saved = json.loads(INDEX.read_text(encoding='utf-8'))
    assert saved == construct(), 'DOCUMENT_OR_SCREENSHOT_DRIFT'
    entries = [e for e in saved['entries'] if key in [e['mechanism'], e['name']]]
    return dict(status='user_documented_partial' if entries else 'unknown',
        source_sha256=saved['source_sha256'], entries=entries, complete_combat_semantics=False,
        limits='词条定义；非实际对局轨迹，不据此补全通用时序或未明确的状态继承。')

def verify():
    saved = json.loads(INDEX.read_text(encoding='utf-8'))
    assert saved == construct()
    assert len(saved['entries']) == len({e['mechanism'] for e in saved['entries']}) == 56
    assert list(Counter(e['section'] for e in saved['entries']).values()) == [18, 33, 5]
    for e in saved['entries']:
        assert query(e['mechanism'])['entries'] == [e]
        assert not e['observed_match'] and not e['version_218_sync_verified'] and e['client_version'] is None
    assert query('未定义交互')['status'] == 'unknown'
    assert query('抑制')['entries'][0]['mechanism'] == 'suppress'
    assert query('压制（被压制）')['entries'][0]['mechanism'] == 'pin'
    assert query('veteran')['entries'][0]['reviewed_interpretation']['defense_reset_clears_damage']
    differences = [e for e in saved['entries'] if e['comparison'] == 'wording_difference']
    report = dict(result='PASS', verified_at=datetime.now(timezone.utc).isoformat(),
        entries=56, sections=[18,33,5], query_cases=59,
        comparison_counts=dict(Counter(e['comparison'] for e in saved['entries'])),
        wording_differences=differences, new_mechanisms=[], source_sha256=saved['source_sha256'],
        complete_combat_semantics=False, client_version=None, match_execution_verified=False,
        scope='归档结构/逐条映射/查询/文本比较；不证明实战或完整规则',
        hashes={str(p.relative_to(ROOT)):digest(p) for p in [SOURCE,INDEX,ROOT/'tools/mechanics/user_rule_document.py']})
    write(ART/'user-rule-document-verification.json', report)
    print(json.dumps({k:v for k,v in report.items() if k not in ['wording_differences','hashes']}, ensure_ascii=False))

def record(session='codex-item0017-text-rules'):
    import sys
    verify()
    sys.path.insert(0, str(ROOT/'collab-system/platform'))
    import core
    item = next(i for i in core.registry() if i['id']=='ITEM-0017')
    audit = core.followup_audit()
    gaps = [r for r in audit['records'] if r['id'].startswith('ITEM-0017-U')]
    assert len(gaps)==9
    before = ART/'user-rule-document-before.json'
    if not before.exists(): write(before, dict(item=item, followups=gaps))
    gap = dict(next(r for r in gaps if r['id']=='ITEM-0017-U004'))
    gap['gap'] = '老兵重置花费攻防及清除既有伤害已按词条定义采用；钳击、行动计数和光环继承仍需核实，客户端版本对照未执行'
    gap['next_action'] = '不再询问老兵既有伤害是否清除；继续核实钳击、行动计数和光环继承，并补具名版本化客户端对照'
    core.save_followup(dict(origin_session=session, record=gap))
    extra = '；10-04老兵工作项纠正：重置防御力解释为清除晋升前伤害，主库及用户文档查询一致；user_rule_document.py verify，56条/59查询通过；artifacts/mechanics/user-rule-document-verification.json；仍未客户端实测，U004仅续查钳击/行动计数/光环及版本对照；任务文首含回滚'
    core.update_item(dict(id='ITEM-0017', origin_session=session, evidence=item['evidence']+extra))
    core.record_verdict(dict(id='ITEM-0017',status='待验证',origin_session=session,results=[
        dict(index=1,result='fail',note='56用户词条归档并对照截图；9类核心时序/继承/语义缺口仍开放且具名承接'),
        dict(index=2,result='pass',note='1646官方卡/6860绑定/391关系既有复验通过；用户文档单独分级，不改变官方218原文'),
        dict(index=3,result='pass',note='用户文档56条映射/59查询/分类与来源哈希核对通过；既有11库组及百科/关系复验通过；原文差异及回滚已记录')],
        note='2/3待验证，用户词条不冒充实际对局或完整时序；'+domain.gate_summary()))
    audit=core.followup_audit()
    assert audit['passed'],audit['issues']
    write(ART/'user-rule-document-closure.json',dict(result='PASS',passed=2,total=3,open_gaps=[r['id'] for r in gaps],followup_audit_passed=True))

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['build','verify','query','record'])
    parser.add_argument('key', nargs='?')
    args = parser.parse_args()
    if args.command == 'build': write(INDEX, construct())
    elif args.command == 'verify': verify()
    elif args.command == 'record': record()
    else:
        result = query(args.key)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        raise SystemExit(2 if result['status']=='unknown' else 0)
