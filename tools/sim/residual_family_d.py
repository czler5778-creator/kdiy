"""**残余卡机制批次 D**（共享任务 task-36；独立新层，只被 Lead 按函数名挂钩）。

五张卡的触发面都还没接线（Lead 在共享文件的生产点调用本层），本层只提供**可挂钩的函数**：

| 卡 | 牌文 | 函数 | 复用的既有口径 |
| -- | ---- | ---- | ---- |
| `123s` | 友方单位部署时，将本单位转换为此单位并使其获得此效果。 | `on_unit_deployed` | `effects_recursive_ref.plan_self_effect_grant`（R59/R60a：`effects_transform_batch._convert` 唯一转化写点 ＋ `gs.recursive_ref_granted` 授予标记 ＋ `MAX_RECURSION=200` 护栏） |
| `91st_astrakhan` | 本单位获得钳击加成时，获得 +1+2。 | `on_pincer_gained` | **委托** `state_trigger_family_round3.on_pincer_gained`（round 323 已实现；幂等键 `(实例, 回合, 伙伴)`，写点 `attack_delta/defense_delta`） |
| `partisans` | 控制 1 个敌方单位。友方回合结束时，将其返回所有者手牌。 | `run_partisans` ／ `on_turn_end` | 控制＝`effects_control` 的 `control_unit` 模板（移到我方同战线并改归属、满员拒绝）；返回＝`Player.remove_from_board` ＋ `move_to('hand')`（手牌上限 `HAND_LIMIT=9`） |
| `protect_the_pocket` | 抽 4 张牌。若友方钳击单位数不小于 4，立即结束下个敌方回合。 | `run_protect_the_pocket` | 抽牌＝`Deck.draw`（唯一抽牌原语）；「钳击单位」＝`pincer_rules.has_pincer` ∪ 卡池 `pincer` 属性（两个既有通道的并集，同一单位不重复计） |
| `pz_befehlswagen_35t` | 友方占领前线时，若本单位在手中，将其加入前线。 | `on_frontline_captured` | **复用既有模板** `effects_templates_batch3.hand_self_to_frontline_on_claim`（`claim_frontline`＋`place`；前线满/未在手 ⇒ 模板自己拒绝） |

**纪律**

· 观察者自判本体：只扫 `player.lane(zone)` 的**真实格位**（不读 `inst.zone`）；「在手中」读**手牌列表**
  （`player.hand`），并核 `effective_text` 不含被抑制（被抑制 ⇒ 空串 ⇒ 无观察者）。
· **未命中返回 `None` 且零改动**；命中写一行 `gs.log`（前缀 `residual_family_d_`，`layer_logs(gs)` 可数）。
  效果**被拒绝**（如前线已满、手牌已满、我方战线已满）时如实返回带 `ok=False`／`reason` 的读数并留一行日志。
· 不 play 牌、不改共享文件；转化只走 `_convert`、控制只走 `control_unit`、抽牌只走 `Deck.draw`。
· **性能**：热路径用 `actions.gs.facts`；三个计划（123s／控制／加入前线）与 `cached_facts()` 都做
  模块级惰性缓存（不每次 `CardFacts()`、不每次编译模板）。

## assumption（未核实；接线前请读）

1. `123s`：R60a「此效果」＝**转化后的新实例仍带这句触发效果**（`effects_recursive_ref` 的授予标记）；
   本层观察者把「带 `123s` 卡号 **或** 带授予标记」的在场实例都当作本体（这样**转化后的单位再遇友方部署
   会继续转换**，即 R60a 的递归）。转化按 R49：全新实例、旧实例进 `removed`、不继承旧面板。
   多个本体同时在场时**各自转化**（各自一行日志）；递归护栏 `MAX_RECURSION=200`（与
   `effects_recursive_ref` 同一常量），按**单次事件**计数——转化本身不派发新的部署事件，故无同事件重入。
2. `91st_astrakhan` 在既有实现里**已由** `pincer_rules.link` → `state_trigger_family_round3.on_pincer_gained`
   接线（round 323）：本层同名入口**委托同一实现**，接线二选一即可（幂等键保证双接也不会重复 +1+2）。
   该卡自身没有「钳击：」文本 ⇒ 只能由"被授予钳击"的路径触发（引擎是否支持授予钳击未核实）。
3. `partisans`：控制按 `effects_control` 的既有口径（**永久**控制：牌文没有「直到回合结束」；移到我方
   **同一战线**，满员拒绝）。「友方回合结束时返回**所有者手牌**」——与 `effects_control.expire_controlled`
   （归还到原控制者**同一战线**）不同，因此本层单独登记 `gs.partisan_returns`，在 `on_turn_end` 里
   返回**原所有者手牌**；手牌已达 `HAND_LIMIT` ⇒ **拒绝并保留登记**（下次友方回合结束重试；官方是否
   改为弃牌未核实）。单位已离场／找不到 ⇒ 丢弃该登记（不猜）。
4. `protect_the_pocket`：「立即结束下个敌方回合」本层只**记标记**（`gs.end_next_enemy_turn = {
   'side': 敌方, 'controller': 施放方, 'set_turn': …}`），回合引擎的消费点由 Lead 接（本层不改引擎）。
   「友方钳击单位数」按 `pincer_rules.has_pincer`（文本以「钳击：」开头）或卡池属性 `pincer` 的并集计。
5. `pz_befehlswagen_35t`：占线前置＝若传了 `moved`，它必须在本方**前线真实格位**（否则未命中）；
   手牌里**恰好一张**时接（0 张或多张时口径未核实 ⇒ 未命中，不猜）；前线已满时由既有模板如实拒绝。
6. 观察者被抑制（`inhibited`，`effective_text` 为空）时不触发；被压制（`suppressed`）不影响常驻观察者。
"""
from facts import FRONTLINE, HAND_LIMIT, SUPPORT

