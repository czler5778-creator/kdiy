# -*- coding: utf-8 -*-
"""**群体永久 +A+B / 弃牌落点**（轮 299）。

A. `110e_rgiment_motoris`「每回合，友方首次洗切友方卡组时，使**其他**友方单位获得 +1+1。」
   触发头已认（`deck_shuffled` + first 守卫），此前只差正文执行器：本层补「群体永久数值增益」，
   `其他` ⇒ 排除来源自身（牌文写「其他」）；数值直接写 `attack_delta/defense_delta`（牌文无时长 ⇒ 永久）。

B. `m4a1`「…友方因敌方弃牌时，抽取此牌。」——观察者：友方**因敌方**弃牌时，把「此牌」从**卡组/弃牌堆**
   移到手牌（R55 同类口径：按卡号匹配牌文）。
"""
import re

from sources import CARD_TEXT

GROUP_BUFF_RE = re.compile(
    r'^使(?P<scope>其他|所有|全体|全部)友方(?P<filter>[^，。]{0,12}?)获得 *(?P<attack>[+-]\d)(?P<defense>[+-]\d)。?$')

ASSUMPTION = ('群体永久增益：直接写 attack_delta/defense_delta（牌文无"直到回合结束" ⇒ 永久）；'
              '「其他」排除来源自身；"抽取此牌"＝从卡组/弃牌堆移到手牌（按牌文精确匹配）。')

DRAW_SELF_TEXT = '无法被敌方指令指向。友方因敌方弃牌时，抽取此牌。'


def plan_group_buff(body):
    match = GROUP_BUFF_RE.match((body or '').strip())
    if match is None:
        return None
    return {'exclude_self': match.group('scope') == '其他',
            'attack': int(match.group('attack')),
            'defense': int(match.group('defense')),
            'filter': match.group('filter').strip()}


def run_group_buff(actions, source, body):
    spec = plan_group_buff(body)
    if spec is None:
        return None
    gs = actions.gs
    side = getattr(source, 'owner', None)
    touched = []
    for unit in gs.players[side].units_on_board():
        if unit is None:
            continue
        if spec['exclude_self'] and getattr(unit, 'inst', None) == getattr(source, 'inst', None):
            continue
        unit.attack_delta = (getattr(unit, 'attack_delta', 0) or 0) + spec['attack']
        unit.defense_delta = (getattr(unit, 'defense_delta', 0) or 0) + spec['defense']
        touched.append(getattr(unit, 'inst', None))
    gs.log.append(('group_buff_perm', getattr(source, 'inst', None), len(touched)))
    return {'ok': True, 'touched': touched, 'attack': spec['attack'],
            'defense': spec['defense'], 'assumption': ASSUMPTION}


class DiscardDrawSelfObserver:
    """`m4a1`：友方因敌方弃牌时，抽取此牌（从卡组/弃牌堆到手中）。"""

    kind = 'card_discarded'
    basis = CARD_TEXT
    text_pattern = '友方因敌方弃牌时，抽取此牌。'

    def matches(self, gs, event):
        return event is not None and event.side in gs.players

    def _observers(self, gs, side):
        out = []
        for zone in (gs.players[side].deck, gs.players[side].discard,
                     gs.players[side].hand):
            for inst in zone:
                if (gs.facts.effective_text(inst) or '').strip() == DRAW_SELF_TEXT:
                    out.append(inst)
        return out

    def apply(self, actions, event):
        gs = actions.gs
        side = event.side
        by_side = getattr(event, 'data', {}).get('by_side')
        if by_side is None or by_side == side:
            return []
        drew = []
        player = gs.players[side]
        for inst in self._observers(gs, side):
            if inst in player.hand:
                continue
            if inst in player.deck:
                player.deck.remove(inst)
            elif inst in player.discard:
                player.discard.remove(inst)
            else:
                continue
            inst.move_to('hand')
            player.hand.append(inst)
            actions.mutations.append(__import__('actions').Mutation('draw', inst, source='m4a1'))
            gs.log.append(('m4a1_draw_self', side, getattr(inst, 'inst', None)))
            drew.append(getattr(inst, 'inst', None))
        return drew


def plan_draw_self(body):
    return {'body': body} if (body or '').strip() == '抽取此牌' else None


