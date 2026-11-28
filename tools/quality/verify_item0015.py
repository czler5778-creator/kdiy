"""Reproducible offline assertions; synthetic feedback never enters project records."""
import argparse
import copy
import json
import sys
import tempfile
from pathlib import Path
import feedback as f


def run(record=False):
    checks = []
    ids = f.seed()
    comparison = f.compare(ids)
    assert len(ids) == 5 and len(set(ids)) == 5
    checks.append('Five immutable historical cases; source capture hash verified')
    assert all(c['program_validation']['after']['valid'] for c in comparison['cases'])
    checks.append('Five after decks independently pass official v218 rules and player constraints')
    human_count = sum(len(c['human_evaluations']) for c in comparison['cases'])
    decision_count = sum(len(c['user_decisions']) for c in comparison['cases'])
    checks.append('Existing feedback preserved and validated; verifier creates no project feedback')
    sys.path.insert(0, str(f.ROOT/'collab-system/platform')); import core
    prerequisites = {i['id']: i['status'] for i in core.registry() if i['id'] in ('ITEM-0009', 'ITEM-0014')}
    owner_source = f.ROOT/'data/quality/owner-feedback-2026-10-02.md'
    owner_decisions = [e for c in comparison['cases'] for e in c['user_decisions']
                       if e.get('user') == '项目所有者' and e.get('context', {}).get('source') ==
                       'data/quality/owner-feedback-2026-10-02.md' and
                       e.get('context', {}).get('source_sha256') == f.file_hash(owner_source)]
    decision_pass = bool(owner_decisions)
    passed = 2 if decision_pass else 1
    coverage = {d: [c['id'] for c in comparison['cases'] if any(
        e['ratings'][d]['result'] != 'not_evaluated' for e in c['human_evaluations'])] for d in f.DIMENSIONS}
    assert sum(f.load_case(i)['model']['execution'] == 'local_proof_no_model_call' for i in ids) == 2
    assert all(f.load_case(i)['model']['name'] == 'deepseek-flash' for i in ids[:3])
    checks.append('Three saved model recommendations distinguished from two local proofs')
    with tempfile.TemporaryDirectory() as tmp:
        store = Path(tmp)
        case = f.load_case(ids[0]); f.save_case(case, store)
        def refused(callback):
            try: callback()
            except (ValueError, FileExistsError): return
            raise AssertionError('Expected refusal')
        changed = copy.deepcopy(case); changed['request']['goal'] = 'changed'
        refused(lambda: f.save_case(changed, store))
        checks.append('Existing sample overwrite refused')
        rating = {'kind': 'human_evaluation', 'reviewer': 'synthetic-test-only', 'reviewer_type': 'human',
                  'ratings': {d: {'result': 'uncertain', 'reason': 'Synthetic test, not actual human evidence'}
                              for d in f.DIMENSIONS}}
        first = f.append_event(case['id'], rating, store)
        for decision in ('accepted', 'rejected'):
            f.append_event(case['id'], {'kind': 'user_decision', 'decision': decision,
                                      'user': 'synthetic-test-only', 'reason': 'Synthetic boundary test'}, store)
        report = f.compare([case['id']], store)['cases'][0]
        assert len(report['human_evaluations']) == 1 and len(report['user_decisions']) == 2
        assert all(e['case_sha256'] == f.digest(case) for e in report['user_decisions'])
        checks.append('Four-dimension evaluation and both decision reasons retained as separate append-only events')
        invalid = copy.deepcopy(rating); del invalid['ratings']['usability']
        refused(lambda: f.append_event(case['id'], invalid, store))
        invalid = copy.deepcopy(rating); invalid['reviewer_type'] = 'bot'
        refused(lambda: f.append_event(case['id'], invalid, store))
        refused(lambda: f.append_event(case['id'], {'kind': 'user_decision', 'decision': 'accepted',
                                                 'user': 'test', 'reason': ''}, store))
        refused(lambda: f.append_event('../escape', rating, store))
        refused(lambda: f.append_event(case['id'], {'kind': 'program_validation'}, store))
        checks.append('Missing dimension, bot-as-human, empty decision reason, path traversal and injected program event refused')
        path = store/'events'/(first['id']+'.json'); damaged = f.read(path)
        damaged['case_sha256'] = 'wrong'; path.write_text(json.dumps(damaged), encoding='utf-8')
        refused(lambda: f.compare([case['id']], store))
        checks.append('Feedback tied to different sample content refused')
        path.unlink()
        path = store/'cases'/(case['id']+'.json'); damaged = copy.deepcopy(case)
        damaged['data']['game_version'] = 219; path.write_text(json.dumps(damaged), encoding='utf-8')
        refused(lambda: f.compare([case['id']], store))
        checks.append('Old/new game version mixing refused')
        damaged = copy.deepcopy(case); damaged['data']['database_sha256'] = 'wrong'
        path.write_text(json.dumps(damaged), encoding='utf-8')
        refused(lambda: f.compare([case['id']], store))
        checks.append('Changed card database refused')
        path.write_text(json.dumps(case), encoding='utf-8')
        event_path = next((store/'events').glob('*.json'))
        damaged = f.read(event_path); damaged['reason'] = ''
        event_path.write_text(json.dumps(damaged), encoding='utf-8')
        refused(lambda: f.compare([case['id']], store))
        checks.append('Malformed stored decision refused on replay')
    catalog = f.Catalog(); original = f.load_case(ids[0])['before']
    counts = {e['card_id']: e['count'] for e in original['cards']}
    alternatives = ['102_grenadier', '18_infantry_regiment', '30_infantry_regiment']
    assert all(catalog.cards[i]['cost'] == 1 and counts[i] == 4 for i in alternatives)
    checks.append('Owner 1-cost alternatives match captured card costs; sample already holds four copies each')
    art = f.ROOT/'artifacts/item-0015'; art.mkdir(parents=True, exist_ok=True)
    strategy_path = art/'card-evaluator-verification.json'
    strategy = f.read(strategy_path) if strategy_path.exists() else None
    if strategy:
        assert strategy['result'] == 'PASS'
        assert all(f.file_hash(f.ROOT/path) == sha for path, sha in strategy['hashes'].items()), 'Strategy evidence stale; rerun verify_card_evaluator.py'
    owner_plans_path = art/'owner-plans-verification.json'
    owner_plans = f.read(owner_plans_path) if owner_plans_path.exists() else None
    if owner_plans:
        assert owner_plans['result'] == 'PASS'
        assert all(f.file_hash(f.ROOT/path) == sha for path, sha in owner_plans['hashes'].items()), 'Owner-plan evidence stale; rerun verify_owner_plans.py'
    (art/'human-review.md').write_text(f.review_packet(ids), encoding='utf-8')
    (art/'comparison.json').write_text(json.dumps(comparison, ensure_ascii=False, indent=2), encoding='utf-8')
    evidence = {'item': 'ITEM-0015', 'delivery_type': 'bot可验证', 'assertions': checks,
                'assertion_count': len(checks), 'assertion_result': 'PASS',
                'acceptance': {'1': 'pending: owner strategy opinion recorded; human legality/usability and full explanation review missing',
                               '2': 'pass: owner accepted with reason and conditional copy weights, source hash verified' if decision_pass else 'pending: verified owner decision missing',
                               '3': 'pass: separated program metrics/human events and hash-linked comparison'},
                'passed': passed, 'total': 3, 'status': '待验证', 'human_dimension_coverage': coverage,
                'autonomous_evaluation': {'evidence':strategy_path.relative_to(f.ROOT).as_posix(),
                                          'assertions':strategy['assertion_count'], 'kind':'autonomous_heuristic_not_human'} if strategy else None,
                'owner_strategy_plans': {'evidence':owner_plans_path.relative_to(f.ROOT).as_posix(),
                                         'decks':owner_plans['owner_decks'], 'assertions':owner_plans['assertion_count'],
                                         'draw_empty_hand':'compatible when unload sequence permits'} if owner_plans else None,
                'real_human_evaluations': human_count, 'real_user_decisions': decision_count,
                'count_scope': 'Submitted identities are declared; counts alone do not pass subjective acceptance',
                'prerequisites': prerequisites,
                'not_verified': ['Human legality/usability and full explanation review',
                                 'Other four cases have no owner feedback', 'Optimal copy weights by whole-deck archetype', 'Client battles and win rate'],
                'formal_gates': '未配置未执行',
                'hashes': {p.relative_to(f.ROOT).as_posix(): f.file_hash(p) for p in
                           [Path(__file__), Path(f.__file__), art/'comparison.json', art/'human-review.md'] +
                           sorted((f.STORE/'cases').glob('*.json')) + sorted((f.STORE/'events').glob('*.json')) +
                           ([owner_source, Path(__file__).with_name('record_owner_feedback.py')] if owner_source.exists() else [])+
                           ([strategy_path] if strategy else [])+([owner_plans_path] if owner_plans else [])}}
    (art/'verification.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
    if record:
        item = next(i for i in core.registry() if i['id'] == 'ITEM-0015')
        backup = art/'register-before.json'
        if not backup.exists(): f.write_new(backup, item)
        core.update_item({'id': 'ITEM-0015', 'owner_role': 'Codex', 'origin_session': 'codex-item0015',
                          'evidence': 'docs/tasks/2026-10-01-KARDS开发路线配置.md · ITEM-0015所有者反馈；docs/tasks/2026-10-02-ITEM-0015-自主评价标准.md；tools/quality/README.md；重跑tools/quality/verify_card_evaluator.py、verify_owner_plans.py后verify_item0015.py --record；artifacts/item-0015/verification.json、comparison.json、card-evaluator-verification.json、strategy-comparison.json、owner-plans-verification.json；'+str(len(checks))+'组记录断言/5历史推荐独立校验；自主评价'+str(strategy['assertion_count'] if strategy else 0)+'组；所有者构筑/手牌循环'+str(owner_plans['assertion_count'] if owner_plans else 0)+'组；抽牌与空手依卸牌时序兼容；人工评价'+str(human_count)+'/用户决策'+str(decision_count)+'；①原人工口径部分、②'+('通过' if decision_pass else '待验证')+'、③通过，'+str(passed)+'/3；开放机制计划不限定卡组类别；自主分不冒充人工或胜率；尚未接入网页；前置读数'+str(prerequisites)+'；bot可验证；正式门禁未配置未执行'})
        core.record_verdict({'id': 'ITEM-0015', 'status': '待验证', 'origin_session': 'codex-item0015',
                             'results': [{'index': 1, 'result': 'fail', 'note': '已录入所有者策略意见；合法性/操作可用性未评，解释未全面审核，其他样例未评'},
                                         {'index': 2, 'result': 'pass' if decision_pass else 'fail', 'note': '模型/版本/前后组齐备；所有者接受及配比条件有原文/内容哈希证据' if decision_pass else '缺所有者来源可复核的真实决策'},
                                         {'index': 3, 'result': 'pass', 'note': '程序验证/构筑指标/主观评价分离，比较与来源哈希可追溯'}],
                             'note': str(passed)+'/3，所有者快攻/变速控制权重意见仅为玩家评价，不当官方规则或胜率；不修改前置或总项'})
    print(json.dumps(evidence, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--record', action='store_true')
    run(parser.parse_args().record)
