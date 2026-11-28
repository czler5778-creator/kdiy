# -*- coding: utf-8 -*-
"""**揭示 / 隐蔽**（轮 300，所有者 R62 口径）。

所有者原文（2026-10-21）：
> 隐蔽只能由**敌方单位攻击指向**揭示或**己方主动攻击**揭示，也有特殊案例（如描述了揭示 / 可对隐蔽造成影响的牌），
> 除此之外，隐蔽无法被单位部署、指令、反制影响。

本层实现：
1. `reveal()`：把隐蔽实例的 `covert` 移出（`removed_keywords`），记 `revealed_turn`，发 `revealed` 事件（真实派发点）；
2. `on_attack()`：战斗层唯一钩子——
   · **己方主动攻击** ⇒ 攻击者若隐蔽，揭示自己；
   · **敌方单位攻击** ⇒ 目标若隐蔽，揭示目标；
3. `order_may_target()`：指令目标合法性——隐蔽单位**不能被指令指定**，除非该指令牌文提到「隐蔽」或「揭示」（特殊案例）；
4. `on_revealed()`：揭示时结算——「揭示：…」的自指效果（逐卡精确文本表）＋ 场上「友方隐蔽单位被揭示时」观察者。
"""
import re

COVERT = 'covert'
REVEAL_MARK = '揭示'

ASSUMPTION = ('R62：隐蔽只能由敌方单位攻击指向、己方主动攻击、或牌文明确写"揭示/对隐蔽造成影响"的卡影响；'
              '其余指令/反制不能指定隐蔽单位。')


def is_covert(gs, inst):
    return inst is not None and COVERT in gs.facts.effective_attributes(inst)


