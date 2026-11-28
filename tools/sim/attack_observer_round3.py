"""**攻击/死亡观察者 第三批**（共享任务 task-28；独立新层，只被 Lead 按函数名挂钩）。

五张卡的触发面都还没接线（Lead 在生产点调用本层），本层只提供**可挂钩的函数**：
每个函数自己判定**本体在场**（扫本方两个阵线的真实格位，**不读 `inst.zone`**——`remove` 之后该字段不变）、
未命中返回 `None` 且**零改动**、命中写**一行** `gs.log`（前缀 `attack_observer3_`，测试用 `layer_logs()` 可数）。
本层不 play 牌、不新建 `CardFacts()`（一律用 `actions.gs.facts`；类型表与「敌方随机弃」模板按模块级惰性缓存）。

| 卡 | 牌文 | 函数 | 复用 |
| -- | ---- | ---- | ---- |
| `stuka_87g_vet` | 友方单位攻击并消灭 1 个**陆军**时，敌方随机弃 1 张牌。 | `on_attack_kill` | `effect_lang` 的 `enemy_discard` 模板 run（含既有两个弃牌回执钩子） |
| `jagdpanzer_iv` | 友方单位攻击并消灭敌方单位时，随机将 1 张敌方手牌转换为“生产”。 | `on_attack_kill_convert` | 原地改 `card_id`（与 `promotion.Promotion.promote` 同款写法）＋`Mutation('convert_hand')`；随机走 `random_ops.effect_rng` |
| `kawasaki_ki10` | 友方**日本**单位攻击后，本单位具有 +1 攻击力，直到回合结束。 | `on_friendly_japanese_attacked` | `inst.attack_delta += 1` ＋ `inst.temporary_buffs.append((gs.turn, 1, 0))`（`expire_temporary_buffs` 回合结束时回收） |
| `sd_kfz_10_pak_38` | 因其他卡牌增加攻击力时，具有 +1 攻击力，直到回合结束。 | `on_attack_gained` | 同上；**按"结算后攻击力"去重**（`gs.attack_observer3_marks`，`Instance` 有 `__slots__` 不能挂属性） |
| `type_88_aa_gun` | 空军与本单位交战后，将其压制。 | `on_air_fought` | `Instance.pin`（压制唯一入口）＋压制前只读免疫预检 |

## 击杀事实的口径（未核实项写进 assumption，不猜）

  · "攻击并消灭"的**攻击/击杀事实由调用方保证**（函数名即契约）；本层只做可核对的部分：
    击杀者为该方单位、受害者是**敌方**单位、受害者**已离场或已受致命伤**（`damage >= 防御力`）。
    `gs.kills_by_turn`（`damage.destroy_unit` 唯一写入点）**可用时**会交叉核对 killer/victim，
    账本里没有这笔（例如效果击杀未带 killer）时按"调用方保证"继续——**不静默拒绝**。
  · 「陆军」＝`effect_lang.TYPE_WORDS['陆军']`（infantry/tank/artillery）；「空军」＝`TYPE_WORDS['空军']`
    （fighter/bomber）。类型表模块级缓存，不每次构造 `CardFacts`。
  · 「转换为生产」：`production`（卡名「生产」，指令）是卡池真实卡号；手牌转换**原地改卡号**
    （保留实例号与位置，与 `promotion` 的晋升同一写法）。既有 `effects_transform_batch._convert`
    只接**场上单位**（还要求目标卡是单位）⇒ 手牌转换在本层实现，并**不发** `convert` 事件
    （既有 convert 观察者面向场上转换；是否需要发事件留给 Lead 决定）。
  · 「直到回合结束」：沿用 `temporary_buffs` 既有到期口径（`TurnFlow.end` 调
    `expire_temporary_buffs(gs.turn)`，`buff[0] <= turn` 回收，回收时从 `attack_delta` 扣回）。
  · 「本单位」类观察者＝该卡自身；`kawasaki_ki10` 的「+1 攻」作用在**观察者**身上（多个同名实例各自累积），
    不作用在攻击者身上。`sd_kfz_10_pak_38` 的去重键＝(实例号, 回合) → **已处理的结算后攻击力**：
    同一攻击力值重复调用 ⇒ 未命中（零改动），每次真正的新增攻才 +1。
  · 压制前的只读免疫预检（`has_restriction('无法被压制')`／`pincer_rules.immune_to_pin`）——免疫 ⇒ 未命中。
"""
import random_ops

CARD_STUKA = 'stuka_87g_vet'
CARD_JAGDPANZER = 'jagdpanzer_iv'
CARD_KI10 = 'kawasaki_ki10'
CARD_PAK38 = 'sd_kfz_10_pak_38'
CARD_AA = 'type_88_aa_gun'
PRODUCTION_CARD = 'production'
LOG_PREFIX = 'attack_observer3_'
MARKS_ATTR = 'attack_observer3_marks'