# ── 卡号与牌文（逐字相等才认；牌文改了本层不再静默继承）────────────────
CARD_123S = '123s'
CARD_PINCER_GAIN = '91st_astrakhan'
CARD_PARTISANS = 'partisans'
CARD_POCKET = 'protect_the_pocket'
CARD_PZ = 'pz_befehlswagen_35t'

CARD_IDS = (CARD_123S, CARD_PINCER_GAIN, CARD_PARTISANS, CARD_POCKET, CARD_PZ)
CARD_TEXTS = {
    CARD_123S: '友方单位部署时，将本单位转换为此单位并使其获得此效果。',
    CARD_PINCER_GAIN: '本单位获得钳击加成时，获得 +1+2。',
    CARD_PARTISANS: '控制 1 个敌方单位。友方回合结束时，将其返回所有者手牌。',
    CARD_POCKET: '抽 4 张牌。若友方钳击单位数不小于 4，立即结束下个敌方回合。',
    CARD_PZ: '友方占领前线时，若本单位在手中，将其加入前线。',
}

CONTROL_CLAUSE = '控制 1 个敌方单位。'
POCKET_DRAW_COUNT = 4              # 「抽 4 张牌」
POCKET_PINCER_MIN = 4              # 「友方钳击单位数不小于 4」
PINCER_GAIN_ATTACK = 1             # 「获得 +1+2」
PINCER_GAIN_DEFENSE = 2
MAX_RECURSION = 200                # R59/R60 护栏（与 effects_recursive_ref.MAX_RECURSION 同值）
POCKET_MARKER = 'end_next_enemy_turn'   # gs 级标记（回合引擎的消费点由 Lead 接）
PARTISAN_STORE = 'partisan_returns'
LOG_PREFIX = 'residual_family_d_'

