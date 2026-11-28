"""轮 341（Lead）：两张「权限/限制位」指令的真实实现（owner 批准 (a) 接线）。

① `lightning_conquest`「本回合，所有友方步兵具有免疫，且能在同一回合移动并攻击。」
   · 免疫：`immunity.grant_unit(inst, turn=gs.turn)`（本回合有效，`unit_immune` 读 `gs.turn<=immunity_until`）；
   · 同一回合移动并攻击：账在 **`gs`**（`Instance` 有 `__slots__`，不能挂实例属性）——
     `gs.lightning_move_attack = {side: turn}`；消费点＝
     `action_permissions.can(gs, inst, 'move_and_attack')`（`movement.can_act` 的唯一权限入口）。
② `on_the_horizon`「本回合，使所有友方单位具有免疫，且：“无法攻击敌方总部。”」
   · 免疫：同上，范围＝本方**所有单位**；
   · 授予限制：`gs.horizon_hq_restriction = {side: turn}`；消费点＝
     `effects_restriction_conjunction.has_restriction`（`combat.attack` face 分支唯一入口）。

如实口径（assumption）："本回合"＝到 `gs.turn` 增加为止（与 `immunity_until`／`temporary_buffs` 同口径）。
"""
LIGHTNING = 'lightning_conquest'
HORIZON = 'on_the_horizon'
LIGHTNING_TEXT = '本回合，所有友方步兵具有免疫，且能在同一回合移动并攻击。'
HORIZON_TEXT = '本回合，使所有友方单位具有免疫，且：“无法攻击敌方总部。”'
HQ_ATTACK_FLAG = '无法攻击敌方总部'

ASSUMPTION = ('"本回合"＝到回合号增加为止；免疫只挡伤害（既有 immunity.unit_immune 口径）；'
              '"移动并攻击"只放开**本方步兵**本回合的额度（不改其他权限）；'
              'on_the_horizon 的授予限制按 gs 账本（不写回牌文，剥离引号后仍可查询）。')


def _friendly_units(gs, side):
    return list(gs.players[side].units_on_board())


def _ledger(gs, name):
    ledger = getattr(gs, name, None)
    if ledger is None:
        ledger = {}
        setattr(gs, name, ledger)
    return ledger


def apply_lightning_conquest(actions, side):
    gs = actions.gs
    import immunity
    touched = []
    for inst in _friendly_units(gs, side):
        if gs.facts.get(inst.card_id).get('type') != 'infantry':
            continue
        immunity.grant_unit(inst, turn=gs.turn)
        touched.append(getattr(inst, 'inst', None))
    _ledger(gs, 'lightning_move_attack')[side] = gs.turn
    gs.log.append(('lightning_conquest', side, gs.turn, touched))
    return {'ok': True, 'immune': touched, 'move_and_attack': side, 'turn': gs.turn,
            'assumption': ASSUMPTION}


def apply_on_the_horizon(actions, side):
    gs = actions.gs
    import immunity
    touched = []
    for inst in _friendly_units(gs, side):
        immunity.grant_unit(inst, turn=gs.turn)
        touched.append(getattr(inst, 'inst', None))
    _ledger(gs, 'horizon_hq_restriction')[side] = gs.turn
    gs.log.append(('on_the_horizon', side, gs.turn, touched))
    return {'ok': True, 'immune': touched, 'restricted': HQ_ATTACK_FLAG, 'turn': gs.turn,
            'assumption': ASSUMPTION}


def may_move_and_attack(gs, inst):
    """`action_permissions` 消费入口：本方**步兵**本回合被放开"移动并攻击"。"""
    owner = getattr(inst, 'owner', None)
    turn = (getattr(gs, 'lightning_move_attack', None) or {}).get(owner)
    if turn is None or gs.turn > turn:
        return False
    return gs.facts.get(getattr(inst, 'card_id', None)).get('type') == 'infantry'


def restriction_active(gs, inst, flag):
    """`has_restriction` 消费入口：本方单位本回合被授予的「无法攻击敌方总部」。"""
    if flag != HQ_ATTACK_FLAG:
        return False
    owner = getattr(inst, 'owner', None)
    turn = (getattr(gs, 'horizon_hq_restriction', None) or {}).get(owner)
    return turn is not None and gs.turn <= turn


def on_immunity_group(actions, side, text):
    """immunity 模板 group 分支的后置：这两张指令的额外语义。"""
    value = (text or '').replace('\r', ' ').replace('\n', ' ').strip()
    if value == LIGHTNING_TEXT:
        return {'extra': apply_lightning_conquest(actions, side),
                'wired_extra': ['move_and_attack']}
    compact = value.replace('\r', '').replace('\n', '')
    if compact == HORIZON_TEXT.replace('\r', '').replace('\n', ''):
        return {'extra': apply_on_the_horizon(actions, side),
                'wired_extra': ['cannot_attack_enemy_hq']}
    # strip_granted_abilities 之后只剩「本回合，使所有友方单位具有免疫，且：」——按前缀认这张
    if compact.startswith('本回合，使所有友方单位具有免疫，且：'):
        return {'extra': apply_on_the_horizon(actions, side),
                'wired_extra': ['cannot_attack_enemy_hq']}
    return None


def recognized(text):
    """编译通道认账（整卡语义由本模块两份 apply 承接）。"""
    value = (text or '').replace('\r', ' ').replace('\n', ' ').strip()
    if value == LIGHTNING_TEXT:
        return {'channel': 'order_permission_grant',
                'planner': 'order_permissions_round341.apply_lightning_conquest（消费者：immunity／action_permissions）',
                'assumption': ASSUMPTION}
    if value.replace('\r', '').replace('\n', '').startswith('本回合，使所有友方单位具有免疫，且：'):
        return {'channel': 'order_permission_grant',
                'planner': 'order_permissions_round341.apply_on_the_horizon（消费者：immunity／has_restriction）',
                'assumption': ASSUMPTION}
    return None
