"""虎王＋第二战线 回执：复制 → 复制回来的那个回合（OTK 回合）的行动账本。

跑：python -X utf8 tools/sim/receipt_tiger_secondfront.py --write
"""
import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from facts import SUPPORT, CardFacts  # noqa: E402
from measure import run_action_loop  # noqa: E402
from scenario import build_state, describe  # noqa: E402
from second_front import SecondFront  # noqa: E402
from triggers import RuleRegistry  # noqa: E402
from turns import TurnEngine  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
TIGER = 'king_tiger'
SECOND = 'second_front'
GERMANS = ('101_infantry_regiment', '102_grenadier', '104_panzergrenadier')


def run(max_iter=6):
    facts = CardFacts()
    gs = build_state(facts, {'self': {'slots': 12, 'cp': 20,
                                      'support': [TIGER, None, None, None],
                                      'hand': [SECOND, TIGER]}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    turns = TurnEngine(gs)
    front = SecondFront(actions, turns)
    before = describe(gs)
    # ① 施放第二战线：把场上的虎王移出，排程"下个敌方回合结束时返回并复制"
    spell = front.resolve('self', gs.players['self'].support[0])
    # ② 推进：回合 2 敌方（未到期）→ 回合 3（返回并复制）
    turn2 = turns.advance('opp')
    turn3 = turns.advance('self')
    # ③ 复制回来的那个回合＝OTK 回合：补场面后让虎王自己行动，看回蓝
    for cid in GERMANS:
        gs.players['self'].place(gs.new_instance(cid, 'self', SUPPORT), SUPPORT)
    tigers = [i for i in gs.players['self'].units_on_board() if i.card_id == TIGER]
    gs.players['self'].command_points = 30
    summary = run_action_loop(actions, 'self', tigers[0], max_iter=max_iter)
    german = sum(1 for i in gs.players['self'].units_on_board()
                 if gs.facts.get(i.card_id)['faction'] == 'Germany')
    return {'gs': gs, 'actions': actions, 'turns': turns, 'front': front, 'before': before,
            'spell': spell, 'turn2': turn2, 'turn3': turn3, 'tigers': tigers,
            'german': german, 'summary': summary}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    data = run()
    gs, summary = data['gs'], data['summary']
    receipt = {
        'scope': '虎王＋第二战线：第二战线把 1 张虎王变成 2 张；OTK 发生在**复制回来的那个回合**',
        'initial_state': data['before'],
        'second_front': {'removed': data['spell']['removed'], 'fire_turn': data['spell']['fire_turn'],
                         'note': data['spell']['note'], 'source': data['spell']['source']},
        'turn2_fired': data['turn2'],
        'turn3_fired': [{'label': f['label'], 'result': f['result']} for f in data['turn3']],
        'otk_turn': {
            'tigers_on_field': len(data['tigers']),
            'german_units_on_field': data['german'],
            'action_cost': summary['iterations_detail'][0]['action_cost'] if summary['iterations_detail'] else None,
            'cp_gain_per_action': sorted({r['cp_gain'] for r in summary['iterations_detail']}),
            'net_per_iteration': summary['net_per_iteration'],
            'iterations_run': len(summary['iterations_detail']),
            'stop_reason': summary['stop_reason'],
        },
        'notes': [
            '第二战线的"返回并复制"**不触发部署类效果**（所有者 2026-10-06 口径）',
            '虎王回蓝是"**本单位**行动后"触发 → 一张虎王一次行动只结算自己那一次',
            '回蓝量＝2×在场德国单位数；因此"复制出两张虎王 ＋ 铺好场面"是这套的关键',
            'max_iter 是安全阀：不代表循环有限',
        ],
        'assumptions': [
            '本回执未建模：第 30 步兵团的减行动费、蓝色军团的按支出 +1+1、第 3 装甲掷弹兵团的 +1+1、'
            '35(t) 的部署减费、豹式坦克 A 型的行动次数成长——它们是"行动链"的底层，尚未实现',
        ],
    }
    print('第二战线：移除 %s，%d 回合结束时返回并复制' % (data['spell']['removed'], data['spell']['fire_turn']))
    print('回合 2 到期结算:', len(data['turn2']))
    print('回合 3 到期结算:', json.dumps(receipt['turn3_fired'], ensure_ascii=False)[:160])
    print('OTK 回合：虎王 %d 张、德国单位 %d 个、行动费 %s、每次回蓝 %s、净 %s'
          % (receipt['otk_turn']['tigers_on_field'], data['german'],
             receipt['otk_turn']['action_cost'], receipt['otk_turn']['cp_gain_per_action'],
             receipt['otk_turn']['net_per_iteration']))
    if args.write:
        target = ROOT / 'artifacts/sim/tiger-secondfront-receipt.json'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
        print('已写', target)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
