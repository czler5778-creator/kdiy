# -*- coding: utf-8 -*-
"""「揭示：」族**第二批**独立新层（轮 301 worker F，共享任务 task-18）。

本层只补 3 张真实卡的「揭示：」细则，**揭示判定全部复用** `tools/sim/reveal_covert.py`
（R62 揭示系统）：`is_covert()` 判隐蔽、`covert_turns()` 算隐蔽回合数、`reveal()`／
`on_revealed()` 是唯一派发口。本层**不自建第二套揭示判定**，也不改任何共享文件。

## 覆盖的 3 张卡（文本以 `facts.CardFacts().get(cid)['effect']` 为准）

  | 卡号 | 牌文 | 入口 |
  | --- | --- | --- |
  | `115th_separate_btn` | 揭示：处于隐蔽状态下友方回合每结束一次，获得一次 +2+1。 | `on_friendly_turn_end(actions, side)` |
  | `133rd_ironman` | 揭示：此前每有一回合在前线，对敌方总部造成一次 3 点伤害。 | `on_revealed(actions, side, inst)` |
  | `38th_guard_rifles` | 揭示：若处于隐蔽的回合不小于 3，将 1 个“T-34 1942”加入支援阵线。 | `on_revealed(actions, side, inst)` |

## 设计要点

  · **115th**：不是一次性揭示效果，而是「**只要还在隐蔽**，每个友方回合结束都 +2+1」——
    逐回合累积（第 1 次回合结束 +2+1、第 2 次再 +2+1…）。揭示后 `covert` 消失 ⇒ 自然停止累积。
  · **133rd**：需要"此前在前线的回合数"账本，引擎没有 ⇒ **本层自建**（`gs.reveal_round2_state`）。
    接入点：每个回合结束（`turn_flow.TurnFlow.end(side)` 里已有的 `on_turn_end(actions, side)` 位置）
    调 `on_turn_end(actions, side)`（内部先 `record_turn_end` 再 `on_friendly_turn_end`）。
    计数口径与 `reveal_covert.covert_turns` 的 `(turn - deployed)//2 + 1` **同源**：`gs.turn` 每
    **玩家回合** +1（`turns.TurnEngine.advance`），故"一回合"按**轮**计 —— 本层在**该方回合结束**时
    记录它是否在前线，一个单位待满一整轮记 1（与隐蔽回合数同口径；官方是否按"每个玩家回合"计
    ⇒ 2 倍**未核实**，写进 `ASSUMPTION`）。
  · **38th**：隐蔽回合数直接用 `reveal_covert.covert_turns`（不自己算）；「T-34 1942」按**卡名**
    在卡池里取第一张（卡池有 `t34_1942` 与同名的 `t34_1942_b`，取池内顺序第一个＝`t34_1942`，
    未核实是否应含同形态）。
  · 加单位：`gs.new_instance(card_id, side, SUPPORT)` ＋ `player.place(inst, SUPPORT)`，**不放 deploy
    事件**（牌文写"加入支援阵线"，不是"部署"）；支援阵线满 ⇒ 如实拒绝、零改动。
  · 伤害：`damage.damage_hq(actions, 敌方, 3×N, source=…)`（唯一伤害入口）。
  · 纪律：命中写**一行** `gs.log`；没有任何本层卡命中 ⇒ 返回 `None` 且**零改动**；条件不满足
    （未隐蔽／隐蔽回合不足／前线回合为 0／支援满）⇒ 记一条跳过行、零改动、回执带 `skipped`。

## 接入点（Lead 合并，本层不改共享文件）

  1. `reveal_covert.on_revealed()` 末尾：`reveal_effects_round2.on_revealed(actions, side, inst)`
     （或需要"先揭示再结算"的调用方直接用 `fire_revealed(actions, inst)`，它内部走
     `reveal_covert.reveal()` 真实路径后立刻调本层）。
  2. `turn_flow.TurnFlow.end(side)` 里已有 `on_turn_end(actions, side)` 派发位置：
     加 `reveal_effects_round2.on_turn_end(actions, side)`（内部＝记账＋115th 结算）。
"""
from damage import damage_hq
from facts import ON_BOARD, SUPPORT
import reveal_covert as rc

CARD_IDS = ('115th_separate_btn', '133rd_ironman', '38th_guard_rifles')

TEXT_115TH = '揭示：处于隐蔽状态下友方回合每结束一次，获得一次 +2+1。'
TEXT_133RD = '揭示：此前每有一回合在前线，对敌方总部造成一次 3 点伤害。'
TEXT_38TH = '揭示：若处于隐蔽的回合不小于 3，将 1 个“T-34 1942”加入支援阵线。'

GAIN_115TH = (2, 1)                  # +2 攻击力 / +1 防御力
IRONMAN_DAMAGE_PER_TURN = 3          # 每有一回合在前线 ⇒ 3 点
GUARD_COVERT_TURNS = 3               # 隐蔽回合数门槛
REINFORCE_NAME = 'T-34 1942'         # 38th 加的单位（卡名）
STATE_KEY = 'reveal_round2_state'

