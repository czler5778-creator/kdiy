"""ITEM-0030: compare independently evidenced observations with engine checkpoints.

Only reported fields are compared. Owner reports are accepted as official reports
under the current project policy; original capture provenance stays separate.
CLI exits 2 for missing evidence, 1 for a drift
or invalid binding, and 0 for matching observations (see evidence grade).
"""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GRADES = {'owner_report', 'owner_decision', 'official_text', 'client_capture'}
SOURCE_ROOTS = ('data/mechanics', 'artifacts/mechanics', 'artifacts/sim/kards-api', 'docs/tasks')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def same(a, b):
    # JSON equality must distinguish true, 1, 1.0 and null/missing.
    return json.dumps(a, sort_keys=True, ensure_ascii=False, allow_nan=False) == json.dumps(b, sort_keys=True, ensure_ascii=False, allow_nan=False)


def source_file(root, relative):
    if not isinstance(relative, str):
        raise ValueError('source path must be a string')
    path = (root / relative).resolve()
    if not any(path.is_relative_to((root / folder).resolve()) for folder in SOURCE_ROOTS):
        raise ValueError('evidence must be an archived external source, not engine code or DIY material')
    if not path.is_file():
        raise ValueError('source is missing: ' + relative)
    return path


def validate_expected(expected, root):
    if not isinstance(expected, dict) or type(expected.get('schema')) is not int or expected['schema'] != 1:
        raise ValueError('schema must be integer 1')
    binding = expected.get('binding')
    if not isinstance(binding, dict) or binding.get('mode') not in ('standard', 'classic'):
        raise ValueError('mode must be standard or classic')
    for key in ('pool_version', 'pool_sha256', 'rules_sha256'):
        if not isinstance(binding.get(key), str) or not binding[key].strip():
            raise ValueError('missing binding: ' + key)
    for key in ('pool_sha256', 'rules_sha256'):
        if len(binding[key]) != 64 or any(c not in '0123456789abcdef' for c in binding[key]):
            raise ValueError('invalid SHA256: ' + key)
    if 'client_version' not in binding:
        raise ValueError('unknown client version must be explicit null')
    if binding['client_version'] is not None and (not isinstance(binding['client_version'], str) or not binding['client_version'].strip()):
        raise ValueError('invalid client version')
    if not isinstance(expected.get('initial'), dict) or not isinstance(expected.get('actions'), list) or not expected['actions']:
        raise ValueError('initial state and nonempty ordered actions required')
    evidence = expected.get('evidence')
    if not isinstance(evidence, dict) or evidence.get('grade') not in GRADES:
        raise ValueError('unsupported evidence grade; engine-derived expectations prohibited')
    refs = evidence.get('sources')
    if not isinstance(refs, list) or not refs:
        raise ValueError('independent source references required')
    for ref in refs:
        if not isinstance(ref, dict):
            raise ValueError('invalid source reference')
        path = source_file(root, ref.get('path'))
        if digest(path) != ref.get('sha256'):
            raise ValueError('source hash drift: ' + ref['path'])
        anchor = ref.get('anchor')
        if not isinstance(anchor, str) or not anchor or anchor not in path.read_text(encoding='utf-8'):
            raise ValueError('source anchor missing: ' + ref['path'])
    if evidence['grade'] == 'client_capture':
        if not binding['client_version'] or not isinstance(evidence.get('capture_method'), str) or not evidence['capture_method'].strip():
            raise ValueError('client capture requires version and actual capture method')
        captures = evidence.get('captures')
        if not isinstance(captures, list) or not captures:
            raise ValueError('raw client capture required')
        for capture in captures:
            if not isinstance(capture, dict):
                raise ValueError('invalid capture reference')
            path = source_file(root, capture.get('path'))
            if not path.stat().st_size or digest(path) != capture.get('sha256'):
                raise ValueError('capture missing, empty or hash drift')
    checks = expected.get('checkpoints')
    if not isinstance(checks, list) or len(checks) != len(expected['actions']):
        raise ValueError('one nonempty checkpoint per action required')
    for index, check in enumerate(checks):
        if not isinstance(check, dict) or type(check.get('step')) is not int or check['step'] != index + 1:
            raise ValueError('checkpoints must be in action order, without omissions')
        observed = check.get('observed')
        if not isinstance(observed, dict) or not observed or not leaves(observed):
            raise ValueError('empty observations cannot pass')


