"""残余触发批次 C（task-35）：5 张卡的**消费端**独立层。

本文件**不是** `effects_` 前缀层 ⇒ 不会被 `effect_registry.discover()` 加载；只**暴露函数**给
生产派发点接线，测试直接调函数。**不改任何既有文件**、不 play 牌。

## 五张卡与必暴露函数（牌文从 `facts.CardFacts().get(cid)['effect']` 读）

| 卡号 | 牌文 | 函数 |
|---|---|---|
| `392nd_rifles` | 其他友方单位部署时，使其获得 +2 攻击力，对其造成 1 点伤害。本单位累计造成的伤害不小于 4 时，升为老兵。 | `on_unit_deployed(actions, side, deployed)` |
| `henschel_hs_129` | 对抗陆军和总部时，具有 +2 攻击力。部署：与 1 个敌方单位战斗。 | `attack_bonus(gs, inst) -> int` ＋ `run_deploy(actions, side, inst)` |
| `panzer_ib_vet` | 升为老兵时，将 1 张「一号坦克 B 型」加入手牌。 | `on_promoted(actions, inst)` |
| `stz5_katyusha` | 本单位造成对战伤害时，将等量的「爆破」加入手中。 | `on_damage_dealt(actions, side, amount)` |
| `run_the_battlefield` | 每个攻击力不小于 4 的友方单位随机触发一项：获得 3 个指挥点，获得 +2+2 或抽 1 张牌。 | `run_the_battlefield(actions, side)` |

## 纪律（前几批的教训）

  1. **observer 自判本体/在场**：真实格位（扫 `player.lane(support/frontline)`，**不读 `inst.zone`**）
     ＋ 印刷牌文形状 ＋ 未抑制；`side` 必须存在。不满足 ⇒ `None`，**零改动**、不写 log。
  2. 命中才动状态 ＋ 写**一行** `gs.log`（`(LOG_KIND, 标签, inst, 详情)`）。
  3. **复用既有写点**：伤害＝`damage.damage_unit`（`source_inst` 会进 `gs.damaged_by_turn` 账本）；
     升老兵＝`promotion.Promotion(gs).promote(inst)`（数据字段 `BecomesVeteran:`，保留已受伤伤害）；
     按卡名入手＝既有 `add_named_to_hand` 模板（含 `HAND_LIMIT` 截断口径）；战斗＝
     `effects_fight_batch.fight`；随机＝`random_ops.effect_rng`（引擎种子源，可复现）。
  4. **性能**：**不**构造 `CardFacts()`；形状用 `gs.facts` 惰性缓存（`_SHAPE_CACHE`），
     纯查询前先做 `card_id` 便宜门控。
  5. 「未命中」对 observer 一律 `None` 零改动；对**结算类**函数（`run_deploy`／
     `run_the_battlefield`）无合法对象时返回空回执且零改动。

## 未核实口径（`ASSUMPTIONS`）

  · `392nd_rifles` 的「本单位累计造成的伤害」＝既有账本 `gs.damaged_by_turn` 里
    **来源实例＝本体**的全部 `amount` 跨回合求和（本层自己不另记；`damage_unit(source_inst=本体)`
    就是唯一写入点）；阈值 4 见 `CUMULATIVE_DAMAGE_THRESHOLD`；触发时先 +2 攻、再 1 伤、再查累计并晋升。
  · `henschel_hs_129` 的「陆军」＝既有 `effects_adjacent_grant.LAND_TYPES`（tank/infantry/artillery）；
    `attack_bonus(gs, inst)` **不传对手时返回静态值 2**（消费点由 Lead 只在「对抗陆军/总部」时调用），
    传 `opponent`／`opponent_is_hq` 时按条件求值（空军等 ⇒ 0）。
  · `panzer_ib_vet`：按卡名解析（既有模板口径＝卡池首个同名卡；实测 `panzer_ib` 在 `panzer_ib_vet`
    之前 ⇒ 解析到基础版 1/2）；手牌满（`HAND_LIMIT`=9）⇒ `{'ok': False, 'reason': 'hand_full'}` 零改动。
  · `stz5_katyusha`：`blast` 张数＝`min(amount, 9 - 手牌数)`，超出部分**不创建**并计入 `not_added`
    （与既有 `add_named_to_hand` 的截断口径一致）；`amount` 必须是非负整数 > 0（排除 bool）。
  · `run_the_battlefield`：三选一＝`('command_points', 'buff', 'draw')` 均匀独立抽取；候选＝该方
    **场上**且当前攻击力 ≥ 4 的友方单位（含本体）；指挥点写 `player.command_points`（不是 slots）。
"""
from actions import Event, Mutation
from facts import DECK, DISCARD, FRONTLINE, HAND, HAND_LIMIT, ON_BOARD, REMOVED, SUPPORT

