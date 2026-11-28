"""「友方总部受到伤害时，改为由本单位承受」——总部伤害转移消费层（W-05 第五批，轮 128）。

真实卡：`royal_ulster_rifles`（步兵）「友方总部受到伤害时，改为由本单位承受。」
此前拒接原因（`effects_damage_mods_batch` 注释）："友方**总部**受伤没有事件"——但总部伤害有**唯一入口**
`damage.damage_hq`，与 5 张总部受伤反制（`sisu`／`retaliation`／`hms_talbot`／`heartland_defense`／
`national_fire_service`）同一消费点；本层把"单位承受"接在该入口。

assumption（未核实、写进返回值）：
  · **全额转移**：总部不承受任何伤害、不记 `gs.hq_damage` 账本，也不触发"总部受到伤害后"类反制；
  · 多名承受者取**实例序最早**的一个（牌池只有 1 张，仍写明口径）；
  · 被抑制单位（`effective_text` 为空）不转移；转移可致该单位被消灭，**剩余伤害不溢出、不回总部**；
  · 优先级：单位转移**先于**总部受伤反制（"改为由本单位承受"更具体）。
"""
ASSUMPTION = ('全额转移（总部不记伤害/不触发受伤后反制）；多承受者取实例序最早；被抑制不转移；'
              '转移致死时剩余伤害不溢出；优先于总部受伤反制')
TEXT_MARKERS = ('友方总部受到伤害时', '改为由本单位承受')


def candidates(gs, side):
    """该方场上能"代总部承受伤害"的单位（按实例序，稳定）。"""
    out = []
    for inst in gs.players[side].units_on_board():
        text = gs.facts.effective_text(inst) or ''
        if all(marker in text for marker in TEXT_MARKERS):
            out.append(inst)
    return sorted(out, key=lambda inst: inst.inst)


def transfer_to_unit(actions, side, amount, source='效果'):
    """把总部即将受到的 `amount` 转给场上承受单位；无可承受者返回 None。"""
    gs = actions.gs
    if not amount or amount < 0:
        return None
    units = candidates(gs, side)
    if not units:
        return None
    unit = units[0]
    from damage import damage_unit
    actual = damage_unit(actions, unit, int(amount), source='总部伤害转移')
    gs.log.append(('hq_damage_redirected', side, unit.inst, int(amount), actual, source))
    return {'unit': unit.inst, 'requested': int(amount), 'damage': actual,
            'hq_damage': 0, 'returned': 0, 'source': source, 'assumption': ASSUMPTION}