ASSUMPTION = (
    '击杀/攻击事实由调用方保证（本层核对：击杀者属该方、受害者属敌方且已离场或致命伤；'
    'gs.kills_by_turn 可用时交叉核对）；「陆军」/「空军」用 effect_lang.TYPE_WORDS（模块级缓存）；'
    '「转换为生产」＝卡池 production 的原地改卡号（保留实例号，与 promotion 同写法，不发 convert 事件）；'
    '「直到回合结束」用 temporary_buffs 既有到期口径；sd_kfz 按(实例,回合)→已处理结算后攻击力去重；'
    '压制前只读免疫预检，免疫视为未命中；不构造 CardFacts（用 gs.facts）')

# ── 模块级惰性缓存（性能：不每次 CardFacts／不每次编译模板）───────────────
_TYPE_WORDS = None
_DISCARD_RUNS = {}


def _type_words():
    global _TYPE_WORDS
    if _TYPE_WORDS is None:
        import effect_lang
        _TYPE_WORDS = dict(getattr(effect_lang, 'TYPE_WORDS', {}) or {})
    return _TYPE_WORDS


def _ground_types():
    return tuple(_type_words().get('陆军') or ('infantry', 'tank', 'artillery'))


def _air_types():
    return tuple(_type_words().get('空军') or ('fighter', 'bomber'))


def _enemy_discard_run(count=1):
    """「敌方随机弃 N 张牌。」的既有模板 run（`effect_lang.enemy_discard`；含既有回执钩子）。"""
    if count not in _DISCARD_RUNS:
        import effect_lang
        compiled = effect_lang.compile_effect('敌方随机弃 %d 张牌。' % count)
        _DISCARD_RUNS[count] = (compiled or {}).get('run')
    return _DISCARD_RUNS[count]


# ── 基础设施 ─────────────────────────────────────────────────────────────
def _gs(actions):
    return getattr(actions, 'gs', None) if actions is not None else None


def _other(side):
    return 'opp' if side == 'self' else 'self'


def _in_lane(player, inst):
    """实例是否真的在本方两个阵线的**格位**里（不读 `inst.zone`：`remove` 之后它不变）。"""
    if player is None or inst is None:
        return False
    for zone in ('support', 'frontline'):
        for cell in player.lane(zone):
            if cell is inst:
                return True
    return False


def _observers(gs, side, card_id):
    """本方场上所有该卡实例（按真实格位；顺序＝支援阵线→前线、格位序）。"""
    player = getattr(gs, 'players', {}).get(side) if gs is not None else None
    if player is None:
        return []
    return [inst for inst in player.units_on_board(card_id=card_id)
            if _in_lane(player, inst)]


def _log(gs, kind, *row):
    gs.log.append((LOG_PREFIX + kind,) + row)
    return row


def _card(gs, inst):
    return gs.facts.get(inst.card_id) if inst is not None else {}


def _type_of(gs, inst):
    return _card(gs, inst).get('type')


def _faction_of(gs, inst):
    return _card(gs, inst).get('faction')


def _lethal(gs, inst):
    """受害者是否"已死/将死"：已不在格位，或已受致命伤。"""
    player = gs.players.get(getattr(inst, 'owner', None))
    if player is None:
        return False
    if not _in_lane(player, inst):
        return True                                   # 已离场 ⇒ 视为已被消灭
    stats = inst.current_stats(gs.facts, gs)
    return int(getattr(inst, 'damage', 0) or 0) >= int(stats.get('defense') or 0)


def _kill_ledger_ok(gs, killer, victim):
    """`gs.kills_by_turn` 交叉核对：账本有这笔 ⇒ 必须 killer/victim 都对上；
    账本里根本没有该受害者时返回 True（"调用方保证"，不静默拒绝）。"""
    rows = []
    for turn_rows in (getattr(gs, 'kills_by_turn', None) or {}).values():
        rows.extend(row for row in turn_rows
                    if row.get('victim') == getattr(victim, 'inst', None))
    if not rows:
        return True
    killer_id = getattr(killer, 'inst', None)
    if killer_id is None:
        return True
    return any(row.get('killer') == killer_id for row in rows)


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


def _valid_attack_kill(gs, side, killer, victim, need_ground):
    """击杀面公共校验：击杀者属该方、受害者属敌方、受害者是（陆军）且已死/将死、账本一致。"""
    if victim is None or getattr(victim, 'owner', None) == side:
        return False, 'victim_not_enemy'
    if _type_of(gs, victim) is None:
        return False, 'victim_unknown_card'
    if need_ground and _type_of(gs, victim) not in _ground_types():
        return False, 'victim_not_ground'
    if not _lethal(gs, victim):
        return False, 'victim_not_killed'
    if killer is not None:
        if getattr(killer, 'owner', None) != side:
            return False, 'killer_not_friendly'
        if not _kill_ledger_ok(gs, killer, victim):
            return False, 'kill_ledger_mismatch'
    return True, None


