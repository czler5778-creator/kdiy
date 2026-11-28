"""观察者／触发面第二批（task-14）：5 张**事件型**卡的独立钩子层。

本层**不注册 `@pattern` 模板**（不参与编译择优、不影响任何既有编译读数），只导出 5 个
**按名挂钩**的函数，由 Lead 在既有派发点调用（签名已被 task-14 固定，不得改）：

  · `on_card_added_to_hand(actions, side, inst)`  — `27_fsiliers`「德国单位加入手牌时，使其获得 -1 花费，至少为 1。」
  · `on_action_paid(actions, side, inst, cost)`    — `2nd_michigan`「行动花费不小于 3 的友方单位移动或攻击时，获得 2 个指挥点。」
  · `on_hq_friendly_damage(actions, side, amount)` — `34th_guards`「若在手中，每次友方总部受到友方伤害时，获得 -2 花费。」
  · `on_unit_promoted(actions, inst)`              — `49th_karachev`「敌方单位升为老兵时，对其造成 2 点伤害。」
  · `on_shock_gained(actions, side, inst)`         — `511th_airborne`「本单位冲击后，获得 -3 行动花费。」

## 统一口径

1. **命中才动状态**：每个函数先做完整校验；不满足条件一律返回 `None`（调用方不得据此改状态）。
   命中时只碰该卡允许的那**一个**字段：`inst.cost_delta`／`gs.players[side].command_points`／
   `damage.damage_unit`／`inst.action_cost_delta`，并往 `gs.log` 写**一行**事件。
2. **不 play 牌**：函数内不调用 `Actions.play_order`／`deploy`／`move_zone`（只改上面那一个字段）。
3. **观察者本体条件由调用方保证**：签名里没有"观察者实例"参数（`27_fsiliers`／`2nd_michigan`／
   `49th_karachev` 的在场、`34th_guards` 的"若在手中"由本函数自行查手牌）。调用方只在该观察者
   处于有效状态时挂钩，本层不重复判断观察者在场。
4. **单一口径复用**：
   · "德国单位"＝`facts.get(card_id)['faction'] == 'Germany'`（卡池字段，不另立词表）；
   · "升为老兵"＝`promotion.veteran_of(facts, inst)`（`VeteranOf:` 数据字段的既有唯一读法）
     或 `card_id` 以 `_vet` 结尾（任务给定口径，二者取或）；
   · "冲击后"＝`inst.shock_spent` 已置位——这是引擎里"冲击已消耗"的**唯一**表示法
     （写入点 `combat.py` 的 `attacker.shock_spent = True`；`promotion_producers` 的
     `SHOCK_RE` 分支也读同一字段）；**注意函数名是 `on_shock_gained`，但牌文是"冲击后"**，
     即"冲击被消耗之后"，本函数按牌文实现；
   · 伤害＝`damage.damage_unit`（统一伤害入口，免疫／受伤触发／死亡结算都走它）。
5. **无下限的按牌文处理**：`34th_guards`／`511th_airborne` 牌文没写"至少为 X" ⇒ 不设下限
   （`current_cost` 自身 `max(0, …)`、行动费读取方亦各自有下限，本层不重复夹）；
   只有 `27_fsiliers` 牌文明写"至少为 1" ⇒ 在**总费用**上夹到 ≥1（含其它费用修正）。

## 未核实／假设（如实记录，不当作官方规则）

  · `34th_guards` 的"友方伤害"＝**由友方来源造成**的总部伤害；签名里没有来源信息，
    由调用方判定（本层只校验"在手中 + amount>0"）。
  · `49th_karachev` 的"敌方单位"由调用方判定（签名里没有观察者侧）；本层只校验
    "该实例在场且确为老兵版本"。
  · `27_fsiliers` 的"加入手牌"时点＝调用方在实例已进入 `hand` 后调用；本层要求 `zone == 'hand'`。
  · `2nd_michigan` 的"移动或攻击"两个 producer 由调用方区分；本层只按 `cost >= 3` 判定。
  · `511th_airborne` 是否每次冲击（含重新获得后再消耗）都触发，牌文未细分；本层按"每次收到
    冲击已消耗事件"各触发一次。
  · 与既有实现的**重叠提醒**（不是本层能改的）：`34th_guards` 目前还被
    `effects_aura.in_hand_cost_delta` 以**一次性** `cost_delta += -2` 承接；集成时应只保留一条路径，
    否则同一次总部伤害会减两次。
"""

import promotion

from actions import Mutation
from damage import damage_unit
from facts import HAND, ON_BOARD

__all__ = ('on_card_added_to_hand', 'on_action_paid', 'on_hq_friendly_damage',
           'on_unit_promoted', 'on_shock_gained')