ASSUMPTION = (
    '123s 复用 effects_recursive_ref.plan_self_effect_grant（R59/R60a：_convert 唯一转化写点＋'
    'gs.recursive_ref_granted 授予标记，MAX_RECURSION=200 单事件计数）；'
    '91st_astrakhan 委托 state_trigger_family_round3.on_pincer_gained（幂等键 (实例,回合,伙伴)，'
    '既有已由 pincer_rules.link 接线，双接安全、接线二选一）；'
    'partisans 控制走 effects_control.control_unit（永久、我方同战线、满员拒绝），返回走'
    'gs.partisan_returns 在友方回合结束返回原所有者手牌（手牌满⇒拒绝并保留登记）；'
    'protect_the_pocket 只记 gs.end_next_enemy_turn 标记，回合引擎消费点由 Lead 接；'
    '钳击单位数＝has_pincer ∪ 卡池 pincer 属性；pz 只接"手牌恰好一张"且前线满由既有模板拒绝；'
    '未命中 None 零改动；热路径不构造 CardFacts')

NOT_IMPLEMENTED = (
    'on_unit_deployed(123s) 的消费点：部署路径（对每个友方部署调用一次；与 deploy_observers／'
    'deploy_observer_round3 同一段）',
    'on_pincer_gained(91st) 的消费点：钳击加成生效处（既有 pincer_rules.link 已调 round323 实现，'
    '本层同名入口二选一）',
    'run_partisans／on_turn_end 的消费点：指令打出路径（run_partisans）＋ 友方回合结束'
    '（turn_flow.end 的 end 段调用 on_turn_end）',
    'run_protect_the_pocket 的消费点：指令打出路径；标记 gs.end_next_enemy_turn 的回合引擎消费点由 Lead 接',
    'on_frontline_captured(pz) 的消费点：占领前线事件生产者（全仓暂无 Event("frontline_claimed")）',
)


# ── 模块级惰性缓存（性能：不每次 CardFacts／不每次编译模板）───────────────
_FACTS = None
_PLANS = {}


def cached_facts():
    """模块级 `CardFacts` 单例——只给 describe()／自检；热路径用 `actions.gs.facts`。"""
    global _FACTS
    if _FACTS is None:
        from facts import CardFacts
        _FACTS = CardFacts()
    return _FACTS


def _plan_self_effect():
    """`123s` 的既有计划（R60a）：`run(actions, side, target=被部署单位, source=本体, event_key=…)`。"""
    if 'self_effect' not in _PLANS:
        import effects_recursive_ref
        _PLANS['self_effect'] = effects_recursive_ref.plan_self_effect_grant(CARD_TEXTS[CARD_123S])
    return _PLANS['self_effect']


def _plan_control():
    """「控制 1 个敌方单位。」的既有模板计划（`control_unit`）。"""
    if 'control' not in _PLANS:
        import effect_lang
        _PLANS['control'] = effect_lang.compile_effect(CONTROL_CLAUSE)
    return _PLANS['control']


def _plan_hand_to_frontline():
    """`pz_befehlswagen_35t` 的既有模板计划（`hand_self_to_frontline_on_claim`）。"""
    if 'hand_to_frontline' not in _PLANS:
        import effect_lang
        _PLANS['hand_to_frontline'] = effect_lang.compile_effect(CARD_TEXTS[CARD_PZ])
    return _PLANS['hand_to_frontline']


# ── 基础设施（无副作用、失败安全）───────────────────────────────────────
def _gs(actions):
    return getattr(actions, 'gs', None) if actions is not None else None


def _other(side):
    return 'opp' if side == 'self' else 'self'


def _player(gs, side):
    return (getattr(gs, 'players', None) or {}).get(side)


def _slots(player):
    """该方两个阵线的真实格位（顺序＝支援阵线→前线、格位序）。"""
    if player is None:
        return []
    out = []
    for zone in (SUPPORT, FRONTLINE):
        try:
            out.extend(cell for cell in player.lane(zone) if cell is not None)
        except (ValueError, AttributeError, TypeError):
            continue
    return out


def _in_lane(player, inst):
    """实例是否真的在本方两个阵线的**格位**里（不读 `inst.zone`）。"""
    if player is None or inst is None:
        return False
    for zone in (SUPPORT, FRONTLINE):
        for cell in player.lane(zone):
            if cell is inst:
                return True
    return False


def _in_frontline(gs, inst):
    """实例是否真的在**前线格位**里。"""
    player = _player(gs, getattr(inst, 'owner', None))
    if player is None or inst is None:
        return False
    for cell in player.lane(FRONTLINE):
        if cell is inst:
            return True
    return False


