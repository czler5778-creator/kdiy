# -*- coding: utf-8 -*-
"""**预报流程**（轮 301，所有者 R53 口径完整实现）。

R53 原文：预报 → 选大方向（蓝天/迷雾/狂风）→ 每个费用档（2k/4k/6k）从 3 个变体里**随机展示 1 个**
（共 3 张）→ 玩家 **3 选 1** → **下个友方回合开始时（抽牌后）** 加入手牌；一方一回合只能**使用**一个天气；
可以**预报多次**；预报本身无费用；未选中的 2 张弃置；预报展示对对手不可见；入口牌不打出。

本层：`forecast()` 是**唯一预报入口**；`on_turn_begin()` 把已选牌在抽牌后加入手牌；
`play_weather_card()` 是天气牌（含预报生成的 `wx_*` 虚拟卡）的唯一打出入口（含"一回合一个天气"限制）。
"""
import random_ops

import weather_cards

ASSUMPTION = ('R53：预报无费用；每次预报独立成组、未选中的 2 张弃置；选中的牌在下个友方回合开始时（抽牌后）入手；'
              '一方一回合只能使用一个天气（预报不限次数）；天气牌按 R57 属"凭空造"的卡组外卡。')

ENTRY_IDS = set(weather_cards.ENTRY_CARDS)


def _direction_list():
    return list(weather_cards.DIRECTIONS)


def forecast(actions, side, direction=None, pick=None):
    """一次预报：选方向 → 每费档随机展示 1 张 → 3 选 1 → 进 pending（下个友方回合抽牌后入手）。"""
    gs = actions.gs
    rng = random_ops.effect_rng(actions)
    directions = _direction_list()
    if direction is None:
        direction = rng.choose(directions)
    if direction not in directions:
        return {'ok': False, 'reason': '未知方向：%r' % (direction,)}
    shown = []
    for tier in weather_cards.TIERS:
        variants = weather_cards.variants_for(direction, tier)
        shown.append(rng.choose(variants))
    if pick is None:
        pick = rng.randrange(len(shown)) if hasattr(rng, 'randrange') else 0
    if not (0 <= int(pick) < len(shown)):
        return {'ok': False, 'reason': '选择越界：%r' % (pick,)}
    chosen = shown[int(pick)]
    pending = getattr(gs, 'weather_pending', None)
    if pending is None:
        pending = []
        gs.weather_pending = pending
    pending.append({'side': side, 'turn': gs.turn, 'card_id': chosen['card_id'],
                    'direction': direction, 'tier': chosen['tier']})
    gs.log.append(('forecast', side, direction, chosen['card_id'], gs.turn))
    actions.mutations.append(__import__('actions').Mutation('forecast', None,
                                                           direction=direction,
                                                           card_id=chosen['card_id']))
    receipts = on_forecast_observers(actions, side)
    return {'ok': True, 'direction': direction, 'shown': [row['card_id'] for row in shown],
            'chosen': chosen['card_id'], 'observers': receipts, 'assumption': ASSUMPTION}


# 预报观察者（逐卡精确文本；同层唯一记账点）
OBSERVER_PREFIXES = [
    ('友方预报时，抽 1 张牌', 'draw_one'),
    ('友方预报时，使其他友方单位获得 +1+1', 'group_buff_others'),
]

OBSERVER_TEXTS = {
    '友方预报时，抽 1 张牌。': 'draw_one',
    '友方预报时，使其他友方单位获得 +1+1。': 'group_buff_others',
}


def on_forecast_observers(actions, side):
    gs = actions.gs
    receipts = []
    for unit in gs.players[side].units_on_board():
        text = (gs.facts.effective_text(unit) or '').strip()
        kind = None
        for sentence in text.replace('\r', '').split('。'):
            sentence = sentence.strip()
            for prefix, key in OBSERVER_PREFIXES:
                if sentence.startswith(prefix):
                    kind = key
                    break
            if kind is not None:
                break
        if kind is None:
            continue
        if kind == 'draw_one':
            actions.deck.draw(side, 1, actions, normal_turn_draw=False)
            receipts.append({'card_id': unit.card_id, 'kind': kind})
        else:
            touched = []
            for other in gs.players[side].units_on_board():
                if getattr(other, 'inst', None) == getattr(unit, 'inst', None):
                    continue
                other.attack_delta += 1
                other.defense_delta += 1
                touched.append(getattr(other, 'inst', None))
            receipts.append({'card_id': unit.card_id, 'kind': kind, 'touched': touched})
    if receipts:
        gs.log.append(('forecast_observers', side, len(receipts)))
    return receipts