# ── ① stuka_87g_vet：友方攻击消灭陆军 ⇒ 敌方随机弃 1 ─────────────────────
def on_attack_kill(actions, side, killer, victim):
    """「友方单位攻击并消灭 1 个陆军时，敌方随机弃 1 张牌。」"""
    gs = _gs(actions)
    if gs is None:
        return None
    observers = _observers(gs, side, CARD_STUKA)
    if not observers:
        return None
    ok, reason = _valid_attack_kill(gs, side, killer, victim, need_ground=True)
    if not ok:
        return None
    run = _enemy_discard_run(1)
    if run is None:
        return None
    player = gs.players[_other(side)]
    if not player.hand:
        return None                                    # 敌方没有手牌 ⇒ 未命中（零改动）
    result = run(actions, side)
    discarded = list((result or {}).get('discarded') or [])
    if not discarded:
        return None
    _log(gs, 'stuka_discard', side, observers[0].inst, victim.inst, tuple(discarded))
    return {'ok': True, 'card_id': CARD_STUKA, 'observer': observers[0].inst,
            'killer': getattr(killer, 'inst', None), 'victim': victim.inst,
            'discarded': discarded, 'remaining_hand': len(player.hand),
            'assumption': ASSUMPTION}


# ── ② jagdpanzer_iv：友方攻击消灭敌方单位 ⇒ 随机 1 张敌方手牌转换为“生产” ─
def on_attack_kill_convert(actions, side, killer, victim):
    """「友方单位攻击并消灭敌方单位时，随机将 1 张敌方手牌转换为“生产”。」"""
    gs = _gs(actions)
    if gs is None:
        return None
    observers = _observers(gs, side, CARD_JAGDPANZER)
    if not observers:
        return None
    ok, reason = _valid_attack_kill(gs, side, killer, victim, need_ground=False)
    if not ok:
        return None
    enemy = _other(side)
    player = gs.players[enemy]
    pool = [card for card in player.hand if card.card_id != PRODUCTION_CARD]
    if not pool:
        return None                                    # 没有可转换的手牌 ⇒ 未命中（零改动）
    if PRODUCTION_CARD not in getattr(gs.facts.catalog, 'cards', {}):
        return None                                    # 卡池没有“生产” ⇒ 不猜
    target = random_ops.effect_rng(actions).choose(pool)
    old_card_id = target.card_id
    target.card_id = PRODUCTION_CARD                   # 原地改卡号（promotion 同款写法）
    from actions import Mutation
    actions.mutations.append(Mutation('convert_hand', target, by=side,
                                      old_card_id=old_card_id,
                                      card_id=PRODUCTION_CARD))
    _log(gs, 'jagdpanzer_convert', side, observers[0].inst, victim.inst,
         target.inst, old_card_id, PRODUCTION_CARD)
    return {'ok': True, 'card_id': CARD_JAGDPANZER, 'observer': observers[0].inst,
            'killer': getattr(killer, 'inst', None), 'victim': victim.inst,
            'converted': target.inst, 'from_card_id': old_card_id,
            'to_card_id': PRODUCTION_CARD, 'hand_size': len(player.hand),
            'assumption': ASSUMPTION}


# ── ③ kawasaki_ki10：友方日本单位攻击后，本体 +1 攻（直到回合结束，可累积）──
def on_friendly_japanese_attacked(actions, side, attacker):
    """「友方日本单位攻击后，本单位具有 +1 攻击力，直到回合结束。」"""
    gs = _gs(actions)
    if gs is None:
        return None
    observers = _observers(gs, side, CARD_KI10)
    if not observers:
        return None
    if attacker is None or getattr(attacker, 'owner', None) != side:
        return None                                    # 只响应**友方**单位的攻击
    if not _in_lane(gs.players[side], attacker):
        return None                                    # 攻击者须在场（真实格位）
    if _faction_of(gs, attacker) != 'Japan':
        return None                                    # 不是日本单位 ⇒ 未命中
    for observer in observers:
        observer.attack_delta += 1
        observer.temporary_buffs.append((gs.turn, 1, 0))
    _log(gs, 'ki10_buff', side, tuple(observer.inst for observer in observers),
         getattr(attacker, 'inst', None), gs.turn)
    return {'ok': True, 'card_id': CARD_KI10,
            'observers': [observer.inst for observer in observers],
            'attacker': getattr(attacker, 'inst', None), 'attack': 1,
            'temporary': True, 'turn': gs.turn, 'assumption': ASSUMPTION}