GERMANY = 'Germany'
FSILIERS = '27_fsiliers'
GUARDS = '34th_guards'
MICHIGAN = '2nd_michigan'
KARACHEV = '49th_karachev'
AIRBORNE = '511th_airborne'

FSILIERS_COST_FLOOR = 1          # 牌文明写「至少为 1」
MICHIGAN_MIN_ACTION_COST = 3     # 牌文「行动花费不小于 3」
MICHIGAN_CP_GAIN = 2
GUARDS_COST_GAIN = -2
KARACHEV_DAMAGE = 2
AIRBORNE_ACTION_COST = -3


def _gs(actions):
    """取 GameState；没有对局上下文返回 None（所有钩子共用）。"""
    return getattr(actions, 'gs', None)


def _mutation(actions, kind, inst, **detail):
    """记一条状态迁移（与既有层同形状；`damage_unit` 自己会记 damage，不重复）。"""
    mutations = getattr(actions, 'mutations', None)
    if mutations is not None:
        mutations.append(Mutation(kind, inst, **detail))


def on_card_added_to_hand(actions, side, inst):
    """`27_fsiliers`：德国**单位**加入手牌时，使其获得 -1 花费（总费用至少为 1）。

    命中条件：`inst` 非空、属于 `side`、当前在 `hand`、是**单位**卡、卡池 `faction == 'Germany'`、
    有数值印刷费。命中即写 `inst.cost_delta`（已在下限时只记事件、不再改值）。
    """
    gs = _gs(actions)
    if gs is None or inst is None:
        return None
    facts = gs.facts
    if getattr(inst, 'owner', None) != side:
        return None
    if getattr(inst, 'zone', None) != HAND:
        return None
    card_id = getattr(inst, 'card_id', None)
    if not card_id or not facts.is_unit(card_id):
        return None
    row = facts.get(card_id)
    if row.get('faction') != GERMANY:
        return None
    base = row.get('cost')
    if type(base) is not int:
        return None
    before = inst.current_cost(facts)
    before_delta = inst.cost_delta
    if base < FSILIERS_COST_FLOOR:
        # 印刷费本身就在下限之下：减费无从施加（不把费用反推高）
        gs.log.append(('fsiliers_cost_skipped', side, inst.inst, card_id,
                       'base_below_floor', base))
        return {'ok': True, 'changed': False, 'reason': '印刷费已低于下限',
                'cost_before': before, 'cost_after': before,
                'floor': FSILIERS_COST_FLOOR, 'assumption': '牌文「至少为 1」在总费用上钳制'}
    new_delta = before_delta - 1
    if base + new_delta < FSILIERS_COST_FLOOR:
        new_delta = FSILIERS_COST_FLOOR - base        # 总费用夹到 ≥ 1
    changed = new_delta != before_delta
    if changed:
        inst.cost_delta = new_delta
        _mutation(actions, 'cost_delta', inst, value=-1, reason='fsiliers_added_to_hand')
    after = inst.current_cost(facts)
    gs.log.append(('fsiliers_cost', side, inst.inst, card_id,
                   before, after, 'floored' if not changed else 'discounted'))
    return {'ok': True, 'changed': changed, 'card_id': card_id,
            'cost_before': before, 'cost_after': after,
            'cost_delta_before': before_delta, 'cost_delta_after': inst.cost_delta,
            'floor': FSILIERS_COST_FLOOR, 'observer': FSILIERS,
            'assumption': '「至少为 1」在总费用上钳制（含其它费用修正）；观察者在场由调用方保证'}


def on_action_paid(actions, side, inst, cost):
    """`2nd_michigan`：行动花费不小于 3 的**友方**单位移动或攻击时，本方获得 2 个指挥点。

    命中条件：`inst` 在场且属于 `side`、`cost` 为整数且 ≥ 3。命中即加
    `gs.players[side].command_points += 2`（观察者自己的在场由调用方保证）。
    """
    gs = _gs(actions)
    if gs is None or inst is None:
        return None
    if getattr(inst, 'owner', None) != side:
        return None
    if getattr(inst, 'zone', None) not in ON_BOARD:
        return None
    if type(cost) is not int or cost < MICHIGAN_MIN_ACTION_COST:
        return None
    player = gs.players[side]
    before = player.command_points
    player.command_points = before + MICHIGAN_CP_GAIN
    _mutation(actions, 'command_points', inst, value=MICHIGAN_CP_GAIN,
              reason='michigan_friendly_action', action_cost=cost)
    gs.log.append(('michigan_cp', side, inst.inst, cost, before, player.command_points))
    return {'ok': True, 'cp_before': before, 'cp_after': player.command_points,
            'gained': MICHIGAN_CP_GAIN, 'action_cost': cost, 'actor': inst.inst,
            'observer': MICHIGAN,
            'assumption': '"移动或攻击"两个 producer 由调用方区分；本层只按行动花费 ≥3 判定'}


