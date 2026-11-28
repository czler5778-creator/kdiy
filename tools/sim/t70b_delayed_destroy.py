# -*- coding: utf-8 -*-
"""轮 328（Lead）：`t70_b`「下个友方回合结束时，消灭本单位。」

· 部署时登记（(实例, 部署回合)）；该方**下一个**回合结束时消灭。
· assumption：'下个友方回合结束'＝部署后**严格更晚**的该方回合结束（部署当回合结束不结算）。
"""
T70B_TEXT = '下个友方回合结束时，消灭本单位。'

ASSUMPTION = ('"下个友方回合结束"＝部署回合之后严格更晚的该方回合结束（当回合结束不结算）；'
              '离场/已消灭则跳过（幂等）。')


def _marks(gs):
    marks = getattr(gs, 't70b_marks', None)
    if marks is None:
        marks = []
        gs.t70b_marks = marks
    return marks


def on_deployed(actions, side, inst):
    if inst is None or getattr(inst, 'card_id', None) != 't70_b':
        return None
    gs = actions.gs
    _marks(gs).append({'inst': inst, 'side': side, 'deploy_turn': gs.turn})
    gs.log.append(('t70b_registered', side, getattr(inst, 'inst', None), gs.turn))
    return {'ok': True, 'assumption': ASSUMPTION}


def on_turn_end(actions, side):
    gs = actions.gs
    marks = _marks(gs)
    fired = []
    keep = []
    from damage import destroy_unit
    for mark in marks:
        inst = mark['inst']
        if mark['side'] != side or gs.turn <= mark['deploy_turn']:
            keep.append(mark)
            continue
        if getattr(inst, 'zone', None) not in ('support', 'frontline'):
            continue
        destroy_unit(actions, inst, reason='t70_b')
        fired.append(getattr(inst, 'inst', None))
    gs.t70b_marks = keep
    if fired:
        gs.log.append(('t70b_destroyed', side, fired))
        return {'ok': True, 'destroyed': fired, 'assumption': ASSUMPTION}
    return None
