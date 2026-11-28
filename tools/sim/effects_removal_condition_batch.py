"""「带条件的消灭/移除」簇（ITEM-0091 族批）：整句锚定 + 既有写点，不新开结算路径。

本层**只写自己**（不改任何既有文件）。普查口径＝`artifacts/sim/full-pool-20261016/analysis.json`
的 `evidence_kind == 'removal_needs_condition'`（22 张）＋ `facts.CardFacts()` 取牌文逐句实测：
其中 **7 张已由既有族批覆盖**（不重复实现）、**4 张本层接通**、**10 张如实拒绝**（`REFUSED`）；
另 1 张（`volunteer_corps`）已由 Lead 在 goal 第 37 批接通（见下「已由 Lead 接通」）。

## 本层接通的四张（都是「能整句解释 + 有既有写点 + 有既有消费点」）
  · `destroy_all_other_damaged`  —— `isu152`「部署：消灭所有其他受伤的单位。」
      受伤判据复用 `effect_lang._qualifier_ok(..., {'qualifier': 'damaged'})`（不写第二份）；
      「所有」无阵营词 ⇒ 按**所有者裁定 R3**（「所有」＝含友方与敌方）作用于双方；
      「其他」＝排除**被部署的本单位**（走 `deploy_effects` 的 `self_instance` 约定，target＝卡本体）；
      写点＝`damage.destroy_unit`（唯一消灭写点）。
  · `destroy_attack_max_and_same_name` —— `overpower`「消灭 1 个攻击力不大于 2 的单位和其他同名单位。」
      目标由玩家选（裸宾语位 ⇒ 所有者裁定 **R19**：不限阵营）；限定词复用 `_qualifier_ok`
      的 `attack_max` 口径；「其他同名单位」＝卡池 `name` 相同的**其余**在场单位（双方，未核实见 assumption）。
      同句两段 ⇒ 声明 `declare_combined`（整句形态，命中即丢弃同文本的子句命中）。
  · `destroy_attacked_this_turn` —— `target_acquired`「消灭 1 个本回合被攻击的单位。」
      条件来自**既有账本** `gs.attacked_by_turn[本回合]`（`combat._record_attacked` 的唯一写入点，
      `suppress_passives`／`effects_suppress_shapes` 已在用）；条件不成立时**零改动**拒绝。
  · `destroy_friendly_tank_then_spawn_higher_cost` —— `upgrade`
      「消灭 1 个友方坦克，随机将 1 个花费高 3 点的相同国家坦克加入同一阵线。」
      同句两段（消灭＋加入）⇒ 整句锚定 + `declare_combined`；**先校验候选池再消灭**（无候选 ⇒ 零改动拒绝）；
      消灭＝`damage.destroy_unit`；加入＝`spawn_ops.spawn_unit`（落回目标原格＝同一阵线）；
      随机＝`random_ops.effect_rng`（引擎种子源；测试注入 `actions.rng` 时优先用它）。

## 已由既有族批覆盖的 7 张（本层**不重复实现**，测试里钉住「本层没吃」）
  `2nd_para_c`（`pincer_ability_marker` 内层 `destroy_damaged_by_self`）、`no_1_commando`／`sissi`／
  `white_guard`（`destroy_damaged_by_self` 被动）、`spearhead`（`destroy_side_unit_and_adjacent_buff_by_count`）、
  `high_altitude_bombing`（`random_destroy_multi`）、`forward_base`（`discard_leftmost_then_damage_equal_cost`）。

## 已由 Lead 接通（本层不再是缺口，故**不在** `REFUSED` 里）
  · `volunteer_corps`「移除 1 个单位，直到回合结束。」——本层原本拒绝的理由是
    `removal_rules.RETURN_TURN_END` **没有生产者**（`turn_flow.end(side)` 从未调用
    `removal_rules.on_turn_end(...)`）。goal 第 37 批 Lead 补上了该生产者（`turn_flow.end`）
    并新增层 `effects_remove_until_turn_end.py`（模板 `remove_target_until_turn_end`）⇒ 本层不再声明它。

## 本批如实拒绝（`REFUSED`，每条都指出缺哪个**共享**能力；需要 Lead 改共享文件，本层不改）
  · `salamander`／`meteor`「本单位攻击后，移除本单位…」——`event_hooks.on_unit_attacked` 的
    `self_ref` 正则只认「本单位攻击后，**升为/本单位/获得/具有/得到**」；这两句逗号后是「移除本单位」，
    于是执行器**不传实例**（`run(actions, side)`），模板拿不到「本单位」只能拒绝。缺：`self_ref`
    词表加「移除」（一行）；`meteor` 还缺「复制加入卡组＋双倍攻防」的写点。
  · `second_front`「移除 1 个德国陆军。下个敌方回合结束时，将其返回并复制。」——返回时机是
    **下个敌方回合结束**（既有规则只有「记录所有者的回合结束」／「下个友方回合开始」），且「并复制」
    需要「返回时再复制一份」的钩子（`removal_rules.return_removed` 里没有）⇒ 拒。
  · `m10_wolverine`「消灭受到本单位伤害的敌方坦克。」——消费点 `suppress_passives.on_damage` 的
    `DESTROY_DAMAGED_RE` 只吃**无筛选词**的「消灭受到本单位（对战）伤害的单位。」；带「敌方坦克」
    的变体在共享文件里，本层无法接（被动不是模板能自己触发的）⇒ 拒。
  · `1st_grenadier_regiment`「消灭对本单位以外的目标造成伤害的敌方单位。」——这是**第三方观察者**
    被动（敌方单位伤害了别人时，摧毁**那个敌方单位**），而唯一伤害时消费点只按**来源自己的牌文**匹配；
    需要「伤害发生时扫描全场此形状」的新消费点（共享）⇒ 拒。
  · `wakamatsu_regiment`「亡计：消灭所有友方“马坦尼考守备队”。」——名字能解析（就是本卡自己，
    `facts.catalog` 里 `name == 马坦尼考守备队` 的卡号＝`wakamatsu_regiment`），但亡计正文必须过
    `death_clause.DEATH_TEMPLATE_GUARDS` **白名单**（共享文件）⇒ 本层模板进不了死亡路径 ⇒ 拒。
  · `monastyr`「消灭所有对战词条数不大于 1 的单位。」——「对战词条」集合**未登记**（哪些 attributes
    算、是否含授予词条），既有 `effects_scaling`／`effects_scaling_batch2`／`effect_lang` 三处
    已把它记为拒绝 ⇒ 拒（不猜）。
  · `on_the_ascent`「消灭并收缴所有攻击力最低的单位。」——「收缴」在 `keywords.UNRESOLVED`（未核实），
    `zone_ops_program.OPAQUE_WORDS` 也把「收缴」列为不碰 ⇒ 整句（消灭**并**收缴）无法完整解释 ⇒ 拒。
  · `depths_of_winter`「移除所有单位。将等量“轻步兵”加入同一阵线。」——第一句可做（`removal_rules.remove_unit`
    唯一写点），但第二句「同一阵线」**没写是哪一方的阵线**（图形 op 里同时有 `DoesSideControlTheFrontline`
    与 `LessEqual_IntInt`，无法判定是「本方前线／双方各自阵线／被移除单位的原位」）⇒ 半编译 ⇒ 拒。
  · `flight_to_oblivion`「移除卡组顶的 1 张空军。造成等同于其攻击力的伤害，随机分配至所有敌方目标。」——
    「卡组顶的 1 张空军」有两种读法（顶牌**若是**空军才移除／从顶部区找 1 张空军），且「其攻击力」
    指哪张牌、跨句绑定 ⇒ 拒（不猜）。

随机：只有 `destroy_friendly_tank_then_spawn_higher_cost` 涉及随机，走引擎种子源
（`random_ops.effect_rng`；测试注入 `actions.rng` 时优先），不使用 Python 全局 `random`。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern
from facts import FRONTLINE, SUPPORT

TEMPLATES = ('destroy_all_other_damaged', 'destroy_attack_max_and_same_name',
             'destroy_attacked_this_turn', 'destroy_friendly_tank_then_spawn_higher_cost')
declare_priority(TEMPLATES)
# 同句两段（「消灭 X 和 其他同名单位」／「消灭 X，随机将 Y 加入同一阵线」）⇒ 整句形态
COMBINED = ('destroy_attack_max_and_same_name', 'destroy_friendly_tank_then_spawn_higher_cost')
declare_combined(COMBINED)

REFUSED = (
    # goal 第 37 批：`volunteer_corps` **已接通**（Lead 补上唯一缺失的生产者：
    # `turn_flow.end` → `removal_rules.on_turn_end`，模板 `remove_target_until_turn_end`）
    ('salamander', '「本单位攻击后，移除本单位，直到下个友方回合开始。」：事件钩子的 self_ref 词表不含「移除」'),
    ('meteor', '「本单位攻击后，移除本单位。将 1 张具有双倍攻击力和防御力的复制加入卡组。」：'
               '攻击后正文形状＋「面板修正型复制」写点都缺'),
    ('second_front', '「下个敌方回合结束」无规则，且「返回时再复制一份」无钩子'),
    ('1st_grenadier_regiment', '「消灭对本单位以外的目标造成伤害的敌方单位。」：需新增「第三方观察者」伤害消费点'),
    ('wakamatsu_regiment', '「亡计：消灭所有友方“马坦尼考守备队”。」：亡计白名单缺「友方具名消灭」条目'),
    ('monastyr', '对战词条集合未登记'),
    ('on_the_ascent', '「收缴」在 `keywords.UNRESOLVED`'),
    ('depths_of_winter', '「将等量“轻步兵”加入**同一阵线**」没写哪一方'),
    ('flight_to_oblivion', '「移除卡组顶的 1 张空军」两种读法，且跨句绑定未建模'),
)

ASSUMPTION_DAMAGED = ('受伤＝`effect_lang._qualifier_ok` 的 damaged 口径（`inst.damage > 0`）；'
                      '「所有」无阵营词 ⇒ 按所有者裁定 R3 作用于双方；「其他」＝排除被部署的本单位')
ASSUMPTION_SAME_NAME = ('目标由玩家选（裸宾语位 ⇒ 所有者裁定 R19 不限阵营）；'
                        '「其他同名单位」＝卡池 `name` 相同的其余在场单位，**双方都算**（未核实）；'
                        '同句两段在同一次结算里依次执行（先目标、后同名）')
ASSUMPTION_ATTACKED = ('「本回合被攻击」＝`gs.attacked_by_turn[当前回合]` 里作为 victim 出现过的单位'
                       '（账本由 `combat._record_attacked` 写入；攻击总部不产生单位 victim）；'
                       '条件不成立时零改动拒绝')
ASSUMPTION_UPGRADE = ('花费用卡池 `cost` 原值（不含实例修正，未核实）；「相同国家」＝卡池 `faction`；'
                      '候选＝该阵营 `cost == 目标 cost + N` 的**坦克**卡，池内空则零改动拒绝；'
                      '落位＝目标被消灭前所在的阵线与格位（「同一阵线」）；随机走引擎种子源')

# ── ① 消灭所有其他受伤的单位（`isu152`）─────────────────────────────
DAMAGED_OTHERS_RE = re.compile(
    r'^(?:部署：|战吼：|〇+[，,]\s*)?消灭 *(?:所有|全体)其他受伤的单位。?$')


@pattern('destroy_all_other_damaged')
def _destroy_all_other_damaged(actions, side, text, card_id):
    if DAMAGED_OTHERS_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        from damage import destroy_unit
        import effect_lang
        gs = _gs(actions_)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法结算'}
        if target is None or getattr(target, 'inst', None) is None:
            return {'ok': False, 'reason': '该效果需要本单位实例（其他＝排除本单位）'}
        victims = []
        for owner in ('self', 'opp'):
            for inst in list(gs.players[owner].units_on_board()):
                if inst.inst == target.inst:
                    continue
                if inst.zone not in (SUPPORT, FRONTLINE):
                    continue
                if not effect_lang._qualifier_ok(actions_, inst, {'qualifier': 'damaged'}):
                    continue
                victims.append(inst)
        hits = []
        for inst in victims:                      # 先收集再消灭：死亡链会改盘面
            if inst.zone not in (SUPPORT, FRONTLINE):
                continue
            hits.append({'target': inst.inst, 'card': inst.card_id,
                         'destroyed': destroy_unit(actions_, inst,
                                                   reason='效果:消灭其他受伤单位')})
        gs.log.append(('destroy_all_other_damaged', side_, target.inst,
                       [row['target'] for row in hits]))
        return {'ok': True, 'destroyed': hits, 'count': len(hits),
                'assumption': ASSUMPTION_DAMAGED}

    return {'name': 'destroy_all_other_damaged', 'run': run,
            'requires_target': False, 'self_instance': True,
            'assumption': ASSUMPTION_DAMAGED}


# ── ② 消灭 1 个攻击力不大于 N 的单位和其他同名单位（`overpower`）──────
ATTACK_MAX_SAME_NAME_RE = re.compile(
    r'^消灭 *(?P<count>\d+) *个攻击力不大于 *(?P<limit>\d+) *的单位和其他同名单位。?$')


@pattern('destroy_attack_max_and_same_name')
def _destroy_attack_max_and_same_name(actions, side, text, card_id):
    match = ATTACK_MAX_SAME_NAME_RE.match((text or '').strip())
    if match is None:
        return None
    if int(match.group('count')) != 1:
        return None                       # 只实现「1 个」（多目标形态未建模 ⇒ 拒绝）
    limit = int(match.group('limit'))

    def run(actions_, side_, target=None, **_ignored):
        from damage import destroy_unit
        import effect_lang
        gs = _gs(actions_)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法结算'}
        if target is None or getattr(target, 'inst', None) is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        if target.zone not in (SUPPORT, FRONTLINE):
            return {'ok': False, 'reason': '目标不在场上'}
        if not effect_lang._qualifier_ok(actions_, target,
                                         {'qualifier': 'attack_max', 'qualifier_value': limit}):
            return {'ok': False, 'reason': '目标攻击力大于 %d（条件不成立）' % limit}
        name = gs.facts.get(target.card_id).get('name')
        others = [inst for owner in ('self', 'opp')
                  for inst in list(gs.players[owner].units_on_board())
                  if inst.inst != target.inst and inst.zone in (SUPPORT, FRONTLINE)
                  and gs.facts.get(inst.card_id).get('name') == name]
        hits = [{'target': target.inst, 'card': target.card_id,
                 'destroyed': destroy_unit(actions_, target, reason='效果:同名清理(目标)')}]
        for inst in others:
            if inst.zone not in (SUPPORT, FRONTLINE):
                continue
            hits.append({'target': inst.inst, 'card': inst.card_id,
                         'destroyed': destroy_unit(actions_, inst, reason='效果:同名清理')})
        gs.log.append(('destroy_attack_max_and_same_name', side_, limit, name,
                       [row['target'] for row in hits]))
        return {'ok': True, 'limit': limit, 'name': name, 'destroyed': hits,
                'count': len(hits), 'assumption': ASSUMPTION_SAME_NAME}

    return {'name': 'destroy_attack_max_and_same_name', 'limit': limit, 'run': run,
            'requires_target': True, 'player_target': True,
            'assumption': ASSUMPTION_SAME_NAME}


# ── ③ 消灭 1 个本回合被攻击的单位（`target_acquired`）────────────────
ATTACKED_THIS_TURN_RE = re.compile(r'^消灭 *(?P<count>\d+) *个本回合被攻击的单位。?$')


@pattern('destroy_attacked_this_turn')
def _destroy_attacked_this_turn(actions, side, text, card_id):
    match = ATTACKED_THIS_TURN_RE.match((text or '').strip())
    if match is None:
        return None
    if int(match.group('count')) != 1:
        return None

    def run(actions_, side_, target=None, **_ignored):
        from damage import destroy_unit
        gs = _gs(actions_)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法结算'}
        if target is None or getattr(target, 'inst', None) is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        if target.zone not in (SUPPORT, FRONTLINE):
            return {'ok': False, 'reason': '目标不在场上'}
        victims = _attacked_this_turn(gs)
        if target.inst not in victims:
            return {'ok': False, 'reason': '目标本回合没有被攻击过（条件不成立）'}
        destroyed = destroy_unit(actions_, target, reason='效果:消灭本回合被攻击的单位')
        gs.log.append(('destroy_attacked_this_turn', side_, target.inst, destroyed))
        return {'ok': True, 'target': target.inst, 'destroyed': destroyed,
                'victims_this_turn': sorted(victims), 'assumption': ASSUMPTION_ATTACKED}

    return {'name': 'destroy_attacked_this_turn', 'run': run,
            'requires_target': True, 'player_target': True,
            'assumption': ASSUMPTION_ATTACKED}


def _attacked_this_turn(gs):
    """本回合作为被攻击方出现过的单位实例 id（账本 `gs.attacked_by_turn`，唯一写入点）。"""
    ledger = getattr(gs, 'attacked_by_turn', None) or {}
    out = set()
    for rows in (ledger.get(gs.turn) or {}).values():
        for row in rows or ():
            victim = row.get('victim')
            if victim is not None:
                out.add(victim)
    return out


# ── ④ 消灭 1 个友方坦克，随机将 1 个花费高 N 点的相同国家坦克加入同一阵线（`upgrade`）──
UPGRADE_RE = re.compile(
    r'^消灭 *(?P<count>\d+) *个友方坦克[，,] *随机将 *(?P<spawn>\d+) *个'
    r'花费高 *(?P<delta>\d+) *点的相同国家坦克加入同一阵线。?$')


@pattern('destroy_friendly_tank_then_spawn_higher_cost')
def _destroy_friendly_tank_then_spawn_higher_cost(actions, side, text, card_id):
    match = UPGRADE_RE.match((text or '').strip())
    if match is None:
        return None
    if int(match.group('count')) != 1 or int(match.group('spawn')) != 1:
        return None                       # 只实现「1 个／1 个」
    delta = int(match.group('delta'))

    def run(actions_, side_, target=None, **_ignored):
        from damage import destroy_unit
        import spawn_ops
        gs = _gs(actions_)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法结算'}
        if target is None or getattr(target, 'inst', None) is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        if target.owner != side_:
            return {'ok': False, 'reason': '目标阵营不符（要求友方）'}
        if target.zone not in (SUPPORT, FRONTLINE):
            return {'ok': False, 'reason': '目标不在场上'}
        row = gs.facts.get(target.card_id)
        if row.get('type') != 'tank':
            return {'ok': False, 'reason': '目标不是坦克'}
        cost = row.get('cost')
        if type(cost) is not int:
            return {'ok': False, 'reason': '目标没有官方花费'}
        # **先算候选池再消灭**：池空 ⇒ 零改动拒绝（不半执行）
        candidates = sorted(
            cid for cid, raw in gs.facts.catalog.cards.items()
            if raw.get('type') == 'tank' and raw.get('faction') == row.get('faction')
            and type(raw.get('cost')) is int and raw.get('cost') == cost + delta)
        if not candidates:
            return {'ok': False,
                    'reason': '卡池里没有花费高 %d 点的%s坦克' % (delta, row.get('faction'))}
        zone = target.zone
        lane = gs.players[target.owner].lane(zone)
        index = lane.index(target)
        picked = _rng(actions_).choose(candidates)
        destroyed = destroy_unit(actions_, target, reason='效果:升级(消灭旧坦克)')
        spawned = spawn_ops.spawn_unit(actions_, side_, picked, zone=zone, index=index)
        gs.log.append(('destroy_friendly_tank_then_spawn_higher_cost', side_, target.inst,
                       picked, destroyed, spawned.get('inst')))
        return {'ok': bool(spawned.get('ok')), 'picked': picked,
                'candidates': candidates, 'delta': delta, 'destroyed': destroyed,
                'spawned': spawned, 'assumption': ASSUMPTION_UPGRADE,
                'rng': 'actions.rng' if getattr(actions_, 'rng', None) is not None
                       else 'random_ops.effect_rng'}

    return {'name': 'destroy_friendly_tank_then_spawn_higher_cost', 'delta': delta, 'run': run,
            'requires_target': True, 'player_target': True,
            'assumption': ASSUMPTION_UPGRADE}


def _gs(actions_):
    gs = getattr(actions_, 'gs', None)
    return gs


def _rng(actions_):
    """随机源：测试注入的 `actions.rng` 优先，否则引擎种子源（裁定 R2，同种子可复现）。"""
    rng = getattr(actions_, 'rng', None)
    if rng is not None:
        return rng
    import random_ops
    return random_ops.effect_rng(actions_)
