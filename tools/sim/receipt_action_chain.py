"""行动链回执：第 30 步兵团把行动费压到 0 后，同一回合能行动几次、每次回多少蓝。

跑：python -X utf8 tools/sim/receipt_action_chain.py --write
"""
import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions, Event  # noqa: E402
from facts import SUPPORT, CardFacts  # noqa: E402
from measure import run_action_loop, state_fingerprint  # noqa: E402
from scenario import build_state, describe  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
TIGER = 'king_tiger'
INF30 = '30_infantry_regiment'
BLUE = 'blue_legion'
GREN = '3rd_panzergrenadier'
TANK35 = '35t_tank'


def find_ids(facts, names):
    """按中文名找 id（避免我手抄 id 出错）。"""
    out = {}
    for i, c in facts.catalog.cards.items():
        if c.get('name') in names:
            out[c['name']] = i
    return out


def run(max_iter=8):
    facts = CardFacts()
    ids = find_ids(facts, {'第 30 步兵团', '蓝色军团', '第 3 装甲掷弹兵团', '35(t) 坦克'})
    gs = build_state(facts, {'self': {'slots': 12, 'cp': 30, 'support': [TIGER, None, None, None]}})
    # 铺场面：行动链的辅助件
    for name, cid in ids.items():
        if name == '第 30 步兵团':
            for _ in range(3):
                gs.players['self'].place(gs.new_instance(cid, 'self', SUPPORT), SUPPORT)
        else:
            gs.players['self'].place(gs.new_instance(cid, 'self', SUPPORT), SUPPORT)
    gs.players['self'].place(gs.new_instance(TIGER, 'self', SUPPORT), SUPPORT)  # 第二张虎王
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    tiger = [i for i in gs.players['self'].units_on_board() if i.card_id == TIGER][0]
    before = describe(gs)
    before_cost = max(0, (facts.get(tiger.card_id)['operation_cost'] or 0) + tiger.action_cost_delta)
    summary = run_action_loop(actions, 'self', tiger, max_iter=max_iter)
    detail = summary['iterations_detail']
    return {'gs': gs, 'actions': actions, 'ids': ids, 'before': before,
            'before_cost': before_cost, 'summary': summary, 'detail': detail,
            'tiger': tiger}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    data = run()
    tiger = data['tiger']
    detail = data['detail']
    receipt = {
        'scope': '行动链：第 30 步兵团（友方德国单位行动后本单位 -1 行动花费，最低 0）'
                 '＋ 虎王（自身行动后按部队规模回蓝）＋ 蓝色军团/第 3 装甲掷弹兵团（按行动给 +1+1）',
        'initial_state': data['before'],
        'helpers': data['ids'],
        'tiger_action_cost_before': data['before_cost'],
        'tiger_action_cost_after': [row['action_cost'] for row in detail],
        'cp_gain_per_action': [row['cp_gain'] for row in detail],
        'net_per_iteration': [row['net'] for row in detail],
        'actions_run': len(detail),
        'stop_reason': data['summary']['stop_reason'],
        'tiger_action_cost_delta_final': tiger.action_cost_delta,
        'growth_mutations': _summarize(data['actions']),
        'notes': [
            '行动费修正最低 0（所有者 2026-10-06：「第 30 步兵团会减到0」）',
            '虎王回蓝是"本单位行动后"触发 → 每张虎王只在自己行动时结算',
            'max_iter 是安全阀，不代表循环有限',
        ],
        'assumptions': [
            '未实现：35(t) 的部署减费、豹式坦克 A 型的行动次数成长（本回执未铺这两张）',
            '+1+1 只记进 mutations 与日志，尚未写回单位面板（M3 再补属性写回）',
        ],
    }
    print('虎王行动费：初始 %d → 逐轮 %s' % (data['before_cost'], receipt['tiger_action_cost_after']))
    print('每次回蓝：%s ｜ 净：%s ｜ 行动 %d 次 ｜ 停因：%s'
          % (receipt['cp_gain_per_action'], receipt['net_per_iteration'],
             receipt['actions_run'], receipt['stop_reason']))
    print('第 30 步兵团累计给虎王减费：%d' % tiger.action_cost_delta)
    if args.write:
        target = ROOT / 'artifacts/sim/action-chain-receipt.json'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
        print('已写', target)
    return 0


def _summarize(actions):
    from collections import Counter
    return dict(Counter(m.kind for m in actions.mutations))


if __name__ == '__main__':
    raise SystemExit(main())
