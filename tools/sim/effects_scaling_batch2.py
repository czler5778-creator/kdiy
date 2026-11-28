r"""「数值缩放／计数／区间」族**余量**批（ITEM-0091，2026-10-16，族批 2：sweep-scaling-family）。

只通过 `effect_registry.pattern` 注册模板，由 `effect_registry.discover()` 自动发现——
**不修改任何既有文件**（含上一批 `effects_scaling_batch.py` 与任何 pin）。

## 为什么是这 6 张（普查口径）

先按 `artifacts/sim/full-pool-20261016/analysis.json` 的 `family=数值缩放/计数/区间`（38 张）
逐卡跑**当前** `compile_all`：余量 22 张；再叠上"牌文含 每有／等同／区间／不小于"的全池扫描
（237 张候选、52 张未命中），逐个查**派发点是否存在**与**计数口径是否已登记**。够条件的只有下面 6 张；
其余按原因逐条记在文末（拒绝同样可核对）。

## 承接的真实牌（逐卡一句；测试逐卡 pin）

  · `convoy_attack`「对 1 个目标造成 0-2 点伤害。」
        → `damage_random_range`（区间均匀含端点；随机源＝引擎 RNG，同种子可复现）
  · `uprising`「对所有单位造成等同于本局对战此前被消灭的波兰单位数的伤害。」
        → `aoe_damage_all_by_dead_count`（计数＝已登记账本 `gs.dead_by_turn`，伤害复用 `aoe_damage_all`）
  · `retribution_c`「使 1 个友方单位造成等同于其攻击力的伤害，随机分配至所有敌方目标。」
        → `damage_distributed_by_target_attack`（"其攻击力"＝`current_stats`；分配复用 `random_ops.split_damage_random`）
  · `15th_engineers`「部署：前线每有 1 个单位，获得 1 个指挥点槽。使所有友方单位获得同等攻击力。」
        → `cp_slot_and_attack_by_frontline_count`（槽位复用 `grant_cp_slot` 的唯一写点，含 `SLOT_HARD_CAP`）
  · `ki44_tojo`「部署：敌方随机弃掉 1 张轰炸机。」
        → `enemy_hand_discard_by_unit_filter`（过滤词复用 `effect_lang._parse_unit_filter`）
  · `169_grenadiers`「敌方使用指令后，其随机弃 1 张牌。」
        → `enemy_discard_after_enemy_order`（派发点＝`event_hooks.on_order_played`；"其"＝打出指令的那一方）

## 单一实现来源（不写第二份口径／写点）

  · 伤害：`damage.damage_unit`；群体伤害：复用既有 `aoe_damage_all`（合成"对所有单位造成 N 点伤害。"再 `build`）。
  · 随机分配：`random_ops.split_damage_random`（既有"逐点随机落点"口径）。
  · 随机源：**优先** `actions.rng`（既有测试注入约定），否则 `random_ops.effect_rng(actions)`
    ——与 `effects_develop_draw_batch` 同一写法；不使用 Python 全局 random。
  · 指挥点槽：复用既有 `grant_cp_slot`（唯一写点，含 `state.SLOT_HARD_CAP`），不自己写 `player.slots`。
  · 兵种／阵营过滤：`effect_lang._parse_unit_filter`（编译期）＋ `effect_lang._filter_ok`（运行期）。
  · 面板值：`facts.Instance.current_stats(facts, gs)`（唯一"攻击力"定义）。
  · 被消灭账本：`gs.dead_by_turn`（`damage.destroy_unit` 是唯一写入点）。
  · 弃牌写点：三步（`hand.remove` ＋ `move_to(DISCARD)` ＋ `discard.append`）＋ Mutation ＋ log，
    与 `effect_lang._enemy_discard`／`effects_zone_modifier_batch` 同一写法（同一份状态迁移形状）。

## 唯一承接者守卫（照抄 `effects_zone_modifier_batch._no_other_template` 的口径）

本层每条模板只在"整段文本上没有**其它**模板命中"时才接手（原文 ∧ 掩码同一判定）。
于是本层必然就是 `compile_effect` 选中的那一条：既不会重复结算，也不会出现"进了计划却不执行"的假接线。
取其它模板构造器抛异常时 fail-closed（当作"有别人"处理，不接手）。

## 明确拒绝／受阻（真实卡；测试逐条断言本层不命中）

  · `110_panzergrenadier`「攻击力不小于 4 的友方陆军造成的伤害 +3。」／`katyusha`「本单位攻击时，
    额外造成 0-1 点伤害。」：消费点是**攻击方加成**（`passives.attacker_bonus` 只收 `damage_bonus_vs`
    的"按目标兵种"规格）与 `attack_program` 的正文表；新规格名不在 `passives.PASSIVE_TEMPLATES` ⇒
    需改共享文件（见交付报告）。
  · `halifax_b_mk_i`／`rush_production`／`57th_rifles`：部署观察者正文，需在 `event_program.BODY_SHAPES`
    增形状；`463rd_battalion` 还缺"攻击时观察者把攻击者当 source 传入"（`event_hooks.ATTACK_CLAUSE` 只传自指 target）。
  · `1st_florida`：亡计正文白名单（`death_clause.DEATH_TEMPLATE_GUARDS`）不放行新模板名。
  · `red_bull`：`turn_flow` 回合开始的自指正则不含"攻击力翻倍" ⇒ 模板即使命中也不会拿到实例。
  · `cannone_da_47`（若友方单位数不大于敌方单位）／`7th_scottish_borderers`（每溢出 1 情报）：
    条件槽 v1 与情报账本都没有这两个谓词。
  · `158th_bushmasters`：`repaired` 事件不带"修复数值"，观察者只拿到实例 ⇒ 无法读量。
  · `110_panzergrenadier` 之外的"每有 1 个X，具有 ±N 攻击力/花费"一簇（12 张，实测名单见报告）：
    已被历史 `attack_delta`／`cost_delta`（`re.search`，历史优先级固定在 `effect_order()` 头部）
    静态承接 ⇒ 本层**无法**抢，需改 effect_lang（共享文件）。
  · `sdf`（计数型光环）／`m6` 类被动：`auras`／`passives` 的规格里 `attack`／`value` 是静止 int，
    承载"值＝计数"要扩契约（m6 已由 `effects_damage_mods_batch` 落地，sdf 仍未）。
  · `mass_deployment`／`mountain_offensive`／`seaborne_invasion`：组合求和型随机生成
    （"总花费等同于指挥点槽数"／"攻击力之和为 6"），组合合法性、随机分布与"无解时怎么办"均无依据。
  · `radar_alert`（"花费相近"无定义）／`friendly_fire`（攻击伤害转移的落点口径）／`royal_scots`
    （"始终是随机效果的目标"）／`sabae_regiment`（洗切观察者＋一回合一次）／`the_tide_turns`
    （需"洗入的海军牌数"）／`sustained_pressure`（回合内行动费累计量）／`panther_a_zimmerit`（行动次数账本）：
    依据或落点未建模（其中 `sustained_pressure`／`tropical_storm` 等已由各自层明确拒绝，本层不重复实现）。
  · `132nd_omsk`／`monastyr`：`对战词条` 集合未登记（哪些 attributes 算、是否含授予词条）。
  · `bypass`「对 1 个总部造成等同于前线所有友方德国坦克花费之和的伤害。」：**"1 个总部"无法作为目标传入**
    （现有 `target` 通道只传单位实例；总部伤害走 `damage_hq(side)`），且"花费之和"的基数无据。
  · `act_on_the_intel`／`infiltrate`：`敌方明牌数`未建模（隐藏信息）。
"""
import re

