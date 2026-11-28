"""随机分配／随机筛选族层（ITEM-0091 族批）。

这一簇＝全量分析里 `random_filter_unverified` 的 19 张（`artifacts/sim/full-pool-20261016/analysis.json`）。
其中 **8 张已被既有层接走**（不重复实现，逐卡列在 `ALREADY_COVERED`）：

  · `169_grenadiers`／`ki44_tojo`（按兵种筛选弃牌）／`deluge`／`ijn_shinano`／`partnership`／
    `retribution_c`（`effects_random_target`／`effects_develop_draw_batch`／`effects_scaling_batch2`）；
  · `friendly_fire`：**反制车道**已实现（`combat.py` 的 `friendly_fire` 分支用 `effect_rng` 选
    `misfire_target`，见 combat.py:199-206）。

其余按"能不能**端到端**跑通"分三档，逐卡写清（这是本层的核心纪律）：

  **① 端到端可跑（真实引擎路径）**：
     · `mountain_offensive`「随机将花费为 1，2 和 3 的山地单位各 1 个加入支援阵线。」
       → `random_mountain_units_by_cost`（真实 `actions.play_order`，逐花费各放 1 张）；
     · `158th_bushmasters`「单位被完全修复时，造成等同于修复数值的伤害，随机分配至所有敌方目标。」
       → `repaired_amount_random_enemy_damage`（真实链路：受伤 → `完全修复本单位。` →
       `Event('repaired')` → 泛型观察者 `RepairedObserverRule` → 本模板）。修复数值取
       `effect_lang._repair` 在派发事件前写下的 `('repaired', side, inst, healed)` 日志行
       （**事件本身仍不带 `amount`**，Lead 已记为承接；本层优先用调用方的 `amount=`，没有才回退读日志）。
  **② body 就绪、缺**共享文件**的一处传参/白名单（本层如实拒绝或标 `not_wired`，不假装生效）**：
     · `463rd_battalion`「本单位攻击时，随机对同一阵线 1 个敌方目标造成 1 点伤害。」
       → `attack_random_enemy_same_lane`；缺 `event_hooks.on_unit_attacks` **把攻击者传进来**
       （它现在只对「本单位攻击时，获得/具有/升为…」这类自指文本传 `target=`，
       本牌的正文以「随机对…」开头 ⇒ 模板永远拿不到攻击者，"同一阵线"无从判定）；
     · `1st_florida`「亡计：随机使 1 个友方单位获得等同于本单位攻击力的攻击力与防御力。」
       → `deathrattle_random_friendly_scaled_buff`；缺 `death_clause.DEATH_TEMPLATE_GUARDS` 的**一行守门**；
     · `sabae_regiment`「一回合一次，友方洗切卡组时，造成等同于所有单位数的伤害，随机分配至所有敌方目标。」
       → `damage_distribute_random_after_prefix`（**委托**既有 `damage_distribute_random`）；
       缺「洗切卡组时」的**生产派发点**（全仓没有 `Event('shuffled')`）。

## 需要 Lead 改共享文件的清单

  1. `event_hooks.on_unit_attacks`：对声明 `self_instance`／`requires_source` 的模板传 `target=攻击者`
     ⇒ `463rd_battalion` 端到端生效（本层模板已写 `self_instance=True`）。
  2. `death_clause.DEATH_TEMPLATE_GUARDS` 加一行
     `'deathrattle_random_friendly_scaled_buff': lambda text: '随机使 1 个友方单位获得' in text`
     ⇒ `1st_florida` 的亡计正文在死亡路径生效（本层模板已写 `self_instance=True`）。
  3. 洗切事件：`effect_lang`／`deck` 的洗切入口派发 `Event('shuffled')` ＋ 观察者规则
     ⇒ `sabae_regiment` 触发（正文已委托既有模板）。
  4. `Event('repaired')` 带上 `amount=healed` 并让 `repaired_observers` 传给 `run(amount=…)`
     （可选、更干净；本层已能靠日志行跑通）。
  5. 旧 pin 同步（我实测漂移）：`test_sim_card_rule_wiring.py` 的 `NOT_SERVED` 去掉
     `158th_bushmasters`、`EXPECTED_CLAIMS` 加上它（该卡子句**确实**已实现并端到端跑通，
     行为证据＝本层测试 `test_repaired_observer_reaches_the_body_and_uses_the_logged_amount`）。

## 复用（不写第二份）

  · 随机源：`random_ops.effect_rng(actions)`（裁定 R2；**不用** `random` 模块、不读 `actions.rng`）；
  · 伤害分配：`random_ops.split_damage_random`；
  · 卡池随机选取＋放置：`effects_develop_draw_batch` 的 `_pool`／`_rng`／`_place`／`_has_room`
    （`partnership`「随机将 1 个美国精英单位加入支援阵线」已按同一口径接线：**池＝卡池**而非卡组）；
  · 伤害写点：`damage.damage_unit`；词条授予：`inst.granted_keywords`（`facts.effective_attributes`
    的读取方口径）。

## 如实拒绝（逐卡理由见 `REFUSED`）

  · `mass_deployment`／`seaborne_invasion`：需要"总花费／攻击力之和"的**子集约束**选取；
  · `radar_alert`：「与其花费相近」没有口径；
  · `royal_scots`：改的是**全局随机选靶规则**（"始终是随机效果的目标"）；
  · `57th_rifles`／`counterattack`：「随机与 1 个敌方单位战斗」缺**战斗**原语（全仓只有 `combat.attack`）；
  · `77th_guards`：「1 个随机**对战词条**」——「对战词条」集合未登记（既有三层同口径拒绝）。
"""
import re

