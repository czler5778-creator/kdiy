"""**防守／观察者 第四批**（共享任务 task-30；独立新层，只被 Lead 按函数名挂钩）。

四张卡的触发面都还没接线（Lead 在共享文件的生产点调用本层），本层只提供**可挂钩的函数**：

| 卡 | 牌文 | 函数 | 复用的既有口径 |
| -- | ---- | ---- | ---- |
| `whirlwind` | 敌方指向或攻击本单位时，对其总部造成 3 点伤害。 | `on_targeted` | 触发面＝`actions.play_order`（mode='order'）／`combat.attack`（mode='attack'）——与 `targeted_passives.on_targeted` **同两个调用点**；伤害走 `damage.damage_hq` |
| `wirbelwind` | 本单位在前线时，敌方空军进入战场时会被压制。 | `on_enemy_air_deployed` | **复用既有模板** `effects_templates_batch3.pin_enemy_air_on_deploy_while_frontline`（`Instance.pin` 唯一压制写点）；本层只做派发＋真实格位判定 |
| `type_96_aa_gun` | 敌方空军进入战场时，使其防御力为 1。亡计：抽 1 张牌。 | `on_enemy_air_deployed` ／ `on_destroyed` | 防御力＝`current_stats` 的**delta 口径**（把当前防御补到 1）；亡计抽牌＝`Deck.draw`（与既有亡计子句同一个抽牌原语） |
| `typhoon_mk_ib` | 陆军撤退时，抽 1 张牌。 | `on_unit_retreated` | 「陆军」＝`effect_lang.TYPE_WORDS['陆军']`（模块级缓存）；抽牌＝`Deck.draw` |

**口径与纪律**

· `side` 参数一律＝**触发方／引发方**（与 `targeted_passives.on_targeted(..., source_side)`、
  `deploy_observer_round3.on_deploy(actions, side, ...)` 同一约定）：
  `on_targeted` 的 `side`＝指向/攻击的一方；`on_enemy_air_deployed` 的 `side`＝**部署进场**的一方，
  观察者取 `_other(side)`（即"我的敌方空军进场"）。
· **观察者自判本体／在场**：只扫 `player.lane(zone)` 的**真实格位**（不读 `inst.zone`——`remove`
  之后该字段不更新），并校验 `effective_text` 与牌文**逐字相等**（被抑制 ⇒ 空串 ⇒ 无观察者；
  牌文若被改，本层不静默继承）。
· **未命中返回 `None` 且零改动**；**命中写一行 `gs.log`**（前缀 `defensive_observer3_`，
  测试用 `layer_logs(gs)` 可数）。一次调用若有多个观察者命中，每个观察者各写一行。
· 不 play 牌、不修改共享文件；伤害只走 `damage.damage_hq`、压制只走既有模板（`Instance.pin`）。
· **性能**：热路径一律用 `actions.gs.facts`，**不构造 `CardFacts()`**（模块级 `cached_facts()`
  仅供 describe() 自检）；类型表与压缩放模板各做一次**模块级惰性缓存**。

## assumption（未核实；接线前请读）

1. `mode` 只认 `'order'`／`'attack'`（任务口径）；其它生产者（例如部署指向的 `'deploy'`）需要先
   扩白名单，本层不猜。
2. `whirlwind` 的「其总部」＝**引发方**（指向/攻击的那一方）的总部，即 `damage_hq(actions, side, 3)`；
   只对**敌方**指向/攻击触发（`target.owner != side`）。
3. `wirbelwind` 的「在前线」按**真实前线格位**判定（模板自身还会再查 `me.zone`，两道一致）；
   「会被压制」＝`Instance.pin`（不额外抑制）；已被压制/免疫「无法被压制」的目标视为未命中（零改动）。
4. `type_96_aa_gun` 的「使其防御力为 1」按**当前防御**（`current_stats`，含光环/修正）补 delta 到 1，
   不是"设置印刷防御力"；免疫不影响属性修改（既有免疫只挡伤害），未额外加免疫预检。
5. `type_96_aa_gun` 的**亡计抽 1 已在既有 `death_rules`／`death_clause` 里可执行**
   （`executable_plan` 对「亡计：抽 1 张牌。」给出 draw 步骤）。本层 `on_destroyed` 是独立入口：
   若日志里已有该实例的死亡子句执行痕迹（`death_effect`／`death_draw`／`granted_deathrattle`）
   则**视为未命中**（不双抽）；接线时仍建议二选一。
6. `typhoon_mk_ib` 的「陆军撤退时」没有阵营词 ⇒ **任意一方**陆军撤退都触发（多个台风各抽 1）；
   抽牌走 `Deck.draw`（牌库空 ⇒ 既有疲劳口径）；只按卡池 `type` 判「陆军」（infantry/tank/artillery）。
7. 观察者被抑制（`inhibited`，`effective_text` 为空）时不触发；被压制（`suppressed`）不影响常驻观察者。
8. `on_destroyed` 用 `inst.lost_deathrattle` 挡被剥夺亡计的情形；死亡实例已离场，不做格位检查。
"""
from facts import FRONTLINE, SUPPORT

