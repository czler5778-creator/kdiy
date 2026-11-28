r"""**回合内账本**（ITEM-0091，goal 轮 183）：本回合"部署过单位数"与"行动花费合计"。

为什么需要：`sustained_pressure`「对 1 个单位造成等同于本回合单位行动花费的指挥点数的伤害。」与
`13e_dragons`「若本回合部署过单位，无法被部署。」都读**本回合累计量**，而既有 `gs.log` 没有回合字段、
`Player` 也没有该账本 ⇒ 建立统一账本（按 `gs.turn` 惰性归零，跨回合不会串）。

写入方：`Actions.deploy`（部署成功）／`Actions.act`（行动成功）。
读取方：`effects_batch_183.sustained_pressure_damage`／`deploy_gate.blocked`。
"""
ASSUMPTION = ('"本回合"按 `gs.turn` 归零（同一回合内累计）；行动花费按 `Actions.act` 的实际扣费（`op_cost`，含光环修正）累加')


def _state(gs):
    state = getattr(gs, 'turn_ledger', None)
    if state is None or state.get('turn') != gs.turn:
        state = {'turn': gs.turn, 'deploys': {'self': 0, 'opp': 0},
                 'act_cost': {'self': 0, 'opp': 0}}
        gs.turn_ledger = state
    return state


def record_deploy(gs, side, inst=None):
    state = _state(gs)
    state['deploys'][side] = state['deploys'].get(side, 0) + 1
    return state['deploys'][side]


def record_act_cost(gs, side, cost):
    state = _state(gs)
    state['act_cost'][side] = state['act_cost'].get(side, 0) + int(cost or 0)
    return state['act_cost'][side]


def deploys_this_turn(gs, side):
    return int(_state(gs)['deploys'].get(side, 0))


def act_cost_this_turn(gs, side):
    return int(_state(gs)['act_cost'].get(side, 0))

# 轮 197：**本回合友方对敌方总部造成的伤害**（`qf_40mm_mk_iii`「若本回合友方对敌方总部造成过伤害」）。
# 由 `damage.damage_hq` 在**实际结算后**记账（`victim` 为受损方；记到**造成方**名下）。不写 gs.log，保持日志序列不变。
def record_hq_damage(gs, victim_side, amount):
    if not amount:
        return
    ledger = _state(gs)
    attacker = 'opp' if victim_side == 'self' else 'self'
    key = 'hq_damage_' + attacker
    ledger[key] = ledger.get(key, 0) + int(amount)


def hq_damage_this_turn(gs, side):
    return int(_state(gs).get('hq_damage_' + side, 0))