from actions import Mutation
from damage import damage_unit
from effect_registry import PATTERNS, build, declare_priority, pattern
from facts import DISCARD, FRONTLINE, ON_BOARD

# 结算时机前缀（不是效果本身）；`〇+[，,]` 分支＝统一守卫掩掉触发从句后的形态
PREFIX = r'^(?:部署：|亡计：|指令：|战吼：|〇+[，,]\s*)?'

TARGET_KINDS = ('目标', '单位', '陆军', '空军', '步兵', '坦克', '炮兵', '战斗机', '轰炸机')

PRIORITY = ('damage_random_range', 'aoe_damage_all_by_dead_count',
            'damage_distributed_by_target_attack',
            'cp_slot_and_attack_by_frontline_count',
            'enemy_hand_discard_by_unit_filter', 'enemy_discard_after_enemy_order')

MINE = frozenset(PRIORITY)

RNG_ASSUMPTION = ('随机源＝actions.rng（若注入）否则 random_ops.effect_rng（引擎种子源）；同种子可复现')

# 唯一承接者守卫的重入标记（照抄 effects_zone_modifier_batch 的写法）
_GUARD_DEPTH = []
# 句首掩码头（统一守卫的产物；判定前剥掉，见 `_claimed_by_others`）
MASK_HEAD_RE = re.compile(r'^〇+[，,]\s*')