def leaves(value, prefix=()):
    if isinstance(value, dict):
        return [entry for key, child in value.items() for entry in leaves(child, prefix + (key,))]
    return [(prefix, value)]


def differences(expected, actual, prefix=()):
    result = []
    for path, value in leaves(expected, prefix):
        node = actual
        missing = False
        for key in path[len(prefix):]:
            if not isinstance(node, dict) or key not in node:
                missing = True
                break
            node = node[key]
        if missing or not same(value, node):
            result.append({'path': list(path), 'expected': value,
                           'actual': None if missing else node, 'actual_missing': missing})
    return result


def compare(expected, actual, *, root=ROOT):
    validate_expected(expected, root)
    if not isinstance(actual, dict) or type(actual.get('schema')) is not int or actual['schema'] != 1:
        raise ValueError('engine artifact schema must be integer 1')
    for key in ('case_id', 'binding', 'initial', 'actions'):
        if not same(expected.get(key), actual.get(key)):
            raise ValueError('comparison binding drift: ' + key)
    if not isinstance(expected.get('case_id'), str) or not expected['case_id'].strip():
        raise ValueError('case_id required')
    checks = actual.get('checkpoints')
    if not isinstance(checks, list):
        raise ValueError('engine checkpoints missing')
    rows = []
    for index, check in enumerate(expected['checkpoints']):
        got = checks[index] if index < len(checks) else {}
        if not isinstance(got, dict) or type(got.get('step')) is not int or got['step'] != check['step']:
            rows.append({'step': check['step'], 'path': ['step'], 'expected': check['step'],
                         'actual': got.get('step') if isinstance(got, dict) else None,
                         'actual_missing': not isinstance(got, dict) or 'step' not in got})
            continue
        rows.extend(dict(row, step=check['step']) for row in differences(check['observed'], got.get('observed', {})))
    if len(checks) > len(expected['checkpoints']):
        rows.append({'path': ['checkpoints', 'length'], 'expected': len(expected['checkpoints']), 'actual': len(checks)})
    grade = expected['evidence']['grade']
    policy_path = root / 'platform/verification-scope.json'
    policy = json.loads(policy_path.read_text(encoding='utf-8')) if policy_path.exists() else None
    owner_official = grade == 'owner_report' and policy is not None and policy['owner_reports']['authority'] == 'official_report'
    return {'case_id': expected['case_id'], 'matched': not rows, 'evidence_grade': grade,
            'evidence_authority': 'official_report' if owner_official else grade,
            'accepted_as_official_report': owner_official,
            'official_client_acceptance_required': bool(policy and policy['official_client_acceptance']['enabled']),
            'rule_report_conformant': not rows,
            'client_capture_bound': grade == 'client_capture', 'officially_verified': False,
            'limits': 'Only supplied observations compared; source/capture hashes do not establish authenticity, unobserved ordering, or full-rule coverage.',
            'observed_fields': sum(len(leaves(c['observed'])) for c in expected['checkpoints']),
            'differences': rows, 'first_difference_step': rows[0].get('step') if rows else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expected', required=True)
    parser.add_argument('--actual', required=True)
    parser.add_argument('--output', required=True, help='New report path; existing files are never overwritten')
    args = parser.parse_args()
    report_path = Path(args.output).resolve()
    if not report_path.is_relative_to((ROOT / 'artifacts/sim').resolve()):
        parser.error('output must be under artifacts/sim')
    try:
        report = compare(json.loads(Path(args.expected).read_text(encoding='utf-8')),
                         json.loads(Path(args.actual).read_text(encoding='utf-8')))
    except (ValueError, OSError) as error:
        report = {'matched': False, 'officially_verified': False, 'error': str(error)}
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False))
    return 2 if 'error' in report else (1 if not report.get('matched') else 0)


if __name__ == '__main__':
    raise SystemExit(main())
