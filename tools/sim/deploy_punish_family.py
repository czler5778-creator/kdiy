"""**部署/行动惩罚 ＋ 揭示后触发**（共享任务 task-17；独立新层，只被 Lead 按函数名挂钩）。

四张卡的"触发面"都还没接线（Lead 负责在生产点调用本层），本模块只提供**可挂钩的函数**，
每个函数自己判定观察者是否**真的在场**（扫本方两个阵线的真实格位，**不读 `inst.zone`**——
实例被 `remove` 后该字段并不会变），未命中返回 `None` 且**零改动**，命中写**一行** `gs.log`。

## 四张卡 ↔ 函数

| 卡 | 牌文 | 函数 | 复用 |
| -- | ---- | ---- | ---- |
| `fw_ta_152_vet` | 敌方单位行动或部署后，将其压制，直到回合结束。 | `on_enemy_unit_acted`／`on_enemy_unit_deployed` | `Instance.pin`（压制的唯一入口） |
| `3rd_maizuru_snlf` | 友方山地加入或部署时，随机对 1 个敌方目标造成 1 点伤害并压制。 | `on_friendly_mountain_deployed` | R54 目标池（`effects_random_target_hq.choose_random_target`）＋`damage.damage_unit`／`damage.damage_hq`＋`Instance.pin` |
| `57th_rifles` | 友方 T-34 部署或加入时，使其随机与 1 个敌方单位战斗。 | `on_t34_deployed` | `effects_fight_batch.fight`（既有战斗原语，双方同时互伤） |
| `92nd_naval_brigade` | 揭示：下个友方回合开始时，失去 3 个指挥点。 | `on_revealed`／`on_friendly_turn_begin` | `delayed_destroy.schedule_cp_loss`／`resolve_turn_start`（既有延迟账本；`turn_flow.begin` 已在该处结算） |

## 口径与 assumption（未核实项一律写明，不猜）

  · **R54**：「随机对 1 个敌方目标」的目标池＝**敌方单位 ∪ 敌方总部**（`effects_random_target_hq`，
    与轮 254 同源、同种子可复现）；抽到总部**只伤害不压制**。
  · **「随机与 1 个敌方单位战斗」**：牌面写「单位」⇒ 池**只含敌方单位**（不含总部）；
    战斗复用 `effects_fight_batch.fight`（双方同时按各自攻击力互伤，不消耗攻击行动、不触发攻击链）。
  · **「山地」**＝`facts.effective_attributes(inst)` 含 `alpine`；**「T-34」**＝`card_id` 以 `t34`
    开头（卡池实测：`t34_1942`／`t34_1942_b`／`t34_76_pl`／`t3476d`／`t3485`／`t3485_1944`／
    `t3485_1945`；`ot34` 不是 T-34 家族，按前缀口径**排除**）。
  · **「直到回合结束」**：沿用 `Instance.pin` 既有到期口径（按拥有者回合计）；本层不另立压制时限账本。
    压制前先做**只读**预检（`has_restriction('无法被压制')`／`pincer_rules.immune_to_pin`），
    免疫则视为未命中（不写日志、零改动）。
  · **「揭示」**：本层不产生揭示事件（`on_revealed` 由 Lead 的揭示生产点调用）；同一实例**重复揭示**
    视为未命中（已登记过 ⇒ 零改动）。「失去 3 个指挥点」按**指挥点**（`command_points`，下限 0），
    不是指挥点槽。
  · **延迟结算**：`on_friendly_turn_begin` 委托 `delayed_destroy.resolve_turn_start`（到期＝登记回合
    之后该方的**第一个**回合开始，`gs.turn > scheduled_turn`；结算后到期项被移除 ⇒ **幂等**）。
    92nd 离场不取消已登记项（未核实，按"账本为准"实现）。
  · **本层日志**：每次命中恰写 **1 行** `('deploy_punish_*', ...)`；被复用的引擎原语（damage／pin／
    fight／delayed_*）自有的日志照旧（那是引擎层，不是本层）。
"""
import random_ops

