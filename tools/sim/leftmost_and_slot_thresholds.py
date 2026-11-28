# -*- coding: utf-8 -*-
"""**最左侧手牌 / 额外指挥点槽阈值族**（轮 311）。

· `the_silent_seventh_vet`「友方最左侧手牌具有 -2 花费，至少为 1。」
  ⇒ 该方场上有时，**最左侧手牌**费用 -2，且**总费用不低于 1**（`auras.cost_delta` 内钳制）。
· `tropic_lightning`「友方第一次额外获得指挥点槽时，抽 1 张牌。第二次时，使所有友方单位获得 +2+2。
  第三次时，升为老兵。」⇒ 每次"额外获得指挥点槽"按**该方累计次数**触发第 1/2/3 阶。
"""
LEFTMOST_VET_TEXT = '友方最左侧手牌具有 -2 花费，至少为 1。'
TROPIC_TEXT = ('友方第一次额外获得指挥点槽时，抽 1 张牌。第二次时，使所有友方单位获得 +2+2。'
               '第三次时，升为老兵。')

ASSUMPTION = ('"最左侧手牌"按费用求值瞬间的手牌位置；"至少为 1"在总费用上钳制（含其他加成）；'
              '"第一次/第二次/第三次"按该方**累计**获得额外槽的次数。')


def leftmost_cost_delta(gs, inst):
    """`the_silent_seventh_vet`：最左且该方场上有此面 ⇒ -2（钳制在调用方总费用上做）。"""
    owner = getattr(inst, 'owner', None)
    if owner is None:
        return 0
    hand = gs.players[owner].hand
    if not hand or hand[0] is not inst:
        return 0
    for unit in gs.players[owner].units_on_board():
        if unit is not None and (gs.facts.effective_text(unit) or '').strip() == LEFTMOST_VET_TEXT:
            return -2
    return 0


def _tropic_faces(gs, side):
    return [u for u in gs.players[side].units_on_board()
            if u is not None and (gs.facts.effective_text(u) or '').strip() == TROPIC_TEXT]


def note_extra_slot(actions, side):
    """`tropic_lightning`：该方累计第 1/2/3 次额外获得指挥点槽时各触发一次。"""
    gs = getattr(actions, 'gs', None)
    if gs is None:
        return None
    faces = _tropic_faces(gs, side)
    if not faces:
        return None
    counter = getattr(gs, 'extra_slot_marks', None)
    if counter is None:
        counter = {}
        gs.extra_slot_marks = counter
    counter[side] = counter.get(side, 0) + 1
    index = counter[side]
    fired = None
    if index == 1:
        actions.deck.draw(side, 1, actions, normal_turn_draw=False)
        fired = {'kind': 'tropic_draw'}
    elif index == 2:
        touched = []
        for unit in gs.players[side].units_on_board():
            if unit is None:
                continue
            unit.attack_delta += 2
            unit.defense_delta += 2
            touched.append(getattr(unit, 'inst', None))
        fired = {'kind': 'tropic_buff', 'touched': touched}
    elif index == 3:
        from promotion import Promotion
        promoted = [Promotion(gs).promote(face) for face in faces]
        fired = {'kind': 'tropic_promote', 'promoted': promoted}
    if fired is not None:
        gs.log.append(('tropic_lightning', side, index, fired.get('kind')))
        fired['index'] = index
    return fired