import random_ops

try:                                                  # 陆军＝既有口径（读不到就退化为同值常量）
    from effects_adjacent_grant import LAND_TYPES as _LAND_TYPES
except Exception:                                     # noqa: BLE001
    _LAND_TYPES = ('tank', 'infantry', 'artillery')

CARD_392 = '392nd_rifles'
CARD_HENSCHEL = 'henschel_hs_129'
CARD_PANZER_VET = 'panzer_ib_vet'
CARD_KATYUSHA = 'stz5_katyusha'
CARD_BATTLEFIELD = 'run_the_battlefield'

CARD_IDS = frozenset((CARD_392, CARD_HENSCHEL, CARD_PANZER_VET, CARD_KATYUSHA,
                      CARD_BATTLEFIELD))

LOG_KIND = 'residual_family_c'

DEPLOY_392_ATTACK_BONUS = 2
DEPLOY_392_DAMAGE = 1
CUMULATIVE_DAMAGE_THRESHOLD = 4
HENSCHEL_BONUS = 2
NAMED_ADD_TEXT = '将 1 张\u201c一号坦克 B 型\u201d加入手牌。'
NAMED_ADD_NAME = '一号坦克 B 型'
KATYUSHA_CARD = 'blast'
BATTLEFIELD_MIN_ATTACK = 4
BATTLEFIELD_CP = 3
BATTLEFIELD_BUFF = 2
BATTLEFIELD_OPTIONS = ('command_points', 'buff', 'draw')

ASSUMPTIONS = (
    '392nd_rifles 的「累计造成的伤害」＝既有账本 gs.damaged_by_turn 里来源实例＝本体的 amount 跨回合求和'
    '（damage_unit(source_inst=本体) 是唯一写入点，本层不另记账本）；阈值 4；每次触发先 +2 攻、再 1 伤、再查累计晋升；',
    'henschel_hs_129 的「陆军」＝effects_adjacent_grant.LAND_TYPES；attack_bonus 不传对手时返回静态值 2'
    '（消费点由 Lead 只在对抗陆军/总部时调用），传 opponent/opponent_is_hq 时条件求值；',
    'panzer_ib_vet：按卡名解析沿用既有 add_named_to_hand 模板口径（卡池首个同名卡；实测解析到基础版 panzer_ib）；'
    '手牌满 ⇒ ok=False reason=hand_full 且零改动；',
    'stz5_katyusha：张数＝min(amount, 9-手牌数)，超出不创建并计入 not_added（与 add_named_to_hand 截断口径一致）；'
    'amount 必须是非负整数且 > 0（排除 bool）；',
    'run_the_battlefield：三选一均匀独立抽取（random_ops.effect_rng）；候选＝该方场上且当前攻击力≥4 的友方单位；'
    '指挥点写 player.command_points；无候选 ⇒ 空回执且零改动；',
    'observer 一律真实格位判定（不读 inst.zone）；不构造 CardFacts()（形状用 gs.facts 惰性缓存 + card_id 便宜门控）。')

_SHAPE_CACHE = {}
_NAMED_ADD_PLAN = None


# ── 内部工具 ────────────────────────────────────────────────────────────
def _norm(text):
    """牌文归一化：去掉全部空白（含 \\r\\n）。"""
    return ''.join(str(text or '').split())


def _gs(actions_or_gs):
    return getattr(actions_or_gs, 'gs', actions_or_gs)


def _shape(gs, card_id):
    """该卡号的印刷牌文（归一化）；**惰性缓存**，不构造 CardFacts()。"""
    cached = _SHAPE_CACHE.get(card_id)
    if cached is None:
        row = (gs.facts.get(card_id) if gs is not None else None) or {}
        cached = _norm(row.get('effect') or '')
        if cached:
            _SHAPE_CACHE[card_id] = cached
    return cached