# ── 卡号与牌文（逐字相等才认；牌文改了本层不再静默继承）────────────────
CARD_WHIRLWIND = 'whirlwind'
CARD_WIRBELWIND = 'wirbelwind'
CARD_AA = 'type_96_aa_gun'
CARD_TYPHOON = 'typhoon_mk_ib'

CARD_IDS = (CARD_WHIRLWIND, CARD_WIRBELWIND, CARD_AA, CARD_TYPHOON)
CARD_TEXTS = {
    CARD_WHIRLWIND: '敌方指向或攻击本单位时，对其总部造成 3 点伤害。',
    CARD_WIRBELWIND: '本单位在前线时，敌方空军进入战场时会被压制。',
    CARD_AA: '敌方空军进入战场时，使其防御力为 1。亡计：抽 1 张牌。',
    CARD_TYPHOON: '陆军撤退时，抽 1 张牌。',
}

WHIRLWIND_HQ_DAMAGE = 3            # 「对其总部造成 3 点伤害」
AA_DEFENSE_TARGET = 1              # 「使其防御力为 1」
AA_DEATHRATTLE_CLAUSE = '亡计：抽 1 张牌。'
TYPHOON_DRAW_COUNT = 1             # 「抽 1 张牌」
TARGET_MODES = ('order', 'attack')
LOG_PREFIX = 'defensive_observer3_'
# 既有亡计引擎的日志标签（用于"已被 death_clause 结算过 ⇒ 本层不再抽"）
DEATH_RESOLVED_TAGS = ('death_effect', 'death_draw', 'granted_deathrattle',
                       LOG_PREFIX + 'aa_gun_deathrattle_draw')

ASSUMPTION = (
    'side＝触发方（指向/攻击方 或 部署进场方），观察者取 _other(side) 或本体；'
    '观察者按真实格位＋effective_text 逐字判定（不读 inst.zone）；'
    'whirlwind 的"其总部"＝引发方总部，伤害走 damage.damage_hq；'
    'wirbelwind 复用既有模板 pin_enemy_air_on_deploy_while_frontline（Instance.pin），只在前线触发；'
    'type_96_aa_gun 防御力按 current_stats 的 delta 口径补到 1；其亡计已被 death_clause 覆盖，'
    '本层按日志痕迹去重（不双抽）；typhoon_mk_ib 任意一方陆军撤退都触发、多个台风各抽 1；'
    'mode 只认 order/attack；未命中 None 零改动；热路径不构造 CardFacts')