CARD_ENEMY_PUNISH = 'fw_ta_152_vet'
CARD_MAIZURU = '3rd_maizuru_snlf'
CARD_T34 = '57th_rifles'
CARD_REVEAL = '92nd_naval_brigade'
T34_PREFIX = 't34'
ALPINE = 'alpine'
CP_LOSS = 3
LOG_PREFIX = 'deploy_punish_'

ASSUMPTION = (
    '随机目标按 R54（单位 ∪ 总部；总部只伤害不压制）；随机战斗复用 effects_fight_batch.fight；'
    '「直到回合结束」沿用 Instance.pin 的到期口径；压制前做只读免疫预检；'
    '「山地」＝effective_attributes 含 alpine；「T-34」＝card_id 以 t34 开头（ot34 排除）；'
    '「揭示」由 Lead 的生产点调用、重复揭示视为未命中；「失去 3 个指挥点」＝command_points（下限 0）；'
    '92nd 的延迟结算委托 delayed_destroy 既有账本（下个该方回合开始、幂等、离场不取消）')


# ── 基础设施 ─────────────────────────────────────────────────────────────
def _gs(actions):
    return getattr(actions, 'gs', None) if actions is not None else None


def _other(side):
    return 'opp' if side == 'self' else 'self'


def _in_lane(player, inst):
    """实例是否真的在本方两个阵线的**格位**里（不读 `inst.zone`：remove 后它不变）。"""
    if player is None or inst is None:
        return False
    for zone in ('support', 'frontline'):
        for cell in player.lane(zone):
            if cell is inst:
                return True
    return False


def _on_board(gs, side, card_id):
    """本方场上是否有该卡（按真实格位）；返回第一个实例或 None。"""
    player = getattr(gs, 'players', {}).get(side) if gs is not None else None
    if player is None:
        return None
    for inst in player.units_on_board(card_id=card_id):
        if _in_lane(player, inst):
            return inst
    return None


def _log(gs, kind, *row):
    gs.log.append((LOG_PREFIX + kind,) + row)
    return row


def _suppress_immune(actions, inst):
    """压制前的**只读**免疫预检（与 `Instance.pin` 同一判据；免疫 ⇒ 本层视为未命中）。"""
    gs = actions.gs
    try:
        import effects_restriction_conjunction as restrictions
        if restrictions.has_restriction(gs, inst, '无法被压制'):
            if '钳击：' in (gs.facts.effective_text(inst) or ''):
                import pincer_rules
                return not pincer_rules.immune_to_pin(gs, inst)
            return True
    except Exception:                                    # noqa: BLE001
        pass
    try:
        import pincer_rules
        return bool(pincer_rules.immune_to_pin(gs, inst))
    except Exception:                                    # noqa: BLE001
        return False


# ── ① fw_ta_152_vet：敌方单位行动/部署后压制（直到回合结束）──────────────
def on_enemy_unit_acted(actions, side, inst):
    """「敌方单位行动或部署后，将其压制，直到回合结束。」——行动面。"""
    return _punish_enemy_unit(actions, side, inst, 'acted')


def on_enemy_unit_deployed(actions, side, inst):
    """同一张牌的**部署面**（`actions.deploy` 之后调用）。"""
    return _punish_enemy_unit(actions, side, inst, 'deployed')


def _punish_enemy_unit(actions, side, inst, phase):
    gs = _gs(actions)
    if gs is None:
        return None
    observer = _on_board(gs, side, CARD_ENEMY_PUNISH)
    if observer is None:
        return None                                    # 观察者不在场 ⇒ 未命中
    enemy = _other(side)
    if inst is None or getattr(inst, 'owner', None) != enemy:
        return None                                    # 只惩罚敌方单位
    if not _in_lane(gs.players[enemy], inst):
        return None                                    # 已离场 ⇒ 未命中
    if getattr(inst, 'suppressed', False):
        return None                                    # 已被压制 ⇒ 未命中（零改动）
    if _suppress_immune(actions, inst):
        return None                                    # 免疫「无法被压制」⇒ 未命中
    inst.pin(gs)
    if not getattr(inst, 'suppressed', False):
        return None                                    # 兜底：pin 未生效则视为未命中
    _log(gs, 'pin', side, observer.inst, inst.inst, phase)
    return {'ok': True, 'card_id': CARD_ENEMY_PUNISH, 'observer': observer.inst,
            'target': inst.inst, 'phase': phase, 'until': 'end_of_turn',
            'assumption': ASSUMPTION}