def _real_location(gs, inst):
    """实例的**真实位置**：board／hand／deck／discard／removed／None（不信 `inst.zone`）。"""
    if gs is None or inst is None or getattr(inst, 'inst', None) is None:
        return None
    players = getattr(gs, 'players', None) or {}
    for player in players.values():
        for zone in (SUPPORT, FRONTLINE):
            if any(unit is inst for unit in player.lane(zone) if unit is not None):
                return 'board'
    for player in players.values():
        for attr_name in (HAND, DECK, DISCARD):
            if any(unit is inst for unit in (getattr(player, attr_name, ()) or ())):
                return attr_name
    try:
        import removal_rules
        for record in removal_rules.removals(gs):
            if getattr(record, 'inst', None) is inst:
                return REMOVED
    except Exception:                                   # noqa: BLE001
        pass
    return None


def _is_shape(gs, inst, card_id):
    """本体判定：真实在场 ＋ 未抑制 ＋ 印刷牌文（归一化）命中该卡形状。"""
    if gs is None or inst is None or getattr(inst, 'card_id', None) != card_id:
        return False
    expected = _shape(gs, card_id)
    if not expected:
        return False
    if _real_location(gs, inst) != 'board':
        return False
    if getattr(inst, 'inhibited', False):
        return False
    try:
        text = gs.facts.effective_text(inst)
    except Exception:                                   # noqa: BLE001
        return False
    return _norm(text) == expected


def _observers(gs, side, card_id):
    """该方场上**全部**本体（按实例号排序；多份各触发一次）。"""
    players = getattr(gs, 'players', None) or {}
    if side not in players:
        return []
    found = [unit for unit in players[side].units_on_board() if _is_shape(gs, unit, card_id)]
    return sorted(found, key=lambda item: item.inst)


def _log(gs, tag, inst, detail):
    gs.log.append((LOG_KIND, tag, getattr(inst, 'inst', None), detail))


def _mutate(actions, inst, attack=0, defense=0):
    mutations = getattr(actions, 'mutations', None)
    if mutations is not None:
        mutations.append(Mutation('stat_delta', inst, attack=attack, defense=defense,
                                  source=LOG_KIND))


def _current_attack(gs, inst):
    try:
        return int(inst.current_stats(gs.facts, gs).get('attack') or 0)
    except Exception:                                   # noqa: BLE001
        return 0


def _damage_dealt_total(gs, inst):
    """该实例**累计造成的伤害**（既有 `gs.damaged_by_turn` 账本，跨回合求和）。"""
    ledger = getattr(gs, 'damaged_by_turn', None) or {}
    total = 0
    for turn_ledger in ledger.values():
        for row in (turn_ledger.get(getattr(inst, 'inst', None)) or ()):
            try:
                total += int(row.get('amount') or 0)
            except Exception:                           # noqa: BLE001
                continue
    return total


def _named_add_plan():
    """既有「按卡名加入手牌」模板（只编译一次；含 HAND_LIMIT 截断口径）。"""
    global _NAMED_ADD_PLAN
    if _NAMED_ADD_PLAN is None:
        import effect_lang
        _NAMED_ADD_PLAN = effect_lang.compile_effect(NAMED_ADD_TEXT)
    return _NAMED_ADD_PLAN


# ── ① 392nd_rifles：其他友方单位部署 ⇒ +2 攻、受 1 伤；累计 ≥4 升老兵 ─────
def on_unit_deployed(actions, side, deployed):
    """`side` 方有本体且 `deployed` 是**其他友方单位** ⇒ 该单位 +2 攻、受 1 伤；累计伤害达标升老兵。"""
    gs = _gs(actions)
    if gs is None or side not in (getattr(gs, 'players', None) or {}):
        return None
    watched = _observers(gs, side, CARD_392)
    if not watched:
        return None
    if deployed is None or getattr(deployed, 'inst', None) is None:
        return None
    if getattr(deployed, 'owner', None) != side:
        return None                                     # 必须友方
    results = []
    for watcher in watched:
        if deployed is watcher:
            continue                                    # 「其他」友方单位
        deployed.attack_delta += DEPLOY_392_ATTACK_BONUS
        _mutate(actions, deployed, attack=DEPLOY_392_ATTACK_BONUS)
        from damage import damage_unit
        dealt = damage_unit(actions, deployed, DEPLOY_392_DAMAGE,
                            source='效果:392nd_rifles', source_inst=watcher)
        total = _damage_dealt_total(gs, watcher)
        promoted = None
        if total >= CUMULATIVE_DAMAGE_THRESHOLD:
            from promotion import Promotion
            promoted = Promotion(gs).promote(watcher)
        _log(gs, 'deployed_392', watcher,
             {'side': side, 'deployed': deployed.inst, 'card': deployed.card_id,
              'attack': DEPLOY_392_ATTACK_BONUS, 'damage': dealt,
              'dealt_total': total, 'promoted': bool(promoted and promoted.get('ok'))})
        results.append({'watcher': watcher.inst, 'deployed': deployed.inst,
                        'attack': DEPLOY_392_ATTACK_BONUS, 'damage': dealt,
                        'dealt_total': total,
                        'promoted': bool(promoted and promoted.get('ok')),
                        'promotion': promoted})
    if not results:
        return None
    return {'ok': True, 'side': side, 'deployed': deployed.inst, 'results': results,
            'assumption': ASSUMPTIONS[0]}