def covert_turns(gs, inst):
    """「处于隐蔽的回合数」：按部署回合起算（四舍五入的回合对），仅隐蔽仍生效时有效。"""
    deployed = getattr(inst, 'deployed_turn', None)
    if deployed is None:
        return 0
    return max(1, (getattr(gs, 'turn', 1) - deployed) // 2 + 1)


def _all_units(gs):
    out = []
    for player in gs.players.values():
        out.extend(player.units_on_board())
    return out


# ── 揭示时的自指效果（精确文本；不猜）──────────────────────────────────
REVEAL_TEXTS = {
    '揭示：若在前线，获得 +2+2。': 'self_stats_if_frontline',
    '揭示：若是友方回合，获得 +2 攻击力。': 'self_attack_if_friendly_turn',
    '揭示：若处于隐蔽的回合数不小于 2，使所有友方单位获得 +1+1。': 'all_friendly_if_covert_turns_2',
    '揭示：若处于隐蔽的回合不小于 3，将 1 个“T-34 1942”加入支援阵线。': 'add_named_if_covert_turns_3',
}


def on_attack(actions, side, attacker, target, face=False):
    """战斗层唯一钩子：己方攻击揭示自己；被敌方攻击揭示目标。"""
    gs = actions.gs
    revealed = []
    if attacker is not None and is_covert(gs, attacker):
        if reveal(actions, attacker, reason='own_attack', by_side=side):
            revealed.append({'inst': getattr(attacker, 'inst', None), 'reason': 'own_attack'})
    if target is not None and not face and is_covert(gs, target):
        if reveal(actions, target, reason='enemy_attack',
                  by_side='opp' if side == 'self' else 'self'):
            revealed.append({'inst': getattr(target, 'inst', None), 'reason': 'enemy_attack'})
    return revealed


def order_may_target(gs, target, order_text):
    """R62：隐蔽单位不能被指令指定，除非牌文写「隐蔽」或「揭示」（特殊案例）。"""
    if target is None or not is_covert(gs, target):
        return True
    text = order_text or ''
    return ('隐蔽' in text) or (REVEAL_MARK in text)


def reveal(actions, inst, reason='manual', by_side=None):
    """真实揭示：移出 covert、记揭示回合、发事件、结算「揭示：」与观察者。"""
    gs = actions.gs
    if not is_covert(gs, inst):
        return False
    inst.removed_keywords = set(getattr(inst, 'removed_keywords', set()))
    inst.removed_keywords.add(COVERT)
    inst.revealed_turn = gs.turn
    gs.log.append(('revealed', getattr(inst, 'inst', None), reason, by_side))
    actions.mutations.append(__import__('actions').Mutation('reveal', inst, reason=reason))
    on_revealed(actions, inst, reason=reason)
    try:
        from actions import Event
        actions.drain_events(Event('revealed', side=getattr(inst, 'owner', None), inst=inst,
                                   by_side=by_side, reason=reason))
    except Exception:                                    # noqa: BLE001
        pass
    return True


def on_revealed(actions, inst, reason='reveal'):
    """揭示时结算：自指「揭示：…」＋「友方隐蔽单位被揭示时」观察者。"""
    gs = actions.gs
    side = getattr(inst, 'owner', None)
    text = (gs.facts.effective_text(inst) or '').strip()
    kind = REVEAL_TEXTS.get(text)
    effects = []
    if kind == 'self_stats_if_frontline':
        if getattr(inst, 'zone', None) == 'frontline':
            inst.attack_delta += 2
            inst.defense_delta += 2
            effects.append({'kind': kind, 'attack': 2, 'defense': 2})
        else:
            effects.append({'kind': kind, 'skipped': 'not_frontline'})
    elif kind == 'self_attack_if_friendly_turn':
        if getattr(gs, 'active', None) == side:
            inst.attack_delta += 2
            effects.append({'kind': kind, 'attack': 2})
        else:
            effects.append({'kind': kind, 'skipped': 'not_friendly_turn'})
    elif kind == 'all_friendly_if_covert_turns_2':
        turns = covert_turns(gs, inst)
        if turns >= 2:
            touched = []
            for unit in gs.players[side].units_on_board():
                unit.attack_delta += 1
                unit.defense_delta += 1
                touched.append(getattr(unit, 'inst', None))
            effects.append({'kind': kind, 'turns': turns, 'touched': touched})
        else:
            effects.append({'kind': kind, 'turns': turns, 'skipped': 'turns_lt_2'})
    # 「友方隐蔽单位被揭示时」（`186th_recon_company`：所有友方单位 +1+1）
    for unit in gs.players[side].units_on_board():
        unit_text = (gs.facts.effective_text(unit) or '').strip()
        if unit_text != '友方隐蔽单位被揭示时，使所有友方单位获得 +1+1。':
            continue
        touched = []
        for other in gs.players[side].units_on_board():
            other.attack_delta += 1
            other.defense_delta += 1
            touched.append(getattr(other, 'inst', None))
        effects.append({'kind': 'reveal_observer_186th', 'source': getattr(unit, 'inst', None),
                        'touched': touched})
    gs.log.append(('reveal_effects', getattr(inst, 'inst', None), len(effects)))
    # 轮 324：揭示族第二批（`115th`/`133rd`/`38th_guard_rifles`）与 `92nd_naval_brigade`。
    # 注意：`reveal_effects_round2.fire_revealed` 走 `reveal_covert.reveal(reason='reveal_round2')`
    # 后会**自己**再调一次本层 ⇒ 这里跳过该包装路径，避免同一揭示二次结算。
    if reason != 'reveal_round2':
        try:
            _owner = getattr(inst, 'owner', None)
            import reveal_effects_round2 as _rer2
            _rer2.on_revealed(actions, _owner, inst)
        except Exception:                            # noqa: BLE001
            pass
        try:
            _owner2 = getattr(inst, 'owner', None)
            import deploy_punish_family as _dpf_reveal
            _dpf_reveal.on_revealed(actions, _owner2, inst)
        except Exception:                            # noqa: BLE001
            pass
        try:
            _owner3 = getattr(inst, 'owner', None)
            import reveal_effects_round3 as _rer3_reveal
            _rer3_reveal.on_revealed(actions, _owner3, inst)
        except Exception:                            # noqa: BLE001
            pass
    return effects

