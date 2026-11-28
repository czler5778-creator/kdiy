"""一次读齐**所有** pin 相关的全局读数（ITEM-0091 提速，Lead 工作流）。

为什么需要它：此前每轮要跑 3-4 次全量 `round_kit`（每次 ~8 分钟）来"发现"旧期望漂移了多少，
再逐个文件改。真正的原因是**逐条猜**：先跑一次拿到 1-2 条失败信息，改完再跑，反复多次。
本脚本把所有会被读数影响的量**一次算清**（编译三档、回执分档、manifest／移动、逐卡主张、
抉择尺、指令分桶、缺口排行），Lead 只需照它做**一遍** pin 同步，然后跑**一次**全量套件。

用法：
    python -X utf8 tools/sim/read_pins.py            # 人读
    python -X utf8 tools/sim/read_pins.py --json out.json
"""
import argparse
import json
import pathlib
import sys

SIM = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(SIM))

from facts import CardFacts  # noqa: E402
import effect_lang  # noqa: E402
import receipt_execution_coverage as receipt  # noqa: E402
import card_rule_layer  # noqa: E402


def collect():
    facts = CardFacts()
    coverage = effect_lang.coverage_multi(facts)
    report = receipt.audit(facts)
    rows = {row['card_id']: row for row in report['rows']}
    by_state = report['by_state'] or {}
    claims, undrained, unserved, evidence = card_rule_layer.card_rule_layer(facts)

    data = {
        'compile': {key: coverage[key] for key in ('complete', 'partial', 'unmatched')},
        'compile_gap': coverage['unmatched'],
        'receipt': {
            'included': report['complete_cards'],
            'categorized_unwired': by_state.get('触发已归类但未接线'),
            'play_and_resolve': by_state.get('打出即结算'),
            'deploy_wired': by_state.get('部署已接线'),
            'multi_trigger': by_state.get('缺接线（多触发：另有未接线触发段）'),
            'no_row': sum(1 for row in report['rows']
                          if row.get('state') in (None, '触发未知')),
        },
        'claims': {'total': len(claims), 'undrained': sorted(undrained),
                   'unserved': sorted(unserved), 'cards': sorted(claims)},
    }

    # manifest / 移动（machine_turn_support 派生）
    try:
        import machine_turn_support as mts
        manifest = mts.turn_support_manifest(facts)
        data['manifest'] = len(manifest)
    except Exception as exc:                                    # noqa: BLE001
        data['manifest'] = 'n/a: %s' % exc

    # 抉择尺（第三把尺）
    try:
        import choice_program
        cards, summary = choice_program.audit()
        data['choice'] = {key: summary.get(key) for key in
                          ('servable', 'refused', 'unmapped_branches', 'total')}
    except Exception as exc:                                    # noqa: BLE001
        data['choice'] = 'n/a: %s' % exc

    # 指令分桶
    try:
        import receipt_order_execution as probe
        data['order'] = probe.probe(facts)['summary']
    except Exception as exc:                                    # noqa: BLE001
        data['order'] = 'n/a: %s' % exc
    # ── **标准 pin 的确切值**（提速第二轮：pin 只认读数，不推导）──
    # `caliber_a` 的三元组＝(已归类未接线, 多触发, 无行)，其 `EXPECTED_UNWIRED`＝三者之和；
    # `final_claims` 的 `unwired_total` 同值；`complete_cards`／`claims`／`manifest` 各自独立。
    categorized = data['receipt'].get('categorized_unwired')
    multi = data['receipt'].get('multi_trigger')
    unknown = data['receipt'].get('no_row')
    triple = (categorized, multi, unknown)
    derivable = all(isinstance(v, int) for v in triple)
    data['pins'] = {
        'unwired_triple': triple,
        'unwired_total': sum(triple) if derivable else None,
        'complete_cards': data['receipt'].get('included'),
        'claims_total': data['claims']['total'],
        'manifest': data.get('manifest'),
        'compile': dict(data['compile']),
        'order': data.get('order'),
        # 推不出来的（必须由各自套件的运行给出）：明确列出，避免"我猜"
        'not_derivable': ['重活套件 test_sim_deploy_action_adversarial 的 supported/unsupported/own_blocked',
                          'wording 套件的 counts（以它自写 adversarial.json 为准）',
                          'machine_move 的 EXPECTED_MOVE_OK / EXPECTED_MOVE_REJECTED',
                          'gap_cost_ranking 的 exact_match 下界'],
    }

    return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--json', default='')
    args = parser.parse_args()
    data = collect()
    if args.json:
        pathlib.Path(args.json).write_text(
            json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
        print('已写', args.json)
    print(json.dumps({key: value for key, value in data.items()
                      if key not in ('claims', 'order')}, ensure_ascii=False, indent=2,
                     default=str))
    print('order 分桶:', json.dumps(data.get('order'), ensure_ascii=False, default=str))
    print('claims 数:', data['claims']['total'], '| unserved:', data['claims']['unserved'])


if __name__ == '__main__':
    main()