def _effect_lang():
    import effect_lang
    return effect_lang


def _rng(actions_):
    """随机源：优先测试注入的 `actions.rng`，否则引擎种子源（与 effects_develop_draw_batch 同口径）。"""
    rng = getattr(actions_, 'rng', None)
    if rng is not None:
        return rng
    import random_ops
    return random_ops.effect_rng(actions_)


def _roll_inclusive(actions_, low, high):
    """[low, high] 上的整数：用 `Rng.pick`（唯一公开的"从集合里取一个"原语）＝均匀含端点。

    未核实：官方"0-2 点伤害"的分布（是否均匀、是否含端点）没有条文，这里按均匀含端点实现并写进 assumption。
    """
    rng = _rng(actions_)
    return int(rng.pick(list(range(low, high + 1)), 1)[0])


def _claimed_by_others(text):
    """整段文本上是否有**其它**模板命中（原文 ∧ 掩码同一判定）；重入/异常一律 fail-closed。

    判定前先把**句首掩码头**（统一守卫 `mask_trigger_clauses` 产出的 `〇+[，,]`）剥掉：
    那是守卫的产物、不是牌文内容；否则 `_matches` 对掩码文本再调一次本模板时，
    这里会拿"掩码文本"去问其它模板，得到与原文不一致的答案（实测 169_grenadiers 因此落空）。
    """
    if _GUARD_DEPTH:
        return True
    _GUARD_DEPTH.append(1)
    try:
        lang = _effect_lang()
        probe = MASK_HEAD_RE.sub('', text or '')
        masked = lang.mask_trigger_clauses(probe)
        need = masked != probe
        for name, builder in PATTERNS:
            if name in MINE:
                continue
            try:
                compiled = builder(None, None, probe, None)
            except Exception:                                  # noqa: BLE001 — 其它层构造器异常 ⇒ 不接手
                return True
            if not compiled:
                continue
            if need and builder(None, None, masked, None) is None:
                continue
            return True
        return False
    finally:
        _GUARD_DEPTH.pop()


def _filter_helpers():
    lang = _effect_lang()
    parse_filter = getattr(lang, '_parse_unit_filter', None)
    filter_ok = getattr(lang, '_filter_ok', None)
    if parse_filter is None or filter_ok is None:
        return None
    return parse_filter, filter_ok


def _sole_sentence(text):
    parts = [part.strip() for part in re.split(r'[。；]', text or '') if part.strip()]
    return parts[0] if len(parts) == 1 else None


