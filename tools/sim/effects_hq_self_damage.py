"""「本单位造成伤害时，对友方总部造成等量伤害。」（goal 轮 53，`reckless_assault` 授予来的内层）。

与 `effects_hq_defense.hq_defense_from_event` 同一**触发面**（`event_hooks.on_unit_dealt_damage`），
区别只是后果：**对友方总部造成等量伤害**（而不是加防御力）。

未核实（如实标注，不假装）：伤害是否受总部减伤/护甲影响、是否算作"友方总部受到伤害"触发其它观察者。
"""
import re

from effect_registry import declare_priority, pattern

declare_priority(('hq_self_damage_from_event',))

# **整句锚定**：句首是统一守卫掩码 `〇` 或真实触发从句；其余多余子句一律拒绝（不做半编译）。
HQ_SELF_DAMAGE_RE = re.compile(
    r'^(?:〇+|本单位造成伤害时)[，,] *对友方总部造成(?:等量|同等的?|等量的?)伤害。?$')


@pattern('hq_self_damage_from_event')
def _hq_self_damage_from_event(actions, side, text, card_id):
    if HQ_SELF_DAMAGE_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, amount=None, **_ignored):
        if amount is None:
            return {'ok': False,
                    'reason': '需要触发事件的伤害量（用 amount= 传入）；本模板不猜、不填 0'}
        from effects_hq_defense import _event_amount
        ok, checked = _event_amount(amount)
        if not ok:
            return {'ok': False, 'reason': checked}
        from damage import damage_hq
        damage_hq(actions_, side_, checked, source='本单位造成伤害时（授予）')
        return {'ok': True, 'self_hq_damage': checked,
                'hq_after': actions_.gs.players[side_].hq,
                'assumption': '友方总部受到的伤害＝本次事件的伤害量（口径未与官方核实）'}

    return {'name': 'hq_self_damage_from_event', 'run': run, 'requires_target': False,
            'assumption': '触发面＝event_hooks.on_unit_dealt_damage（本单位造成伤害时）'}