def _text_of(gs, inst):
    """该实例当前**有效**牌文（被抑制 ⇒ 空串）。"""
    facts = getattr(gs, 'facts', None)
    reader = getattr(facts, 'effective_text', None)
    try:
        if reader is not None:
            return (reader(inst) or '').strip()
        row = facts.get(getattr(inst, 'card_id', None)) or {}
        return (row.get('effect') or '').strip()
    except Exception:                                       # noqa: BLE001  读取失败＝无观察者
        return ''


def _log(gs, kind, *row):
    gs.log.append((LOG_PREFIX + kind,) + row)
    return row


def _draw(actions, side, count):
    """抽牌的唯一写法：`Deck.draw(side, count, actions)`（牌库空 ⇒ 既有疲劳口径）。"""
    deck = getattr(actions, 'deck', None)
    if deck is None:
        from deck import game_deck
        deck = game_deck(actions.gs)
    if deck is None:
        return None
    return deck.draw(side, count, actions)


def _has_granted_effect(gs, inst):
    try:
        import effects_recursive_ref
        return effects_recursive_ref.has_granted_effect(gs, inst)
    except Exception:                                       # noqa: BLE001
        return False


def _is_pincer_unit(gs, inst):
    """「钳击单位」＝文本通道（`pincer_rules.has_pincer`）∪ 卡池属性通道（`pincer`）。"""
    try:
        import pincer_rules
        if pincer_rules.has_pincer(gs, inst):
            return True
    except Exception:                                       # noqa: BLE001
        pass
    try:
        return 'pincer' in (gs.facts.effective_attributes(inst) or set())
    except Exception:                                       # noqa: BLE001
        return False


def _hand_limit():
    """手牌上限（`facts.HAND_LIMIT` 可能是 `Sourced` 包装，取 `.value`；与官方口径 9 同源）。"""
    value = HAND_LIMIT
    value = getattr(value, 'value', value)
    return int(value) if isinstance(value, int) else 9


# ── ① 123s：友方部署 ⇒ 本体转化为该卡号新实例并携带此效果（R59/R60a）────
def on_unit_deployed(actions, side, deployed):
    """「友方单位部署时，将本单位转换为此单位并使其获得此效果。」

    `side`＝**部署方**；`deployed`＝被部署的单位。本体＝该方场上（真实格位）**带 `123s` 卡号或
    带「获得此效果」授予标记**的实例（后者实现 R60a 的递归）。每个本体各自转化（R49：全新实例），
    转化后的新实例带上授予标记（由既有计划写入）。
    未命中（无本体／部署不是该方／本体只在手牌）⇒ `None` 零改动。
    """
    gs = _gs(actions)
    if gs is None or deployed is None or side not in ('self', 'opp'):
        return None
    if getattr(deployed, 'owner', None) != side:
        return None                                     # 只响应**友方**部署
    plan = _plan_self_effect()
    if plan is None:
        return None
    player = _player(gs, side)
    bodies = [inst for inst in _slots(player)
              if inst is not deployed
              and (getattr(inst, 'card_id', None) == CARD_123S or _has_granted_effect(gs, inst))]
    if not bodies:
        return None
    event_key = 'residual_d_123s:%s' % getattr(deployed, 'inst', None)
    converted = []
    for source in bodies:
        if len(converted) >= MAX_RECURSION:             # R59/R60 工程护栏（单事件 ≤200）
            gs.log.append(('recursion_limit', event_key, len(converted), MAX_RECURSION))
            break
        outcome = plan['run'](actions, side, target=deployed, source=source,
                              event_key=event_key) or {}
        if not (outcome.get('ok') and outcome.get('converted')):
            continue
        _log(gs, '123s_convert', side, outcome.get('old'), outcome.get('new'),
             outcome.get('card_id'))
        converted.append({'source': getattr(source, 'inst', None), 'old': outcome.get('old'),
                          'new': outcome.get('new'), 'card_id': outcome.get('card_id')})
    if not converted:
        return None
    return {'ok': True, 'side': side, 'deployed': getattr(deployed, 'inst', None),
            'converted': converted, 'grant_text': CARD_TEXTS[CARD_123S],
            'assumption': ASSUMPTION}