def _type_spec(kind):
    """兵种词 → spec；'目标'／'单位' 无兵种限定返回 None（＝不筛）。"""
    if kind in ('目标', '单位'):
        return None
    words = getattr(_effect_lang(), 'TYPE_WORDS', None)
    if not words or kind not in words or not words[kind]:
        return None
    return {'types': words[kind], 'faction': None, 'factions': None}


def _target_ok(actions_, target, spec):
    """目标是否在场上且满足兵种限定；校验器不可用返回 None（调用方拒绝）。"""
    if target is None or getattr(target, 'zone', None) not in ON_BOARD:
        return False
    if spec is None:
        return True
    helpers = _filter_helpers()
    if helpers is None:
        return None
    return bool(helpers[1](actions_, target, spec))


def _discard_random_from_hand(actions_, owner_side, count, reason):
    """从 `owner_side` 手牌里随机弃 `count` 张（三步写点 ＋ Mutation ＋ log，与既有弃牌同形状）。"""
    gs = actions_.gs
    player = gs.players[owner_side]
    rng = _rng(actions_)
    picked = []
    candidates = list(player.hand)
    for _ in range(min(count, len(candidates))):
        chosen = rng.choose(candidates)
        candidates.remove(chosen)
        picked.append(chosen)
    for inst in picked:
        player.hand.remove(inst)
        inst.move_to(DISCARD)
        player.discard.append(inst)
        actions_.mutations.append(Mutation(reason, inst, owner=owner_side))
        gs.log.append((reason, owner_side, inst.inst, inst.card_id))
    return picked


# ══════════════════════════════════════════════════════════════════════════
# 模板 1：damage_random_range —— 「对 1 个[兵种]造成 N-M 点伤害。」
# 正例 convoy_attack；反例：固定数值伤害、非数字区间、"0-1"在攻击时从句里（katyusha，本层不接）
# ══════════════════════════════════════════════════════════════════════════
RANGE_DAMAGE_RE = re.compile(
    PREFIX + r'对\s*1\s*个(?P<kind>' + '|'.join(TARGET_KINDS) +
    r')造成\s*(?P<low>\d+)\s*[-–~]\s*(?P<high>\d+)\s*点伤害。?$')

RANGE_ASSUMPTION = ('区间读作 [low, high] 的均匀整数（含端点）——官方分布未核实；'
                    '随机源＝引擎 RNG，同种子可复现；伤害在结算时掷出（非打出时锁定）')


@pattern('damage_random_range')
def _damage_random_range(actions, side, text, card_id):
    """对 1 个（兵种）目标造成区间内均匀随机的伤害（目标由玩家指定）。"""
    sentence = _sole_sentence(text)
    if sentence is None:
        return None
    match = RANGE_DAMAGE_RE.match(sentence)
    if match is None:
        return None
    low, high = int(match.group('low')), int(match.group('high'))
    if low > high:
        return None
    kind = match.group('kind')
    spec = _type_spec(kind)
    if kind not in ('目标', '单位') and spec is None:
        return None
    if _claimed_by_others(sentence):
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文', 'assumption': RANGE_ASSUMPTION}
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标（玩家自选）',
                    'assumption': RANGE_ASSUMPTION}
        ok = _target_ok(actions_, target, spec)
        if ok is None:
            return {'ok': False, 'reason': '兵种过滤校验器不可用，拒绝执行（不猜）',
                    'assumption': RANGE_ASSUMPTION}
        if not ok:
            return {'ok': False, 'reason': '目标不在场上或不满足「%s」' % kind,
                    'assumption': RANGE_ASSUMPTION}
        roll = _roll_inclusive(actions_, low, high)
        actual = damage_unit(actions_, target, roll)
        return {'ok': True, 'roll': roll, 'low': low, 'high': high, 'damage': actual,
                'target': target.inst, 'assumption': RANGE_ASSUMPTION}

    return {'name': 'damage_random_range', 'low': low, 'high': high, 'run': run,
            'requires_target': True, 'player_target': True, 'limit': 1,
            'assumption': RANGE_ASSUMPTION}