def on_hq_friendly_damage(actions, side, amount):
    """`34th_guards`：**若在手中**，每次友方总部受到友方伤害时，该牌获得 -2 花费（可重复）。

    命中条件：`side` 的**手牌**里至少有 1 张 `34th_guards`，且 `amount` 为正整数（伤害确实发生）。
    命中即对**每一张**在手中的 34th_guards 写 `cost_delta -= 2`（牌文没写下限 ⇒ 不设下限）。
    """
    gs = _gs(actions)
    if gs is None:
        return None
    if type(amount) is not int or amount <= 0:
        return None
    player = gs.players.get(side)
    if player is None:
        return None
    copies = [inst for inst in player.hand if getattr(inst, 'card_id', None) == GUARDS]
    if not copies:
        return None
    before = [inst.cost_delta for inst in copies]
    for inst in copies:
        inst.cost_delta += GUARDS_COST_GAIN
        _mutation(actions, 'cost_delta', inst, value=GUARDS_COST_GAIN,
                  reason='guards_hq_friendly_damage')
    gs.log.append(('guards_cost', side, amount, [inst.inst for inst in copies],
                   before, [inst.cost_delta for inst in copies]))
    return {'ok': True, 'copies': [inst.inst for inst in copies],
            'cost_delta_before': before,
            'cost_delta_after': [inst.cost_delta for inst in copies],
            'delta': GUARDS_COST_GAIN, 'hq_damage': amount, 'observer': GUARDS,
            'assumption': '"友方伤害"由调用方判定；"若在手中"由本函数查手牌；牌文无下限'}


def on_unit_promoted(actions, inst):
    """`49th_karachev`：**敌方**单位升为老兵时，对其造成 2 点伤害。

    命中条件：`inst` 非空、在场、且确为老兵版本
    （`promotion.veteran_of` 命中 `VeteranOf:` 字段，或 `card_id` 以 `_vet` 结尾）。
    命中即 `damage.damage_unit(actions, inst, 2)`（统一伤害入口：免疫/受伤触发/死亡结算都走它）。
    """
    gs = _gs(actions)
    if gs is None or inst is None:
        return None
    if getattr(inst, 'zone', None) not in ON_BOARD:
        return None
    facts = gs.facts
    base = promotion.veteran_of(facts, inst)
    card_id = getattr(inst, 'card_id', '') or ''
    if base is None and not card_id.endswith('_vet'):
        return None
    actual = damage_unit(actions, inst, KARACHEV_DAMAGE, source='效果:第49卡拉切夫团')
    gs.log.append(('karachev_damage', getattr(inst, 'owner', None), inst.inst,
                   card_id, KARACHEV_DAMAGE, actual))
    return {'ok': True, 'target': inst.inst, 'card_id': card_id,
            'veteran_of': base, 'damage_requested': KARACHEV_DAMAGE,
            'damage': actual, 'observer': KARACHEV,
            'assumption': '"敌方"由调用方判定（签名无观察者侧）；升为老兵按 VeteranOf/_vet 判定'}


def on_shock_gained(actions, side, inst):
    """`511th_airborne`：本单位**冲击后**（冲击已被消耗），获得 -3 行动花费。

    命中条件：`inst` 在场且属于 `side`、且 `inst.shock_spent` 已置位
    （引擎里"冲击已消耗"的唯一表示法；`combat.py` 唯一写入点、`promotion_producers` 同口径）。
    命中即 `inst.action_cost_delta -= 3`（牌文无下限 ⇒ 不夹）。
    """
    gs = _gs(actions)
    if gs is None or inst is None:
        return None
    if getattr(inst, 'owner', None) != side:
        return None
    if getattr(inst, 'zone', None) not in ON_BOARD:
        return None
    if not getattr(inst, 'shock_spent', False):
        return None
    before = inst.action_cost_delta
    inst.action_cost_delta += AIRBORNE_ACTION_COST
    _mutation(actions, 'action_cost_delta', inst, value=AIRBORNE_ACTION_COST,
              reason='airborne_after_shock')
    gs.log.append(('airborne_action_cost', side, inst.inst, before,
                   inst.action_cost_delta))
    return {'ok': True, 'action_cost_delta_before': before,
            'action_cost_delta_after': inst.action_cost_delta,
            'delta': AIRBORNE_ACTION_COST, 'target': inst.inst, 'observer': AIRBORNE,
            'assumption': '「冲击后」读作 inst.shock_spent 已置位（同名钩子按牌文实现）；无下限'}