def run_draw_self(actions, source):
    """把来源牌从卡组/弃牌堆移到手牌（`m4a1`）。"""
    gs = actions.gs
    side = getattr(source, 'owner', None)
    player = gs.players[side]
    for zone in (player.deck, player.discard):
        if source in zone:
            zone.remove(source)
            source.move_to('hand')
            player.hand.append(source)
            actions.mutations.append(__import__('actions').Mutation('draw', source,
                                                                   source='draw_self'))
            gs.log.append(('draw_self', side, getattr(source, 'inst', None)))
            return {'ok': True, 'drew': getattr(source, 'inst', None),
                    'assumption': ASSUMPTION}
    return {'ok': True, 'drew': None, 'assumption': ASSUMPTION}


DISCARD_LANDING = {'改为加入支援阵线': 'support', '改为加入战场': 'support',
                   '改为加入总部相邻处': 'support', '改为加入前线': 'frontline'}


def plan_discard_landing(body):
    zone = DISCARD_LANDING.get((body or '').strip())
    return {'zone': zone} if zone else None


RIGHTMOST_LANDINGS = frozenset(('改为加入战场', '改为加入总部相邻处'))


def run_discard_landing(actions, source, body):
    """被弃掉时改为加入指定阵线（占用空位；无空位则保持弃牌堆并记日志）。"""
    spec = plan_discard_landing(body)
    if spec is None:
        return None
    gs = actions.gs
    side = getattr(source, 'owner', None)
    player = gs.players[side]
    if source in player.discard:
        player.discard.remove(source)
    elif source in player.hand:
        player.hand.remove(source)
    if player.free_slots(spec['zone']) <= 0:
        gs.log.append(('discard_landing_no_space', getattr(source, 'inst', None), spec['zone']))
        return {'ok': True, 'placed': None, 'zone': spec['zone'], 'reason': 'no_space',
                'assumption': ASSUMPTION}
    if (body or '').strip() in RIGHTMOST_LANDINGS:
        lane = player.lane(spec['zone'])
        placed = None
        for index in range(len(lane) - 1, -1, -1):
            if lane[index] is None:
                placed = player.place(source, spec['zone'], index)
                break
        if placed is None:
            gs.log.append(('discard_landing_no_space_rightmost', getattr(source, 'inst', None)))
            return {'ok': True, 'placed': None, 'reason': 'no_space',
                    'assumption': ASSUMPTION}
    else:
        player.place(source, spec['zone'])
    actions.mutations.append(__import__('actions').Mutation('move', source, to=spec['zone']))
    gs.log.append(('discard_landing', getattr(source, 'inst', None), spec['zone']))
    return {'ok': True, 'placed': getattr(source, 'inst', None), 'zone': spec['zone'],
            'assumption': ASSUMPTION}


def on_enemy_discard(actions, discarding_side, discarded, by_side):
    """敌方导致弃牌后的**统一回执钩子**（唯一调用点：effect_lang 的敌方弃牌出口）。

    · 被弃的牌若是「被弃掉时，改为加入X阵线/战场」⇒ 落点改写；
    · 该方卡组/弃牌/手牌里若有「因敌方弃牌时，抽取此牌」⇒ 抽到手中。
    """
    gs = actions.gs
    receipts = []
    text = (gs.facts.effective_text(discarded) or '').strip()
    first = text.split('。')[0] if text else ''
    body = first.split('，', 1)[1].strip() if '，' in first else first.strip()
    landing = plan_discard_landing(body)
    if landing is not None:
        results = run_discard_landing(actions, discarded, body)
        receipts.append({'kind': 'discard_landing', 'result': results})
    player = gs.players[discarding_side]
    for zone in (player.deck, player.discard, player.hand):
        for inst in list(zone):
            if (gs.facts.effective_text(inst) or '').strip() != DRAW_SELF_TEXT:
                continue
            drawn = run_draw_self(actions, inst)
            receipts.append({'kind': 'draw_self', 'result': drawn})
    return receipts


DEPLOY_RANDOM_DISCARD = '部署：随机弃 1 张牌。'


def on_deploy(actions, side, deployed):
    """`g4m1_betty` 的部署部分：「部署：随机弃 1 张牌。」（部署成功的公共位置调用）。"""
    gs = actions.gs
    text = (gs.facts.effective_text(deployed) or '').strip()
    if DEPLOY_RANDOM_DISCARD not in text:
        return []
    player = gs.players[side]
    if not player.hand:
        return []
    import random_ops
    rng = random_ops.effect_rng(actions)
    chosen = rng.choose(player.hand)
    player.hand.remove(chosen)
    chosen.move_to('discard')
    player.discard.append(chosen)
    actions.mutations.append(__import__('actions').Mutation('discard', chosen,
                                                           reason='g4m1_deploy'))
    gs.log.append(('g4m1_deploy_discard', side, getattr(chosen, 'inst', None)))
    return [getattr(chosen, 'inst', None)]
