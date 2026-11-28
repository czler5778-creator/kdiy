r"""**静态部署门**（ITEM-0091，goal 轮 183）：牌文自带的"不能部署"条件。

形状（两张，均为**静态规则**、没有触发面 ⇒ 不走模板，走 `card_rule_channels` 通道认账）：
  · `13e_dragons`「若本回合部署过单位，无法被部署。」
  · `152e_rgiment`「若友方指挥点槽数小于 6，无法部署。」

消费点＝`Actions.deploy` 的入口守卫（`blocked(gs, side, inst)` 返回阻断原因或 None）。
读数来源＝`turn_ledger`（本回合部署数）与 `player.slots`（指挥点槽数）。
"""
import re

import turn_ledger

ASSUMPTION = ('两张都是**静态规则**（无触发面）⇒ 走通道认账；"本回合部署过单位"按 `turn_ledger` 的累计（含部署本卡之前的部署）；'
              '"指挥点槽数"读 `player.slots`（≥6 才可部署）')

DEPLOYED_THIS_TURN_TEXT = '若本回合部署过单位，无法被部署。'
SLOTS_AT_LEAST_SIX_TEXT = '若友方指挥点槽数小于 6，无法部署。'
SLOTS_RE = re.compile(r'若友方指挥点槽数小于 *(?P<n>\d+)[，,]\s*无法部署。?$')

KNOWN_TEXTS = (DEPLOYED_THIS_TURN_TEXT, SLOTS_AT_LEAST_SIX_TEXT)


def blocked(gs, side, inst):
    """该实例此刻是否被自身牌文的部署门阻断 ⇒ 返回原因字符串；否则 None。"""
    text = (gs.facts.effective_text(inst) or '').strip()
    if not text:
        return None
    if text == DEPLOYED_THIS_TURN_TEXT:
        if turn_ledger.deploys_this_turn(gs, side) > 0:
            return '本回合已部署过单位（13e_dragons 型部署门）'
        return None
    match = SLOTS_RE.match(text)
    if match:
        needed = int(match.group('n'))
        if gs.players[side].slots < needed:
            return '指挥点槽数小于 %d（152e_rgiment 型部署门）' % needed
        return None
    return None


def recognized(text):
    """通道识别：牌文是已知部署门形状 ⇒ 返回通道描述；否则 None。"""
    stripped = (text or '').strip()
    if stripped in KNOWN_TEXTS or SLOTS_RE.match(stripped):
        return {'channel': 'deploy_gate',
                'planner': 'deploy_gate.blocked（消费者：Actions.deploy 入口守卫）',
                'assumption': ASSUMPTION}
    return None
