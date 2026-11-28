"""行动链规则（所有者 2026-10-06 点名的五张牌）：

| 卡 | 牌文 | 收益 |
|---|---|---|
| 第 30 步兵团 | 友方德国单位行动后，**本单位获得 -1 行动花费** | 越行动越便宜（最低 0） |
| 蓝色军团 | 友方单位行动后，**行动每花费 1 个指挥点**，使其获得一次 +1+1 | 按该次行动**实际花费**成长 |
| 第 3 装甲掷弹兵团 | 友方德国单位行动后，本单位获得 +1+1 | 每次行动 +1+1 |
| 35(t) 坦克 | 部署：若有友方步兵，获得 -1 行动花费 | 部署即减行动费 |
| 豹式坦克 A 型 | 本单位行动后，获得等同于**本局对战本单位行动次数**的数值 | 行动次数越多越大 |
"""
import re

from actions import Mutation
from sources import CARD_TEXT

# 牌文模式
ALLY_GERMAN_ACTED = '友方德国单位行动后'
PLAIN_ALLY_ACTED = '友方单位行动后'
COST_PER_CP_TEXT = '行动每花费 1 个指挥点'
ACTION_COUNT_TEXT = '等同于本局对战本单位行动次数'
DEPLOY_INFANTRY_DISCOUNT = '若有友方步兵，获得 -1 行动花费'


def _acts():
    import actions
    return actions


def is_german(gs, inst):
    """行动者是否为德国单位——「友方**德国**单位行动后」的前置条件（牌文原文）。"""
    return inst is not None and gs.facts.get(inst.card_id)['faction'] == 'Germany'


def action_counts(gs):
    """整局行动次数计数器（存于 GameState）。

    第四十四批（D2，实测缺陷）：计数原先挂在 `TankTrackGrowth` 的**规则实例**上，而
    `RuleRegistry()` 每次构造都会新建规则对象（`match_session` 每个请求都新建一次）→
    「获得等同于**本局对战**本单位行动次数的数值」每次请求都从 1 重新开始。
    行动次数属于**整局状态**，故改存 gs（与 `granted_deathrattles`／`hq_abilities` 同一模式，
    不改 `Instance.__slots__`）。
    """
    counts = getattr(gs, 'action_counts', None)
    if counts is None:
        counts = {}
        gs.action_counts = counts
    return counts


class GermanActedDiscount:
    """第 30 步兵团：友方德国单位行动后，**本单位**（＝这张辅助件自己）获得 -1 行动花费（最低 0）。

    关键：匹配对象是**场上的辅助件**，不是行动者自己——行动者（如虎王）牌文里没有这一句。
    我第一版查了行动者的牌文，因此恒为 False（连一次都没触发）。
    """

    kind = 'act'
    basis = CARD_TEXT

    def __init__(self):
        self.text_pattern = ALLY_GERMAN_ACTED

    def matches(self, gs, event):
        if event.inst is None:
            return False
        if gs.facts.get(event.inst.card_id)['faction'] != 'Germany':
            return False          # 只有"德国单位"行动才触发
        return any(ALLY_GERMAN_ACTED in gs.facts.effective_text(i)
                   and '行动花费' in gs.facts.effective_text(i)
                   for i in gs.players[event.side].units_on_board())

    def apply(self, actions, event):
        gs = actions.gs
        for inst in gs.players[event.side].units_on_board():
            text = gs.facts.effective_text(inst)
            if ALLY_GERMAN_ACTED in text and '行动花费' in text:
                inst.action_cost_delta -= 1
                actions.mutations.append(Mutation('action_cost_down', inst,
                                                  delta=inst.action_cost_delta))
                gs.log.append(('action_cost_down', event.side, inst.inst,
                               inst.action_cost_delta))
        return []


class BlueLegionGrowth:
    """蓝色军团：友方单位行动后，行动每花费 1 个指挥点，使其获得一次 +1+1。"""

    kind = 'act'

    basis = CARD_TEXT

    def __init__(self):
        self.text_pattern = COST_PER_CP_TEXT

    def matches(self, gs, event):
        if event.inst is None:
            return False
        return any(self.text_pattern in gs.facts.effective_text(i)
                   for i in gs.players[event.side].units_on_board())

    def apply(self, actions, event):
        gs = actions.gs
        spent = event.data.get('cost', 0) or 0
        if spent <= 0:
            return []
        target = event.inst
        for inst in gs.players[event.side].units_on_board():
            if self.text_pattern not in gs.facts.effective_text(inst):
                continue
            # 写回面板：按该次行动的**实际花费**次数给目标 +1+1
            target.attack_delta += spent
            target.defense_delta += spent
            actions.mutations.append(Mutation('growth', target, source=inst.card_id,
                                              attack=spent, defense=spent,
                                              panel=(target.attack_delta, target.defense_delta)))
            gs.log.append(('blue_legion_growth', event.side, target.inst, spent,
                           target.attack_delta, target.defense_delta))
        return []


