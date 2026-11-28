"""Reconstruct PLAYER-026/030 terminal expectations independently of the engine.

Both modes are binding checks for minimal state scenarios, not legal full decks.
No client was run. Every expected result remains owner_report, officially_verified=false.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path

from client_compare import ROOT, compare, digest
from match_session import SimulationSession


def rules_hash():
    # Hash the complete Python engine surface; sorted names prevent ambiguous concatenation.
    return hashlib.sha256(b''.join(p.name.encode() + b'\0' + p.read_bytes() + b'\0'
        for p in sorted((ROOT / 'tools/sim').glob('*.py')))).hexdigest()


def run_cases():
    source = ROOT / 'data/mechanics/player-reports.json'
    reports = {r['id']: r for r in json.loads(source.read_text(encoding='utf-8'))['reports']}
    # Literals from the independently archived statements; never computed from actual output.
    definitions = (
        ('single-self', 'PLAYER-030', 'self', 0, 20, 'opp'),
        ('single-opp', 'PLAYER-030', 'opp', 20, 0, 'self'),
        ('simultaneous-self', 'PLAYER-026', 'self', 0, 0, 'opp'),
        ('simultaneous-opp', 'PLAYER-026', 'opp', 0, 0, 'self'),
    )
    items = []
    for mode in ('standard', 'classic'):
        for cid, report_id, active, self_hq, opp_hq, winner in definitions:
            report = reports[report_id]
            initial = {'self': {'hq': self_hq}, 'opp': {'hq': opp_hq}, 'active': active}
            session = SimulationSession({}, mode=mode)
            session.gs.active = active
            session.gs.players['self'].hq = self_hq
            session.gs.players['opp'].hq = opp_hq
            expected = {'schema': 1, 'case_id': mode + '-' + cid,
                'binding': {'mode': mode, 'pool_version': '218', 'pool_sha256': session.pool_hash,
                            'rules_sha256': rules_hash(), 'client_version': report['game_version']},
                'initial': initial, 'actions': [{'kind': 'read_outcome'}],
                'evidence': {'grade': 'owner_report', 'sources': [
                    {'path': source.relative_to(ROOT).as_posix(), 'sha256': digest(source),
                     'anchor': report['statement'], 'locator': report_id}]},
                'checkpoints': [{'step': 1, 'observed': {'outcome': {'winner': winner}}}]}
            actual = {key: copy.deepcopy(value) for key, value in expected.items() if key != 'evidence'}
            actual['checkpoints'] = [{'step': 1, 'observed': {
                'outcome': session.outcome(), 'state': session.observe(active), 'events': list(session.gs.log)}}]
            items.append({'expected': expected, 'actual': actual, 'comparison': compare(expected, actual)})
    return items


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', required=True, help='A new directory under artifacts/sim')
    args = parser.parse_args()
    folder = Path(args.output_dir).resolve()
    if not folder.is_relative_to((ROOT / 'artifacts/sim').resolve()):
        parser.error('output must be under artifacts/sim')
    folder.mkdir(parents=True, exist_ok=False)
    rows = run_cases()
    for row in rows:
        case_id = row['expected']['case_id']
        for side in ('expected', 'actual', 'comparison'):
            (folder / (case_id + '-' + side + '.json')).write_text(
                json.dumps(row[side], ensure_ascii=False, indent=2), encoding='utf-8')
    summary = {'item': 'ITEM-0030', 'cases': len(rows),
        'matched': sum(row['comparison']['matched'] for row in rows),
        'client_traces': 0, 'officially_verified': False,
        'scope': 'Owner-reported terminal rules in bound minimal states, not official client replay or complete match validation',
        'rows': [row['comparison'] for row in rows]}
    (folder / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print({key: value for key, value in summary.items() if key != 'rows'})
    return 0 if summary['matched'] == summary['cases'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
