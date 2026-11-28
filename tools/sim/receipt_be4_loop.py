"""别4 OTK 循环回执：执行器实际跑出的迭代、费用、离场与伤害（M1 交付物）。

跑：python -X utf8 tools/sim/receipt_be4_loop.py --write
"""
import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import CANNOT_RETREAT, Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from measure import run_deploy_loop, state_fingerprint  # noqa: E402
from scenario import build_state, describe  # noqa: E402
from sources import collect_sources  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

BE4 = 'beriev_be4'
KANAZAWA = 'kanazawa_regiment'
ROOT = pathlib.Path(__file__).resolve().parents[2]


def run(max_iter=12):
    facts = CardFacts()
    gs = build_state(facts, {'self': {
        'slots': 12, 'cp': 12,
        'support': [BE4, KANAZAWA, None, None],
        'protect': {0: [CANNOT_RETREAT]},
        'hand': [(BE4, 3)]}})
    registry = RuleRegistry()
    actions = Actions(gs, registry.as_actions_rules())
    summary = run_deploy_loop(actions, 'self', BE4, max_iter=max_iter)
    return gs, actions, registry, summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    gs, actions, registry, summary = run()
    detail = summary['iterations_detail']
    # 执行器观察到的规律（不写死公式）
    zero_after_first = all(row['cost'] == 0 for row in detail[1:])
    receipt = {
        'scope': '别4 OTK 循环：由 L1 执行器实际执行（状态迁移＋state hash），非公式推导',
        'initial_state': describe(gs),
        'iterations': detail,
        'observed': {
            'first_iteration_cost': detail[0]['cost'] if detail else None,
            'all_zero_after_first': zero_after_first,
            'retreats_total': summary['retreats_total'],
            'hq_damage': summary['hq_damage'],
            'damage_per_iteration': sorted({row['retreats'] * 2 for row in detail if row['retreats']}),
            'stop_reason': summary['stop_reason'],
        },
        'run_summary': {k: v for k, v in summary.items() if k != 'iterations_detail'},
        'rules_used': [s.as_dict() for s in registry.sources],
        'rule_sources': collect_sources(registry.sources),
        'final_fingerprint': state_fingerprint(gs),
        'notes': [
            '首次迭代 1 费（场上只有 1 张减费件），此后恒 0 费（场上 2 张减费件）',
            '每次迭代 = 1 次部署 ＋ 1 次离场（未贴的那张回手）＝ 2 点总部伤害',
            '被"无法撤退"保护的那张**始终不动**（Q2：挡一切撤退）',
            '迭代上限由本次执行的 max_iter 决定；这只证明"可重复"，不证明"无限"',
        ],
    }
    print(json.dumps(receipt['observed'], ensure_ascii=False, indent=2))
    print()
    print('逐轮：')
    for row in detail:
        print('  #%d 费=%d CP %d→%d 撤退=%d 场上=%d 手上同名=%d'
              % (row['iteration'], row['cost'], row['cp_before'], row['cp_after'],
                 row['retreats'], row['support_used'], row['hand_copies']))
    print()
    print('规则来源：%s' % receipt['rule_sources'])
    if args.write:
        target = ROOT / 'artifacts/sim/be4-loop-receipt.json'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
        print('已写', target)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