from effect_registry import build, declare_priority, pattern
import random_ops

# 本层模板的择优顺序（＝定义顺序）；正例在加入前全部是未命中牌
PRIORITY = ('random_mountain_units_by_cost', 'attack_random_enemy_same_lane',
            'repaired_amount_random_enemy_damage', 'deathrattle_random_friendly_scaled_buff',
            'damage_distribute_random_after_prefix')
declare_priority(PRIORITY)

ASSUMPTION = ('随机源＝random_ops.effect_rng（引擎种子源；所有者裁定 R2「同种子可复现」），'
              '不使用 random 模块、不读 actions.rng；候选顺序按卡号/实例名排序保证可复现')

# 已被既有层接走的同簇卡（本层不重复实现）
ALREADY_COVERED = (
    ('169_grenadiers', 'effects_scaling_batch2.enemy_discard_by_unit_filter（敌方使用指令后随机弃）'),
    ('ki44_tojo', 'effects_scaling_batch2.enemy_hand_discard_by_unit_filter（按兵种筛选弃牌）'),
    ('deluge', 'effects_random_target.defense_distribute_random'),
    ('ijn_shinano', 'effects_random_target.damage_distribute_random'),
    ('partnership', 'effects_develop_draw_batch.random_add_elite_to_support'),
    ('retribution_c', 'effects_scaling_batch2.damage_distributed_by_target_attack'),
    ('friendly_fire', 'combat.py 的反制分支（effect_rng 选 misfire_target，combat.py:199-206）'),
)

# 本层**故意不接**的真实牌（逐卡理由）
REFUSED = (
    ('mass_deployment_OLD', '「总花费等同于指挥点槽数的 3 个美国单位」＝子集和约束，无该选取原语'),
    ('seaborne_invasion', '（已由 effects_develop_batch3 接通）原：总攻击力约束＋同句撤退子句'),
    ('radar_alert', '「与其花费相近」没有口径（相近到什么程度未核实）'),
    ('royal_scots', '「始终是随机效果的目标」改的是**全局随机选靶规则**，不是本牌自己的效果'),
    ('57th_rifles', '「随机与 1 个敌方单位战斗」缺**战斗**原语（全仓只有 combat.attack）'),
    ('counterattack', '同上（「使每个友方单位随机与 1 个敌方单位战斗」）'),
    ('77th_guards', '「1 个随机**对战词条**」：该集合未登记（effects_scaling／removal_condition／'
                    'scaling_aura 三层同口径拒绝）'),
)

EFFECT_PREFIXES = ('部署：', '亡计：', '指令：', '抽取：', '揭示：')


def _sentences(text):
    return [part.strip() for part in re.split(r'[。；]', text or '') if part.strip()]


def _body(text):
    return (text or '').strip()


def _strip_prefix(sentence):
    out = sentence.strip()
    changed = True
    while changed:
        changed = False
        for prefix in EFFECT_PREFIXES:
            if out.startswith(prefix):
                out = out[len(prefix):].strip()
                changed = True
    return out


def _require_context(actions_):
    return actions_ is not None and getattr(actions_, 'gs', None) is not None


def _other(side):
    return 'opp' if side == 'self' else 'self'