# ── ② 91st_astrakhan：获得钳击加成 ⇒ +1+2（委托既有幂等实现）────────────
def on_pincer_gained(actions, side, inst):
    """「本单位获得钳击加成时，获得 +1+2。」——**委托** `state_trigger_family_round3` 的同一实现
    （幂等键 `(实例, 回合, 伙伴)`；写点 `attack_delta/defense_delta`）。

    `inst` 给了就必须是**本体**（卡号＋牌文＋真实格位＋属该方），否则 `None`（不把别的单位当成
    本体——既有委托实现有"按形状找唯一本体"的兜底，本层在此收窄为显式契约）。`inst=None` 时
    交给既有实现按"该方场上唯一的本体"解析。
    未命中（不是本体／同回合同伙伴已结算过／钳击文本在但配对未生效）⇒ `None` 零改动。
    """
    gs = _gs(actions)
    if gs is None:
        return None
    if inst is not None:
        if getattr(inst, 'card_id', None) != CARD_PINCER_GAIN:
            return None
        if _text_of(gs, inst) != CARD_TEXTS[CARD_PINCER_GAIN]:
            return None
        if getattr(inst, 'owner', None) != side:
            return None
        if not _in_lane(_player(gs, side), inst):
            return None
    import state_trigger_family_round3 as st3
    result = st3.on_pincer_gained(actions, side, inst)
    if result is None:
        return None
    _log(gs, '91st_pincer_gain', side, getattr(inst, 'inst', None),
         result.get('partner'), result.get('attack'), result.get('defense'))
    return result


# ── ③ partisans：控制敌方单位，友方回合结束返回所有者手牌 ───────────────
def run_partisans(actions, side, target=None):
    """「控制 1 个敌方单位。友方回合结束时，将其返回所有者手牌。」

    控制复用既有 `control_unit` 模板（永久控制：移到我方同战线并改归属；我方该战线满员 ⇒ 拒绝）；
    成功后登记 `gs.partisan_returns`（`on_turn_end` 用）。未命中（无目标／目标是友方／不在真实格位）
    ⇒ `None` 零改动；被控制模板拒绝时**如实返回**该拒绝读数（零改动）。
    """
    gs = _gs(actions)
    if gs is None or side not in ('self', 'opp') or target is None:
        return None
    if getattr(target, 'owner', None) == side:
        return None                                     # 只控**敌方**
    if not _in_lane(_player(gs, getattr(target, 'owner', None)), target):
        return None
    plan = _plan_control()
    if plan is None:
        return None
    outcome = plan['run'](actions, side, target=target) or {}
    if not outcome.get('ok'):
        return outcome                                  # 满员/其它拒绝：如实返回，零改动
    store = getattr(gs, PARTISAN_STORE, None)
    if not isinstance(store, list):
        store = []
        setattr(gs, PARTISAN_STORE, store)
    record = {'inst': getattr(target, 'inst', None), 'controller': side,
              'original_owner': outcome.get('from'), 'turn': getattr(gs, 'turn', None)}
    store.append(record)
    _log(gs, 'partisans_control', side, record['inst'], record['original_owner'])
    return dict(outcome, registered=True, returns_at='friendly_turn_end',
                record=record, assumption=ASSUMPTION)