NOT_IMPLEMENTED = (
    'on_targeted 的消费点：actions.play_order（mode=order）／combat.attack（mode=attack），'
    '与 targeted_passives.on_targeted 同一处（共享文件，Lead 接线）',
    'on_enemy_air_deployed 的消费点：部署路径（actions.deploy 里与 '
    'deploy_punish_family.on_enemy_unit_deployed 同一处；「加入战场」路径若也要覆盖需另接）',
    'on_unit_retreated 的消费点：Actions.retreat 成功后（或 leave_board 事件消费点，reason=撤退）',
    'on_destroyed 的消费点：死亡路径；但 type_96_aa_gun 的亡计已在 death_rules/death_clause 可执行 ⇒ '
    '接线二选一',
)


# ── 模块级惰性缓存（性能：不每次 CardFacts／不每次编译模板）───────────────
_FACTS = None
_TYPE_WORDS = None
_WIRBELWIND_RUNS = {}


def cached_facts():
    """模块级 `CardFacts` 单例——**只给 describe()／自检**用；热路径用 `actions.gs.facts`。"""
    global _FACTS
    if _FACTS is None:
        from facts import CardFacts
        _FACTS = CardFacts()
    return _FACTS


def _type_words():
    global _TYPE_WORDS
    if _TYPE_WORDS is None:
        import effect_lang
        _TYPE_WORDS = dict(getattr(effect_lang, 'TYPE_WORDS', {}) or {})
    return _TYPE_WORDS


def _ground_types():
    """「陆军」＝infantry/tank/artillery（`effect_lang.TYPE_WORDS` 唯一口径）。"""
    return tuple(_type_words().get('陆军') or ('infantry', 'tank', 'artillery'))


def _air_types():
    """「空军」＝fighter/bomber（同一份口径）。"""
    return tuple(_type_words().get('空军') or ('fighter', 'bomber'))


def _wirbelwind_run():
    """既有压缩放模板的 `run`（模块级缓存；`effects_templates_batch3` 口径）。"""
    if 'run' not in _WIRBELWIND_RUNS:
        import effect_lang
        compiled = effect_lang.compile_effect(CARD_TEXTS[CARD_WIRBELWIND])
        _WIRBELWIND_RUNS['run'] = (compiled or {}).get('run')
        _WIRBELWIND_RUNS['name'] = (compiled or {}).get('name')
    return _WIRBELWIND_RUNS['run']


# ── 基础设施（全部无副作用、失败安全）───────────────────────────────────
def _gs(actions):
    return getattr(actions, 'gs', None) if actions is not None else None


def _other(side):
    return 'opp' if side == 'self' else 'self'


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
    """实例是否真的在**前线格位**里（`wirbelwind` 的「在前线」判据）。"""
    if gs is None or inst is None:
        return False
    player = (getattr(gs, 'players', None) or {}).get(getattr(inst, 'owner', None))
    if player is None:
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


def _observers(gs, side, card_id):
    """某方场上所有该卡实例（真实格位＋牌文逐字相等；顺序＝支援阵线→前线、格位序）。"""
    player = (getattr(gs, 'players', None) or {}).get(side) if gs is not None else None
    if player is None:
        return []
    expected = CARD_TEXTS.get(card_id)
    out = []
    for zone in (SUPPORT, FRONTLINE):
        for inst in player.lane(zone):
            if inst is None or inst.owner != side or inst.card_id != card_id:
                continue
            if expected is not None and _text_of(gs, inst) != expected:
                continue
            out.append(inst)
    return out


def _card(gs, inst):
    return gs.facts.get(inst.card_id) if inst is not None else {}


def _type_of(gs, inst):
    return _card(gs, inst).get('type')


def _log(gs, kind, *row):
    gs.log.append((LOG_PREFIX + kind,) + row)
    return row