# ══════════════════════════════════════════════════════════════════════════
# 模板 2：aoe_damage_all_by_dead_count —— 「对所有单位造成等同于本局对战此前被消灭的<阵营>单位数的伤害。」
# 正例 uprising；计数＝已登记账本 gs.dead_by_turn；伤害复用 aoe_damage_all（双方单位、不含总部）
# ══════════════════════════════════════════════════════════════════════════
DEAD_COUNT_AOE_RE = re.compile(
    PREFIX + r'对所有单位造成等同于本局对战此前被消灭的(?P<faction>[^，。]{1,4}?)单位数的伤害。?$')

DEAD_LEDGER_ASSUMPTION = ('计数＝gs.dead_by_turn（damage.destroy_unit 的唯一写入点）里**本局此前**'
                          '全部已记录的该阵营单位数，含本回合此前被消灭者；账本缺字段时按 0 计'
                          '（"此前"是否含当前结算这一笔，牌文未写，未核实）；'
                          '伤害沿用 aoe_damage_all 的"所有单位＝双方、不含总部"口径')


@pattern('aoe_damage_all_by_dead_count')
def _aoe_damage_all_by_dead_count(actions, side, text, card_id):
    """对所有单位造成等同于"本局此前被消灭的<阵营>单位数"的伤害（数量在结算时数）。"""
    sentence = _sole_sentence(text)
    if sentence is None:
        return None
    match = DEAD_COUNT_AOE_RE.match(sentence)
    if match is None:
        return None
    faction_words = getattr(_effect_lang(), 'FACTION_WORDS', None)
    if not faction_words:
        return None
    faction = faction_words.get(match.group('faction').strip())
    if faction is None:
        return None
    if _claimed_by_others(sentence):
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文', 'assumption': DEAD_LEDGER_ASSUMPTION}
        ledger = getattr(gs, 'dead_by_turn', None) or {}
        count = 0
        for entries in ledger.values():
            for row in entries or ():
                cid = (row or {}).get('card_id')
                if cid and gs.facts.get(cid)['faction'] == faction:
                    count += 1
        base = {'name': 'aoe_damage_all_by_dead_count', 'count': count,
                'faction': faction, 'assumption': DEAD_LEDGER_ASSUMPTION}
        if count <= 0:
            return dict(base, ok=True, damage=0, hits=[],
                        reason='账本里没有该类被消灭单位 ⇒ 零改动')
        plan = build('aoe_damage_all', None, None, '对所有单位造成 %d 点伤害。' % count)
        if plan is None:
            return dict(base, ok=False, reason='群体伤害模板不可用（不猜）')
        result = plan['run'](actions_, side_)
        return dict(base, **dict(result, count=count,
                                 based_on='本局对战此前被消灭的%s单位数' % match.group('faction').strip()))

    return {'name': 'aoe_damage_all_by_dead_count', 'faction': faction, 'run': run,
            'requires_target': False, 'assumption': DEAD_LEDGER_ASSUMPTION}


# ══════════════════════════════════════════════════════════════════════════
# 模板 3：damage_distributed_by_target_attack
#   「使 1 个友方单位造成等同于其攻击力的伤害，随机分配至所有敌方目标。」
# 正例 retribution_c；"其攻击力"＝current_stats；分配复用 random_ops.split_damage_random
# ══════════════════════════════════════════════════════════════════════════
TARGET_ATTACK_DIST_RE = re.compile(
    PREFIX + r'使\s*1\s*个(?P<trel>友方)(?P<tfilter>[^，。]{0,8}?)造成等同于其攻击力的伤害[，,]\s*'
             r'随机分配至所有敌方目标。?$')

ATTACK_DIST_ASSUMPTION = ('"其攻击力"＝该友方单位**结算时**的 current_stats(facts, gs) 攻击力'
                          '（含实例修正与光环）；"随机分配至所有敌方目标"沿用 random_ops 的'
                          '逐点均匀随机落点口径（敌方**场上单位**，不含敌方总部；目标清空后剩余不再生效）')