def _repaired_amount_from_log(gs, inst):
    """本次修复数值：取唯一派发点（`effect_lang._repair` 的 `run`）写下的 `('repaired', side, inst, healed)`。

    为什么读日志而不是等事件带参数：`Event('repaired', side=…, inst=…)` 目前**不带 `amount`**
    （Lead 已记为承接），而 `_repair` 在派发事件前把 `healed` 写进了 `gs.log` 的同一行记录——
    那就是本次事件的权威读数（按实例取**最后一条**，因为事件紧随该行派发）。
    调用方显式传 `amount=` 时以显式值为准（未来的接线不必改本层）。
    """
    if gs is None or inst is None:
        return None
    target_inst = getattr(inst, 'inst', None)
    for row in reversed(getattr(gs, 'log', None) or ()):
        if len(row) >= 4 and row[0] == 'repaired' and row[2] == target_inst:
            return int(row[3])
    return None


# ── 模板 1：随机将花费为 a，b 和 c 的<词条>单位各 1 个加入支援阵线 ─────────
# 正例 `mountain_offensive`；**端到端**（指令经 actions.play_order 打出即结算）。
BY_COST_RE = re.compile(
    r'^随机将花费为 *(?P<costs>[\d，,、和\s]+) *的 *(?P<filter>[^，。；]{1,10}?) *单位 *各 *1 *个'
    r'加入支援阵线。?$')


@pattern('random_mountain_units_by_cost')
def _random_mountain_units_by_cost(actions, side, text, card_id):
    """「随机将花费为 a，b 和 c 的<词条>单位各 1 个加入支援阵线。」→ 逐花费随机取 1 张放入支援阵线。

    卡池筛选复用 `effects_develop_draw_batch._pool`（与 `partnership` 同一口径：池＝**卡池**中
    collectible 的卡，不是卡组）；词条筛选用 `keywords.attribute_for_word`（认不出来就拒绝）。
    """
    match = BY_COST_RE.match(_body(text))
    if match is None:
        return None
    costs = [int(n) for n in re.findall(r'\d+', match.group('costs'))]
    if not costs or len(set(costs)) != len(costs):
        return None
    import keywords
    attribute = keywords.attribute_for_word(match.group('filter').strip())
    if attribute is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        import effects_develop_draw_batch as develop
        if not _require_context(actions_):
            return {'ok': False, 'reason': '缺少对局上下文，无法放置单位', 'assumption': ASSUMPTION}
        gs = actions_.gs
        player = gs.players[side_]
        rng = develop._rng(actions_)
        placed, shortfall = [], []
        for cost in costs:
            spec = {'types': develop.UNIT_TYPES, 'factions': (), 'rarity': None,
                    'cost_le': None, 'cost_eq': cost}
            pool = [card for card in develop._pool(gs.facts, spec)
                    if attribute in (gs.facts.raw_attributes.get(card) or [])]
            if not pool:
                shortfall.append({'cost': cost, 'reason': '卡池里没有满足条件的卡'})
                continue
            if not develop._has_room(player, 'support', 1):
                shortfall.append({'cost': cost, 'reason': '支援阵线没有空位'})
                continue
            picked = rng.choose(pool)
            inst = develop._place(actions_, side_, player, picked, 'support')
            if inst is None:                       # pragma: no cover（预检后空位消失）
                shortfall.append({'cost': cost, 'reason': '放置失败'})
                continue
            placed.append({'cost': cost, 'card_id': picked, 'inst': inst.inst})
        return {'ok': True, 'placed': placed, 'shortfall': shortfall,
                'costs': costs, 'attribute': attribute, 'pool_basis': 'card_pool',
                'assumption': ASSUMPTION
                + '；池＝卡池（与 random_add_elite_to_support 同口径，非卡组）；'
                  '「各 1 个」按逐花费各取 1 张；同花费多候选时随机取一张'}

    return {'name': 'random_mountain_units_by_cost', 'costs': tuple(costs),
            'attribute': attribute, 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}


# ── 模板 2：本单位攻击时，随机对同一阵线 1 个敌方目标造成 N 点伤害 ────────
# 正例 `463rd_battalion`；触发面＝`event_hooks.on_unit_attacks`（ATTACK_CLAUSE_RE）。
# **缺**：该执行器只对自指文本传 `target=`，本牌正文以「随机对…」开头 ⇒ 拿不到攻击者。
ATTACK_SAME_LANE_RE = re.compile(
    r'^(?:本单位攻击时[，,]\s*|〇+[，,]\s*)'
    r'随机对同一阵线 *1 *个敌方目标造成 *(?P<value>\d+) *点伤害。?$')