def _suppress_immune(actions, inst):
    """压制前的**只读**免疫预检（与 `Instance.pin` 同一判据；免疫 ⇒ 本层视为未命中）。"""
    gs = actions.gs
    try:
        import effects_restriction_conjunction as restrictions
        if restrictions.has_restriction(gs, inst, '无法被压制'):
            if '钳击：' in (_text_of(gs, inst) or ''):
                import pincer_rules
                return not pincer_rules.immune_to_pin(gs, inst)
            return True
    except Exception:                                       # noqa: BLE001
        pass
    try:
        import pincer_rules
        return bool(pincer_rules.immune_to_pin(gs, inst))
    except Exception:                                       # noqa: BLE001
        return False


def _draw(actions, side, count):
    """抽牌的唯一写法：`Deck.draw(side, count, actions)`（牌库空 ⇒ 既有疲劳口径）。"""
    deck = getattr(actions, 'deck', None)
    if deck is None:
        from deck import game_deck
        deck = game_deck(actions.gs)
    if deck is None:
        return None
    return deck.draw(side, count, actions)


# ── ① whirlwind：敌方指向或攻击本体 ⇒ 对**其**总部 3 伤 ──────────────────
def on_targeted(actions, side, target, mode):
    """「敌方指向或攻击本单位时，对其总部造成 3 点伤害。」

    `side`＝**引发方**（指向/攻击的一方）；`target`＝被指向/被攻击的单位（须是本体 `whirlwind`，
    且在真实格位）；`mode` ∈ {'order','attack'}。命中 ⇒ `damage_hq(actions, side, 3)`（引发方总部）。
    未命中（不是本体／同方指向／mode 不认识／本体不在格位）⇒ `None` 且零改动。
    """
    gs = _gs(actions)
    if gs is None or target is None or side not in ('self', 'opp'):
        return None
    if mode not in TARGET_MODES:
        return None
    if getattr(target, 'owner', None) == side:
        return None                                    # 只有**敌方**指向/攻击才触发
    if getattr(target, 'card_id', None) != CARD_WHIRLWIND:
        return None
    if _text_of(gs, target) != CARD_TEXTS[CARD_WHIRLWIND]:
        return None
    if not _in_lane((getattr(gs, 'players', None) or {}).get(target.owner), target):
        return None                                    # 本体必须在真实格位
    from damage import damage_hq
    actual = damage_hq(actions, side, WHIRLWIND_HQ_DAMAGE, source='旋风:被指向/被攻击')
    _log(gs, 'whirlwind_hq_damage', target.inst, mode, side, actual)
    return {'ok': True, 'card_id': CARD_WHIRLWIND, 'observer': target.inst,
            'mode': mode, 'hq_side': side, 'damage': actual,
            'damage_requested': WHIRLWIND_HQ_DAMAGE,
            'hq_after': gs.players[side].hq, 'assumption': ASSUMPTION}


# ── ②③ 敌方空军进入战场：wirbelwind 压制 ／ type_96_aa_gun 防御置 1 ──────
def on_enemy_air_deployed(actions, side, deployed):
    """敌方空军**进入战场**时的两个观察者（`side`＝部署进场的一方）。

    · `wirbelwind`（须在观察者方**前线**真实格位）⇒ 用既有压缩放模板压制该空军；
    · `type_96_aa_gun`（任意阵线）⇒ 用 delta 口径把该空军**当前防御**补到 1。
    两者可同时触发（各写一行日志）。未命中（非空军／本体不在场或不在前线／已压制／免疫）⇒ `None`。
    """
    gs = _gs(actions)
    if gs is None or deployed is None or side not in ('self', 'opp'):
        return None
    if getattr(deployed, 'owner', None) != side:
        return None
    if _type_of(gs, deployed) not in _air_types():
        return None
    observer_side = _other(side)
    fired = []
    # ② wirbelwind：只在前线触发；压制走既有模板（Instance.pin）
    run = _wirbelwind_run()
    if run is not None and not _suppress_immune(actions, deployed):
        for observer in _observers(gs, observer_side, CARD_WIRBELWIND):
            if not _in_frontline(gs, observer):
                continue
            outcome = run(actions, observer_side, target=deployed, source=observer)
            if not (outcome or {}).get('ok'):
                continue
            if not (outcome or {}).get('pinned'):
                continue
            _log(gs, 'wirbelwind_pin', observer_side, observer.inst, deployed.inst)
            fired.append({'card_id': CARD_WIRBELWIND, 'observer': observer.inst,
                          'target': deployed.inst, 'pinned': True})
    # ③ type_96_aa_gun：任意阵线；当前防御按 delta 口径补到 1
    for observer in _observers(gs, observer_side, CARD_AA):
        current = int((deployed.current_stats(gs.facts, gs) or {}).get('defense') or 0)
        delta = AA_DEFENSE_TARGET - current
        deployed.defense_delta = int(getattr(deployed, 'defense_delta', 0) or 0) + delta
        _log(gs, 'aa_gun_defense_set', observer_side, observer.inst, deployed.inst,
             current, delta)
        fired.append({'card_id': CARD_AA, 'observer': observer.inst, 'target': deployed.inst,
                      'defense_before': current, 'defense_after': AA_DEFENSE_TARGET,
                      'delta': delta})
    if not fired:
        return None
    return {'ok': True, 'deployed': deployed.inst, 'side': side, 'fired': fired,
            'assumption': ASSUMPTION}