@pattern('damage_distributed_by_target_attack')
def _damage_distributed_by_target_attack(actions, side, text, card_id):
    """使 1 个（玩家自选）友方单位造成等同于其攻击力的伤害，随机分配至所有敌方目标。"""
    sentence = _sole_sentence(text)
    if sentence is None:
        return None
    match = TARGET_ATTACK_DIST_RE.match(sentence)
    if match is None:
        return None
    tfilter = (match.group('tfilter') or '').strip()
    spec = None
    if tfilter and tfilter != '单位':
        helpers = _filter_helpers()
        if helpers is None:
            return None
        spec = helpers[0](tfilter)
        if spec is None:
            return None
    if _claimed_by_others(sentence):
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文', 'assumption': ATTACK_DIST_ASSUMPTION}
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标（友方单位，玩家自选）',
                    'assumption': ATTACK_DIST_ASSUMPTION}
        if getattr(target, 'owner', None) != side_:
            return {'ok': False, 'reason': '目标不是我方单位', 'assumption': ATTACK_DIST_ASSUMPTION}
        helpers = _filter_helpers()
        if helpers is None:
            return {'ok': False, 'reason': '兵种/阵营过滤校验器不可用，拒绝执行（不猜）',
                    'assumption': ATTACK_DIST_ASSUMPTION}
        if target.zone not in ON_BOARD or not helpers[1](actions_, target, spec or {}):
            return {'ok': False, 'reason': '目标不在场上或不满足「%s」' % (tfilter or '单位'),
                    'assumption': ATTACK_DIST_ASSUMPTION}
        amount = target.current_stats(gs.facts, gs)['attack']
        base = {'name': 'damage_distributed_by_target_attack', 'amount': amount,
                'source_unit': target.inst, 'assumption': ATTACK_DIST_ASSUMPTION}
        if amount <= 0:
            return dict(base, ok=True, damage=0, assigned=0, landed={},
                        reason='攻击力为 0 ⇒ 零改动')
        import random_ops
        result = random_ops.split_damage_random(actions_, side_, amount, source='效果：惩戒')
        return dict(base, **result)

    return {'name': 'damage_distributed_by_target_attack', 'run': run,
            'requires_target': True, 'player_target': True, 'limit': 1,
            'assumption': ATTACK_DIST_ASSUMPTION}


# ══════════════════════════════════════════════════════════════════════════
# 模板 4：cp_slot_and_attack_by_frontline_count
#   「部署：前线每有 1 个单位，获得 1 个指挥点槽。使所有友方单位获得同等攻击力。」
# 正例 15th_engineers；槽位复用 grant_cp_slot（唯一写点）
# ══════════════════════════════════════════════════════════════════════════
FRONTLINE_CP_ATTACK_RE = re.compile(
    PREFIX + r'前线每有\s*1\s*个单位[，,]\s*获得\s*1\s*个指挥点槽。'
             r'使所有友方单位获得同等攻击力。?$')

FRONTLINE_ASSUMPTION = ('计数＝**前线**上双方（牌文无阵营词，沿用"无阵营词＝双方"口径；'
                        '前线是双方之间单一战线，同一时间只允许一方占领）的在场单位数；'
                        '"同等攻击力"读作与本次计数量相同（若受槽位硬上限影响，实际加的槽数另见 slots_added）；'
                        '槽位写入复用 grant_cp_slot（含 state.SLOT_HARD_CAP），不自己写 player.slots')


