# -*- coding: utf-8 -*-
"""轮 339（Lead）：owner 裁定落地——`panzer_ib_vet`「升为老兵时，将 1 张“一号坦克 B 型”加入手牌」
中的卡名按 owner 裁定（"取 panzer_ib"）解析为**基础版** `panzer_ib`（排除 `*_vet` 变体）。
"""
CARD_VET = 'panzer_ib_vet'
CARD_BASE = 'panzer_ib'
HAND_LIMIT = 9

ASSUMPTION = ('owner 2026-10-22 裁定：同名两版"取 panzer_ib"（基础版）。'
              '"升为老兵时"＝该实例被晋升成 `panzer_ib_vet` 的那次晋升；手牌满 9 张则如实拒绝（零改动）。')


def on_promoted_to_vet(gs, inst):
    """晋升完成后：若目标卡是 panzer_ib_vet ⇒ 把基础版 panzer_ib 加入其所有者手牌。"""
    if gs is None or inst is None:
        return None
    if getattr(inst, 'card_id', None) != CARD_VET:
        return None
    owner = getattr(inst, 'owner', None)
    player = gs.players.get(owner)
    if player is None:
        return None
    if len(player.hand) >= HAND_LIMIT:
        gs.log.append(('panzer_vet_hand_full', owner, getattr(inst, 'inst', None)))
        return {'ok': False, 'reason': 'hand_full', 'hand': len(player.hand)}
    try:
        card = gs.new_instance(CARD_BASE, owner, 'hand')
        player.hand.append(card)
        gs.log.append(('panzer_vet_add_base', owner, getattr(inst, 'inst', None),
                       getattr(card, 'inst', None)))
        return {'ok': True, 'added': getattr(card, 'inst', None), 'card_id': CARD_BASE,
                'assumption': ASSUMPTION}
    except Exception as exc:                             # noqa: BLE001
        gs.log.append(('panzer_vet_add_failed', owner, '%s: %s' % (type(exc).__name__, exc)))
        return {'ok': False, 'reason': 'new_instance_failed'}
