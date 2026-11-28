"""Answer-integrity gate: owner reports are official reports under current policy.

Owner answers are the strongest evidence available for several boundaries, which is exactly why they are
dangerous: it is easy for a later edit to promote "the owner said so" into `resolved`, or to quote the
answer with a word the owner did not use. This gate checks the boundaries around answers, not their
content -- whether they match the client is a question only a client trace can answer.

Checks:
  * every archived owner report keeps officially_verified=false and a non-null original_answer
  * every timing boundary that cites `owner_answered` is role=regression, resolved=false, has `unstated`
  * the cited report itself carries unstated/scope_note, and its original_answer is quoted verbatim
  * a report that records a wording ambiguity must be flagged on the boundary row (parsing_checked)
  * a boundary may only be resolved when its source_kind is official_clause

Run: python -X utf8 tools/mechanics/check_answer_integrity.py [--json]
"""
import argparse, json, pathlib, sys

ROOT = pathlib.Path('.')
ART = ROOT / 'artifacts/mechanics'
sys.path.insert(0, str(ROOT / 'tools/mechanics'))
import domain


def check():
    problems = []
    reports = {r['id']: r for r in domain.player_reports()}
    contracts = domain.contracts()
    lib = domain.library()

    for rid, r in sorted(reports.items()):
        if r.get('authority') != 'official_report' or r.get('accepted_as_official_report') is not True:
            problems.append('%s: owner report must be accepted as official_report under current policy' % rid)
        if r.get('officially_verified') is not False:
            problems.append('%s: officially_verified must be false' % rid)
        if not str(r.get('original_answer') or '').strip():
            problems.append('%s: original_answer is empty -- the owner words must be kept verbatim' % rid)
        # the status vocabulary is closed: a new value must be added here deliberately, so an
        # unknown status cannot be introduced silently (this check already caught one).
        if r.get('status') not in ('owner_reported', 'player_reported', 'owner_waived',
                                   'owner_waived_superseded', 'owner_played'):
            problems.append('%s: unexpected status %r' % (rid, r.get('status')))

    # mechanisms bound to an owner report must not claim official verification either
    for mid, m in sorted(lib['mechanisms'].items()):
        if m.get('status') in ('owner_reported', 'player_reported'):
            for e in m.get('evidence') or []:
                if isinstance(e, dict) and e.get('officially_verified') is True:
                    problems.append('mechanism %s cites an owner report as officially verified' % mid)

    for b in contracts['boundaries']:
        if (b['source_kind'] == 'official_clause') != (b['resolved'] is True):
            problems.append('%s: resolved must be true exactly for official_clause' % b['id'])
        if b.get('officially_verified') is not False:
            problems.append('%s: officially_verified must stay false' % b['id'])
        owner = b.get('owner_answered')
        if not owner:
            continue
        if owner not in reports:
            problems.append('%s: cites unknown owner report %s' % (b['id'], owner))
            continue
        r = reports[owner]
        if b['role'] != 'regression':
            problems.append('%s: an owner-answered boundary must be role=regression' % b['id'])
        if b['resolved'] is not False:
            problems.append('%s: an owner answer must never resolve the boundary' % b['id'])
        if not b.get('unstated'):
            problems.append('%s: must declare what the owner answer leaves unstated' % b['id'])
        if not r.get('unstated') or not r.get('scope_note'):
            problems.append('%s: archived report %s lacks unstated/scope_note' % (b['id'], owner))
        if r.get('parsing_note') and not b.get('parsing_checked'):
            problems.append('%s: report %s records a wording ambiguity but the row does not flag it'
                            % (b['id'], owner))
        # the boundary's own wording must not add a term the owner did not use
        for wrong in ('部署效果',):
            if wrong not in str(r.get('statement') or '') and wrong in str(b.get('judgement') or ''):
                if wrong not in str(r.get('parsing_note') or ''):
                    problems.append('%s: judgement uses %r which the owner did not say' % (b['id'], wrong))
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()
    problems = check()
    data = dict(result='PASS' if not problems else 'FAIL',
                owner_reports=len(domain.player_reports()),
                owner_answered_boundaries=sum(1 for b in domain.contracts()['boundaries']
                                              if b.get('owner_answered')),
                problems=problems)
    print(json.dumps(data, ensure_ascii=False, indent=1))
    return 0 if not problems else 1


if __name__ == '__main__':
    sys.exit(main())