# ── ④ typhoon_mk_ib：陆军撤退时，观察者方抽 1 张牌 ──────────────────────
def on_unit_retreated(actions, inst):
    """「陆军撤退时，抽 1 张牌。」——`inst`＝刚撤退的单位（任意一方；「陆军」按卡池 type 判）。

    每个在真实格位的 `typhoon_mk_ib` 各抽 1 张（其所有者抽）。未命中（不是陆军／场上没有台风）⇒ `None`。
    """
    gs = _gs(actions)
    if gs is None or inst is None:
        return None
    if _type_of(gs, inst) not in _ground_types():
        return None
    observers = []
    for side in ('self', 'opp'):
        for observer in _observers(gs, side, CARD_TYPHOON):
            observers.append((side, observer))
    if not observers:
        return None
    fired = []
    for side, observer in observers:
        result = _draw(actions, side, TYPHOON_DRAW_COUNT) or {}
        drawn = list(result.get('drawn') or [])
        _log(gs, 'typhoon_draw', side, observer.inst, getattr(inst, 'inst', None), tuple(drawn))
        fired.append({'observer': observer.inst, 'side': side, 'drawn': drawn,
                      'fatigue_damage': result.get('fatigue_damage')})
    return {'ok': True, 'retreated': getattr(inst, 'inst', None), 'fired': fired,
            'assumption': ASSUMPTION}


# ── ③ 亡计：type_96_aa_gun 被消灭 ⇒ 抽 1（既有亡计引擎已覆盖 ⇒ 去重）────
def _deathrattle_already_resolved(gs, inst_id):
    """既有亡计引擎是否已为该实例结算过（`death_effect`／`death_draw`／`granted_deathrattle`）。"""
    if inst_id is None:
        return False
    for row in (getattr(gs, 'log', None) or []):
        if (isinstance(row, tuple) and len(row) > 1
                and row[0] in DEATH_RESOLVED_TAGS and row[1] == inst_id):
            return True
    return False