# ── ② 3rd_maizuru_snlf：友方山地部署/加入后，随机 1 个敌方目标伤害＋压制 ──
def on_friendly_mountain_deployed(actions, side, deployed_inst):
    """「友方山地加入或部署时，随机对 1 个敌方目标造成 1 点伤害并压制。」"""
    gs = _gs(actions)
    if gs is None:
        return None
    observer = _on_board(gs, side, CARD_MAIZURU)
    if observer is None:
        return None                                    # 观察者不在场 ⇒ 未命中
    if deployed_inst is None or getattr(deployed_inst, 'owner', None) != side:
        return None                                    # 只响应**友方**单位的部署/加入
    if not _in_lane(gs.players[side], deployed_inst):
        return None                                    # 已离场 ⇒ 未命中
    if ALPINE not in (gs.facts.effective_attributes(deployed_inst) or ()):
        return None                                    # 不是山地 ⇒ 未命中（零改动）
    import effects_random_target_hq as random_target
    chosen = random_target.choose_random_target(actions, side)   # R54：单位 ∪ 总部
    picked = chosen['picked']
    if picked is None:
        return None                                    # 没有敌方目标 ⇒ 未命中（零改动）
    from damage import damage_hq, damage_unit
    if picked['kind'] == random_target.HQ:
        dealt = damage_hq(actions, picked['side'], 1, source=CARD_MAIZURU)
        target_id, suppressed = None, False            # R54：总部只伤害、不压制
    else:
        target = picked['target']
        dealt = damage_unit(actions, target, 1, source=CARD_MAIZURU)
        suppressed = False
        owner = getattr(target, 'owner', None)
        if (owner in gs.players and _in_lane(gs.players[owner], target)
                and not _suppress_immune(actions, target)):
            target.pin(gs)
            suppressed = bool(getattr(target, 'suppressed', False))
        target_id = getattr(target, 'inst', None)
    _log(gs, 'maizuru', side, observer.inst, deployed_inst.inst,
         picked['kind'], target_id, dealt, suppressed)
    return {'ok': True, 'card_id': CARD_MAIZURU, 'observer': observer.inst,
            'trigger': getattr(deployed_inst, 'inst', None),
            'kind': picked['kind'], 'target': target_id, 'dealt': dealt,
            'suppressed': suppressed, 'suppress_skipped': picked['kind'] == random_target.HQ,
            'pool_size': chosen['plan']['size'], 'assumption': ASSUMPTION}


# ── ③ 57th_rifles：友方 T-34 部署/加入后，随机与 1 个敌方单位战斗 ─────────
def on_t34_deployed(actions, side, deployed_inst):
    """「友方 T-34 部署或加入时，使其随机与 1 个敌方单位战斗。」"""
    gs = _gs(actions)
    if gs is None:
        return None
    observer = _on_board(gs, side, CARD_T34)
    if observer is None:
        return None                                    # 观察者不在场 ⇒ 未命中
    if deployed_inst is None or getattr(deployed_inst, 'owner', None) != side:
        return None
    if not _in_lane(gs.players[side], deployed_inst):
        return None
    if not str(getattr(deployed_inst, 'card_id', '')).startswith(T34_PREFIX):
        return None                                    # 不是 T-34 ⇒ 未命中
    pool = random_ops.enemy_targets(actions, side)      # 只有敌方单位（牌面写「单位」）
    if not pool:
        return None                                    # 没有敌方单位 ⇒ 未命中（零改动）
    enemy = random_ops.effect_rng(actions).choose(pool)
    import effects_fight_batch
    result = effects_fight_batch.fight(actions, deployed_inst, enemy)
    _log(gs, 't34_fight', side, observer.inst, deployed_inst.inst, enemy.inst)
    return {'ok': True, 'card_id': CARD_T34, 'observer': observer.inst,
            'attacker': deployed_inst.inst, 'target': enemy.inst,
            'attacker_damage': result['attacker_damage'],
            'defender_damage': result['defender_damage'],
            'steps': result['steps'], 'assumption': ASSUMPTION}


