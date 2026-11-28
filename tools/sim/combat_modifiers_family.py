# -*- coding: utf-8 -*-
"""**对战修正族**（轮 305）：`252nd_rifles_vet` 与 `me_bf_109_g_fi`。

· `252nd_rifles_vet`「无法被压制或被抑制。对抗陆军时，受到的对战伤害 -1。」
  静态限制部分由既有限制层承载；本层补**减伤**：防御方牌文匹配且攻击方是**陆军**
  （步兵/坦克/炮兵）时，本次对战伤害 **-1**（最低 0）。
· `me_bf_109_g_fi`「本单位攻击敌方总部时，从敌方卡组抽 1 张牌。回合结束时，将其弃掉。」
  攻击敌方总部后：把**敌方卡组顶**的 1 张加入**己方手牌**，登记 `gs.delayed_discard_side`；
  该方回合结束时若还在手里则弃掉（一次性，不跨回合继承）。
"""
import random_ops

REDUCE_TEXT = '无法被压制或被抑制。对抗陆军时，受到的对战伤害 -1。'
HQ_DRAW_TEXT = '本单位攻击敌方总部时，从敌方卡组抽 1 张牌。回合结束时，将其弃掉。'
GROUND_TYPES = ('infantry', 'tank', 'artillery')

ASSUMPTION = ('减伤只对"对战伤害"且攻击方为陆军生效，最低 0；攻击总部抽牌取敌方卡组顶，'
              '登记到该方回合结束弃掉（若已不在手牌则跳过）。')


def reduce_combat_damage(gs, attacker, defender, damage):
    """防御方 252nd 型牌文、攻击方陆军 ⇒ 对战伤害 -1。"""
    if not damage or attacker is None or defender is None:
        return damage
    if gs.facts.effective_text(defender) != REDUCE_TEXT:
        return damage
    if gs.facts.get(attacker.card_id).get('type') not in GROUND_TYPES:
        return damage
    reduced = max(0, damage - 1)
    gs.log.append(('combat_damage_reduced', getattr(defender, 'inst', None), damage, reduced))
    return reduced


def on_attack_hq(actions, side, attacker):
    """`me_bf_109_g_fi`：攻击敌方总部后，从敌方卡组抽 1 张（进己方手牌），登记回合结束弃掉。"""
    gs = actions.gs
    if attacker is None:
        return None
    if (gs.facts.effective_text(attacker) or '').strip() != HQ_DRAW_TEXT:
        return None
    enemy = 'opp' if side == 'self' else 'self'
    enemy_deck = gs.players[enemy].deck
    if not enemy_deck:
        return {'ok': False, 'reason': '敌方卡组为空'}
    rng = random_ops.effect_rng(actions)
    card = rng.choose(enemy_deck)
    enemy_deck.remove(card)
    card.move_to('hand')
    card.owner = side
    gs.players[side].hand.append(card)
    ledger = getattr(gs, 'delayed_discard_side', None)
    if ledger is None:
        ledger = {}
        gs.delayed_discard_side = ledger
    ledger.setdefault(side, []).append(getattr(card, 'inst', None))
    gs.log.append(('hq_attack_draw_enemy_deck', side, getattr(attacker, 'inst', None),
                   getattr(card, 'inst', None)))
    return {'ok': True, 'drawn': getattr(card, 'inst', None)}


def on_turn_end(actions, side):
    """该方回合结束时，把登记的牌从手牌弃掉。"""
    gs = getattr(actions, 'gs', None) if actions is not None else None
    if gs is None:
        return []
    ledger = getattr(gs, 'delayed_discard_side', None) or {}
    pending = ledger.pop(side, [])
    discarded = []
    player = gs.players[side]
    for inst_id in pending:
        card = next((c for c in player.hand if getattr(c, 'inst', None) == inst_id), None)
        if card is None:
            continue
        player.hand.remove(card)
        card.move_to('discard')
        player.discard.append(card)
        discarded.append(inst_id)
    if discarded:
        gs.log.append(('delayed_discard', side, discarded))
    return discarded


UNIQUE_DEPLOY_TEXT = '回合结束时，若本单位是本回合唯一部署的单位，使行动花费为 0。'


def apply_unique_deploy_op_cost(actions, side):
    """`18e_rgiment`：若本单位是本回合唯一部署的单位 ⇒ 行动花费为 0（R64 4.1：永久）。"""
    gs = getattr(actions, 'gs', None) if actions is not None else None
    if gs is None:
        return []
    ledger = getattr(gs, 'deploys_by_turn', None) or {}
    deployed = ledger.get((gs.turn, side)) or []
    if len(deployed) != 1:
        return []
    target_inst = deployed[0]
    for unit in gs.players[side].units_on_board():
        if unit is None or getattr(unit, 'inst', None) != target_inst:
            continue
        if (gs.facts.effective_text(unit) or '').strip() != UNIQUE_DEPLOY_TEXT:
            continue
        base = gs.facts.get(unit.card_id).get('operation_cost')
        if base is None:
            import operation_costs as _opc
            base = _opc.cost_for(unit.card_id) or 0
        unit.action_cost_delta = -int(base)
        gs.log.append(('unique_deploy_op_cost_zero', getattr(unit, 'inst', None)))
        return [getattr(unit, 'inst', None)]
    return []
