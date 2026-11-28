"""受伤/状态触发第三批（task-16）：4 张卡的**消费端**独立层。

本文件**不是** `effects_` 前缀层 ⇒ 不会被 `effect_registry.discover()` 自动加载；
它只**暴露函数**给生产派发点接线，测试直接调函数。**不改任何既有文件**、不 play 牌。

## 四张卡与必暴露函数（牌文从 `facts.CardFacts().get(cid)['effect']` 读）

| 卡号 | 牌文 | 函数 |
|---|---|---|
| `676th_regiment` | 受到伤害时，获得 +2 攻击力和冲击。 | `on_unit_damaged(actions, victim, amount)` |
| `58th_infantry_regiment` | 具有冲击时，具有 +2 攻击力。 | `shock_attack_bonus(gs, inst) -> int`（**纯函数**：每帧求值、不写状态） |
| `91st_astrakhan` | 本单位获得钳击加成时，获得 +1+2。 | `on_pincer_gained(actions, side, inst)` |
| `buffs` | 被指令或部署指向时，获得 +1+1。 | `on_targeted(actions, target, mode)`（mode ∈ {'order','deploy'}） |

## 纪律（Lead 指出的回归点：**不得依赖调用方门控**）

每个函数**自己**判定「本体 + 在场 + 未抑制 + 形状（印刷牌文归一化后精确相等）」，
任一不成立 ⇒ **返回 None／0 且零改动**（不写 `attack_delta`／`defense_delta`／
`granted_keywords`，不写 `gs.log`／`actions.mutations`）。命中时：
  ① 改状态（面板增量与既有 `attack_delta`／`defense_delta` 同字段；冲击写 `granted_keywords`），
  ② 追加一条 `Mutation`（若 `actions.mutations` 存在），
  ③ `gs.log` **恰好一行** `(LOG_KIND, 标签, inst, 详情)`。

「本体」用**印刷牌文**（`facts.effective_text`）判定，不硬编码卡号；抑制时 `effective_text` 为空
⇒ 自动未命中（与 `inhibit` 抹掉能力同口径）。

## 未核实口径（写进 `ASSUMPTIONS`，不当作官方规则）

  · `on_pincer_gained` 的「钳击加成生效」：本卡自身**没有**「钳击：…」文本 ⇒ 引擎的
    `pincer_rules.active` 对它恒为 False（`has_pincer` 要求文本以「钳击：」开头）。因此门控分层：
    **本体/在场/未抑制** 必须成立（这是本层能自证的部分）；若该实例**确实带钳击文本**
    （`pincer_rules.has_pincer` 为真，例如被授予钳击或未来变体），则再要求
    `pincer_rules.active(gs, inst)`；否则（＝本卡）**钳击加成是否发生由生产调用点判定**
    （它只在加成结算处调用）——本层不猜、也不因此伪造加成。
  · 同一配对（`(回合, 伙伴)`）**同回合只结算一次**（`gs.state_trigger_round3_pincer_marks` 幂等标记）；
    换伙伴或跨回合可再次获得。避免集成侧重复调用导致双加。
  · `on_unit_damaged` 只认**实际伤害**：`amount` 必须是非负整数且 > 0（排除 bool）⇒ 0／非法值不触发。
  · `on_targeted` 每次调用＝一次「被指向」事件，**不做幂等**（同一回合被指向两次就 +1+1 两次）。
  · 冲击判定＝`'shock' in facts.effective_attributes(inst)` **或** `'shock' in inst.granted_keywords`
    （前者已含授予与 `shock_spent`／`removed_keywords` 的口径，后者是 Lead 点名的兜底）。
"""
from actions import Mutation
from facts import ON_BOARD

SHAPE_DAMAGED = '受到伤害时，获得 +2 攻击力和冲击。'
SHAPE_SHOCK_ATTACK = '具有冲击时，具有 +2 攻击力。'
SHAPE_PINCER_GAIN = '本单位获得钳击加成时，获得 +1+2。'
SHAPE_TARGETED = '被指令或部署指向时，获得 +1+1。'

MODES = ('order', 'deploy')
LOG_KIND = 'state_trigger_round3'
MARKS_ATTR = 'state_trigger_round3_pincer_marks'

