"""**行动权限的唯一消费者**（`movement.can_act` 调用）。

`can(g, inst, kind)`：kind ∈ {'suppressed', 'move_and_attack'}。扫描**本方场上来源**的编译规格里
是否带 `allow_suppressed` / `move_and_attack`，并用 `auras._matches` 判定该实例是否在作用范围内
（`self_only`＝仅来源自身；`attribute`／`word`／types／factions＝筛选）。**只读，不写状态。**
"""
from __future__ import annotations


def _specs(gs, owner):
    out = []
    for inst in gs.players[owner].units_on_board():
        compiled = _compiled(gs, inst)
        if not compiled:
            continue
        aura = compiled.get('aura')
        if isinstance(aura, dict):
            # `auras._matches` 的 `self_only`／来源判定读 `source` 键 ⇒ 这里必须挂上（与 `board_auras` 同形）
            aura = dict(aura)
            aura['source'] = inst
            out.append((inst, aura))
    return out


def _compiled(gs, inst):
    try:
        import effect_lang
        text = gs.facts.grant_aware_text(inst) or ''
        return effect_lang.compile_effect(effect_lang.strip_granted_abilities(text),
                                          gs.facts.get(inst.card_id)['type'])
    except Exception:                                        # noqa: BLE001
        return None


def can(gs, inst, kind):
    # 轮 341：`lightning_conquest`「能在同一回合移动并攻击」——实例级账由本模块 apply 写入。
    if kind == 'move_and_attack':
        try:
            import order_permissions_round341 as _op341
            if _op341.may_move_and_attack(gs, inst):
                return True
        except Exception:                            # noqa: BLE001
            pass
    import auras
    for source, aura in _specs(gs, getattr(inst, 'owner', None)):
        if kind == 'suppressed' and not aura.get('allow_suppressed'):
            continue
        if kind == 'move_and_attack' and not aura.get('move_and_attack'):
            continue
        if aura.get('self_only') and source is not inst:
            continue
        if auras._matches(gs, inst, aura):
            return True
    return False