# ── ② henschel_hs_129：对抗陆军/总部 +2；部署随机与敌方单位战斗 ───────────
def attack_bonus(gs, inst, opponent=None, opponent_is_hq=False):
    """`henschel_hs_129` 的「对抗陆军和总部时 +2」。

    不传对手 ⇒ 返回静态值 2（对抗条件的**消费点**由 Lead 接：只在对抗陆军/总部时调用）；
    传 `opponent` 或 `opponent_is_hq=True` 时按条件求值（空军等非陆军 ⇒ 0）。**只读**。
    """
    if getattr(inst, 'card_id', None) != CARD_HENSCHEL:
        return 0                                        # 便宜门控
    if not _is_shape(gs, inst, CARD_HENSCHEL):
        return 0
    if opponent_is_hq:
        return HENSCHEL_BONUS
    if opponent is None:
        return HENSCHEL_BONUS                           # 静态值口径（消费点判定条件）
    try:
        row = gs.facts.get(getattr(opponent, 'card_id', None)) or {}
    except Exception:                                   # noqa: BLE001
        return 0
    if row.get('type') in _LAND_TYPES:
        return HENSCHEL_BONUS
    return 0


def run_deploy(actions, side, inst=None):
    """部署路径：与**随机 1 个敌方单位**战斗（复用 `effects_fight_batch.fight`）。"""
    gs = _gs(actions)
    if gs is None or side not in (getattr(gs, 'players', None) or {}):
        return {'ok': False, 'reason': 'invalid_side_or_state'}
    unit = inst
    if unit is None:
        found = _observers(gs, side, CARD_HENSCHEL)
        unit = found[0] if len(found) == 1 else None
    if unit is None or not _is_shape(gs, unit, CARD_HENSCHEL):
        return None                                     # 不是本体/不在场 ⇒ 零改动
    opponent = 'opp' if side == 'self' else 'self'
    enemies = [u for u in gs.players[opponent].units_on_board() if u is not None]
    if not enemies:
        return {'ok': True, 'side': side, 'fought': None, 'targets': [],
                'note': '没有敌方单位可战斗（零改动）', 'assumption': ASSUMPTIONS[1]}
    target = random_ops.effect_rng(actions).choose(enemies)
    from effects_fight_batch import fight
    outcome = fight(actions, unit, target)
    _log(gs, 'deploy_fight', unit,
         {'side': side, 'target': target.inst, 'target_card': target.card_id,
          'attacker_damage': outcome.get('attacker_damage'),
          'defender_damage': outcome.get('defender_damage')})
    return {'ok': True, 'side': side, 'source': unit.inst, 'fought': target.inst,
            'fight': outcome, 'assumption': ASSUMPTIONS[1]}


# ── ③ panzer_ib_vet：升为老兵 ⇒ 按卡名加入「一号坦克 B 型」────────────────
def on_promoted(actions, inst):
    """本体（`panzer_ib_vet`）升为老兵后：把 1 张「一号坦克 B 型」加入该方手牌。"""
    gs = _gs(actions)
    if gs is None or inst is None:
        return None
    if not _is_shape(gs, inst, CARD_PANZER_VET):
        return None                                     # 本体/在场自判
    owner = inst.owner
    player = gs.players.get(owner)
    if player is None:
        return None
    if len(player.hand) >= int(HAND_LIMIT.value):
        return {'ok': False, 'reason': 'hand_full', 'hand': len(player.hand),
                'hand_limit': int(HAND_LIMIT.value), 'assumption': ASSUMPTIONS[2]}
    plan = _named_add_plan()
    if plan is None or not plan.get('run'):
        return {'ok': False, 'reason': 'named_add_template_unavailable'}
    outcome = plan['run'](actions, owner)
    added = list(outcome.get('added') or [])
    _log(gs, 'promoted_add', inst,
         {'side': owner, 'added': added, 'not_added': outcome.get('not_added'),
          'name': NAMED_ADD_NAME})
    return {'ok': bool(outcome.get('ok')), 'side': owner, 'inst': inst.inst,
            'added': added, 'not_added': outcome.get('not_added'), 'name': NAMED_ADD_NAME,
            'hand': len(player.hand), 'assumption': ASSUMPTIONS[2]}


