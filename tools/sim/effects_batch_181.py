r"""**轮 181 批：3 张卡**（ITEM-0091；机制族＝"具名加入阵线"＋"位置型行动费光环"）。

  · `momentum`「若前线没有敌方单位，将 2 个"一号坦克 B 型"加入前线。」
    —— 条件加入：敌方前线为空时，把 2 个 `panzer_ib` 放进**我方前线**（复用既有 `_add_to_lane` 口径）。
  · `line_of_engagement`「将 2 张"轻步兵"加入战场，若可能，将其中 1 张加入前线。」
    —— 加入 2 个 `light_infantry`：可能时 1 张进前线、其余进支援阵线。
  · `raaf_walrus_vet`「本单位左侧所有单位具有 -1 行动花费。」
    —— 位置型行动费光环：aura `{op_cost: -1, left_of_source: True}`；读取方＝`auras.op_cost_delta`
    （已被 `Actions.act` 消费）；本层给 `auras._matches` 补"来源左侧同阵线"判定。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern
from facts import FRONTLINE, SUPPORT

declare_combined(('momentum_add_named_to_frontline', 'add_two_named_one_frontline',
                  'aura_left_op_cost_minus_one'))
declare_priority(('momentum_add_named_to_frontline', 'add_two_named_one_frontline',
                  'aura_left_op_cost_minus_one'))

MOMENTUM_RE = re.compile(r'^(?:若前线没有敌方单位|〇+)\s*[，,]\s*将 *2 *个“[^”]+”加入前线 *。?$')
LINE_RE = re.compile(r'^将 *2 *张“[^”]+”加入战场 *[，,]\s*若可能 *[，,]\s*将其中 *1 *张加入前线 *。?$')
AURA_LEFT_RE = re.compile(r'^本单位左侧所有单位具有 *-1 *行动花费 *。?$')

ASSUMPTION = ('`momentum`/`line_of_engagement` 的落点与既有"加入阵线"口径一致（frontline/support 空位优先；'
              '前线被敌方占据时不可加入）；`raaf_walrus_vet`："左侧"＝同一阵线中索引更小的格子（与相邻口径同源）')


def _add_to_lane(actions, side, lane, card_id, count):
    gs = actions.gs
    player = gs.players[side]
    placed = []
    for _ in range(count):
        if player.free_slots(lane) <= 0:
            break
        inst = gs.new_instance(card_id, side, lane)
        if player.place(inst, lane) is None:
            break
        inst.deployed_turn = gs.turn
        placed.append(inst.inst)
        gs.log.append(('add_to_lane', side, card_id, lane, inst.inst))
    return placed


def _card_id_by_name(gs, name):
    for card_id in sorted(gs.facts.catalog.cards):
        if (gs.facts.get(card_id).get('name') or '') == name:
            return card_id
    return None


def _named_in_text(text):
    match = re.search(r'“([^”]+)”', text or '')
    return match.group(1) if match else None


@pattern('momentum_add_named_to_frontline')
def _momentum(actions, side, text, card_id):
    if MOMENTUM_RE.match((text or '').strip()) is None:
        return None
    name = _named_in_text(text)

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        enemy = 'opp' if side_ == 'self' else 'self'
        if any(inst is not None for inst in gs.players[enemy].frontline):
            return {'ok': True, 'placed': [], 'reason': '敌方前线仍有单位（条件不成立，零动作）',
                    'assumption': ASSUMPTION}
        token = _card_id_by_name(gs, name)
        if token is None:
            return {'ok': False, 'reason': '卡池找不到具名 token：%s' % name}
        placed = _add_to_lane(actions_, side_, FRONTLINE, token, 2)
        return {'ok': True, 'placed': placed, 'card_id': token, 'assumption': ASSUMPTION}

    return {'name': 'momentum_add_named_to_frontline', 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}


@pattern('add_two_named_one_frontline')
def _line_of_engagement(actions, side, text, card_id):
    if LINE_RE.match((text or '').strip()) is None:
        return None
    name = _named_in_text(text)

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        token = _card_id_by_name(gs, name)
        if token is None:
            return {'ok': False, 'reason': '卡池找不到具名 token：%s' % name}
        placed = {'frontline': [], 'support': []}
        if gs.players[side_].free_slots(FRONTLINE) > 0:
            placed['frontline'] = _add_to_lane(actions_, side_, FRONTLINE, token, 1)
        remaining = 2 - len(placed['frontline'])
        if remaining:
            placed['support'] = _add_to_lane(actions_, side_, SUPPORT, token, remaining)
        return {'ok': True, 'placed': placed, 'card_id': token, 'assumption': ASSUMPTION}

    return {'name': 'add_two_named_one_frontline', 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}


@pattern('aura_left_op_cost_minus_one')
def _aura_left_op_cost(actions, side, text, card_id):
    if AURA_LEFT_RE.match((text or '').strip()) is None:
        return None
    aura = {'op_cost': -1, 'left_of_source': True}

    def run(actions_, side_, target=None, **_ignored):
        return {'ok': True, 'static': True, 'aura': dict(aura), 'assumption': ASSUMPTION}

    return {'name': 'aura_left_op_cost_minus_one', 'aura': dict(aura), 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}
