# -*- coding: utf-8 -*-
"""**复制落点（R57/R64）/ 攻击后移除+复制 / 授予"交战存活"消费者**（轮 321）。

· `75th_rifle_regiment`「被敌方效果指向时，将 1 个复制加入友方总部相邻处。」
  ⇒ 敌方效果指向它时，把一个复制放到**总部相邻处**（R64 4.2：支援阵线紧邻总部一侧，即该阵线最右）。
· `meteor`「本单位攻击后，移除本单位。将 1 张具有双倍攻击力和防御力的复制加入卡组。」
  ⇒ 攻击后把自身**移出对局**（`facts.REMOVED`），再放一个 `attack_delta/defense_delta` 各 +基础值的复制进**卡组**。
· `first_to_fight`「使 1 个友方单位获得：“本单位交战并存活后，将 1 个“军团”加入支援阵线。”」
  ⇒ 写授予片段；该单位**交战并存活后**把 `legions` 加入支援阵线（一次性）。
"""
import copy_ops

RIFLE75_TEXT = '被敌方效果指向时，将 1 个复制加入友方总部相邻处。'
METEOR_TEXT = '本单位攻击后，移除本单位。将 1 张具有双倍攻击力和防御力的复制加入卡组。'
FIRST_TO_FIGHT_TEXT = '使 1 个友方单位获得：“本单位交战并存活后，将 1 个“军团”加入支援阵线。”'
SURVIVE_MARK = '本单位交战并存活后，将 1 个“军团”加入支援阵线。'
LEGIONS_ID = 'legions'

ASSUMPTION = ('"总部相邻处"按 R64 4.2（支援阵线紧邻总部一侧＝该阵线最右）；'
              '"双倍攻击力和防御力"按**印刷值再 +1 份**（即 delta=基础值）；'
              '"交战并存活后"在攻击结算后攻击者仍在场时触发一次。')


def _hq_adjacent_index(gs, side):
    """总部相邻处＝该方支援阵线最右（R64 4.2）。"""
    return len(gs.players[side].support)


def _grant(inst, mark):
    granted = getattr(inst, 'granted_ability_text', None)
    if granted is None:
        granted = []
        inst.granted_ability_text = granted
    if mark not in granted:
        granted.append(mark)


def on_targeted_by_enemy_effect(actions, target):
    """`75th_rifle_regiment`：被敌方效果指向 ⇒ 复制一个到总部相邻处。"""
    if target is None:
        return None
    gs = actions.gs
    if (gs.facts.effective_text(target) or '').strip() != RIFLE75_TEXT:
        return None
    if getattr(target, 'zone', None) not in ('support', 'frontline'):
        return None
    owner = getattr(target, 'owner', None)
    player = gs.players[owner]
    if player.free_slots('support') <= 0:
        gs.log.append(('copy75_blocked_support_full', getattr(target, 'inst', None)))
        return {'ok': False, 'reason': '支援阵线已满'}
    inst = gs.new_instance(target.card_id, owner, 'support')
    player.place(inst, 'support', index=_hq_adjacent_index(gs, owner) - 1)
    gs.log.append(('copy75_hq_adjacent', owner, getattr(inst, 'inst', None)))
    return {'ok': True, 'copy': getattr(inst, 'inst', None), 'assumption': ASSUMPTION}


def on_attack_after(actions, side, attacker):
    """`meteor`：攻击后移除自身，并把双倍数值的复制加入卡组。"""
    if attacker is None:
        return None
    gs = actions.gs
    if (gs.facts.effective_text(attacker) or '').strip() != METEOR_TEXT:
        return None
    if getattr(attacker, 'zone', None) not in ('support', 'frontline'):
        return None
    owner = attacker.owner
    printed = gs.facts.get(attacker.card_id)
    base_attack = int(printed.get('attack') or 0)
    base_defense = int(printed.get('defense') or 0)
    from facts import REMOVED
    player = gs.players[owner]
    player.remove_from_board(attacker)
    attacker.move_to(REMOVED)
    copy = gs.new_instance(attacker.card_id, owner, 'deck')
    copy.attack_delta += base_attack
    copy.defense_delta += base_defense
    player.deck.append(copy)
    gs.log.append(('meteor_copy_to_deck', owner, getattr(copy, 'inst', None),
                   base_attack, base_defense))
    return {'ok': True, 'removed': getattr(attacker, 'inst', None),
            'copy': getattr(copy, 'inst', None), 'attack_delta': base_attack,
            'defense_delta': base_defense, 'assumption': ASSUMPTION}


def plan(text):
    body = (text or '').strip()
    return {'kind': 'first_to_fight'} if body == FIRST_TO_FIGHT_TEXT else None


def run(actions, side, text, target=None, choice=None, card_inst=None):
    spec = plan(text)
    if spec is None:
        return None
    gs = actions.gs
    if target is None or getattr(target, 'zone', None) not in ('support', 'frontline'):
        return {'ok': False, 'reason': '需要指定友方单位'}
    _grant(target, SURVIVE_MARK)
    gs.log.append(('first_to_fight_granted', side, getattr(target, 'inst', None)))
    return {'ok': True, 'granted': SURVIVE_MARK, 'assumption': ASSUMPTION}


def on_combat_survived(actions, side, attacker):
    """`first_to_fight` 授予的「交战并存活后，将 1 个军团加入支援阵线」。"""
    if attacker is None:
        return None
    granted = getattr(attacker, 'granted_ability_text', None) or []
    if SURVIVE_MARK not in granted:
        return None
    if getattr(attacker, 'zone', None) not in ('support', 'frontline'):
        return None
    gs = actions.gs
    owner = attacker.owner
    player = gs.players[owner]
    if player.free_slots('support') <= 0:
        gs.log.append(('first_to_fight_blocked', getattr(attacker, 'inst', None)))
        return {'ok': False, 'reason': '支援阵线已满'}
    inst = gs.new_instance(LEGIONS_ID, owner, 'support')
    player.place(inst, 'support')
    granted.remove(SURVIVE_MARK)
    gs.log.append(('first_to_fight_legions', owner, getattr(inst, 'inst', None)))
    return {'ok': True, 'added': getattr(inst, 'inst', None), 'assumption': ASSUMPTION}