# ── ④ stz5_katyusha：造成 N 点对战伤害 ⇒ N 张「爆破」入手（9 截断）────────
def on_damage_dealt(actions, side, amount):
    """本体造成 `amount` 点（对战）伤害后：把等量 `blast` 加入该方手中，手牌上限截断并如实记录。"""
    gs = _gs(actions)
    if gs is None or side not in (getattr(gs, 'players', None) or {}):
        return None
    watched = _observers(gs, side, CARD_KATYUSHA)
    if not watched:
        return None
    if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
        return None                                     # 没有实际伤害 ⇒ 未命中
    player = gs.players[side]
    room = max(0, int(HAND_LIMIT.value) - len(player.hand))
    take = min(amount, room)
    made = []
    for _ in range(take):
        card = gs.new_instance(KATYUSHA_CARD, side, HAND)
        player.hand.append(card)
        made.append(card.inst)
    not_added = amount - take
    _log(gs, 'damage_dealt', watched[0],
         {'side': side, 'amount': amount, 'added': made, 'not_added': not_added,
          'hand': len(player.hand)})
    return {'ok': True, 'side': side, 'amount': amount, 'added': made,
            'added_count': len(made), 'not_added': not_added, 'hand': len(player.hand),
            'observers': [item.inst for item in watched], 'assumption': ASSUMPTIONS[3]}


# ── ⑤ run_the_battlefield：每个攻≥4 友方单位独立随机三选一 ────────────────
def run_the_battlefield(actions, side):
    """结算「掌控战场」：对每个当前攻击力 ≥ 4 的友方单位独立随机三选一。"""
    gs = _gs(actions)
    if gs is None or side not in (getattr(gs, 'players', None) or {}):
        return {'ok': False, 'reason': 'invalid_side_or_state'}
    player = gs.players[side]
    units = [unit for unit in player.units_on_board()
             if unit is not None and _current_attack(gs, unit) >= BATTLEFIELD_MIN_ATTACK]
    if not units:
        return {'ok': True, 'side': side, 'results': [], 'count': 0,
                'note': '没有攻击力不小于 4 的友方单位（零改动）', 'assumption': ASSUMPTIONS[4]}
    rng = random_ops.effect_rng(actions)
    results = []
    for unit in sorted(units, key=lambda item: item.inst):
        option = rng.choose(list(BATTLEFIELD_OPTIONS))
        detail = {}
        if option == 'command_points':
            player.command_points += BATTLEFIELD_CP
            detail['command_points'] = player.command_points
        elif option == 'buff':
            unit.attack_delta += BATTLEFIELD_BUFF
            unit.defense_delta += BATTLEFIELD_BUFF
            _mutate(actions, unit, attack=BATTLEFIELD_BUFF, defense=BATTLEFIELD_BUFF)
            detail['attack_delta'] = unit.attack_delta
            detail['defense_delta'] = unit.defense_delta
        else:
            deck = getattr(actions, 'deck', None) or getattr(gs, 'deck', None)
            if deck is None:
                detail['drawn'] = []
                detail['note'] = 'no_deck（无法抽牌，零改动）'
            else:
                drawn = deck.draw(side, 1, actions=actions)
                detail['drawn'] = list(drawn.get('drawn') or [])
        results.append({'unit': unit.inst, 'card': unit.card_id, 'option': option,
                        'detail': detail})
    _log(gs, 'the_battlefield', units[0],
         {'side': side, 'count': len(results),
          'options': [row['option'] for row in results]})
    return {'ok': True, 'side': side, 'results': results, 'count': len(results),
            'command_points': player.command_points, 'assumption': ASSUMPTIONS[4]}


__all__ = ('on_unit_deployed', 'attack_bonus', 'run_deploy', 'on_promoted',
           'on_damage_dealt', 'run_the_battlefield', 'CARD_IDS', 'LOG_KIND', 'ASSUMPTIONS',
           'BATTLEFIELD_OPTIONS', 'BATTLEFIELD_MIN_ATTACK', 'CUMULATIVE_DAMAGE_THRESHOLD')