def on_destroyed(actions, inst):
    """「亡计：抽 1 张牌。」——`inst`＝被消灭的本体（`type_96_aa_gun`）。

    未命中（不是该卡／牌文不符／亡计已被剥夺／既有亡计引擎已结算过该实例）⇒ `None` 且零改动。
    """
    gs = _gs(actions)
    if gs is None or inst is None:
        return None
    if getattr(inst, 'card_id', None) != CARD_AA:
        return None
    row = gs.facts.get(CARD_AA) or {}
    if AA_DEATHRATTLE_CLAUSE not in (row.get('effect') or ''):
        return None
    if getattr(inst, 'lost_deathrattle', False):
        return None
    inst_id = getattr(inst, 'inst', None)
    if _deathrattle_already_resolved(gs, inst_id):
        return None                                    # 既有 death_clause 已抽过 ⇒ 不双抽
    owner = getattr(inst, 'owner', None)
    if owner not in ('self', 'opp'):
        return None
    result = _draw(actions, owner, 1) or {}
    drawn = list(result.get('drawn') or [])
    # 日志列序与既有亡计引擎一致（row[1]＝实例号），本层的去重检查据此识别"已抽过"
    _log(gs, 'aa_gun_deathrattle_draw', inst_id, owner, tuple(drawn))
    return {'ok': True, 'card_id': CARD_AA, 'owner': owner, 'drawn': drawn,
            'fatigue_damage': result.get('fatigue_damage'), 'assumption': ASSUMPTION}


# ── 读数（测试/回执：一次快照，便于断言"未命中零改动"）──────────────────
def snapshot(actions):
    """零改动断言的基线快照（日志条数／突变数／手牌／面板／压制／临时账）。"""
    gs = _gs(actions)
    out = {'log': len(gs.log), 'mutations': len(getattr(actions, 'mutations', []) or []),
           'hand': {}, 'defense': {}, 'attack': {}, 'suppressed': {}, 'hq': {}}
    for side in ('self', 'opp'):
        player = gs.players[side]
        out['hand'][side] = [card.card_id for card in player.hand]
        out['hq'][side] = player.hq
        out['defense'][side] = {inst.inst: inst.current_stats(gs.facts, gs)['defense']
                                for inst in player.units_on_board()}
        out['attack'][side] = {inst.inst: inst.current_stats(gs.facts, gs)['attack']
                               for inst in player.units_on_board()}
        out['suppressed'][side] = sorted(inst.inst for inst in player.units_on_board()
                                         if getattr(inst, 'suppressed', False))
    return out


def layer_logs(gs):
    """本层自己写的日志行（命中恰 1 行/观察者；引擎原语的日志不算）。"""
    return [row for row in (getattr(gs, 'log', None) or [])
            if isinstance(row, tuple) and str(row[0]).startswith(LOG_PREFIX)]


def describe():
    """给回执/审阅用的只读描述（牌文、数值、口径、假设与未完成消费点）。"""
    return {
        'module': 'defensive_observer_round3',
        'cards': {
            CARD_WHIRLWIND: {'text': CARD_TEXTS[CARD_WHIRLWIND],
                             'functions': ['on_targeted'], 'modes': list(TARGET_MODES),
                             'hq_damage': WHIRLWIND_HQ_DAMAGE, 'damage_point': 'damage.damage_hq'},
            CARD_WIRBELWIND: {'text': CARD_TEXTS[CARD_WIRBELWIND],
                              'functions': ['on_enemy_air_deployed'],
                              'reused_template': (_WIRBELWIND_RUNS.get('name')
                                                  or 'pin_enemy_air_on_deploy_while_frontline'),
                              'write_point': 'Instance.pin'},
            CARD_AA: {'text': CARD_TEXTS[CARD_AA], 'functions': ['on_enemy_air_deployed',
                                                                 'on_destroyed'],
                      'defense_target': AA_DEFENSE_TARGET, 'deathrattle': AA_DEATHRATTLE_CLAUSE,
                      'deathrattle_note': '既有 death_rules/death_clause 已可执行；本层按日志去重'},
            CARD_TYPHOON: {'text': CARD_TEXTS[CARD_TYPHOON], 'functions': ['on_unit_retreated'],
                           'draw': TYPHOON_DRAW_COUNT,
                           'army_types': list(_ground_types())},
        },
        'assumption': ASSUMPTION,
        'not_implemented': list(NOT_IMPLEMENTED),
        'purity': '未命中 None 且零改动；命中写一行 gs.log（前缀 defensive_observer3_）；'
                  '热路径不构造 CardFacts（模块级 cached_facts() 仅自检用）',
    }
