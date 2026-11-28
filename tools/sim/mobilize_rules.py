# -*- coding: utf-8 -*-
"""动员（mobilize）——所有者裁定 R66（2026-10-22）：

「动员单位回合开始时获得 +1+1，受到伤害后会失去动员。」

实现：
  · `on_turn_begin(actions, side)`：该方回合开始时，对仍具 `mobilize` 属性的友方单位
    （攻击 +1、防御 +1）；失去动员由 `owner_rulings_round337.lose_mobilize_on_damage` 在受伤时处理。
  · 该效果是**永久累积**（不做回合末回收），直到失去动员。
"""
MOBILIZE = 'mobilize'

ASSUMPTION = ('R66 原话「回合开始时获得 +1+1，受到伤害后会失去动员」：'
              '加成永久累积、不做回合回收；"回合开始时"指该单位所有者的回合开始。')


def on_turn_begin(actions, side):
    gs = actions.gs
    touched = []
    for inst in gs.players[side].units_on_board():
        attrs = gs.facts.effective_attributes(inst) or ()
        if MOBILIZE not in attrs:
            continue
        inst.attack_delta += 1
        inst.defense_delta += 1
        touched.append(getattr(inst, 'inst', None))
    if touched:
        gs.log.append(('mobilize_turn_begin', side, touched))
    return touched


def recognized(text):
    """编译通道认账：动员是**词条属性**（卡池 attributes），不是独立牌文句；供回执说明用。"""
    value = (text or '').replace('\r', ' ').replace('\n', ' ').strip()
    if value.startswith('动员') or '动员' in value:
        return {'channel': 'mobilize_keyword',
                'planner': 'mobilize_rules.on_turn_begin（消费者：turn_flow.begin）',
                'assumption': ASSUMPTION}
    return None