@pattern('cp_slot_and_attack_by_frontline_count')
def _cp_slot_and_attack_by_frontline_count(actions, side, text, card_id):
    """前线每有 1 个单位：获得 1 个指挥点槽，并使所有友方单位获得同等攻击力。

    两张子句是**同一张牌的同一结算**（"同等攻击力"的先行词就是本句计数量），因此整段锚定、
    不按单句切分；两子句都必须命中才接手（宁缺勿错）。
    """
    sentence = (text or '').strip()
    match = FRONTLINE_CP_ATTACK_RE.match(sentence)
    if match is None:
        return None
    if _claimed_by_others(sentence):
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文', 'assumption': FRONTLINE_ASSUMPTION}
        count = sum(1 for one in ('self', 'opp')
                    for inst in gs.players[one].units_on_board()
                    if inst.zone == FRONTLINE)
        base = {'name': 'cp_slot_and_attack_by_frontline_count', 'count': count,
                'assumption': FRONTLINE_ASSUMPTION}
        if count <= 0:
            return dict(base, ok=True, hits=[], slots=None,
                        reason='前线没有单位 ⇒ 零改动')
        slots = None
        plan = build('grant_cp_slot', None, None, '额外获得 %d 个指挥点槽。' % count)
        if plan is None:
            return dict(base, ok=False, reason='指挥点槽模板不可用（不猜）')
        granted = plan['run'](actions_, side_)
        if isinstance(granted, dict):
            slots = (granted.get('granted') or {}).get(side_)
        hits = []
        for inst in list(gs.players[side_].units_on_board()):
            inst.attack_delta += count
            hits.append(inst.inst)
        if hits:
            actions_.mutations.append(Mutation('buff_scaled', None, value=count,
                                               attack=count, hits=hits,
                                               based_on='前线每有 1 个单位'))
        return dict(base, ok=True, hits=hits, slots=slots, attack=count,
                    slots_added=(slots or {}).get('added'))

    return {'name': 'cp_slot_and_attack_by_frontline_count', 'run': run,
            'requires_target': False, 'assumption': FRONTLINE_ASSUMPTION}


# ══════════════════════════════════════════════════════════════════════════
# 模板 5：enemy_hand_discard_by_unit_filter —— 「[部署：]敌方随机弃掉 N 张<兵种/阵营/词条>。」
# 正例 ki44_tojo（轰炸机）；反例：既有 enemy_discard（无过滤）／enemy_hand_discard_by_cost（带"手牌"与花费）
# ══════════════════════════════════════════════════════════════════════════
ENEMY_DISCARD_FILTERED_RE = re.compile(
    PREFIX + r'敌方随机弃掉?\s*(?P<count>\d+)\s*张(?P<spec>[^，。；]{1,10}?)。?$')

DISCARD_FILTER_ASSUMPTION = ('从**敌方手牌**里随机弃（逐张从合格池里均匀取，同种子可复现）；'
                             '过滤词走 effect_lang._parse_unit_filter／keywords（单一口径）；'
                             '合格牌不足时弃能弃的（shortfall 如实报）；手牌顺序不可观测（未核实）')