ASSUMPTION = (
    '「揭示：」判定全部复用 reveal_covert（is_covert／covert_turns／reveal／on_revealed），本层不另写；'
    '115th 是"仍在隐蔽的每个友方回合结束 +2+1"（逐回合累积，揭示后自然停止）；'
    '133rd 的前线回合账本为本层自建：每次该方回合结束记录其是否在前线，一个单位待满一整轮记 1，'
    '与 reveal_covert.covert_turns 的 (turn-deployed)//2+1 同口径（gs.turn 每玩家回合 +1）；'
    '官方是否按"每个玩家回合"计（2 倍）或是否计入当回合**未核实**；'
    '38th 的隐蔽回合数用 covert_turns，「T-34 1942」按卡名取卡池第一张（t34_1942 先于同名 t34_1942_b），'
    '是否应含同形态未核实；"加入支援阵线"不发 deploy 事件、只记 deployed_turn＝当前回合；'
    '支援阵线满如实拒绝、零改动'
)


def _state(gs):
    """本层账本（gs 级；`Instance` 是 __slots__ 类，不往实例上挂）。"""
    store = getattr(gs, STATE_KEY, None)
    if store is None:
        store = {'frontline_turns': {}}
        setattr(gs, STATE_KEY, store)
    store.setdefault('frontline_turns', {})
    return store


def _text(gs, inst):
    try:
        return (gs.facts.effective_text(inst) or '').strip()
    except Exception:                                        # noqa: BLE001
        return ''


def _other(side):
    return 'opp' if side == 'self' else 'self'


def _mutation(actions, kind, inst, **detail):
    try:
        from actions import Mutation
        actions.mutations.append(Mutation(kind, inst, **detail))
    except Exception:                                        # noqa: BLE001
        pass


def resolve_named_unit(gs, name):
    """按**卡名**取卡池第一张的卡号（池内顺序；判不出返回 None，不猜）。"""
    for card_id in gs.facts.catalog.cards:
        if (gs.facts.get(card_id).get('name') or '') == name:
            return card_id
    return None


def frontline_turns(gs, inst):
    """「此前在该方回合结束时处于前线」的累计次数（本层账本；实例不在账上 ⇒ 0）。"""
    return int((_state(gs)['frontline_turns']).get(getattr(inst, 'inst', None), 0))


def record_turn_end(actions, side):
    """该方回合结束：给**该方在场且在前线**的单位各记 1 次（133rd 的账本）。

    返回 `{'side','turn','recorded'}`；没有单位在前线 ⇒ `None` 且零改动（不写日志）。
    """
    gs = getattr(actions, 'gs', None)
    if gs is None:
        return None
    player = gs.players.get(side)
    if player is None:
        return None
    ledger = _state(gs)['frontline_turns']
    recorded = {}
    for unit in player.units_on_board():
        if getattr(unit, 'zone', None) != 'frontline':
            continue
        key = getattr(unit, 'inst', None)
        ledger[key] = ledger.get(key, 0) + 1
        recorded[key] = ledger[key]
    if not recorded:
        return None
    gs.log.append(('reveal_round2_frontline_turn', side, getattr(gs, 'turn', 0), len(recorded)))
    return {'side': side, 'turn': getattr(gs, 'turn', 0), 'recorded': recorded,
            'assumption': ASSUMPTION}


def on_friendly_turn_end(actions, side):
    """`115th_separate_btn`：仍在隐蔽的该方单位，每个友方回合结束 +2+1（逐回合累积）。

    返回命中回执列表；没有任何本层卡 ⇒ `None`（零改动）。
    """
    gs = getattr(actions, 'gs', None)
    if gs is None:
        return None
    player = gs.players.get(side)
    if player is None:
        return None
    hits = []
    for unit in player.units_on_board():
        if _text(gs, unit) != TEXT_115TH:
            continue
        if not rc.is_covert(gs, unit):
            gs.log.append(('reveal_round2_115th_skipped', side, getattr(unit, 'inst', None),
                           'not_covert'))
            continue
        unit.attack_delta += GAIN_115TH[0]
        unit.defense_delta += GAIN_115TH[1]
        _mutation(actions, 'reveal_buff', unit, attack=GAIN_115TH[0],
                  defense=GAIN_115TH[1], source='115th_separate_btn')
        gs.log.append(('reveal_round2_115th', side, getattr(unit, 'inst', None),
                       getattr(gs, 'turn', 0), GAIN_115TH[0], GAIN_115TH[1]))
        hits.append({'card_id': getattr(unit, 'card_id', None),
                     'inst': getattr(unit, 'inst', None), 'turn': getattr(gs, 'turn', 0),
                     'attack_delta': unit.attack_delta,
                     'defense_delta': unit.defense_delta,
                     'assumption': ASSUMPTION})
    return hits or None