@pattern('attack_random_enemy_same_lane')
def _attack_random_enemy_same_lane(actions, side, text, card_id):
    """「本单位攻击时，随机对同一阵线 1 个敌方目标造成 N 点伤害。」"""
    match = ATTACK_SAME_LANE_RE.match(_body(text))
    if match is None:
        return None
    value = int(match.group('value'))

    def run(actions_, side_, target=None, **_ignored):
        from damage import damage_unit
        if not _require_context(actions_):
            return {'ok': False, 'reason': '缺少对局上下文，无法结算伤害', 'assumption': ASSUMPTION}
        if target is None or getattr(target, 'inst', None) is None:
            return {'ok': False, 'assumption': ASSUMPTION,
                    'reason': '需要攻击者实例才能判定「同一阵线」'
                              '（Lead 交接：event_hooks.on_unit_attacks 目前只对自指文本传 target）'}
        zone = getattr(target, 'zone', None)
        pool = sorted([inst for inst in actions_.gs.players[_other(side_)].units_on_board()
                       if inst.zone == zone], key=lambda inst: inst.inst)
        if not pool:
            return {'ok': True, 'hits': [], 'note': '同一阵线没有敌方目标（零改动）',
                    'zone': zone, 'assumption': ASSUMPTION}
        picked = random_ops.effect_rng(actions_).choose(pool)
        dealt = damage_unit(actions_, picked, value, source='攻击时随机同阵线伤害')
        return {'ok': True, 'value': value, 'picked': picked.inst, 'picks': [picked.inst],
                'zone': zone, 'dealt': dealt, 'candidates': [inst.inst for inst in pool],
                'assumption': ASSUMPTION}

    return {'name': 'attack_random_enemy_same_lane', 'value': value, 'run': run,
            'requires_target': True, 'self_instance': True, 'trigger': '本单位攻击时',
            'not_wired': True, 'assumption': ASSUMPTION}


# ── 模板 3：单位被完全修复时，造成等同于修复数值的伤害，随机分配至所有敌方目标 ──
# 正例 `158th_bushmasters`；触发面＝`repaired_observers.RepairedObserverRule`（**泛型**：
# `compile_effect(text)` 后 `run(actions, owner, target=inst)`）⇒ 本模板能被调到，
# 但事件不带修复数值 ⇒ 必须由调用方用 `amount=` 传入（拿不到就拒绝，不猜）。
REPAIRED_AMOUNT_RE = re.compile(
    r'^(?:单位被完全修复时[，,]\s*|〇+[，,]\s*)'
    r'造成等同于修复数值的伤害，随机分配至所有敌方目标。?$')


@pattern('repaired_amount_random_enemy_damage')
def _repaired_amount_random_enemy_damage(actions, side, text, card_id):
    """「单位被完全修复时，造成等同于修复数值的伤害，随机分配至所有敌方目标。」"""
    if REPAIRED_AMOUNT_RE.match(_body(text)) is None:
        return None

    def run(actions_, side_, target=None, amount=None, **_ignored):
        if not _require_context(actions_):
            return {'ok': False, 'reason': '缺少对局上下文，无法分配伤害', 'assumption': ASSUMPTION}
        source = 'amount=' if amount is not None else 'gs.log 的 repaired 行'
        if amount is None:
            amount = _repaired_amount_from_log(actions_.gs, target)
        if amount is None:
            return {'ok': False, 'assumption': ASSUMPTION,
                    'reason': '需要本次事件的修复数值：既没有显式 amount=，也没有可用的 '
                              'repaired 日志行（本模板不猜、不填 0）'}
        if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
            return {'ok': False, 'reason': '修复数值必须是非负整数', 'assumption': ASSUMPTION}
        if not amount:
            return {'ok': True, 'hits': [], 'note': '修复数值为 0，无需分配（零改动）',
                    'assumption': ASSUMPTION}
        result = random_ops.split_damage_random(actions_, side_, amount, source='完全修复后随机伤害')
        return dict(result, source_event='repaired', healed=amount, amount_source=source)

    return {'name': 'repaired_amount_random_enemy_damage', 'run': run,
            'requires_target': False, 'needs_event_amount': True, 'trigger': '单位被完全修复时',
            'amount_fallback': 'gs.log 的 repaired 行（effect_lang._repair 写的 healed）',
            'not_wired': False, 'assumption': ASSUMPTION}