def on_turn_end(actions, side):
    """友方（`side`）回合结束：把该方控制的单位返回**原所有者手牌**（幂等；返回后即销登记）。

    手牌已达 `HAND_LIMIT` ⇒ 拒绝该单位并**保留登记**（下次重试；官方是否改为弃牌未核实）；
    单位已离场/找不到 ⇒ 丢弃登记。没有可返回的单位 ⇒ `None` 零改动。
    """
    gs = _gs(actions)
    if gs is None or side not in ('self', 'opp'):
        return None
    store = getattr(gs, PARTISAN_STORE, None)
    if not isinstance(store, list) or not store:
        return None
    returned, blocked, keep = [], [], []
    for record in list(store):
        if record.get('controller') != side:
            keep.append(record)
            continue
        inst = gs.find(record.get('inst'))
        if inst is None or not _in_lane(_player(gs, getattr(inst, 'owner', None)), inst):
            _log(gs, 'partisan_return_skipped', side, record.get('inst'), 'gone')
            continue                                   # 离场 ⇒ 丢弃登记
        owner = _player(gs, record.get('original_owner'))
        if owner is None:
            keep.append(record)
            continue
        if len(owner.hand) >= _hand_limit():
            keep.append(record)
            blocked.append(record.get('inst'))
            _log(gs, 'partisan_return_blocked', side, record.get('inst'),
                 len(owner.hand))
            continue
        _player(gs, getattr(inst, 'owner', None)).remove_from_board(inst)
        inst.owner = record.get('original_owner')
        inst.move_to('hand')
        owner.hand.append(inst)
        _log(gs, 'partisan_returned', side, getattr(inst, 'inst', None),
             record.get('original_owner'))
        returned.append(getattr(inst, 'inst', None))
    setattr(gs, PARTISAN_STORE, keep)
    if not returned and not blocked:
        return None
    return {'ok': bool(returned), 'side': side, 'returned': returned, 'blocked': blocked,
            'assumption': ASSUMPTION}


# ── ④ protect_the_pocket：抽 4；钳击单位 ≥4 ⇒ 下个敌方回合立即结束（记标记）──
def run_protect_the_pocket(actions, side):
    """「抽 4 张牌。若友方钳击单位数不小于 4，立即结束下个敌方回合。」

    抽牌走 `Deck.draw`；「钳击单位」按文本通道 ∪ 卡池 `pincer` 属性计；达标时写
    `gs.end_next_enemy_turn` 标记（回合引擎的消费点由 Lead 接）。无效参数 ⇒ `None`。
    """
    gs = _gs(actions)
    if gs is None or side not in ('self', 'opp'):
        return None
    result = _draw(actions, side, POCKET_DRAW_COUNT) or {}
    drawn = list(result.get('drawn') or [])
    pincers = [inst for inst in _slots(_player(gs, side)) if _is_pincer_unit(gs, inst)]
    count = len(pincers)
    marker = None
    if count >= POCKET_PINCER_MIN:
        marker = {'side': _other(side), 'controller': side,
                  'set_turn': getattr(gs, 'turn', None), 'reason': CARD_POCKET,
                  'pincer_count': count}
        setattr(gs, POCKET_MARKER, marker)
    _log(gs, 'protect_the_pocket', side, len(drawn), count, bool(marker),
         result.get('fatigue_damage'))
    return {'ok': True, 'drawn': drawn, 'draw_count': len(drawn),
            'fatigue_damage': result.get('fatigue_damage'),
            'pincer_count': count, 'pincer_units': [inst.inst for inst in pincers],
            'end_next_enemy_turn': bool(marker), 'marker': marker,
            'assumption': ASSUMPTION}


# ── ⑤ pz_befehlswagen_35t：友方占领前线时，手牌中的本体加入前线 ──────────
def on_frontline_captured(actions, side, moved):
    """「友方占领前线时，若本单位在手中，将其加入前线。」

    前置：`moved`（若有）必须是该方**前线真实格位**上的单位（占线事件由调用方保证；不传则要求该方
    前线至少有一个单位）。本体在**手牌**里**恰好一张**时接（0/多张 ⇒ 未命中，不猜）。
    复用既有模板 `hand_self_to_frontline_on_claim`（`claim_frontline`＋`place`；前线满 ⇒ 模板拒绝，
    本层如实返回该读数并留一行日志）。
    """
    gs = _gs(actions)
    if gs is None or side not in ('self', 'opp'):
        return None
    player = _player(gs, side)
    if player is None:
        return None
    if moved is not None:
        if getattr(moved, 'owner', None) != side or not _in_frontline(gs, moved):
            return None
    elif not any(cell is not None for cell in player.lane(FRONTLINE)):
        return None
    copies = [inst for inst in player.hand if getattr(inst, 'card_id', None) == CARD_PZ]
    if len(copies) != 1:
        return None
    plan = _plan_hand_to_frontline()
    if plan is None:
        return None
    outcome = plan['run'](actions, side, source=copies[0]) or {}
    if not outcome.get('ok'):
        _log(gs, 'pz_join_refused', side, getattr(copies[0], 'inst', None),
             outcome.get('reason'))
        return outcome                                  # 如实拒绝（零改动）
    _log(gs, 'pz_join_frontline', side, getattr(copies[0], 'inst', None),
         outcome.get('slot'))
    return dict(outcome, assumption=ASSUMPTION)


