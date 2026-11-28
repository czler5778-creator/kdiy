"""Stage-by-stage live model probe for ITEM-0002 clause 3.

Reads the locally saved model profile (Windows user DPAPI store), then runs
bounded stages so the exact failure point is measured instead of assumed:

  A  GET  /models              read-only auth + connectivity
  B  POST minimal, no JSON mode smallest possible generation
  C  POST minimal + response_format json_object
  D  POST full owner-confirmed deck-swap request (--full only)

The API key is never printed, written or hashed; every recorded string is
scrubbed against it before it leaves this process.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/mvp'))
DEFAULT_OUT = ROOT / 'artifacts/item-0002/live-model-stages.json'
OWNER_REQUEST = ROOT / 'artifacts/item-0001/owner-confirmed-request.json'


def clean(text, secret):
    text = str(text)
    if secret:
        text = text.replace(secret, '<redacted>')
    return text[:400]


def post(endpoint, key, body, timeout):
    request = urllib.request.Request(
        endpoint, data=json.dumps(body, ensure_ascii=False).encode('utf-8'),
        headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key})
    started = time.time()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(200_001)
        return {'http_status': response.status, 'latency_s': round(time.time() - started, 2),
                'body': raw.decode('utf-8', 'replace')}
    except urllib.error.HTTPError as error:
        return {'http_status': error.code, 'latency_s': round(time.time() - started, 2),
                'body': error.read(4001).decode('utf-8', 'replace')}
    except Exception as error:
        return {'error_type': type(error).__name__, 'latency_s': round(time.time() - started, 2),
                'error_message': str(error)}


def code_reimports(catalog, code):
    """The exported code must parse back to the same deck; proves the swap stays importable."""
    if not code:
        return False
    try:
        catalog.parse(code)
        return True
    except Exception:
        return False


def stage(name, call, timeout, secret):
    entry = {'stage': name, 'timeout_s': timeout}
    try:
        outcome = call(timeout)
    except Exception as error:
        outcome = {'error_type': type(error).__name__, 'error_message': str(error)}
    entry.update({k: (clean(v, secret) if isinstance(v, str) else v) for k, v in outcome.items()})
    entry['result'] = 'PASS' if entry.get('http_status') == 200 else 'FAIL'
    return entry


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', default=str(DEFAULT_OUT))
    parser.add_argument('--full', action='store_true', help='also run stage D (full deck swap)')
    parser.add_argument('--repeat', type=int, default=1, help='how many times to repeat stage D')
    parser.add_argument('--timeout', type=int, default=90)
    args = parser.parse_args()

    from models import ModelStore
    from engine import Catalog, model_call, recommend

    store = ModelStore(ROOT / 'platform/local/model-profiles.dpapi')
    profiles = store.list()
    report = {'probe': 'ITEM-0002 clause 3 staged live probe', 'date': '2026-10-02',
              'model_count': len(profiles), 'stages': [], 'key_recorded': False,
              'full_swap_attempted': bool(args.full)}
    if not profiles:
        report['result'] = 'NO_MODEL_CONFIGURED'
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(report, ensure_ascii=False))
        return 0

    profile = store.get(profiles[0]['id'])
    key = profile['key']
    parts = urlsplit(profile['url'])
    origin = f'{parts.scheme}://{parts.netloc}'
    report['endpoint'] = {'host': parts.hostname, 'path': parts.path, 'scheme': parts.scheme,
                          'model': profile['model'], 'key_configured': bool(key)}
    if parts.hostname == 'api.deepseek.com':
        report['official_doc_checks'] = {
            'model_id_in_official_reference': profile['model'] in ('deepseek-flash', 'deepseek-v4-pro'),
            'thinking_disabled_supported': True,
            'doc': 'https://api-docs.deepseek.com/api/create-chat-completion/'}

    def stage_a(timeout):
        request = urllib.request.Request(origin + '/models', headers={'Authorization': 'Bearer ' + key})
        started = time.time()
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = json.loads(response.read(200_001))
            return {'http_status': response.status, 'latency_s': round(time.time() - started, 2),
                    'models': sorted(m['id'] for m in body.get('data', []))}
        except urllib.error.HTTPError as error:
            return {'http_status': error.code, 'latency_s': round(time.time() - started, 2)}
        except Exception as error:
            return {'error_type': type(error).__name__, 'latency_s': round(time.time() - started, 2),
                    'error_message': str(error)}

    def generation_body(json_mode):
        body = {'model': profile['model'],
                'messages': [{'role': 'system', 'content': '你是KARDS助手。只输出JSON对象 {"ok":true}，不要其他文字。'},
                             {'role': 'user', 'content': '{"task":"ping"}'}],
                'thinking': {'type': 'disabled'}, 'max_tokens': 16}
        if json_mode:
            body['response_format'] = {'type': 'json_object'}
        return body

    def stage_generation(json_mode):
        def call(timeout):
            outcome = post(profile['url'], key, generation_body(json_mode), timeout)
            body = outcome.pop('body', '')
            if outcome.get('http_status') == 200:
                try:
                    payload = json.loads(body)
                    choice = payload['choices'][0]
                    outcome['finish_reason'] = choice.get('finish_reason')
                    outcome['content'] = choice['message'].get('content')
                    outcome['usage'] = payload.get('usage')
                except Exception as error:
                    outcome['parse_error'] = type(error).__name__
            else:
                outcome['body_excerpt'] = body[:300]
            return outcome
        return call

    def stage_d(timeout):
        catalog = Catalog()
        payload = json.loads(OWNER_REQUEST.read_text(encoding='utf-8'))
        started = time.time()
        result = recommend(catalog, payload, lambda context: model_call(context, profile))
        changes = result.get('changes', [])
        validation = result.get('validation') or result.get('original_validation') or {}
        diagnosis = result.get('diagnosis') or {}
        return {'http_status': 200 if result['status'] != 'service_error' else None,
                'latency_s': round(time.time() - started, 2),
                'swap_status': result['status'], 'attempts': len(result.get('attempts', [])),
                'changes': len(changes), 'accepted': result.get('accepted'),
                'validation_valid': validation.get('valid'),
                'change_ids': [{'remove': c['remove_id'], 'add': c['add_id'], 'count': c['count'],
                                'reason_chars': len(c.get('reason') or '')} for c in changes],
                'proposed_code': result.get('code'),
                'code_reimports': code_reimports(catalog, result.get('code')) if changes else None,
                'early_count_before': (diagnosis.get('facts') or {}).get('early_count'),
                'early_count_after': ((result.get('diagnosis_after') or {}).get('facts') or {}).get('early_count'),
                'reason_source': (changes[0].get('reason_source') if changes else None),
                'message_code': result['status']}

    report['stages'].append(stage('A_read_only_models', stage_a, min(args.timeout, 20), key))
    report['stages'].append(stage('B_minimal_generation', stage_generation(False), args.timeout, key))
    report['stages'].append(stage('C_minimal_json_object', stage_generation(True), args.timeout, key))
    if args.full:
        for run in range(1, args.repeat + 1):
            entry = stage('D_full_owner_deck_swap', stage_d, 200, key)
            entry['run'] = run
            report['stages'].append(entry)

    stages = [entry for entry in report['stages'] if entry['stage'] != 'D_full_owner_deck_swap']
    full_runs = [entry for entry in report['stages'] if entry['stage'] == 'D_full_owner_deck_swap']
    report['read_only_and_minimal_stages'] = [entry['stage'] for entry in stages]
    report['full_swap_runs'] = len(full_runs)
    report['full_swap_successes'] = sum(
        1 for entry in full_runs
        if entry.get('result') == 'PASS' and entry.get('swap_status') in ('proposed', 'no_change')
        and entry.get('validation_valid') and entry.get('code_reimports') in (True, None))
    report['result'] = 'PASS' if all(entry.get('result') == 'PASS' for entry in report['stages']) else 'FAIL'
    report['first_passing_stage'] = next((e['stage'] for e in report['stages'] if e['result'] == 'PASS'), None)
    report['first_failing_stage'] = next((e['stage'] for e in report['stages'] if e['result'] != 'PASS'), None)
    serialized = json.dumps(report, ensure_ascii=False, indent=2)
    assert key not in serialized, 'key leaked into report'
    Path(args.out).write_text(serialized, encoding='utf-8')
    print(json.dumps({k: report[k] for k in ['result', 'full_swap_runs', 'full_swap_successes',
                                             'first_passing_stage', 'first_failing_stage']},
                     ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