# ── 模板 4：亡计：随机使 1 个友方单位获得等同于本单位攻击力的攻击力与防御力 ──
# 正例 `1st_florida`；死亡路径对声明 `self_instance` 的模板传 `target=死亡实例`。
DEATHRATTLE_RANDOM_BUFF_RE = re.compile(
    r'^(?:亡计：)?\s*随机使 *1 *个友方单位获得等同于本单位攻击力的攻击力与防御力。?$')


@pattern('deathrattle_random_friendly_scaled_buff')
def _deathrattle_random_friendly_scaled_buff(actions, side, text, card_id):
    """「亡计：随机使 1 个友方单位获得等同于本单位攻击力的攻击力与防御力。」"""
    if DEATHRATTLE_RANDOM_BUFF_RE.match(_body(text)) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        if not _require_context(actions_):
            return {'ok': False, 'reason': '缺少对局上下文，无法改写面板', 'assumption': ASSUMPTION}
        if target is None or getattr(target, 'inst', None) is None:
            return {'ok': False, 'assumption': ASSUMPTION,
                    'reason': '需要本单位实例才能取「等同于本单位攻击力」的数值'}
        value = target.current_stats(actions_.gs.facts, actions_.gs)['attack']
        pool = sorted([inst for inst in actions_.gs.players[side_].units_on_board()
                       if inst is not target], key=lambda inst: inst.inst)
        if not pool:
            return {'ok': True, 'hits': [], 'note': '没有友方单位（零改动）', 'value': value,
                    'assumption': ASSUMPTION}
        picked = random_ops.effect_rng(actions_).choose(pool)
        picked.attack_delta += value
        picked.defense_delta += value
        return {'ok': True, 'value': value, 'picked': picked.inst, 'picks': [picked.inst],
                'candidates': [inst.inst for inst in pool], 'attack': value, 'defense': value,
                'assumption': ASSUMPTION}

    return {'name': 'deathrattle_random_friendly_scaled_buff', 'run': run,
            'requires_target': True, 'self_instance': True, 'trigger': '亡计',
            'not_wired': True, 'assumption': ASSUMPTION}


# ── 模板 5：<前缀>造成等同于 X 的伤害，随机分配至所有敌方目标 ─────────────
# 正例 `sabae_regiment`（计数源「所有单位数」既有 `damage_distribute_random` 已支持）。
# 本模板**只做前缀容忍**，正文整段委托给既有模板（不写第二份伤害分配）。
DISTRIBUTE_AFTER_PREFIX_RE = re.compile(
    r'^(?:一回合一次[，,]\s*)?'
    r'(?:[^，。]{2,24}?[时后][，,]\s*|〇+[，,]\s*)'
    r'(?P<body>造成等同于[^，。]{1,24}的伤害，随机分配至所有敌方目标)。?$')
_DISTRIBUTE_BODY_RE = re.compile(r'^造成等同于.+?的伤害，随机分配至所有敌方目标。?$')


@pattern('damage_distribute_random_after_prefix')
def _damage_distribute_random_after_prefix(actions, side, text, card_id):
    """「<触发从句>造成等同于 X 的伤害，随机分配至所有敌方目标。」——正文委托既有模板。

    前缀**必须存在**（否则就是既有无前缀形状 `ijn_shinano`，本层让位、不抢它的选中模板）；
    再加一道"整段已被既有模板解释就让位"的保险。
    """
    match = DISTRIBUTE_AFTER_PREFIX_RE.match(_body(text))
    if match is None:
        return None
    body = match.group('body').strip()
    if _DISTRIBUTE_BODY_RE.match(body) is None:
        return None
    if build('damage_distribute_random', None, None, _body(text), None) is not None:
        return None                                  # 无前缀形状已由既有模板完整解释 → 让位
    inner = build('damage_distribute_random', None, None, body + '。', None)
    if inner is None:
        return None                                  # 正文既有模板认不出 → 整条拒绝

    def run(actions_, side_, target=None, **_ignored):
        return dict(inner['run'](actions_, side_),
                    delegated_to='damage_distribute_random', body=body,
                    note='正文整段委托既有 damage_distribute_random（本模板只做前缀容忍）')

    return {'name': 'damage_distribute_random_after_prefix', 'body': body, 'run': run,
            'requires_target': False, 'delegates_to': 'damage_distribute_random',
            'count_source': inner.get('count_source'), 'not_wired': True,
            'assumption': ASSUMPTION
            + '；触发面（「一回合一次，友方洗切卡组时」）全仓没有生产派发点，'
              '需 Lead 接洗切事件后本牌才会真的触发'}