CARDS = {
    '676th_regiment': SHAPE_DAMAGED,
    '58th_infantry_regiment': SHAPE_SHOCK_ATTACK,
    '91st_astrakhan': SHAPE_PINCER_GAIN,
    'buffs': SHAPE_TARGETED,
}

ASSUMPTIONS = (
    '本体判定用印刷牌文 effective_text（抑制时为空 ⇒ 未命中），不硬编码卡号；',
    'on_pincer_gained：本卡无「钳击：」文本，pincer_rules.active 对它恒 False ⇒ 只强制「本体/在场/未抑制」；'
    '若实例确实带钳击文本则再要求 active（否则由生产调用点判定加成时机）；'
    '同一 (回合, 伙伴) 同回合只结算一次（幂等标记 ' + MARKS_ATTR + '）；',
    'on_unit_damaged：amount 必须是非负整数且 > 0（排除 bool），否则不触发；',
    'on_targeted：每次调用＝一次「被指向」事件，不做幂等；mode 只能是 order／deploy；',
    '冲击判定＝effective_attributes ∪ granted_keywords（effective_attributes 已含授予与 '
    'shock_spent／removed_keywords 口径）；',
    '本层不 play 牌、不发事件，只改字段与写一行日志，供 Lead 在生产派发点接线。')


# ── 内部工具 ────────────────────────────────────────────────────────────
def _norm(text):
    """牌文归一化：去掉全部空白（含 \r\n 与全角空格）。"""
    return ''.join(str(text or '').split())


def _gs(actions_or_gs):
    """允许传 `Actions` 或 `GameState`（与 `removal_rules._gs_of` 同口径）。"""
    return getattr(actions_or_gs, 'gs', actions_or_gs)


def _on_board(gs, inst):
    """在场判定：zone 属于战场**且**确实在该方阵线里（防御脏数据）。"""
    if gs is None or inst is None or getattr(inst, 'inst', None) is None:
        return False
    if getattr(inst, 'zone', None) not in ON_BOARD:
        return False
    player = (getattr(gs, 'players', None) or {}).get(getattr(inst, 'owner', None))
    if player is None:
        return False
    return any(unit is inst for unit in player.units_on_board())


def _is_shape(gs, inst, shape):
    """本体判定：在场 + 未抑制 + 印刷牌文（归一化）精确等于该形状。"""
    if not _on_board(gs, inst):
        return False
    if getattr(inst, 'inhibited', False):
        return False
    try:
        text = gs.facts.effective_text(inst)
    except Exception:                                   # noqa: BLE001 —— 事实快照异常按未命中
        return False
    return _norm(text) == _norm(shape)


def _has_shock(gs, inst):
    """「具有冲击」：引擎能力集合 或 授予关键词（Lead 点名口径）。"""
    try:
        if 'shock' in gs.facts.effective_attributes(inst):
            return True
    except Exception:                                   # noqa: BLE001
        pass
    return 'shock' in set(getattr(inst, 'granted_keywords', ()) or ())


def _log(gs, tag, inst, detail):
    """命中时的**唯一**一行日志。"""
    gs.log.append((LOG_KIND, tag, getattr(inst, 'inst', None), detail))


def _mutate(actions, kind, inst, **detail):
    mutations = getattr(actions, 'mutations', None)
    if mutations is None:
        return
    mutations.append(Mutation(kind, inst, source=LOG_KIND, **detail))


def _side_observer(gs, side, inst, shape):
    """`on_pincer_gained` 的本体解析：优先用传入实例；否则在该方场上找**唯一**的对应卡。"""
    if _is_shape(gs, inst, shape) and getattr(inst, 'owner', None) == side:
        return inst
    players = getattr(gs, 'players', None) or {}
    if side not in players:
        return None
    found = [unit for unit in players[side].units_on_board() if _is_shape(gs, unit, shape)]
    if len(found) != 1:                                 # 0 张或同形多张 ⇒ 不猜
        return None
    return found[0]


