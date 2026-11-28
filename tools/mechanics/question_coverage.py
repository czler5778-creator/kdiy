"""Coverage gate: never ask the owner what an archived source already answers.

Reads every archived evidence file (owner rule document, client encyclopedia
transcription, official help pages, player reports) and checks each proposed question
against keyword evidence, cited provenance and an explicit residual.

Run: python -X utf8 tools/mechanics/question_coverage.py verify

Env overrides used by tests: DSH_QUESTION_COVERAGE (spec path), DSH_QUESTION_REPORT (report path).
"""
import argparse, json, os, pathlib, re, sys
from library import ROOT, ART, write

DATA = ROOT / 'tools/mechanics/question_coverage.json'
REPORT = ART / 'question-coverage-verification.json'

def sources():
    """All archived text that may answer an owner question, with provenance."""
    out = []
    doc = ROOT / 'data/mechanics/用户游戏词条规则-2026-10-04.md'
    out.append(dict(id='owner-rule-document', path=str(doc.relative_to(ROOT)),
        authority='user_supplied_rule_document', text=doc.read_text(encoding='utf-8')))
    manifest = ART / 'client-encyclopedia-2026-10-04/manifest.json'
    data = json.loads(manifest.read_text(encoding='utf-8'))
    out.append(dict(id='client-encyclopedia', path=str(manifest.relative_to(ROOT)),
        authority='user_supplied_client_encyclopedia',
        text='\n'.join(e['name'] + '：' + e['text'] for e in data['entries'])))
    api = ART / 'sources/support-articles-v2.json'
    articles = json.loads(api.read_text(encoding='utf-8'))['articles']
    for a in articles:
        body = re.sub(r'<[^>]+>', ' ', a.get('body') or '')
        out.append(dict(id='support-' + str(a['id']), path=str(api.relative_to(ROOT)),
            authority='official_public_document_snapshot', text=re.sub(r'\s+', ' ', body)))
    for extra in sorted((ART / 'sources').glob('*.txt')):
        out.append(dict(id='page-' + extra.stem, path=str(extra.relative_to(ROOT)),
            authority='official_public_document_snapshot', text=extra.read_text(encoding='utf-8', errors='replace')))
    reports = json.loads((ROOT / 'data/mechanics/player-reports.json').read_text(encoding='utf-8'))['reports']
    out.append(dict(id='player-reports', path='data/mechanics/player-reports.json', authority='player_report',
        text='\n'.join(r['id'] + '：' + r['statement'] + '｜' + str(r.get('original_answer') or '') for r in reports)))
    return out

def scan(question, corpus):
    hits = []
    for src in corpus:
        for kw in question['keywords']:
            m = re.search(re.escape(kw), src['text'], re.I)
            if m:
                start = max(0, m.start() - 80)
                hits.append(dict(source=src['id'], authority=src['authority'], keyword=kw,
                    excerpt=src['text'][start:m.end() + 120].strip()))
                break
    return hits

def main(command):
    data_path = pathlib.Path(os.environ.get('DSH_QUESTION_COVERAGE', str(DATA)))
    report_path = pathlib.Path(os.environ.get('DSH_QUESTION_REPORT', str(REPORT)))
    spec = json.loads(data_path.read_text(encoding='utf-8'))
    corpus = sources()
    report_rows = json.loads((ROOT / 'data/mechanics/player-reports.json').read_text(encoding='utf-8'))['reports']
    report_ids = {r['id'] for r in report_rows}
    rows, bad = [], []
    for q in spec['questions']:
        hits = scan(q, corpus)
        recorded = q['coverage']
        authoritative = [h for h in hits if h['authority'] in ('user_supplied_rule_document', 'user_supplied_client_encyclopedia')
                         or h['authority'].startswith('official')]
        if recorded == 'covered' and not authoritative:
            bad.append(dict(question=q['id'], why='marked covered but no user/official source hit'))
        if recorded == 'owner_answered' and not [h for h in hits if h['authority'] == 'player_report']:
            bad.append(dict(question=q['id'], why='marked owner_answered but no player report hit'))
        cited_reports = set(re.findall(r'PLAYER-\d{3}', ' '.join(map(str, q.get('answered_by') or []))))
        missing_reports = sorted(cited_reports - report_ids)
        if missing_reports:
            bad.append(dict(question=q['id'], why='cited player report does not exist',
                            missing=missing_reports))
        if recorded == 'owner_answered' and not cited_reports:
            bad.append(dict(question=q['id'], why='owner_answered requires an explicit PLAYER report id'))
        if recorded == 'derivable' and not (authoritative or [h for h in hits if h['authority'] == 'player_report']):
            bad.append(dict(question=q['id'], why='marked derivable but no cited source hit'))
        if recorded == 'owner_waived' and not q.get('answered_by'):
            bad.append(dict(question=q['id'], why='marked owner_waived but no cited waiver'))
        if q.get('ask') and recorded in ('covered', 'derivable', 'owner_answered', 'owner_waived'):
            bad.append(dict(question=q['id'], why='asked although marked ' + recorded))
        if not q.get('ask') and not q.get('answered_by'):
            bad.append(dict(question=q['id'], why='not asked but no answered_by citation'))
        if q.get('ask') and not q.get('residual'):
            bad.append(dict(question=q['id'], why='asked without stating what exactly is missing'))
        rows.append(dict(id=q['id'], title=q['title'], coverage=recorded, ask=bool(q.get('ask')),
            answered_by=q.get('answered_by'), residual=q.get('residual'),
            authoritative_hits=len(authoritative), hits=hits[:4]))
    report = dict(result='PASS' if not bad else 'FAIL',
        sources=[dict(id=s['id'], authority=s['authority']) for s in corpus],
        questions=rows, violations=bad,
        note=('Gate checks that archived sources are consulted before asking and that no question marked '
              'covered/derivable lacks source support; it does not decide rule truth.'),
        owner_reports_origin='PLAYER-015..022 are owner_played (first-hand, owner-confirmed); PLAYER-023 records that confirmation')
    write(report_path, report)
    open_q = [r['id'] for r in rows if r['ask']]
    print(json.dumps(dict(result=report['result'], questions=len(rows), ask=open_q, violations=bad), ensure_ascii=False))
    return 0 if not bad else 1

if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('command', choices=['verify', 'scan'])
    a = p.parse_args()
    raise SystemExit(main(a.command))