# ── ④ 92nd_naval_brigade：揭示 ⇒ 下个友方回合开始时失去 3 个指挥点 ────────
def on_revealed(actions, side, inst):
    """「揭示：下个友方回合开始时，失去 3 个指挥点。」——只**登记**，当场不扣 CP。"""
    gs = _gs(actions)
    if gs is None:
        return None
    observer = _on_board(gs, side, CARD_REVEAL)
    if observer is None:
        return None                                    # 观察者不在场 ⇒ 未命中
    if inst is None:
        inst = observer
    if getattr(inst, 'card_id', None) != CARD_REVEAL:
        return None                                    # 只接本牌的揭示
    if getattr(inst, 'owner', None) != side:
        return None
    if not _in_lane(gs.players[side], inst):
        return None                                    # 不在场 ⇒ 未命中
    import delayed_destroy
    for entry in (getattr(gs, 'delayed_effects', None) or []):
        if (entry.get('kind') == 'lose_cp_next_friendly_turn_start'
                and entry.get('side') == side
                and entry.get('source_inst') == getattr(inst, 'inst', None)):
            return None                                # 重复揭示 ⇒ 未命中（幂等）
    entry = delayed_destroy.schedule_cp_loss(actions, side, CP_LOSS)
    entry['source_card'] = CARD_REVEAL
    entry['source_inst'] = getattr(inst, 'inst', None)
    _log(gs, 'reveal_scheduled', side, getattr(inst, 'inst', None), CP_LOSS, gs.turn)
    return {'ok': True, 'card_id': CARD_REVEAL, 'observer': observer.inst,
            'source': getattr(inst, 'inst', None), 'amount': CP_LOSS,
            'scheduled_turn': gs.turn, 'entry': entry, 'assumption': ASSUMPTION}


def on_friendly_turn_begin(actions, side):
    """在**该方回合开始**结算「下个友方回合开始时失去 3 个指挥点」（委托既有延迟账本，幂等）。"""
    gs = _gs(actions)
    if gs is None:
        return None
    pending = [entry for entry in (getattr(gs, 'delayed_effects', None) or [])
               if entry.get('side') == side
               and entry.get('kind') == 'lose_cp_next_friendly_turn_start'
               and entry.get('source_card') == CARD_REVEAL]
    if not pending:
        return None                                    # 没有本层登记的待办 ⇒ 未命中（零改动）
    import delayed_destroy
    fired = delayed_destroy.resolve_turn_start(actions, side)
    mine = [row for row in fired
            if row.get('kind') == 'lose_cp_next_friendly_turn_start']
    if not mine:
        return None                                    # 还没到期（同回合）⇒ 未命中（零改动）
    amount = sum(int(row['amount']) for row in mine)
    after = gs.players[side].command_points
    _log(gs, 'cp_lost', side, amount, after)
    return {'ok': True, 'card_id': CARD_REVEAL, 'side': side, 'resolved': mine,
            'amount': amount, 'command_points': after, 'assumption': ASSUMPTION}


# ── 读数（测试/回执用：一次快照，便于断言"未命中零改动"）──────────────────
def snapshot(actions, side='self'):
    """零改动断言的基线快照（CP／槽／日志条数／双方场上单位伤害与压制）。"""
    gs = _gs(actions)
    out = {'log': len(gs.log), 'hq': {}, 'cp': {}, 'slots': {},
           'units': {}, 'suppressed': {}}
    for key in ('self', 'opp'):
        player = gs.players[key]
        out['hq'][key] = player.hq
        out['cp'][key] = player.command_points
        out['slots'][key] = player.slots
        out['units'][key] = {inst.inst: inst.damage for inst in player.units_on_board()}
        out['suppressed'][key] = sorted(inst.inst for inst in player.units_on_board()
                                        if getattr(inst, 'suppressed', False))
    out['delayed'] = len(getattr(gs, 'delayed_effects', None) or [])
    return out


def layer_logs(gs):
    """本层自己写的日志行（命中恰 1 行/次；引擎原语的日志不算）。"""
    return [row for row in (getattr(gs, 'log', None) or [])
            if isinstance(row, tuple) and str(row[0]).startswith(LOG_PREFIX)]
