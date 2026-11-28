# -*- coding: utf-8 -*-
"""轮 337（Lead）：所有者裁定落地——
①「动员在受到伤害后失去」：单位受伤后移除 mobilize 词条（owner 2026-10-23 裁定）；
②`compromise` 的抉择分支（第二支＝**双方各进行两次「抽 1 张牌 + 总部 +3 防御力」**）。

43e_rgiment_motoris 的「本单位失去动员时，完全修复所有友方单位」由
`residual_family_f.on_mobilization_lost` 承接（已有层），本模块负责**派发动因**：
受伤 → 失去 mobilize → 调该层。
"""
COMPROMISE_TEXT = '抉择：抽 1 张牌，使总部获得 +3 防御力 或 双方进行两次。'

ASSUMPTION = ('动员失去条件＝该单位**受到伤害后**（owner 2026-10-23 裁定）；'
              'compromise 第二支＝双方各重复两次「抽 1 张牌，使总部获得 +3 防御力」；'
              '失去动员按词条移除记（removed_keywords），不改 card 数据。')


def lose_mobilize_on_damage(actions, inst, amount):
    """受伤后：若该单位仍具有动员 ⇒ 移除 mobilize 并派发「失去动员」观察者。"""
    if inst is None or not amount or amount <= 0:
        return None
    gs = actions.gs
    attrs = set(gs.facts.effective_attributes(inst) or ())
    if 'mobilize' not in attrs:
        return None
    removed = getattr(inst, 'removed_keywords', None)
    if removed is None:
        removed = set()
        inst.removed_keywords = removed
    granted = getattr(inst, 'granted_keywords', None)
    if granted is not None:
        granted.discard('mobilize')
    removed.add('mobilize')
    gs.log.append(('mobilization_lost_on_damage', getattr(inst, 'owner', None),
                   getattr(inst, 'inst', None), amount))
    out = None
    try:
        import residual_family_f as _rff
        out = _rff.on_mobilization_lost(actions, getattr(inst, 'owner', None), inst)
    except Exception:                                    # noqa: BLE001
        out = None
    return {'ok': True, 'lost_mobilize': getattr(inst, 'inst', None),
            'repair': out, 'assumption': ASSUMPTION}


def run_compromise(actions, side, target=None, choice=None):
    """`compromise`：0=抽 1 张牌 + 本方总部 +3 防御力；1=双方各进行两次同一动作。"""
    gs = actions.gs
    player = gs.players.get(side)
    if player is None:
        return {'ok': False, 'reason': 'invalid_side'}
    option = 0 if choice is None else int(choice)
    if option not in (0, 1):
        return {'ok': False, 'reason': 'choice_out_of_range', 'choice': option}
    enemy = 'opp' if side == 'self' else 'self'
    sides = [side] if option == 0 else [side, enemy]
    repeats = 1 if option == 0 else 2
    results = []
    for each_side in sides:
        target_player = gs.players[each_side]
        for _ in range(repeats):
            drawn = []
            try:
                drawn = list(actions.deck.draw(each_side, 1, actions).get('drawn') or [])
            except Exception:                            # noqa: BLE001
                try:
                    drawn = list(gs.players[each_side].deck and
                                 [target_player.deck[0].inst] or [])
                    if target_player.deck:
                        card = target_player.deck.pop(0)
                        target_player.hand.append(card)
                        card.move_to('hand')
                        drawn = [card.inst]
                except Exception:                        # noqa: BLE001
                    drawn = []
            target_player.hq += 3
            results.append({'side': each_side, 'drawn': drawn,
                            'hq': target_player.hq})
    gs.log.append(('compromise', side, option, results))
    return {'ok': True, 'choice': option, 'results': results, 'assumption': ASSUMPTION}
