# -*- coding: utf-8 -*-
"""**重复效果直到无消灭**（轮 296）：`crossfire`「对所有敌方单位造成 1 点伤害。若有单位被消灭，重复此效果。」

口径（R60）：重复到**某次没有单位被消灭**为止；每事件最多 **200 次**（所有者裁定的护栏）；
每次重复执行「对所有敌方单位造成 1 点伤害」这一句（编译复用 `effect_lang`），消灭判定＝敌方在场单位数减少。
"""
import effect_lang

TEXT = '对所有敌方单位造成 1 点伤害。若有单位被消灭，重复此效果。'
BODY = '对所有敌方单位造成 1 点伤害'
MAX_ITERATIONS = 200

ASSUMPTION = ('重复到"某轮无消灭"；每事件最多 200 次（R60 护栏）；消灭判定＝敌方在场单位数减少。')


def plan(text):
    if (text or '').strip() != TEXT:
        return None
    compiled = effect_lang.compile_effect(BODY, 'order')
    if compiled is None or not compiled.get('run'):
        return None
    return {'body': BODY, 'compiled': compiled}


def run(actions, side, text):
    parsed = plan(text)
    if parsed is None:
        return None
    gs = actions.gs
    enemy = 'opp' if side == 'self' else 'self'
    iterations = []
    for index in range(MAX_ITERATIONS):
        before_alive = len(gs.players[enemy].units_on_board())
        result = parsed['compiled']['run'](actions, side)
        after_alive = len(gs.players[enemy].units_on_board())
        iterations.append({'index': index + 1, 'before': before_alive,
                           'after': after_alive, 'killed': before_alive - after_alive})
        if not result or not result.get('ok'):
            return {'ok': False, 'reason': (result or {}).get('reason'),
                    'iterations': iterations, 'assumption': ASSUMPTION}
        if after_alive >= before_alive:
            break
    gs.log.append(('repeat_until_no_kill', side, len(iterations)))
    return {'ok': True, 'iterations': iterations, 'assumption': ASSUMPTION}
