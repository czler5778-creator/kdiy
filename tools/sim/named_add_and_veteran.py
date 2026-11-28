# -*- coding: utf-8 -*-
"""**具名加牌 / 升老兵 / 回合内亡语派发 / 条件费用**（轮 319）。

· `battle_valor`「若可能，将目标单位升为老兵，使其获得 +2+4。」
  ⇒ 目标**能升则升为老兵**（`promotion.Promotion`），随后 **+2 攻 +4 防**（恒结算）。
· `air_cover`「将 2 个“F2A 水牛”加入战场，若可能，加入前线。」
  ⇒ 生成 **2 个 `brewster_f2a`**；前线有空位就进前线，否则进支援阵线。
· `home_defense`「友方总部防御力不大于 10 时，花费为 4 。将“三式中战车”和“D3A2 九九舰爆”加入支援阵线。」
  ⇒ `type_3_chinu` 与 `aichi_d3a2` 加入支援阵线（支援满则入手牌，写进 assumption）；
  费用部分：该牌在**友方总部 ≤10** 时费用固定为 4（`auras.cost_delta` 消费）。
· `do_or_die`「本回合，友方单位被消灭时，将 1 张“爆破”和 1 张“生产”加入手中。」
  ⇒ 设置回合标记；该方**本回合每有一个单位被消灭**，就把 `blast` + `production` 加入手中。
"""
BATTLE_VALOR_TEXT = '若可能，将目标单位升为老兵，使其获得 +2+4。'
AIR_COVER_TEXT = '将 2 个“F2A 水牛”加入战场，若可能，加入前线。'
HOME_DEFENSE_TEXT = '友方总部防御力不大于 10 时，花费为 4 。将“三式中战车”和“D3A2 九九舰爆”加入支援阵线。'
DO_OR_DIE_TEXT = '本回合，友方单位被消灭时，将 1 张“爆破”和 1 张“生产”加入手中。'

NAMED = {'F2A 水牛': 'brewster_f2a', '三式中战车': 'type_3_chinu',
         'D3A2 九九舰爆': 'aichi_d3a2', '爆破': 'blast', '生产': 'production'}

ASSUMPTION = ('"若可能，升为老兵"按 `promotion.Promotion.promote` 的可升判定；+2+4 恒结算；'
              '"加入支援阵线"遇支援已满时改为**加入手牌**（未由所有者裁定，已标注）；'
              '"本回合每有一个友方单位被消灭"按**每次死亡事件**各加一对具名牌。')


def plan(text):
    body = (text or '').strip()
    kind = {BATTLE_VALOR_TEXT: 'valor', AIR_COVER_TEXT: 'air_cover',
            HOME_DEFENSE_TEXT: 'home_defense', DO_OR_DIE_TEXT: 'do_or_die'}.get(body)
    return {'kind': kind} if kind else None


def _add_to_support(actions, side, card_id):
    from facts import HAND_LIMIT
    gs = actions.gs
    player = gs.players[side]
    if player.free_slots('support') > 0:
        inst = gs.new_instance(card_id, side, 'support')
        player.place(inst, 'support')
        where = 'support'
    else:
        inst = gs.new_instance(card_id, side, 'hand')
        player.hand.append(inst)
        where = 'hand'
    gs.log.append(('named_added', side, card_id, where))
    return {'card_id': card_id, 'inst': getattr(inst, 'inst', None), 'where': where}


def _add_to_board(actions, side, card_id, prefer='frontline'):
    gs = actions.gs
    player = gs.players[side]
    zone = None
    for candidate in (prefer, 'support'):
        if candidate and player.free_slots(candidate) > 0:
            zone = candidate
            break
    if zone is None:
        from facts import HAND_LIMIT
        inst = gs.new_instance(card_id, side, 'hand')
        player.hand.append(inst)
        zone = 'hand'
    else:
        inst = gs.new_instance(card_id, side, zone)
        player.place(inst, zone)
    gs.log.append(('named_added', side, card_id, zone))
    return {'card_id': card_id, 'inst': getattr(inst, 'inst', None), 'where': zone}


def run(actions, side, text, target=None, choice=None, card_inst=None):
    spec = plan(text)
    if spec is None:
        return None
    gs = actions.gs
    kind = spec['kind']
    if kind == 'valor':
        if target is None:
            return {'ok': False, 'reason': '需要指定目标'}
        promoted = None
        try:
            from promotion import Promotion
            if not getattr(target, 'card_id', '').endswith('_vet'):
                promoted = Promotion(gs).promote(target)
        except Exception:                                # noqa: BLE001
            promoted = None
        target.attack_delta += 2
        target.defense_delta += 4
        gs.log.append(('battle_valor', side, getattr(target, 'inst', None), bool(promoted)))
        return {'ok': True, 'promoted': bool(promoted), 'attack': 2, 'defense': 4,
                'assumption': ASSUMPTION}
    if kind == 'air_cover':
        added = [_add_to_board(actions, side, NAMED['F2A 水牛'], prefer='frontline')
                 for _ in range(2)]
        return {'ok': True, 'added': added, 'assumption': ASSUMPTION}
    if kind == 'home_defense':
        added = [_add_to_support(actions, side, NAMED['三式中战车']),
                 _add_to_support(actions, side, NAMED['D3A2 九九舰爆'])]
        return {'ok': True, 'added': added, 'assumption': ASSUMPTION}
    # do_or_die
    gs.do_or_die = {'side': side, 'turn': gs.turn}
    gs.log.append(('do_or_die_set', side, gs.turn))
    return {'ok': True, 'assumption': ASSUMPTION}


def home_defense_cost(gs, inst):
    """`home_defense`：友方总部 ≤10 时该牌费用固定 4。"""
    owner = getattr(inst, 'owner', None)
    if owner is None:
        return 0
    text = (gs.facts.effective_text(inst) or '').strip()
    if not text.startswith(HOME_DEFENSE_TEXT.split('。')[0]):
        return 0
    if gs.players[owner].hq > 10:
        return 0
    printed = gs.facts.get(inst.card_id).get('cost') or 0
    return 4 - int(printed)


def note_friendly_death(actions, victim):
    """`do_or_die`：该方本回合每有一个单位被消灭 ⇒ 加 1 张爆破 + 1 张生产。"""
    if victim is None:
        return None
    gs = getattr(actions, 'gs', None)
    rule = getattr(gs, 'do_or_die', None) if gs is not None else None
    if not rule or rule.get('turn') != gs.turn:
        return None
    owner = getattr(victim, 'owner', None)
    if owner not in (rule['side'], 'opp' if rule['side'] == 'self' else 'self'):
        return None
    if owner != rule['side']:
        return None
    player = gs.players[owner]
    from facts import HAND_LIMIT
    added = []
    for card_id in (NAMED['爆破'], NAMED['生产']):
        if len(player.hand) >= int(HAND_LIMIT.value):
            break
        inst = gs.new_instance(card_id, owner, 'hand')
        player.hand.append(inst)
        added.append(card_id)
    gs.log.append(('do_or_die_added', owner, added))
    return added or None


def expire_on_turn_begin(gs, side):
    rule = getattr(gs, 'do_or_die', None)
    if rule and rule.get('side') == side and rule.get('turn') != gs.turn:
        gs.do_or_die = None
        gs.log.append(('do_or_die_expired', side, gs.turn))
        return {'do_or_die': 'expired'}
    return None
