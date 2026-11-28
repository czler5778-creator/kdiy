"""Verify the client-trace scenario list (ITEM-0042) is complete, bound and free of fabricated traces.

Re-runnable checks:
  * the artifact carries a versioned schema, the recorded client version and a recording template
  * the template's required_fields cover what ITEM-0042's acceptance demands
  * every scenario has the required fields and cites gaps that the library actually lists as open
  * scenario ids are unique and gap_coverage agrees with each scenario's own `gap` field
  * every timing gap (all gaps except the declared non-timing ones) has at least one scenario
  * no scenario carries recorded evidence -- the file defines what to observe, it never claims a result

Outputs (with --record):
  artifacts/mechanics/trace-scenarios-verification.json
"""
import argparse, collections, json, pathlib, sys

ROOT = pathlib.Path('.')
ART = ROOT / 'artifacts/mechanics'
TRACE = ART / 'trace-scenarios.json'
CONTRACTS = ART / 'timing-contracts.json'
CLIENT = ART / 'client-version-2026-10-04/manifest.json'
LIB = ROOT / 'data/mechanics/library-v218.json'
VERIFICATION = ART / 'trace-scenarios-verification.json'

REQUIRED_SCENARIO_FIELDS = ('id', 'gap', 'item', 'question', 'initial', 'actions', 'observe', 'rule')
# a scenario describes what to observe; these keys would mean a result was already filled in
FABRICATION_KEYS = ('events', 'recorded_at', 'evidence_files', 'result_vs_rule', 'conclusion')


def verify():
    problems = []
    trace = json.loads(TRACE.read_text(encoding='utf-8'))
    library = json.loads(LIB.read_text(encoding='utf-8'))
    manifest = json.loads(CLIENT.read_text(encoding='utf-8'))
    gaps = {u['id']: list(u.get('open_items') or []) for u in library['unresolved']}

    for field in ('version', 'client_version', 'purpose', 'scenarios', 'template', 'gap_coverage',
                  'how_to_use', 'limits'):
        if not trace.get(field):
            problems.append('artifact missing %s' % field)
    if trace.get('client_version') != manifest['client_version']:
        problems.append('client_version %r does not match the recorded client manifest %r'
                        % (trace.get('client_version'), manifest['client_version']))

    template = trace.get('template') or {}
    have = set(template.get('required_fields') or [])
    need = {'scenario_id', 'client_version', 'recorded_at', 'platform', 'initial_state', 'actions',
            'events', 'result_vs_rule', 'evidence_files'}
    if need - have:
        problems.append('template.required_fields misses %s' % sorted(need - have))

    excluded = set((json.loads(CONTRACTS.read_text(encoding='utf-8')).get('non_timing_gaps') or {})) \
        if CONTRACTS.exists() else set()

    ids = [s.get('id') for s in trace['scenarios']]
    if len(ids) != len(set(ids)):
        problems.append('duplicate scenario ids')
    covered = collections.defaultdict(list)
    for s in trace['scenarios']:
        for field in REQUIRED_SCENARIO_FIELDS:
            if not s.get(field):
                problems.append('%s missing %s' % (s.get('id'), field))
        for key in FABRICATION_KEYS:
            if key in s:
                problems.append('%s carries %r -- the list must not contain recorded results' % (s['id'], key))
        names = s['gap'].split('/')
        if len(names) != len(set(names)):
            problems.append('%s repeats a gap token' % s['id'])
        for g in names:
            if g not in gaps:
                problems.append('%s cites unknown gap %s' % (s['id'], g))
            covered[g].append(s['id'])
        if not isinstance(s.get('actions'), list) or len(s['actions']) < 1:
            problems.append('%s needs at least one action' % s['id'])
        if not isinstance(s.get('observe'), list) or len(s['observe']) < 1:
            problems.append('%s needs at least one observation item' % s['id'])

    declared = {g: sorted(v) for g, v in trace['gap_coverage'].items()}
    actual = {g: sorted(v) for g, v in covered.items()}
    if declared != actual:
        problems.append('gap_coverage disagrees with the scenarios: declared=%s actual=%s' % (declared, actual))

    timing_gaps = [g for g in sorted(gaps) if g not in excluded]
    missing = [g for g in timing_gaps if g not in covered]
    if missing:
        problems.append('timing gaps without any scenario: %s' % missing)

    return dict(result='PASS' if not problems else 'FAIL', version=trace.get('version'),
        client_version=trace.get('client_version'), scenarios=len(trace['scenarios']),
        gaps_total=len(gaps), timing_gaps=len(timing_gaps), gaps_covered=len(covered),
        excluded_gaps=sorted(excluded), template_fields=len(have),
        recorded_traces_present=0, problems=problems), problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--record', action='store_true')
    a = ap.parse_args()
    result, problems = verify()
    if a.record:
        VERIFICATION.write_text(json.dumps(dict(result, recorded=True), ensure_ascii=False, indent=1) + '\n',
                                encoding='utf-8')
        result = dict(result, recorded=True)
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if not problems else 1


if __name__ == '__main__':
    sys.exit(main())
