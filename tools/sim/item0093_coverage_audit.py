"""ITEM-0093 disjoint stage accounting; static wiring is never whole-card proof."""
import json
import pathlib
import sys

SIM = pathlib.Path(__file__).resolve().parent
ROOT = SIM.parents[1]
sys.path.insert(0, str(SIM))
from facts import CardFacts
import effect_lang
from receipt_execution_coverage import audit
from receipt_order_execution import probe


def build():
    facts = CardFacts()
    compilation = effect_lang.coverage_multi(facts)
    execution = audit(facts)
    orders = probe(facts)
    states = execution['by_state']
    missing = sum(n for state, n in states.items()
                  if state in ('触发已归类但未接线', '触发未知')
                  or state.startswith('缺接线（多触发'))
    deliberate = sum(n for state, n in states.items() if state.startswith('有意拒绝'))
    candidates = execution['complete_cards'] - missing - deliberate
    replay = json.loads((ROOT / 'artifacts/sim/item0093-stage-20261011/batch-24.json').read_text(encoding='utf8'))
    order_counts = orders['summary']
    direct = order_counts['可直接结算']
    targeted = order_counts['需要目标或抉择（给目标就能结算）']
    half = order_counts['可直接结算（其中授予句被剥离＝半执行）']
    checks = {
        'compile_population': compilation['complete'] + compilation['partial'] + compilation['unmatched'] == compilation['cards_with_text'],
        'execution_unique_rows': len({r['card_id'] for r in execution['rows']}) == execution['complete_cards'],
        'execution_partition': sum(states.values()) == missing + deliberate + candidates == execution['complete_cards'],
        'grant_consumers': execution['grant_consumer_selfcheck']['passed'],
        'orders_partition': direct + order_counts['需要目标或抉择'] + order_counts['模板需要实例（编译主体待修）'] + order_counts['场景不足（空牌库/空场等）'] == order_counts['合计'],
        'targeted_partition': targeted + order_counts['需要目标或抉择（给目标仍不能）'] == order_counts['需要目标或抉择'],
        'replay': replay['summary']['matches'] == replay['summary']['replay_ok'] == replay['summary']['finished_by_outcome'] == 24 and replay['summary']['illegal_from_legal_list'] == 0,
    }
    return {
        'scope': '同一当前源码；编译、静态接线、行为调用、整卡证明、整局回放分层；不得相加',
        'compilation': {k: compilation[k] for k in ('cards_with_text','complete','partial','unmatched')},
        'static_execution_receipt': {'included': execution['complete_cards'], 'missing_wiring': missing,
                                     'deliberate_refusal': deliberate, 'wired_candidate_only': candidates,
                                     'grant_cards_with_structural_consumer': len(execution['grant_consumer_selfcheck']['cards']),
                                     'consumer_contracts': len(execution['grant_consumer_selfcheck']['checks'])},
        'order_behavior_minimal_scenario': {'total':order_counts['合计'], 'direct_ok':direct,
                                            'target_ok':targeted,'known_half_execution':half,
                                            'ok_without_known_half':direct + targeted - half,
                                            'whole_card_proof':0,
                                            'note':'成功返回不证明整卡所有效果；当前没有全池逐卡行为预期 oracle'},
        'whole_match_replay': {'matches': replay['summary']['matches'], 'replay_ok': replay['summary']['replay_ok'],
                               'batch_hash': replay['batch_hash']},
        'checks':checks, 'passed':all(checks.values())
    }


if __name__ == '__main__':
    result=build()
    target=ROOT/'artifacts/sim/item0093-stage-20261011/coverage-matrix.json'
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(result,ensure_ascii=False,indent=2))
    raise SystemExit(0 if result['passed'] else 1)
