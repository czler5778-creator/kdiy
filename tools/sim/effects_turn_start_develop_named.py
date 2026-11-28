"""「友方回合开始时，从“A”、“B”和“C”中开发 1 张」的 headless 选靶策略（W-05 余量，轮 152）。

实测卡：`tropic_lightning_vet`「友方回合开始时，从“好人寥寥”、“胁迫”和“为了自由”中开发 1 张。」

修复的半执行：回合开始执行器没有**交互选择槽**，`develop_named` 要求 `choice` ⇒ 运行时 `必须显式选择开发候选`
拒绝、零效果，而 receipt 记「回合开始已接线」。

headless 策略（assumption）：无交互选择槽时，从三张具名候选里用**引擎种子化 RNG 均匀选 1 张**加入手牌
（同种子可复现；官方是否应由玩家选择未核实——已写进 assumption 与台账）。手牌满 ⇒ 零改动并记录。
"""
import re

from effect_lang import compile_effect

RE = re.compile(r'^友方回合开始时\s*[，,]\s*从(?P<names>.+?)中开发\s*1\s*张。?$')
NAME_RE = re.compile(r'[“"](?P<name>[^”"]+)[”"]')

ASSUMPTION = ('回合开始没有交互选择槽 ⇒ headless 策略：从具名候选中用引擎种子化 RNG **均匀选 1 张**加入手牌'
              '（同种子可复现；官方是否应玩家选择未核实，属必要解释）；手牌满时零改动')


def plan(text):
    match = RE.match((text or '').strip())
    if match is None:
        return None
    names = [row.group('name').strip() for row in NAME_RE.finditer(match.group('names'))]
    if not names:
        return None
    return {'kind': 'turn_start_develop_named', 'names': names, 'assumption': ASSUMPTION}


def apply(actions, side):
    gs = actions.gs
    plan_ = None
    player = gs.players[side]
    import effects_develop_event as _ede
    for unit in player.units_on_board():
        plan_ = plan(gs.facts.effective_text(unit))
        if plan_ is not None:
            break
    if plan_ is None:
        return None
    cards = []
    for name in plan_['names']:
        cid = _ede.resolve_named_card(gs, name)
        if cid is not None:
            cards.append((name, cid))
    if not cards:
        gs.log.append(('turn_start_develop_no_card', side, plan_['names']))
        return {'ok': False, 'reason': '具名候选都解析不到卡池', 'assumption': ASSUMPTION}
    if len(player.hand) >= 10:
        gs.log.append(('turn_start_develop_hand_full', side, plan_['names']))
        return {'ok': False, 'reason': '手牌已满（零改动）', 'assumption': ASSUMPTION}
    import random_ops
    rng = random_ops.effect_rng(actions)
    name, cid = rng.choose(cards)
    inst = gs.new_instance(cid, side, 'hand')
    player.hand.append(inst)
    gs.log.append(('turn_start_develop_named', side, cid, inst.inst, name))
    return {'ok': True, 'developed': cid, 'hand': inst.inst, 'name': name,
            'candidates': [cid for _n, cid in cards], 'assumption': ASSUMPTION}
