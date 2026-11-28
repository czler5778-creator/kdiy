"""Offline recommendation cases and append-only human feedback. No provider calls."""
import argparse
import hashlib
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/mvp'))
from engine import Catalog, validate

STORE = ROOT / 'data/quality'
DIMENSIONS = ('legality', 'goal_satisfaction', 'explanation_accuracy', 'usability')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                   separators=(',', ':')).encode()).hexdigest()


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def text(value):
    return isinstance(value, str) and bool(value.strip())


def identifier(value):
    import re
    if not isinstance(value, str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}', value):
        raise ValueError('ID must be 1-80 ASCII letters, numbers, underscores or hyphens')
    return value


def write_new(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def validate_case(case):
    identifier(case['id'])
    if case['schema_version'] != 1 or case['kind'] != 'recommendation_case':
        raise ValueError('Unsupported case schema')
    if not text(case['request']['goal']):
        raise ValueError('Goal required')
    if not text(case['model']['execution']) or not text(case['model']['name']):
        raise ValueError('Model execution provenance required; unknown must be explicit')
    for key in ('catalog_version', 'profile_version', 'game_version', 'database_sha256'):
        if not case['data'].get(key):
            raise ValueError('Data provenance missing: ' + key)
    if 'reference_decks' not in case or not text(case['reference_status']):
        raise ValueError('Reference source/absence required')
    if not case['source'].get('sha256') or not text(case['source']['path']):
        raise ValueError('Source receipt required')
    if 'before' not in case or 'after' not in case or 'explanations' not in case:
        raise ValueError('Before/after and explanation required')
    return case


def save_case(case, store=STORE):
    validate_case(case)
    path = store / 'cases' / (case['id'] + '.json')
    if path.exists():
        if read(path) != case:
            raise ValueError('Case is immutable; create a new ID')
    else:
        write_new(path, case)
    return path


def load_case(case_id, store=STORE):
    return validate_case(read(store / 'cases' / (identifier(case_id) + '.json')))


def seed(store=STORE):
    source = ROOT / 'artifacts/item-0009/live-cases.json'
    receipt = read(ROOT / 'artifacts/item-0009/verification.json')
    assert file_hash(source) == receipt['hashes']['artifacts/item-0009/live-cases.json']
    catalog = Catalog()
    db = read(ROOT / 'artifacts/item-0003/official-verification.json')['database']
    result = []
    for entry in read(source):
        response = entry['response']
        proof = entry['name'] in ('zero_change', 'all_locked')
        model = response.get('model', {})
        case = {'schema_version': 1, 'kind': 'recommendation_case',
                'id': 'item0009-' + entry['name'],
                'source': {'path': source.relative_to(ROOT).as_posix(), 'sha256': file_hash(source),
                           'entry': entry['name'], 'captured_at': receipt['verified_at']},
                'request': entry['request'], 'before': response['original'], 'after': response['deck'],
                'status': response['status'], 'explanations': response.get('changes', []),
                'proof': response.get('proof'),
                'model': {'execution': 'local_proof_no_model_call' if proof else 'saved_live_response',
                          'name': 'not_called' if proof else model.get('model', 'unknown'),
                          'profile_id': entry['request'].get('model_id'),
                          'provider': 'not_called' if proof else model.get('url', 'unknown')},
                'data': {k: catalog.profile[k] for k in
                         ('game_version', 'catalog_version', 'profile_version', 'verified_at')},
                'reference_decks': [],
                'reference_status': 'No reference deck dataset used; ITEM-0014 pending',
                'coverage': 'One owner-confirmed Germany deck; inventory/budget/no-change variants; not all nations or modes'}
        case['data']['database_sha256'] = file_hash(ROOT / db)
        save_case(case, store)
        result.append(case['id'])
    return result


def validate_feedback(payload):
    if not isinstance(payload, dict):
        raise ValueError('Feedback must be an object')
    kind = payload.get('kind')
    if kind == 'human_evaluation':
        if not isinstance(payload.get('ratings'), dict) or set(payload['ratings']) != set(DIMENSIONS):
            raise ValueError('All four dimensions required')
        for rating in payload['ratings'].values():
            if not isinstance(rating, dict) or rating.get('result') not in ('pass', 'fail', 'uncertain', 'not_evaluated') or not text(rating.get('reason')):
                raise ValueError('Each dimension needs a result and reason')
        if not text(payload.get('reviewer')) or payload.get('reviewer_type') != 'human':
            raise ValueError('Human reviewer identity required')
    elif kind == 'user_decision':
        if payload.get('decision') not in ('accepted', 'rejected') or not text(payload.get('reason')) or not text(payload.get('user')):
            raise ValueError('Accepted/rejected needs user and reason')
    else:
        raise ValueError('Only human_evaluation and user_decision can be submitted')
    if set(payload) - ({'kind', 'ratings', 'reviewer', 'reviewer_type', 'context'} if kind == 'human_evaluation'
                       else {'kind', 'decision', 'reason', 'user', 'context'}):
        raise ValueError('Unsupported feedback fields')
    return payload


def append_event(case_id, payload, store=STORE):
    case = load_case(case_id, store)
    validate_feedback(payload)
    event = {'schema_version': 1, 'id': uuid.uuid4().hex,
             'case_id': case_id, 'case_sha256': digest(case),
             'recorded_at': datetime.now(timezone.utc).isoformat(), **payload}
    write_new(store / 'events' / (event['id'] + '.json'), event)
    return event


def compare(case_ids, store=STORE):
    catalog = Catalog()
    output = []
    for case_id in case_ids:
        case = load_case(case_id, store)
        if any(case['data'][k] != catalog.profile[k] for k in ('game_version', 'catalog_version', 'profile_version')):
            raise ValueError('Version mismatch; do not evaluate old effects with current data')
        db = read(ROOT / 'artifacts/item-0003/official-verification.json')['database']
        if case['data']['database_sha256'] != file_hash(ROOT / db):
            raise ValueError('Database mismatch')
        base = {'game_version': case['data']['game_version'], 'mode': case['request']['mode'],
                'original_deck': case['before'], 'constraints': case['request']['constraints']}
        events = []
        for path in sorted((store / 'events').glob('*.json')):
            event = read(path)
            if event['case_id'] == case_id:
                if event.get('schema_version') != 1 or event.get('id') != path.stem or not text(event.get('recorded_at')):
                    raise ValueError('Invalid stored event metadata')
                validate_feedback({k: v for k, v in event.items() if k not in
                                   ('schema_version', 'id', 'case_id', 'case_sha256', 'recorded_at')})
                if event['case_sha256'] != digest(case):
                    raise ValueError('Feedback case hash mismatch')
                events.append(event)
        events.sort(key=lambda e: (e['recorded_at'], e['id']))
        output.append({'id': case_id, 'case_sha256': digest(case), 'source': case['source'],
                       'model': case['model'], 'data': case['data'],
                       'program_validation': {name: validate({**base, 'deck': case[name]}, catalog.profile)
                                              for name in ('before', 'after')},
                       'construction_metrics': {name: catalog.diagnose(case[name]) for name in ('before', 'after')},
                       'human_evaluations': [e for e in events if e['kind'] == 'human_evaluation'],
                       'user_decisions': [e for e in events if e['kind'] == 'user_decision']})
    return {'schema_version': 1, 'cases': output,
            'scope': 'Program legality and construction metrics are not human quality ratings or measured win rates; absent feedback remains empty.'}


def review_packet(case_ids, store=STORE):
    catalog = Catalog()
    report = compare(case_ids, store)
    lines = ['# ITEM-0015 人工评价材料', '',
             '仅供评价所列历史方案；程序合法性与曲线读数不替代人工评价或实测胜率。', '',
             '每例请按合法性、目标满足、解释准确性、可用性填写通过/不通过/不确定/未评价与原因；另给接受/拒绝及原因。', '']
    for row in report['cases']:
        case = load_case(row['id'], store)
        lines += ['## ' + case['id'], '', '需求：' + case['request']['goal'], '',
                  '模型：' + case['model']['name'] + '；版本：' + str(case['data']['game_version']), '',
                  '样例内容哈希：' + row['case_sha256'], '',
                  '程序后组合法性：' + row['program_validation']['after']['status'], '',
                  '前组代码：`' + catalog.export(case['before']) + '`', '',
                  '后组代码：`' + catalog.export(case['after']) + '`', '']
        for change in case['explanations']:
            old, new = change['remove_card'], change['add_card']
            lines += ['- ' + str(change['count']) + '张：' + old['name'] + '（' + str(old['cost']) +
                      '费）→' + new['name'] + '（' + str(new['cost']) + '费）',
                      '  - 保存卡牌原文：' + (new['effect'] or '未提供'),
                      '  - 保存模型理由：' + change['reason']]
        if not case['explanations']:
            lines += ['本例无换卡；状态：' + case['status']]
        lines += ['', '已记录人工评价：' + str(len(row['human_evaluations'])) +
                  '；用户决策：' + str(len(row['user_decisions'])), '']
    return '\n'.join(lines)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('seed')
    new = commands.add_parser('case'); new.add_argument('file', type=Path)
    submit = commands.add_parser('submit'); submit.add_argument('case_id'); submit.add_argument('file', type=Path)
    report = commands.add_parser('compare'); report.add_argument('case_ids', nargs='+')
    review = commands.add_parser('review'); review.add_argument('case_ids', nargs='+')
    args = parser.parse_args()
    if args.command == 'seed': result = seed()
    elif args.command == 'case': result = str(save_case(read(args.file)))
    elif args.command == 'submit': result = append_event(args.case_id, read(args.file))
    elif args.command == 'review': result = review_packet(args.case_ids)
    else: result = compare(args.case_ids)
    print(result if args.command == 'review' else json.dumps(result, ensure_ascii=False, indent=2))