class GrenadierGrowth:
    """第 3 装甲掷弹兵团：友方德国单位行动后，本单位获得 +1+1。

    第四十四批（D1，实测缺陷）：本规则原先**不校验行动者的国籍**——只要求场上有这张牌，
    于是任何友方单位（例如苏联单位）行动都会给它 +1+1，与牌文「友方**德国**单位行动后」不符。
    已对齐同族的 `GermanActedDiscount`：先看行动者阵营。
    """

    kind = 'act'

    basis = CARD_TEXT

    def __init__(self):
        self.text_pattern = ALLY_GERMAN_ACTED

    def matches(self, gs, event):
        if not is_german(gs, event.inst):
            return False          # 牌文限定「友方**德国**单位行动后」
        return any((ALLY_GERMAN_ACTED in gs.facts.effective_text(i)
                    and '+1+1' in gs.facts.effective_text(i)
                    and '行动花费' not in gs.facts.effective_text(i))
                   for i in gs.players[event.side].units_on_board())

    def apply(self, actions, event):
        gs = actions.gs
        for inst in gs.players[event.side].units_on_board():
            text = gs.facts.effective_text(inst)
            if ALLY_GERMAN_ACTED in text and '+1+1' in text and '行动花费' not in text:
                inst.attack_delta += 1
                inst.defense_delta += 1
                actions.mutations.append(Mutation('growth', inst, source=inst.card_id,
                                                  attack=1, defense=1,
                                                  panel=(inst.attack_delta, inst.defense_delta)))
        return []


class TankTrackGrowth:
    """豹式坦克 A 型：本单位行动后，获得等同于本局对战本单位行动次数的数值。

    第四十四批（D2，实测缺陷）：计数改存 `gs.action_counts`（整局），不再放在规则实例上——
    规则实例会随 `RuleRegistry()` 重建而丢掉计数（`match_session` 每请求重建）。
    **未核实假设（沿用原实现，未拿到官方文本）**：该"数值"同时加在攻击力与防御力上。
    """

    kind = 'act'

    basis = CARD_TEXT

    def __init__(self):
        self.text_pattern = ACTION_COUNT_TEXT

    def matches(self, gs, event):
        if event.inst is None:
            return False
        return self.text_pattern in gs.facts.effective_text(event.inst)

    def apply(self, actions, event):
        gs = actions.gs
        counts = action_counts(gs)
        key = event.inst.inst
        counts[key] = counts.get(key, 0) + 1
        value = counts[key]
        # 写回面板：获得等同于本局行动次数的数值（攻防各 +value；假设见类文档）
        event.inst.attack_delta += value
        event.inst.defense_delta += value
        actions.mutations.append(Mutation('action_count_growth', event.inst,
                                          count=value, value=value,
                                          panel=(event.inst.attack_delta,
                                                 event.inst.defense_delta)))
        actions.gs.log.append(('tank_track_growth', event.side, key, value))
        return []

class DeployInfantryDiscount:
    """35(t) 坦克：部署：若有友方步兵，获得 -1 行动花费。

    注意：这是**部署时**的自身修正，落在它自己的 `action_cost_delta` 上，
    与"行动后减费"（第 30 步兵团）是两条独立路径。
    """

    kind = 'deploy'
    basis = CARD_TEXT

    def __init__(self):
        self.text_pattern = DEPLOY_INFANTRY_DISCOUNT

    def matches(self, gs, event):
        if event.inst is None:
            return False
        if self.text_pattern not in gs.facts.effective_text(event.inst):
            return False
        return any(gs.facts.get(i.card_id)['type'] == 'infantry'
                   for i in gs.players[event.side].units_on_board()
                   if i is not event.inst)

    def apply(self, actions, event):
        event.inst.action_cost_delta -= 1
        actions.mutations.append(Mutation('deploy_action_cost_down', event.inst,
                                          delta=event.inst.action_cost_delta))
        actions.gs.log.append(('deploy_action_cost_down', event.side, event.inst.inst))
        return []
