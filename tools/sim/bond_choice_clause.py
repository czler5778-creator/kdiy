"""**「协力条件分支」**（goal 轮 84），服务 `kings_african_rifles`。

牌文：「部署：选择手中的 1 张单位。**若其具有协力**，使其获得 +3+3，**否则**，使其获得 +1+1 和协力。」
此前：整卡进 `select_from_hand` 的抉择程序，但部署层见到 `若/否则` 就 **fail-closed** ⇒ 效果不执行。

本层在 fail-closed **之前**接管这一条形状：
  · 判定所选**手牌实例**是否具有协力——`bond` 是卡池已有属性（26 张）；
    另外把实例上的 `granted_keywords` 里已有的 `bond` 也算进来（本轮"否则"支会授予它）；
  · 有协力 ⇒ 该卡 `+3/+3`；
  · 无协力 ⇒ 该卡 `+1/+1` **且** 授予协力（记在 `instance.granted_keywords`）。

未核实（写进 assumption）：`bond` 作为**战斗关键词**的其余规则（协力配对等）不在本层范围，
本层只负责"判定是否具有"与"给手牌实例记上协力"。
"""
import re

BOND_RE = re.compile(
    r'选择手中的 *1 *张(?P<pick>单位|指令|坦克|步兵) *。?\s*'
    r'若其具有协力 *[，,]\s*使其获得 *(?P<wa>[+-]?\d+)(?P<wd>[+-]\d+)[，,]\s*'
    r'否则 *[，,]\s*使其获得 *(?P<oa>[+-]?\d+)(?P<od>[+-]\d+) *和协力')

ASSUMPTION = ('"具有协力"＝卡池 `attributes` 含 `bond` 或实例 `granted_keywords` 含 `bond`；'
              '"获���协力"记入 `instance.granted_keywords`（协力配对其他规则不在本层）')


def plan(text):
    """识别该形状 → `{'pick', 'with_bond': (atk, def), 'without_bond': (atk, def)}`；否则 None。"""
    if not text:
        return None
    match = BOND_RE.search(text)
    if match is None:
        return None
    return {'pick': match.group('pick'),
            'with_bond': (int(match.group('wa')), int(match.group('wd'))),
            'without_bond': (int(match.group('oa')), int(match.group('od')))}


def has_bond(gs, inst):
    """该实例当前是否具有协力（卡池属性或已授予）。"""
    attrs = (gs.facts.get(inst.card_id) or {}).get('attributes') or []
    if 'bond' in [str(a) for a in attrs]:
        return True
    granted = getattr(inst, 'granted_keywords', None) or set()
    return 'bond' in granted


def apply(actions, side, text, chosen):
    """把分支效果施加到**所选的手牌实例**上；返回回执（不适用则空 dict）。"""
    plan_ = plan(text)
    if plan_ is None or chosen is None:
        return {}
    gs = actions.gs
    bonded = has_bond(gs, chosen)
    atk, defense = plan_['with_bond'] if bonded else plan_['without_bond']
    chosen.attack_delta += atk
    chosen.defense_delta += defense
    granted = False
    if not bonded:
        keywords = getattr(chosen, 'granted_keywords', None)
        if keywords is None:
            keywords = set()
            chosen.granted_keywords = keywords
        keywords.add('bond')
        granted = True
    gs.log.append(('bond_branch_applied', side, chosen.inst, bonded, atk, defense, granted))
    return {'kind': 'bond_branch', 'chosen': getattr(chosen, 'inst', None),
            'had_bond': bonded, 'attack': atk, 'defense': defense,
            'granted_bond': granted, 'assumption': ASSUMPTION}
