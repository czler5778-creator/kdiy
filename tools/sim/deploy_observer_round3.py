# -*- coding: utf-8 -*-
"""轮 330（Lead）：`wolfhounds` / `sissiosasto_5_d` / `slashers` 三个观察者。

· `wolfhounds`「友方部署或加入步兵时，获得 +1+1，然后若攻击力不小于 6，升为老兵。」
· `sissiosasto_5_d`「敌方单位加入、部署或被消灭时，获得 +1+1。」（观察者在场才触发）
· `slashers`「友方单位对战并存活后，将 1 个“卫戍”加入支援阵线。」（观察者在场才触发）

assumption：wolfhounds 的"然后若攻击力不小于 6，升为老兵"用既有 `promotion.Promotion` 入口；
slashers 的"卫戍"卡号按卡名从卡池查；加入/部署都走同一观察者入口（生产方在 deploy 路径调用）。
"""
ASSUMPTION = ('wolfhounds 的升级走既有 promotion；slashers 的"卫戍"按卡名查卡池；'
              '三个观察者都必须真实在场（不读 inst.zone）。')


def _facts():
    global _FACTS
    if _FACTS is None:
        from facts import CardFacts
        _FACTS = CardFacts()
    return _FACTS


_FACTS = None


def on_board(gs, side, card_id):
    player = gs.players.get(side)
    if player is None:
        return None
    for zone in ('support', 'frontline'):
        for inst in player.lane(zone):
            if inst is not None and inst.card_id == card_id:
                return inst
    return None


def _card_id_by_name(name):
    for cid, row in _facts().catalog.cards.items():
        if (row.get('name') or '').strip() == name:
            return cid
    return None


def on_deploy(actions, side, deployed):
    """部署/加入后的三个观察者入口（wolfhounds / sissiosasto 的部署面）。"""
    gs = actions.gs
    if deployed is None or getattr(deployed, 'owner', None) != side:
        return None
    fired = []
    kind = _facts().get(deployed.card_id).get('type')
    observer = on_board(gs, side, 'wolfhounds')
    if observer is not None and kind == 'infantry':
        deployed.attack_delta += 1
        deployed.defense_delta += 1
        gs.log.append(('wolfhounds', side, getattr(deployed, 'inst', None)))
        fired.append('wolfhounds')
        if int(deployed.current_stats(gs.facts, gs).get('attack') or 0) >= 6:
            try:
                from promotion import Promotion
                Promotion(gs).promote(deployed)
                fired.append('woolfhounds_promote')
            except Exception:                              # noqa: BLE001
                pass
    enemy = 'opp' if side == 'self' else 'self'
    obs = on_board(gs, enemy, 'sissiosasto_5_d')
    if obs is not None:
        obs.attack_delta += 1
        obs.defense_delta += 1
        gs.log.append(('sissiosasto_deploy', enemy, getattr(deployed, 'inst', None)))
        fired.append('sissiosasto')
    return {'ok': True, 'fired': fired, 'assumption': ASSUMPTION} if fired else None


def on_destroyed(actions, inst):
    """敌方单位被消灭时 `sissiosasto_5_d` +1+1。"""
    gs = actions.gs
    if inst is None:
        return None
    owner = getattr(inst, 'owner', None)
    enemy = 'opp' if owner == 'self' else 'self'
    obs = on_board(gs, enemy, 'sissiosasto_5_d')
    if obs is None:
        return None
    obs.attack_delta += 1
    obs.defense_delta += 1
    gs.log.append(('sissiosasto_destroyed', enemy, getattr(inst, 'inst', None)))
    return {'ok': True, 'assumption': ASSUMPTION}


def on_fight(actions, attacker, defender):
    """友方单位对战并存活后 ⇒ `slashers` 加入 1 个"卫戍"。"""
    gs = actions.gs
    token = _card_id_by_name('卫戍')
    if token is None:
        return None
    result = []
    for unit in (attacker, defender):
        if unit is None:
            continue
        side = getattr(unit, 'owner', None)
        if getattr(unit, 'zone', None) not in ('support', 'frontline'):
            continue
        obs = on_board(gs, side, 'slashers')
        if obs is None:
            continue
        player = gs.players[side]
        if player.free_slots('support') <= 0:
            gs.log.append(('slashers_support_full', side))
            continue
        inst = gs.new_instance(token, side, 'support')
        slot = player.place(inst, 'support')
        if slot is None:
            continue
        gs.log.append(('slashers_token', side, getattr(inst, 'inst', None), slot))
        result.append(getattr(inst, 'inst', None))
    if not result:
        return None
    return {'ok': True, 'tokens': result, 'assumption': ASSUMPTION}