def on_turn_begin(actions, side):
    """下个友方回合开始（抽牌后）：把已选定但未入手的天气牌加入手牌（手牌满 ⇒ 作废并记日志）。"""
    gs = actions.gs
    pending = getattr(gs, 'weather_pending', None) or []
    if not pending:
        return []
    player = gs.players[side]
    delivered = []
    remaining = []
    for row in pending:
        if row.get('side') != side or gs.turn <= row.get('turn', 0):
            remaining.append(row)
            continue
        import facts as _facts_mod
        _limit = getattr(_facts_mod.HAND_LIMIT, 'value', 9)
        if len(player.hand) >= int(_limit):
            gs.log.append(('forecast_hand_full', side, row.get('card_id')))
            delivered.append({'card_id': row.get('card_id'), 'skipped': 'hand_full'})
            continue
        inst = gs.new_instance(row['card_id'], side, 'hand')
        player.hand.append(inst)
        actions.mutations.append(__import__('actions').Mutation('forecast_deliver', inst))
        gs.log.append(('forecast_delivered', side, row.get('card_id')))
        delivered.append({'card_id': row.get('card_id')})
    gs.weather_pending = remaining
    return delivered


def weather_cards_in_hand(gs, side):
    return [inst for inst in gs.players[side].hand
            if weather_cards.is_weather_card(inst.card_id) or inst.card_id in ENTRY_IDS]


def is_weather_card(card_id):
    return weather_cards.is_weather_card(card_id) or card_id in ENTRY_IDS


def may_use_weather(gs, side):
    used = getattr(gs, 'weather_used', None) or {}
    return not used.get((gs.turn, side))


def mark_weather_used(gs, side):
    used = getattr(gs, 'weather_used', None)
    if used is None:
        used = {}
        gs.weather_used = used
    used[(gs.turn, side)] = True


DEPLOY_FORECAST = '部署：预报'
HQ_ATTACK_FORECAST = '本单位攻击敌方总部后，预报。'
MOVE_FRONTLINE_FORECAST = '友方回合中，移至前线时，获得 +1+1，预报。'


DEPLOY_FORECAST_CARDS = frozenset(('coastwatchers', 'kawanishi_h8k'))


def on_deploy(actions, side, deployed):
    """「部署：预报」（`coastwatchers`／`kawanishi_h8k`）——部署成功的公共位置调用。"""
    gs = actions.gs
    # 只对**整卡已接线**的这两张生效；其它「部署：预报」卡（如 yokosuka_e14y 还带条件抽牌）
    # 保持 fail-closed，避免只执行预报这一半（半执行）。
    text = (gs.facts.effective_text(deployed) or '').strip()
    if DEPLOY_FORECAST not in text:
        return None
    # 轮 219 迁移前置：219 的 yokosuka_e14y 整卡只有「部署：预报。」——按文本精确触发；
    # 218 版该卡还有"若指挥点数为 0，抽 1 张牌"句，因此不会命中（保持旧行为，不半执行）。
    import re as _re_219
    _norm = _re_219.sub(r'\s+', '', text)
    _norm = _re_219.sub(r'\s+', '', text)
    if (getattr(deployed, 'card_id', None) not in DEPLOY_FORECAST_CARDS
            and _norm != _re_219.sub(r'\s+', '', DEPLOY_FORECAST + '。')):
        return None
    return forecast(actions, side)


def on_attack_hq(actions, side, attacker):
    """`kingfisher`「本单位攻击敌方总部后，预报。」"""
    gs = actions.gs
    if (gs.facts.effective_text(attacker) or '').strip() != HQ_ATTACK_FORECAST:
        return None
    return forecast(actions, side)


def on_move_frontline(actions, side, unit):
    """`duck`「友方回合中，移至前线时，获得 +1+1，预报。」（仅友方回合）"""
    gs = actions.gs
    if getattr(gs, 'active', None) != side:
        return None
    if (gs.facts.effective_text(unit) or '').strip() != MOVE_FRONTLINE_FORECAST:
        return None
    unit.attack_delta += 1
    unit.defense_delta += 1
    gs.log.append(('duck_frontline_buff', getattr(unit, 'inst', None)))
    return forecast(actions, side)


WEATHER_DISCOUNT_TEXT = '友方天气牌具有 -1 花费。'


def weather_cost_delta(gs, inst):
    """`coastwatchers`「友方天气牌具有 -1 花费」——只对天气牌生效（每条来源一次）。"""
    if not is_weather_card(getattr(inst, 'card_id', None)):
        return 0
    owner = getattr(inst, 'owner', None)
    if owner is None:
        return 0
    sources = 0
    for unit in gs.players[owner].units_on_board():
        text = (gs.facts.effective_text(unit) or '').strip()
        if WEATHER_DISCOUNT_TEXT in text:
            sources += 1
    return -1 * sources