def _ironman(actions, side, unit):
    """133rd：此前每有一回合在前线 ⇒ 对敌方总部造成 3 点（一次结算）。"""
    gs = actions.gs
    turns = frontline_turns(gs, unit)
    receipts = {'card_id': getattr(unit, 'card_id', None),
                'inst': getattr(unit, 'inst', None), 'frontline_turns': turns,
                'assumption': ASSUMPTION}
    if turns <= 0:
        gs.log.append(('reveal_round2_ironman_skipped', side, receipts['inst'],
                       'no_frontline_turns'))
        return dict(receipts, ok=False, skipped='no_frontline_turns', damage=0)
    amount = turns * IRONMAN_DAMAGE_PER_TURN
    victim = _other(side)
    dealt = damage_hq(actions, victim, amount, source='133rd_ironman:揭示')
    gs.log.append(('reveal_round2_ironman', side, receipts['inst'], turns, amount, dealt,
                   getattr(gs.players.get(victim), 'hq', None)))
    return dict(receipts, ok=True, damage=dealt, hq_after=getattr(gs.players[victim], 'hq', None))


def _guard_rifles(actions, side, unit):
    """38th：隐蔽回合数 ≥ 3 ⇒ 将 1 个「T-34 1942」加入支援阵线。"""
    gs = actions.gs
    turns = rc.covert_turns(gs, unit)
    receipts = {'card_id': getattr(unit, 'card_id', None),
                'inst': getattr(unit, 'inst', None), 'covert_turns': turns,
                'assumption': ASSUMPTION}
    if turns < GUARD_COVERT_TURNS:
        gs.log.append(('reveal_round2_guard_skipped', side, receipts['inst'],
                       'covert_turns_lt_%d' % GUARD_COVERT_TURNS, turns))
        return dict(receipts, ok=False, skipped='covert_turns_lt_%d' % GUARD_COVERT_TURNS)
    card_id = resolve_named_unit(gs, REINFORCE_NAME)
    if card_id is None:
        gs.log.append(('reveal_round2_guard_skipped', side, receipts['inst'],
                       'named_card_missing', REINFORCE_NAME))
        return dict(receipts, ok=False, skipped='named_card_missing')
    player = gs.players[side]
    if player.free_slots(SUPPORT) <= 0:
        gs.log.append(('reveal_round2_guard_skipped', side, receipts['inst'], 'support_full'))
        return dict(receipts, ok=False, skipped='support_full', card_id=card_id)
    added = gs.new_instance(card_id, side, SUPPORT)
    slot = player.place(added, SUPPORT)
    if slot is None:                        # 预检后不可达；真出现就如实报错
        raise AssertionError('预检过的支援阵线空格位已被占用')
    added.deployed_turn = getattr(gs, 'turn', 0)
    _mutation(actions, 'reveal_add_unit', added, by=side, card_id=card_id,
              source='38th_guard_rifles')
    gs.log.append(('reveal_round2_guard', side, receipts['inst'], turns, card_id, slot,
                   getattr(added, 'inst', None)))
    return dict(receipts, ok=True, card_id=card_id, added=getattr(added, 'inst', None),
                slot=slot)


def on_revealed(actions, side, inst):
    """揭示结算口（`reveal_covert.on_revealed` 的接入点）。

    `inst`＝被揭示的实例（自指"揭示："卡即本体）；`inst=None` 时**自查**该方场上的本层卡
    （"本方场上有对应卡"）。返回回执列表；没有任何本层卡 ⇒ `None`（零改动）。
    """
    gs = getattr(actions, 'gs', None)
    if gs is None:
        return None
    if inst is not None:
        candidates = [inst]
        side = getattr(inst, 'owner', side)
    else:
        player = gs.players.get(side)
        if player is None:
            return None
        candidates = list(player.units_on_board())
    receipts = []
    for unit in candidates:
        text = _text(gs, unit)
        if text not in (TEXT_133RD, TEXT_38TH):
            continue                                     # 不是本层卡 ⇒ 不写日志、零改动
        if getattr(unit, 'zone', None) not in ON_BOARD:
            gs.log.append(('reveal_round2_off_board_skipped', side,
                           getattr(unit, 'inst', None), 'off_board'))
            continue
        if text == TEXT_133RD:
            receipts.append(_ironman(actions, side, unit))
        else:
            receipts.append(_guard_rifles(actions, side, unit))
    return receipts or None


def fire_revealed(actions, inst):
    """真实揭示＋本层结算：内部走 `reveal_covert.reveal()`（既有派发口），不另写揭示判定。

    已不隐蔽（或 inst 为空）⇒ `None` 且零改动（不会二次结算）。
    """
    gs = getattr(actions, 'gs', None)
    if gs is None or inst is None or not rc.is_covert(gs, inst):
        return None
    side = getattr(inst, 'owner', None)
    rc.reveal(actions, inst, reason='reveal_round2')
    return on_revealed(actions, side, inst)


def on_turn_end(actions, side):
    """回合结束总入口（`turn_flow.TurnFlow.end(side)` 的接入点）：先记账，再 115th 结算。"""
    recorded = record_turn_end(actions, side)
    gains = on_friendly_turn_end(actions, side)
    if recorded is None and gains is None:
        return None
    return {'recorded': recorded, 'gains': gains, 'assumption': ASSUMPTION}