# ── ④ sd_kfz_10_pak_38：因其他卡牌增加攻击力 ⇒ 本体 +1 攻（按结算后攻击力去重）──
def on_attack_gained(actions, side, inst):
    """「因其他卡牌增加攻击力时，具有 +1 攻击力，直到回合结束。」"""
    gs = _gs(actions)
    if gs is None:
        return None
    observers = _observers(gs, side, CARD_PAK38)
    if not observers:
        return None
    if inst is None:
        return None                                    # 未指明"谁被增加攻击力" ⇒ 不猜
    if inst not in observers:
        return None                                    # 只接本体自己的攻击力被增加
    marks = getattr(gs, MARKS_ATTR, None)
    if marks is None:
        marks = {}
        setattr(gs, MARKS_ATTR, marks)
    key = (getattr(inst, 'inst', None), gs.turn)
    attack_now = int(inst.current_stats(gs.facts, gs)['attack'])
    if marks.get(key) == attack_now:
        return None                                    # 同一"结算后攻击力"重复调用 ⇒ 零改动
    inst.attack_delta += 1
    inst.temporary_buffs.append((gs.turn, 1, 0))
    marks[key] = attack_now + 1
    _log(gs, 'pak38_attack_gained', side, getattr(inst, 'inst', None),
         attack_now, attack_now + 1, gs.turn)
    return {'ok': True, 'card_id': CARD_PAK38, 'observer': getattr(inst, 'inst', None),
            'attack_before': attack_now, 'attack_after': attack_now + 1,
            'temporary': True, 'turn': gs.turn, 'assumption': ASSUMPTION}


# ── ⑤ type_88_aa_gun：空军与本单位交战后 ⇒ 将其压制 ───────────────────────
def on_air_fought(actions, side, unit, enemy_air):
    """「空军与本单位交战后，将其压制。」"""
    gs = _gs(actions)
    if gs is None:
        return None
    observers = _observers(gs, side, CARD_AA)
    if not observers:
        return None
    if unit is not None and unit not in observers:
        return None                                    # `unit` 若给定，必须就是本体
    other = _other(side)
    if enemy_air is None or getattr(enemy_air, 'owner', None) != other:
        return None                                    # 只压制**敌方**空军
    if _type_of(gs, enemy_air) not in _air_types():
        return None                                    # 不是空军 ⇒ 未命中
    if not _in_lane(gs.players[other], enemy_air):
        return None                                    # 交战对手须在场
    if getattr(enemy_air, 'suppressed', False):
        return None                                    # 已被压制 ⇒ 未命中
    if _suppress_immune(actions, enemy_air):
        return None
    enemy_air.pin(gs)
    if not getattr(enemy_air, 'suppressed', False):
        return None                                    # 兜底：pin 未生效 ⇒ 未命中
    observer = unit if unit is not None else observers[0]
    _log(gs, 'aa_air_suppressed', side, observer.inst, enemy_air.inst)
    return {'ok': True, 'card_id': CARD_AA, 'observer': observer.inst,
            'air': enemy_air.inst, 'suppressed': True,
            'until': 'end_of_turn', 'assumption': ASSUMPTION}


# ── 读数（测试/回执：一次快照，便于断言"未命中零改动"）──────────────────
def snapshot(actions):
    """零改动断言的基线快照（日志条数／手牌／面板／压制／突变数／临时账）。"""
    gs = _gs(actions)
    out = {'log': len(gs.log), 'mutations': len(getattr(actions, 'mutations', []) or []),
           'hand': {}, 'attack': {}, 'suppressed': {}, 'temp': {}, 'marks': 0}
    for key in ('self', 'opp'):
        player = gs.players[key]
        out['hand'][key] = [card.card_id for card in player.hand]
        out['attack'][key] = {inst.inst: inst.current_stats(gs.facts, gs)['attack']
                              for inst in player.units_on_board()}
        out['suppressed'][key] = sorted(inst.inst for inst in player.units_on_board()
                                        if getattr(inst, 'suppressed', False))
        out['temp'][key] = {inst.inst: list(getattr(inst, 'temporary_buffs', []) or [])
                            for inst in player.units_on_board()}
    marks = getattr(gs, MARKS_ATTR, None) or {}
    out['marks'] = sum(1 for _key in marks)
    return out


def layer_logs(gs):
    """本层自己写的日志行（命中恰 1 行/次；引擎原语的日志不算）。"""
    return [row for row in (getattr(gs, 'log', None) or [])
            if isinstance(row, tuple) and str(row[0]).startswith(LOG_PREFIX)]
