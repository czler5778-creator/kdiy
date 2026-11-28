# -*- coding: utf-8 -*-
"""轮 331（Lead）：`betasom`「开发 1 张海军牌。使卡组顶的牌算作是海军，直到下个友方回合结束。」

· 开发：复用 `develop_capture._develop_pool`（入手落点）。
· "算作是海军"（R58）：给**当前卡组顶**的实例 `granted_keywords.add('naval')`，并登记到期（该方下个回合结束移除）。
  R58 规定"算作"只加判据——`naval_rules.is_naval_instance` 是既有消费点。
"""
BETASOM_TEXT = '开发 1 张海军牌。使卡组顶的牌算作是海军，直到下个友方回合结束。'

ASSUMPTION = ('"下个友方回合结束"＝该方回合结束时回收（登记回合之后严格更晚的该方回合结束）；'
              '只标记**当前**卡组顶那一张实例；"算作海军"只加 `granted_keywords` 的 naval 判据（R58）。')


def plan_kind(text):
    return 'betasom' if (text or '').strip() == BETASOM_TEXT else None


def _marks(gs):
    marks = getattr(gs, 'betasom_marks', None)
    if marks is None:
        marks = []
        gs.betasom_marks = marks
    return marks


def run_betasom(actions, side, target=None, choice=None, card_inst=None):
    gs = actions.gs
    import develop_capture
    import card_word_filters
    naval = [cid for cid in gs.facts.catalog.cards
             if card_word_filters.matches_word(gs.facts, cid, '海军') is True]
    developed = develop_capture._develop_pool(actions, side, naval, choice, '海军牌')
    if not developed.get('ok'):
        return {'ok': False, 'reason': developed.get('reason', 'no_naval_card'),
                'assumption': ASSUMPTION}
    top = gs.players[side].deck[0] if gs.players[side].deck else None
    if top is not None:
        top.granted_keywords.add('naval')
        _marks(gs).append({'side': side, 'inst': top.inst, 'turn': gs.turn})
    gs.log.append(('betasom', side, developed.get('developed'),
                   getattr(top, 'inst', None), gs.turn))
    return {'ok': True, 'developed': developed.get('developed'),
            'top': getattr(top, 'inst', None), 'assumption': ASSUMPTION}


def on_turn_end(actions, side):
    gs = actions.gs
    marks = _marks(gs)
    released = []
    keep = []
    for mark in marks:
        if mark['side'] != side or gs.turn <= mark['turn']:
            keep.append(mark)
            continue
        inst = gs.find(mark['inst'])
        if inst is not None:
            inst.granted_keywords.discard('naval')
        released.append(mark['inst'])
    gs.betasom_marks = keep
    if released:
        gs.log.append(('betasom_release', side, released))
        return {'ok': True, 'released': released, 'assumption': ASSUMPTION}
    return None