# ── 读数（测试/回执：一次快照，便于断言"未命中零改动"）──────────────────
def snapshot(actions):
    """零改动断言的基线快照（日志条数／突变数／手牌／面板／归属／标记／登记）。"""
    gs = _gs(actions)
    out = {'log': len(gs.log), 'mutations': len(getattr(actions, 'mutations', []) or []),
           'hand': {}, 'owner': {}, 'attack': {}, 'defense': {}, 'frontline': {}}
    for side in ('self', 'opp'):
        player = gs.players[side]
        out['hand'][side] = [card.card_id for card in player.hand]
        out['frontline'][side] = [getattr(cell, 'inst', None) for cell in player.lane(FRONTLINE)]
        out['owner'][side] = {inst.inst: inst.owner for inst in player.units_on_board()}
        out['attack'][side] = {inst.inst: inst.current_stats(gs.facts, gs)['attack']
                               for inst in player.units_on_board()}
        out['defense'][side] = {inst.inst: inst.current_stats(gs.facts, gs)['defense']
                                for inst in player.units_on_board()}
    out['partisan_records'] = len(getattr(gs, PARTISAN_STORE, None) or [])
    out['pocket_marker'] = getattr(gs, POCKET_MARKER, None)
    return out


def layer_logs(gs):
    """本层自己写的日志行（命中/拒绝各一行；引擎原语的日志不算）。"""
    return [row for row in (getattr(gs, 'log', None) or [])
            if isinstance(row, tuple) and str(row[0]).startswith(LOG_PREFIX)]


def describe():
    """给回执/审阅用的只读描述（牌文、数值、复用件、假设与未完成消费点）。"""
    return {
        'module': 'residual_family_d',
        'cards': {
            CARD_123S: {'text': CARD_TEXTS[CARD_123S], 'functions': ['on_unit_deployed'],
                        'reuse': 'effects_recursive_ref.plan_self_effect_grant（R59/R60a）',
                        'recursion_limit': MAX_RECURSION},
            CARD_PINCER_GAIN: {'text': CARD_TEXTS[CARD_PINCER_GAIN],
                               'functions': ['on_pincer_gained'],
                               'reuse': 'state_trigger_family_round3.on_pincer_gained（委托）',
                               'bonus': {'attack': PINCER_GAIN_ATTACK,
                                         'defense': PINCER_GAIN_DEFENSE}},
            CARD_PARTISANS: {'text': CARD_TEXTS[CARD_PARTISANS],
                             'functions': ['run_partisans', 'on_turn_end'],
                             'reuse': 'effects_control.control_unit',
                             'return_store': PARTISAN_STORE, 'hand_limit': HAND_LIMIT},
            CARD_POCKET: {'text': CARD_TEXTS[CARD_POCKET],
                          'functions': ['run_protect_the_pocket'],
                          'draw': POCKET_DRAW_COUNT, 'pincer_threshold': POCKET_PINCER_MIN,
                          'marker': POCKET_MARKER},
            CARD_PZ: {'text': CARD_TEXTS[CARD_PZ], 'functions': ['on_frontline_captured'],
                      'reuse': 'effects_templates_batch3.hand_self_to_frontline_on_claim'},
        },
        'assumption': ASSUMPTION,
        'not_implemented': list(NOT_IMPLEMENTED),
        'purity': '未命中 None 且零改动；命中一行 gs.log（前缀 residual_family_d_）；'
                  '热路径不构造 CardFacts（模块级 cached_facts() 仅自检用）',
    }
