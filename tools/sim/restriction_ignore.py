"""**限制否定**的唯一消费者（goal 轮 54）：`ignored_flags(gs, inst)`。

扫**本方场上来源**的编译规格里的 `ignored_flag`，并用 `auras._matches` 判定该实例是否在作用范围内
（`self_only`／类型／阵营／词等筛选复用既有口径，不另写一份）。**只读，不写状态。**
"""
from __future__ import annotations


def _specs(gs, owner):
    out = []
    for inst in gs.players[owner].units_on_board():
        compiled = _compiled(gs, inst)
        if not compiled:
            continue
        aura = compiled.get('aura')
        if isinstance(aura, dict) and aura.get('ignored_flag'):
            aura = dict(aura)
            aura['source'] = inst
            out.append((inst, aura))
    return out


def _compiled(gs, inst):
    try:
        import effect_lang
        return effect_lang.compile_effect((gs.facts.effective_text(inst) or '').strip(),
                                          gs.facts.get(inst.card_id).get('type'))
    except Exception:                                        # noqa: BLE001
        return None


def ignored_flags(gs, inst):
    """该实例当前被忽略的旗标集合（无来源 ⇒ 空集）。"""
    if gs is None or inst is None:
        return set()
    import auras
    owner = getattr(inst, 'owner', None)
    if owner is None:
        return set()
    out = set()
    for _source, aura in _specs(gs, owner):
        if getattr(aura, 'get', None) and aura.get('self_only') and _source is not inst:
            continue
        if auras._matches(gs, inst, aura):
            out.add(aura['ignored_flag'])
    return out
