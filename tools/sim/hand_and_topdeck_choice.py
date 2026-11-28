# -*- coding: utf-8 -*-
"""**手牌位次 / 卡组顶选择 / 手牌授予"使用时"触发面**（轮 314）。

· `hmas_warramunga`「选择 1 张手牌。将其移至最左侧。若是澳新军团牌，使其获得 -1 花费。」
  `choice`＝手牌下标；移到最左；若该牌 `faction == 'Anzac'` ⇒ 自身花费 -1（永久，进手牌账本）。
· `corps_command`「使最左侧和最右侧手牌获得：“使用时，随机消灭 1 个敌方单位。”」
  给两张手牌写 `granted_ability_text`；被打出/部署后由 `on_card_used` 执行内层（随机消灭 1 个敌方单位）。
· `exploit_the_gap`「若前线有友方单位，从卡组顶 3 张单位中选择 1 张，使其获得闪击且花费为 0，
  将其余 2 张置于卡组底。」`choice`＝候选下标（默认 0）。
"""
import random_ops

HMAS_TEXT = '选择 1 张手牌。将其移至最左侧。若是澳新军团牌，使其获得 -1 花费。'
CORPS_TEXT = '使最左侧和最右侧手牌获得：“使用时，随机消灭 1 个敌方单位。”'
EXPLOIT_TEXT = ('若前线有友方单位，从卡组顶 3 张单位中选择 1 张，使其获得闪击且花费为 0，'
                '将其余 2 张置于卡组底。')
USED_INNER = '使用时，随机消灭 1 个敌方单位。'

ASSUMPTION = ('"选择 1 张手牌"按 `choice` 下标（缺省 0）；"澳新军团"按 `faction == Anzac`；'
              '"卡组顶 3 张单位"按卡组顺序取前 3 张**单位**牌，其余 2 张依序置于卡组底；'
              '"使用时"内层在**打出/部署成功后**执行一次。')


def plan(text):
    body = (text or '').strip()
    kind = {HMAS_TEXT: 'hmas', CORPS_TEXT: 'corps', EXPLOIT_TEXT: 'exploit'}.get(body)
    return {'kind': kind} if kind else None


def run(actions, side, text, target=None, choice=None, card_inst=None):
    spec = plan(text)
    if spec is None:
        return None
    gs = actions.gs
    player = gs.players[side]
    if spec['kind'] == 'hmas':
        if not player.hand:
            return {'ok': False, 'reason': '手牌为空'}
        index = 0 if choice is None else int(choice)
        if index < 0 or index >= len(player.hand):
            return {'ok': False, 'reason': '手牌下标越界'}
        card = player.hand.pop(index)
        player.hand.insert(0, card)
        discount = 0
        if gs.facts.get(card.card_id).get('faction') == 'Anzac':
            card.cost_delta = (getattr(card, 'cost_delta', 0) or 0) - 1
            discount = -1
        gs.log.append(('hmas_move_leftmost', side, card.card_id, discount))
        return {'ok': True, 'moved': card.card_id, 'discount': discount, 'assumption': ASSUMPTION}
    if spec['kind'] == 'corps':
        if len(player.hand) < 1:
            return {'ok': False, 'reason': '手牌为空'}
        # 牌文里的"最左侧和最右侧手牌"是**除本牌之外**的手牌（本牌正在被打出）。
        rest_hand = [c for c in player.hand if getattr(c, 'inst', None) != getattr(card_inst, 'inst', None)]
        if not rest_hand:
            return {'ok': False, 'reason': '打出本牌后没有其他手牌'}
        picked = []
        for card in {id(rest_hand[0]): rest_hand[0], id(rest_hand[-1]): rest_hand[-1]}.values():
            granted = getattr(card, 'granted_ability_text', None)
            if granted is None:
                granted = []
                card.granted_ability_text = granted
            granted.append(USED_INNER)
            picked.append(getattr(card, 'inst', None))
        gs.log.append(('corps_command_grant', side, picked))
        return {'ok': True, 'granted': picked, 'assumption': ASSUMPTION}
    # exploit_the_gap
    frontline = [u for u in player.units_on_board()
                 if u is not None and getattr(u, 'zone', None) == 'frontline']
    if not frontline:
        return {'ok': False, 'reason': '前线没有友方单位'}
    candidates = [c for c in player.deck if gs.facts.get(c.card_id).get('type') != 'order'][:3]
    if not candidates:
        return {'ok': False, 'reason': '卡组里没有单位'}
    index = 0 if choice is None else int(choice)
    index = max(0, min(index, len(candidates) - 1))
    chosen = candidates[index]
    rest = [c for c in candidates if c is not chosen]
    player.deck.remove(chosen)
    for card in rest:
        player.deck.remove(card)
    for card in rest:
        player.deck.append(card)
    chosen.move_to('hand')
    player.hand.append(chosen)
    chosen.cost_delta = (getattr(chosen, 'cost_delta', 0) or 0) - (gs.facts.get(chosen.card_id).get('cost') or 0)
    keywords = getattr(chosen, 'granted_keywords', None)
    if keywords is None:
        keywords = set()
        chosen.granted_keywords = keywords
    keywords.add('blitz')
    gs.log.append(('exploit_the_gap', side, chosen.card_id, [c.card_id for c in rest]))
    return {'ok': True, 'chosen': chosen.card_id, 'rest_to_bottom': [c.card_id for c in rest],
            'assumption': ASSUMPTION}


def on_card_used(actions, side, inst):
    """`corps_command` 授予的「使用时，随机消灭 1 个敌方单位。」在打出/部署成功后执行。"""
    if inst is None:
        return None
    granted = getattr(inst, 'granted_ability_text', None) or []
    if USED_INNER not in granted:
        return None
    gs = actions.gs
    enemy = 'opp' if side == 'self' else 'self'
    targets = [u for u in gs.players[enemy].units_on_board() if u is not None]
    if targets:
        rng = random_ops.effect_rng(actions)
        victim = rng.choose(targets)
        from damage import destroy_unit
        destroy_unit(actions, victim, reason='corps_command:使用时')
        fired = getattr(victim, 'inst', None)
    else:
        fired = None
    granted.remove(USED_INNER)
    gs.log.append(('corps_command_used', side, getattr(inst, 'inst', None), fired))
    return {'kind': 'corps_command_used', 'victim': fired}
