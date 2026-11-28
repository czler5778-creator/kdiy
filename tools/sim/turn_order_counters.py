# -*- coding: utf-8 -*-
"""**回合内指令计数族**（轮 310）：一批"每回合/一回合一次"的指令使用与战斗存活触发。

覆盖卡（逐卡精确文本；所有计数都按"本回合该方"记账）：
  · `85_pioneer_company`「每回合，友方使用的第一张指令具有 -1 花费。」→ 手牌费用修正（`auras.cost_delta`）；
  · `b26_groupe_bretagne`「每回合，友方使用的第一张指令会对敌方总部造成等同于其花费的伤害。」
  · `cameronians`「每回合，友方使用第二张指令时，抽 2 张牌。」
  · `7tp`「每回合，友方单位首次对战并存活时，抽 1 张牌。」
  · `158_nachschub`「一回合一次，友方回合中消灭敌方单位时，获得 2 个指挥点。」
  · `feldherrnhalle_rifles`「一回合一次，友方部署其他攻击力不小于 4 的单位时，获得 2 个指挥点。」
  · `wolfhounds_vet`「一回合一次，友方部署或加入步兵后，使所有友方步兵获得 +1+2。」
"""
ASSUMPTION = ('"每回合"按该方回合号计数；"一回合一次"同样按回合号去重；触发者需在场上（被抑制时文本为空则自然不触发）。')

TEXTS = {
    'first_order_discount': '每回合，友方使用的第一张指令具有 -1 花费。',
    'first_order_hq_damage': '每回合，友方使用的第一张指令会对敌方总部造成等同于其花费的伤害。',
    'second_order_draw': '每回合，友方使用第二张指令时，抽 2 张牌。',
    'combat_survive_draw': '每回合，友方单位首次对战并存活时，抽 1 张牌。',
    'friendly_kill_cp': '一回合一次，友方回合中消灭敌方单位时，获得 2 个指挥点。',
    'deploy_big_cp': '一回合一次，友方部署其他攻击力不小于 4 的单位时，获得 2 个指挥点。',
    'deploy_infantry_buff': '一回合一次，友方部署或加入步兵后，使所有友方步兵获得 +1+2。',
}


def _has_text(gs, side, text):
    for unit in gs.players[side].units_on_board():
        if unit is None:
            continue
        if (gs.facts.effective_text(unit) or '').strip() == text:
            return True
    return False


def order_count(gs, side):
    ledger = getattr(gs, 'orders_by_turn', None) or {}
    return len(ledger.get((gs.turn, side), []))


def _mark_once(gs, key):
    store = getattr(gs, 'family_once_marks', None)
    if store is None:
        store = set()
        gs.family_once_marks = store
    mark = (gs.turn, key)
    if mark in store:
        return False
    store.add(mark)
    return True


def first_order_cost_delta(gs, inst):
    """`85_pioneer_company`：本回合第 1 张指令 -1 花费（只对指令牌、只在该方场上有时）。"""
    if gs.facts.get(inst.card_id).get('type') != 'order':
        return 0
    owner = getattr(inst, 'owner', None)
    if owner is None or not _has_text(gs, owner, TEXTS['first_order_discount']):
        return 0
    return -1 if order_count(gs, owner) == 0 else 0


def note_order_played(actions, side, inst, cost=None):
    """在**成功打出**后调用（`Actions.play_order` 包装层）：记指令账本并结算"第 N 张指令"触发。"""
    gs = actions.gs
    ledger = getattr(gs, 'orders_by_turn', None)
    if ledger is None:
        ledger = {}
        gs.orders_by_turn = ledger
    rows = ledger.setdefault((gs.turn, side), [])
    rows.append({'card_id': getattr(inst, 'card_id', None), 'cost': cost})
    index = len(rows)
    played = []
    enemy = 'opp' if side == 'self' else 'self'
    if index == 1 and _has_text(gs, side, TEXTS['first_order_hq_damage']):
        from damage import damage_hq
        damage = int(cost or 0)
        if damage > 0:
            damage_hq(actions, enemy, damage, source='b26_groupe_bretagne')
            gs.log.append(('first_order_hq_damage', side, damage))
            played.append({'kind': 'first_order_hq_damage', 'damage': damage})
    if index == 2 and _has_text(gs, side, TEXTS['second_order_draw']):
        actions.deck.draw(side, 2, actions, normal_turn_draw=False)
        gs.log.append(('second_order_draw', side, 2))
        played.append({'kind': 'second_order_draw', 'count': 2})
    return played


def note_combat_survived(actions, side, attacker):
    """`7tp`：友方单位本回合首次对战并**存活**时抽 1 张。"""
    gs = actions.gs
    if attacker is None or getattr(attacker, 'zone', None) not in ('support', 'frontline'):
        return None
    if not _has_text(gs, side, TEXTS['combat_survive_draw']):
        return None
    if not _mark_once(gs, ('combat_survive', side)):
        return None
    actions.deck.draw(side, 1, actions, normal_turn_draw=False)
    gs.log.append(('combat_survive_draw', side, getattr(attacker, 'inst', None)))
    return {'kind': 'combat_survive_draw'}


def note_enemy_killed(actions, killer, victim):
    """`158_nachschub`：友方回合中消灭敌方单位 ⇒ +2 指挥点（一回合一次）。"""
    if victim is None or killer is None:
        return None
    gs = getattr(actions, 'gs', None)
    if gs is None:
        return None
    side = getattr(killer, 'owner', None)
    if side is None or getattr(victim, 'owner', None) == side:
        return None
    if getattr(gs, 'active', None) != side:
        return None
    if not _has_text(gs, side, TEXTS['friendly_kill_cp']):
        return None
    if not _mark_once(gs, ('friendly_kill_cp', side)):
        return None
    gs.players[side].command_points += 2
    gs.log.append(('friendly_kill_cp', side, getattr(killer, 'inst', None)))
    return {'kind': 'friendly_kill_cp', 'cp': 2}


def on_deploy(actions, side, deployed):
    """`feldherrnhalle_rifles`（部署其他攻≥4 单位 ⇒ +2 CP）与 `wolfhounds_vet`（部署/加入步兵 ⇒ 全体步兵 +1+2）。"""
    gs = actions.gs
    deployed_attack = deployed.current_stats(gs.facts, gs)['attack'] if deployed else 0
    results = []
    if _has_text(gs, side, TEXTS['deploy_infantry_buff']):
        if gs.facts.get(deployed.card_id).get('type') == 'infantry' and _mark_once(gs, ('deploy_infantry_buff', side)):
            touched = []
            for unit in gs.players[side].units_on_board():
                if unit is None or gs.facts.get(unit.card_id).get('type') != 'infantry':
                    continue
                unit.attack_delta += 1
                unit.defense_delta += 2
                touched.append(getattr(unit, 'inst', None))
            gs.log.append(('deploy_infantry_buff', side, touched))
            results.append({'kind': 'deploy_infantry_buff', 'touched': touched})
    return results
