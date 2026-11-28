# -*- coding: utf-8 -*-
"""**第四回合抽取 + 卡组奇费德国牌减费**（轮 324）：`front_and_homeland`。

牌文：「在第四回合抽取。使卡组中的所有奇数花费的德国卡牌获得 -1 花费。」（原文含 CRLF）
· 打出后登记永久标记；**第 4 回合开始**时抽 1 张（只一次）。
· 该方**奇数花费的德国卡牌**费用 **-1**（卡组/手牌一致，`auras.cost_delta` 消费）。
"""
FRONT_AND_HOMELAND_TEXT = '在第四回合抽取。使卡组中的所有奇数花费的德国卡牌获得 -1 花费。'

ASSUMPTION = ('"在第四回合抽取"按**第 4 回合开始**抽 1 张（一次性；第 4 回合早已过则不再触发）；'
              '"奇数花费的德国卡牌"按 `faction == Germany` 且印刷费用为奇数；减费对手牌/卡组同口径。')


def plan(text):
    # 牌文里是**字面** `\r\n`（反斜杠+r+反斜杠+n），不是真实换行，两种都要吃掉。
    body = (text or '').replace('\\r\\n', '').replace('\r\n', '')
    body = body.replace('\r', '').replace('\n', '').strip()
    return {'kind': 'front_and_homeland'} if body == FRONT_AND_HOMELAND_TEXT else None


def run(actions, side, text, target=None, choice=None, card_inst=None):
    if plan(text) is None:
        return None
    gs = actions.gs
    gs.front_and_homeland = {'side': side, 'turn': gs.turn, 'drawn_turn': None}
    gs.log.append(('front_and_homeland_set', side, gs.turn))
    return {'ok': True, 'assumption': ASSUMPTION}


def on_turn_begin(actions, side):
    """第 4 回合开始抽 1（一次性）。"""
    gs = actions.gs
    rule = getattr(gs, 'front_and_homeland', None)
    if not rule or rule.get('side') != side:
        return None
    if rule.get('drawn_turn') is not None:
        return None
    if gs.turn < 4:
        return None
    drawn = actions.deck.draw(side, 1, actions, normal_turn_draw=False)
    rule['drawn_turn'] = gs.turn
    gs.log.append(('front_and_homeland_draw', side, gs.turn))
    return {'ok': True, 'drawn': drawn, 'assumption': ASSUMPTION}


def cost_delta(gs, inst):
    """该方奇数花费的德国卡牌 -1 花费。"""
    rule = getattr(gs, 'front_and_homeland', None)
    if not rule:
        return 0
    owner = getattr(inst, 'owner', None)
    if owner != rule.get('side'):
        return 0
    row = gs.facts.get(inst.card_id)
    if row.get('faction') != 'Germany':
        return 0
    cost = int(row.get('cost') or 0)
    if cost % 2 == 0:
        return 0
    return -1