# ── ① 676th_regiment：受到伤害时，获得 +2 攻击力和冲击 ──────────────────
def on_unit_damaged(actions, victim, amount):
    """`victim` 本体受到实际伤害后：攻击力 +2、授予冲击。未命中/非法量 ⇒ None（零改动）。"""
    gs = _gs(actions)
    if not _is_shape(gs, victim, SHAPE_DAMAGED):
        return None
    if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
        return None
    already = _has_shock(gs, victim)
    victim.attack_delta += 2
    keywords = getattr(victim, 'granted_keywords', None)
    if keywords is None:                                # 兼容无该字段的构造（防御）
        victim.granted_keywords = set()
        keywords = victim.granted_keywords
    keywords.add('shock')
    _mutate(actions, 'stat_delta', victim, attack=2)
    _mutate(actions, 'grant_keyword', victim, keyword='shock')
    _log(gs, 'damaged_gain', victim,
         {'attack': 2, 'granted': ['shock'], 'amount': amount,
          'already_had_shock': already})
    return {'ok': True, 'attack': 2, 'granted': ['shock'], 'amount': amount,
            'already_had_shock': already, 'assumption': ASSUMPTIONS[2]}


# ── ② 58th_infantry_regiment：具有冲击时，具有 +2 攻击力（纯函数）──────────
def shock_attack_bonus(gs, inst):
    """满足条件时返回 **2**，否则 **0**。**只读**：不写任何字段/日志/mutation。"""
    if not _is_shape(gs, inst, SHAPE_SHOCK_ATTACK):
        return 0
    if not _has_shock(gs, inst):
        return 0
    return 2


# ── ③ 91st_astrakhan：本单位获得钳击加成时，获得 +1+2 ───────────────────
def on_pincer_gained(actions, side, inst=None):
    """`inst`（或缺省时该方场上唯一的本体）获得钳击加成：攻击 +1、防御 +2。"""
    gs = _gs(actions)
    unit = _side_observer(gs, side, inst, SHAPE_PINCER_GAIN)
    if unit is None:
        return None
    try:
        import pincer_rules
        has_pincer_text = pincer_rules.has_pincer(gs, unit)
        if has_pincer_text and not pincer_rules.active(gs, unit):
            return None                                 # 带钳击文本但配对未生效 ⇒ 未命中
        partner = pincer_rules.partner_of(gs, unit)
    except Exception:                                   # noqa: BLE001 —— 钳击层异常不猜
        has_pincer_text, partner = False, None
    marks = getattr(gs, MARKS_ATTR, None)
    if marks is None:
        marks = set()
        setattr(gs, MARKS_ATTR, marks)
    partner_id = getattr(partner, 'inst', None)
    mark = (unit.inst, gs.turn, partner_id)
    if mark in marks:                                   # 同一配对同回合只结算一次
        return None
    marks.add(mark)
    unit.attack_delta += 1
    unit.defense_delta += 2
    _mutate(actions, 'stat_delta', unit, attack=1, defense=2)
    _log(gs, 'pincer_gain', unit,
         {'attack': 1, 'defense': 2, 'partner': partner_id,
          'pincer_text': has_pincer_text})
    return {'ok': True, 'attack': 1, 'defense': 2, 'partner': partner_id,
            'pincer_text': has_pincer_text, 'assumption': ASSUMPTIONS[1]}


# ── ④ buffs：被指令或部署指向时，获得 +1+1 ─────────────────────────────
def on_targeted(actions, target, mode):
    """`target` 本体被指令（order）或部署（deploy）指向：攻击 +1、防御 +1。"""
    gs = _gs(actions)
    if mode not in MODES:
        return None
    if not _is_shape(gs, target, SHAPE_TARGETED):
        return None
    target.attack_delta += 1
    target.defense_delta += 1
    _mutate(actions, 'stat_delta', target, attack=1, defense=1)
    _log(gs, 'targeted_gain', target, {'attack': 1, 'defense': 1, 'mode': mode})
    return {'ok': True, 'attack': 1, 'defense': 1, 'mode': mode,
            'assumption': ASSUMPTIONS[3]}


__all__ = ('on_unit_damaged', 'shock_attack_bonus', 'on_pincer_gained', 'on_targeted',
           'SHAPE_DAMAGED', 'SHAPE_SHOCK_ATTACK', 'SHAPE_PINCER_GAIN', 'SHAPE_TARGETED',
           'MODES', 'LOG_KIND', 'MARKS_ATTR', 'CARDS', 'ASSUMPTIONS')