@pattern('enemy_hand_discard_by_unit_filter')
def _enemy_hand_discard_by_unit_filter(actions, side, text, card_id):
    """敌方随机弃掉 N 张满足兵种／阵营／词条过滤的手牌。"""
    sentence = _sole_sentence(text)
    if sentence is None:
        return None
    match = ENEMY_DISCARD_FILTERED_RE.match(sentence)
    if match is None:
        return None
    count = int(match.group('count'))
    if count < 1:
        return None
    raw = match.group('spec').strip()
    helpers = _filter_helpers()
    if helpers is None:
        return None
    spec = helpers[0](raw)
    if spec is None:
        attribute = None
        import keywords
        attribute = keywords.attribute_for_word(raw)
        if attribute is None:
            return None
        spec = {'attribute': attribute}
    if _claimed_by_others(sentence):
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文',
                    'assumption': DISCARD_FILTER_ASSUMPTION}
        helpers_ = _filter_helpers()
        if helpers_ is None:
            return {'ok': False, 'reason': '过滤校验器不可用，拒绝执行（不猜）',
                    'assumption': DISCARD_FILTER_ASSUMPTION}
        opponent = 'opp' if side_ == 'self' else 'self'
        if 'attribute' in spec:
            pool = [inst for inst in gs.players[opponent].hand
                    if spec['attribute'] in gs.facts.effective_attributes(inst)]
        else:
            pool = [inst for inst in gs.players[opponent].hand
                    if helpers_[1](actions_, inst, spec)]
        base = {'name': 'enemy_hand_discard_by_unit_filter', 'count': count, 'filter': raw,
                'pool_size': len(pool), 'assumption': DISCARD_FILTER_ASSUMPTION}
        if not pool:
            return dict(base, ok=True, discarded=[], shortfall=count,
                        reason='敌方手牌没有满足过滤的牌 ⇒ 零改动')
        picked = _discard_random_from_hand(actions_, opponent, count, 'enemy_hand_discard_filtered')
        return dict(base, ok=True, discarded=[inst.inst for inst in picked],
                    card_ids=[inst.card_id for inst in picked],
                    shortfall=count - len(picked))

    return {'name': 'enemy_hand_discard_by_unit_filter', 'count': count, 'filter': raw,
            'run': run, 'requires_target': False, 'assumption': DISCARD_FILTER_ASSUMPTION}


# ══════════════════════════════════════════════════════════════════════════
# 模板 6：enemy_discard_after_enemy_order —— 「敌方使用指令后，其随机弃 N 张牌。」
# 正例 169_grenadiers；派发点＝event_hooks.on_order_played（编译整段牌文并按观察者所有者调用）
# "其"＝**打出指令的那一方**＝观察者所有者的对手
# ══════════════════════════════════════════════════════════════════════════
ENEMY_DISCARD_AFTER_ORDER_RE = re.compile(
    r'^(?:(?:敌方使用指令后|〇+)[，,]\s*)?其随机弃\s*(?P<count>\d+)\s*张牌。?$')

AFTER_ORDER_ASSUMPTION = ('触发＝event_hooks.on_order_played（敌方打出指令后广播）；'
                          '"其"读作**打出指令的那一方**（＝观察者所有者的对手），因此弃的是对手手牌；'
                          '随机源＝引擎 RNG（同种子可复现）；手牌顺序不可观测（未核实）')


@pattern('enemy_discard_after_enemy_order')
def _enemy_discard_after_enemy_order(actions, side, text, card_id):
    """敌方使用指令后，其（＝对手）随机弃 N 张牌。"""
    match = ENEMY_DISCARD_AFTER_ORDER_RE.match((text or '').strip())
    if match is None:
        return None
    count = int(match.group('count'))
    if count < 1:
        return None
    if _claimed_by_others(text):
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文',
                    'assumption': AFTER_ORDER_ASSUMPTION}
        opponent = 'opp' if side_ == 'self' else 'self'
        player = gs.players[opponent]
        base = {'name': 'enemy_discard_after_enemy_order', 'count': count,
                'caster': opponent, 'assumption': AFTER_ORDER_ASSUMPTION}
        if not player.hand:
            return dict(base, ok=True, discarded=[], shortfall=count,
                        reason='对手手牌为空 ⇒ 零改动')
        picked = _discard_random_from_hand(actions_, opponent, count, 'enemy_discard_after_order')
        return dict(base, ok=True, discarded=[inst.inst for inst in picked],
                    card_ids=[inst.card_id for inst in picked],
                    shortfall=count - len(picked))

    return {'name': 'enemy_discard_after_enemy_order', 'count': count, 'run': run,
            'requires_target': False, 'assumption': AFTER_ORDER_ASSUMPTION}


# 本层模板在全局择优顺序里的位置：全排在历史 PRIORITY 与既有层声明之后
# （历史 `enemy_discard`／`aoe_damage_all`／`grant_cp_slot` 先手；本层只补它们没接的形状）。
declare_priority(PRIORITY)
