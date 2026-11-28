"""**静态规则面**（goal 轮 91）：单位在场即生效的"禁止/覆盖"类规则。

本轮两张（官方 EN 逐字）：
  · `kagoshima_regiment`「HQs cannot gain defense.」⇒ **双方总部都无法获得防御力**；
  · `big_red_one`「Cards in your hand cost 4 kredits.」⇒ **友方手牌**费用固定为 4。

接口：
  · `hq_defense_blocked(gs)` → (bool, 阻断源实例 id 列表)：场上（任一方）有 `kagoshima_regiment` 即阻断；
  · `hand_cost_override(gs, inst)` → int | None：若 `inst` 在手牌、其拥有者场上有 `big_red_one` ⇒ 返回 4。
两者都**只认卡池牌文**（`facts.effective_text`），不猜。
"""
import re

HQ_DEFENSE_BLOCK_TEXT = '双方总部无法获得防御力'
HAND_COST_TEXT = r'友方手牌花费为 *(\d+)'

ASSUMPTION = ('`kagoshima_regiment` 按字面「双方总部」⇒ 对**两方**的总部防御力获取都阻断；'
              '`big_red_one` 按字面「友方手牌花费为 4」⇒ 固定 4（覆盖其它费用修正，且不设下限）')


def _board_instances(gs):
    for side in ('self', 'opp'):
        for unit in gs.players[side].units_on_board():
            yield unit


def hq_defense_blocked(gs):
    """场上是否有「双方总部无法获得防御力」的静态源。"""
    sources = []
    for unit in _board_instances(gs):
        if HQ_DEFENSE_BLOCK_TEXT in (gs.facts.effective_text(unit) or ''):
            sources.append(getattr(unit, 'inst', None))
    return bool(sources), sources


def hand_cost_override(gs, inst):
    """该手牌是否被"友方手牌花费为 N"覆盖 ⇒ 返回 N；不适用返回 None。"""
    if inst is None or getattr(inst, 'zone', None) != 'hand':
        return None
    owner = getattr(inst, 'owner', None)
    if owner is None:
        return None
    for unit in gs.players[owner].units_on_board():
        text = gs.facts.effective_text(unit) or ''
        match = re.search(HAND_COST_TEXT, text)
        if match:
            return int(match.group(1))
    return None


REPAIR_BLOCK_TEXT = '所有单位无法被修复'
DISCARD_BLOCK_TEXT = '友方手牌无法被弃掉'


def repair_blocked(gs):
    """「所有单位无法被修复」（`tottori_regiment`）⇒ 场上任一单位持该文即阻断修复。"""
    sources = []
    for unit in _board_instances(gs):
        if REPAIR_BLOCK_TEXT in (gs.facts.effective_text(unit) or ''):
            sources.append(getattr(unit, 'inst', None))
    return bool(sources), sources


def hand_discard_blocked(gs, side):
    """「友方手牌无法被弃掉」（`finnish_boys`）⇒ 该方场上有该单位时其手牌不可被弃。"""
    sources = []
    for unit in gs.players[side].units_on_board():
        if DISCARD_BLOCK_TEXT in (gs.facts.effective_text(unit) or ''):
            sources.append(getattr(unit, 'inst', None))
    return bool(sources), sources


IGNORE_ARMOR_TEXTS = ('本单位的伤害无视重甲', '伤害无视重甲')


def ignores_heavy_armor(gs, source):
    """「伤害无视重甲」（`stug_iiig`）：**伤害来源**持该文 ⇒ 对战伤害跳过重甲减免。

    依据官方 EN「Damage from this unit ignores Heavy Armor.」——注意：只影响**该单位造成的**伤害，
    不影响它**受到的**伤害（所以必须按"来源"判定，不能按"受害方"）。
    """
    if source is None or gs is None:
        return False
    text = gs.facts.effective_text(source) or ''
    return any(marker in text for marker in IGNORE_ARMOR_TEXTS)


ONE_ORDER_TEXTS = ('每回合，双方只能使用至多 1 张指令', '每回合每位玩家只能使用 1 张指令')


def one_order_per_turn_active(gs):
    """「每回合每位玩家只能使用 1 张指令。」（`60th_cavalry_regiment`）⇒ 场上任一方持有即生效。"""
    sources = []
    for unit in _board_instances(gs):
        text = gs.facts.effective_text(unit) or ''
        if any(marker in text for marker in ONE_ORDER_TEXTS):
            sources.append(getattr(unit, 'inst', None))
    return bool(sources), sources


def orders_played_this_turn(gs, side):
    """该方**本回合**已打出的指令数（按回合号记账，回合号变即自动归零）。"""
    ledger = getattr(gs, 'orders_played_turn', None)
    if ledger is None:
        return 0
    return ledger.get((gs.turn, side), 0)


def note_order_played(gs, side):
    # 轮 280：**手牌被动**（「若在手牌中，友方使用指令时，获得 ±N 花费」）唯一记账点是
    # 「本回合已使用指令数」的同一入口（`play_order` 成功路径都会调用本函数）。
    try:
        import effects_hand_passive as _hp_order
        _hp_order.note(gs, 'friendly_order_played', side)
    except Exception:                                # noqa: BLE001
        pass
    """登记该方本回合打出了一张指令。"""
    ledger = getattr(gs, 'orders_played_turn', None)
    if ledger is None:
        ledger = {}
        gs.orders_played_turn = ledger
    key = (gs.turn, side)
    ledger[key] = ledger.get(key, 0) + 1


# ── 「每回合，敌方使用的第 1 张牌花费翻倍。」（`a6m221_zero`，goal 轮 109）──────────
# 官方 EN：「The first card played by the enemy each turn costs double.」
# 判定：**该牌的拥有者**的对手场上持有该单位 ⇒ 生效；且该方本回合**尚未打出任何牌**。
FIRST_CARD_DOUBLE_TEXTS = ('每回合，敌方使用的第 1 张牌花费翻倍', '敌方使用的第 1 张牌花费翻倍')


def first_card_double_active(gs, owner):
    """该方打出的牌是否被"敌方首张牌双倍费"影响（＝其对手场上有该单位）。"""
    if gs is None or owner is None:
        return False
    enemy = 'opp' if owner == 'self' else 'self'
    for unit in gs.players[enemy].units_on_board():
        text = gs.facts.effective_text(unit) or ''
        if any(marker in text for marker in FIRST_CARD_DOUBLE_TEXTS):
            return True
    return False


def cards_played_this_turn(gs, side):
    """该方**本回合**已打出的牌数（含单位与指令；按回合号记账 ⇒ 换回合自动归零）。"""
    ledger = getattr(gs, 'cards_played_turn', None)
    if ledger is None:
        return 0
    return ledger.get((gs.turn, side), 0)


def note_card_played(gs, side):
    """登记该方本回合打出了一张牌（单位或指令）。"""
    ledger = getattr(gs, 'cards_played_turn', None)
    if ledger is None:
        ledger = {}
        gs.cards_played_turn = ledger
    key = (gs.turn, side)
    ledger[key] = ledger.get(key, 0) + 1


# ── 两张静态规则（goal 轮 110）────────────────────────────────────────────────
# · `m26_pershing`「本单位在前线时，友方总部的防御力无法降为 1 以下。」
#   （EN「While in the frontline, your HQ cannot be reduced below 1 defense.」）
# · `no_3_commando`「攻击力不小于 4 的单位无法攻击。」
#   （EN「Units with 4 or more attack cannot attack.」）
HQ_FLOOR_TEXTS = ('本单位在前线时，友方总部的防御力无法降为 1 以下',
                  '友方总部的防御力无法降为 1 以下')
NO_ATTACK_TEXTS = ('攻击力不小于 4 的单位无法攻击',)


def hq_defense_floor_sources(gs, side):
    """该方总部受「防御力无法降为 1 以下」保护时，返回保护源列表（要求来源在**前线**）。"""
    sources = []
    for unit in gs.players[side].units_on_board():
        if getattr(unit, 'zone', None) != 'frontline':
            continue
        text = gs.facts.effective_text(unit) or ''
        if any(marker in text for marker in HQ_FLOOR_TEXTS):
            sources.append(getattr(unit, 'inst', None))
    return sources


def clamp_hq_damage(gs, side, amount):
    """把对总部的伤害压到"总部至少剩 1 点"；返回 (新伤害, 是否被压, 源列表)。"""
    sources = hq_defense_floor_sources(gs, side)
    if not sources or amount <= 0:
        return amount, False, sources
    player = gs.players[side]
    allowed = max(0, player.hq - 1)
    if amount > allowed:
        return allowed, True, sources
    return amount, False, sources


def unit_cannot_attack(gs, inst):
    """「攻击力不小于 4 的单位无法攻击。」⇒ 该单位当前攻击力 ≥4 时不可攻击。"""
    if inst is None or gs is None:
        return False
    active = False
    for unit in _board_instances(gs):
        text = gs.facts.effective_text(unit) or ''
        if any(marker in text for marker in NO_ATTACK_TEXTS):
            active = True
            break
    if not active:
        return False
    stats = inst.current_stats(gs.facts, gs)
    return int(stats.get('attack') or 0) >= 4


# ── 「无法失去冲击」（`t3485_1945`「无法被抑制或失去冲击。」，goal 轮 111）──────────
# 该卡对"失去冲击"免疫；落点＝`effects_strip_keywords`（剥夺词条的唯一写点）。
CANNOT_LOSE_SHOCK_TEXTS = ('无法被抑制或失去冲击', '无法失去冲击')


# 轮 207：**「无法攻击。」**（`bp43_armored_train`）——本单位完全不能攻击；
# 与「无法攻击敌方总部。」（只禁总部）区别在**有无'敌方总部'后缀**。
CANNOT_ATTACK_PLAIN_RE = re.compile(r'^无法攻击 *。?')


def plain_cannot_attack(gs, inst):
    """该单位自身牌文是否写着「无法攻击。」（整条攻击被禁）。"""
    if inst is None or gs is None:
        return False
    text = (gs.facts.effective_text(inst) or '').replace('\r', ' ').strip()
    first = text.split('。')[0].strip() + '。'
    if '无法攻击敌方总部' in first:
        return False
    return CANNOT_ATTACK_PLAIN_RE.match(first) is not None


# 轮 208：**「友方步兵受到的对战伤害至多为 2。」**（`162nd_regiment`）——常驻群体上限；
# 消费点＝`combat.Combat.attack` 的对战伤害计算（只压对战伤害，不压指令伤害）。
INFANTRY_COMBAT_CAP_RE = re.compile(r'^友方步兵受到的对战伤害至多为 *(?P<n>\d+) *。?')


def friendly_infantry_combat_damage_cap(gs, victim):
    """受害方是**该规则持有方**的步兵时，返回对战伤害上限（否则 None）。"""
    if victim is None or gs is None:
        return None
    if gs.facts.get(victim.card_id).get('type') != 'infantry':
        return None
    owner = getattr(victim, 'owner', None)
    if owner is None:
        return None
    for unit in gs.players[owner].units_on_board():
        text = (gs.facts.effective_text(unit) or '').replace('\r', ' ').strip()
        match = INFANTRY_COMBAT_CAP_RE.match(text)
        if match is not None:
            return int(match.group('n'))
    return None


# 轮 209：**「前线至多有 N 个单位。」**（`black_prince`）——动态阵线容量上限；
# 消费点＝`Actions.deploy`（目标阵线＝前线且该方前线单位数已达标 ⇒ 拒绝部署，零状态改动）。
# 口径假设：牌文未写"友方/敌方" ⇒ 作为**双方各自前线**的上限（仿真里双方前线各自独立）。
FRONTLINE_CAP_RE = re.compile(r'^前线至多有 *(?P<n>\d+) *个单位 *。?')


def frontline_capacity_limit(gs):
    """场上若有「前线至多有 N 个单位」来源，返回最小上限；否则 None。"""
    limits = []
    for unit in _board_instances(gs):
        text = (gs.facts.effective_text(unit) or '').replace('\r', ' ').strip()
        match = FRONTLINE_CAP_RE.match(text)
        if match is not None:
            limits.append(int(match.group('n')))
    return min(limits) if limits else None


# 轮 209：**「每溢出 1 情报，对敌方总部造成 1 点伤害。」**（`7th_scottish_borderers`）
# 所有者裁定（2026-10-19，A＋补充）：「情报溢出」＝ Intel 揭示数**超过敌方尚未明牌卡数**的余量。
# 消费点＝`revealed_intel_bridge.sync_intel`（补看时算出溢出并派发）。
INTEL_OVERFLOW_RE = re.compile(r'^每溢出 *1 *情报 *[，,] *对敌方总部造成 *1 *点伤害 *。?')


def intel_overflow_sources(gs, side):
    """该方场上持有「每溢出 1 情报…」的来源单位（每个来源各触发一次）。"""
    sources = []
    for unit in gs.players[side].units_on_board():
        text = (gs.facts.effective_text(unit) or '').replace('\r', ' ').strip()
        if INTEL_OVERFLOW_RE.match(text) is not None:
            sources.append(unit)
    return sources


def cannot_lose_shock(gs, inst):
    """该单位是否「无法失去冲击」（牌文常驻；含并列续写形）。"""
    if inst is None or gs is None:
        return False
    text = gs.facts.effective_text(inst) or ''
    return any(marker in text for marker in CANNOT_LOSE_SHOCK_TEXTS)


# ── 「本单位被攻击时，在伤害造成前撤退。」（`bm13n_us6`，goal 轮 112）──────────────
# 官方 EN：「Retreat this unit before damage is applied when it is attacked.」
# 落点＝`combat.attack`：扣费/行动之后、**伤害结算之前**撤退并终止本次攻击。
RETREAT_BEFORE_DAMAGE_TEXTS = ('被攻击时，在伤害造成前撤退', '在伤害造成前撤退')


def retreats_before_damage(gs, inst):
    """该单位被攻击时是否"在伤害造成前撤退"（触发型能力，牌文常驻）。"""
    if inst is None or gs is None:
        return False
    text = gs.facts.effective_text(inst) or ''
    return any(marker in text for marker in RETREAT_BEFORE_DAMAGE_TEXTS)

# 轮 201：**静态规则面识别**（供 `effect_lang.trigger_known` 的「静态陈述＝被动/常驻」归类
# 与回执认账共用；只认本模块**确已实现消费者**的面，未实现的不列）。
FACE_CHECKS = (
    ('hq_defense_block', lambda text: HQ_DEFENSE_BLOCK_TEXT in text),
    ('hand_cost_override', lambda text: re.search(HAND_COST_TEXT, text) is not None),
    ('repair_block', lambda text: REPAIR_BLOCK_TEXT in text),
    ('hand_discard_block', lambda text: DISCARD_BLOCK_TEXT in text),
    ('ignore_heavy_armor', lambda text: any(m in text for m in IGNORE_ARMOR_TEXTS)),
    ('one_order_per_turn', lambda text: any(m in text for m in ONE_ORDER_TEXTS)),
    ('first_card_double', lambda text: any(m in text for m in FIRST_CARD_DOUBLE_TEXTS)),
    ('hq_defense_floor', lambda text: any(m in text for m in HQ_FLOOR_TEXTS)),
    ('unit_no_attack', lambda text: any(m in text for m in NO_ATTACK_TEXTS)),
    ('cannot_lose_shock', lambda text: any(m in text for m in CANNOT_LOSE_SHOCK_TEXTS)),
    ('retreat_before_damage', lambda text: any(m in text for m in RETREAT_BEFORE_DAMAGE_TEXTS)),
    # 轮 201：**权限类静态面**（消费者＝`effects_action_permissions` 提供常驻规格、`movement.can` 读取；
    # 三者均有既有测试：`test_sim_action_permissions`）。
    ('allow_suppressed', lambda text: re.match(r'^友方被压制的单位可以行动。?$', text) is not None),
    ('allow_move_attack_self', lambda text: re.match(r'^本单位能在同一回合移动并攻击。?$', text) is not None),
    ('allow_move_attack_group',
     lambda text: re.match(r'^所有友方[^。]{0,8}能在同一回合中?移动并攻击。?$', text) is not None),
    # 轮 202：**效果已接线、只差触发归类**的 5 个面（消费者逐一注明）。
    # `m10_wolverine`：`suppress_passives.on_damage`（`effects_suppress_shapes` 已覆盖「牌文无单位后缀」）。
    ('destroy_damaged_enemy_tank',
     lambda text: re.match(r'^消灭受到本单位伤害的敌方坦克。?$', text) is not None),
    # `raaf_walrus_vet`：`auras.op_cost_delta` 的 left_of_source 槽（`effects_batch_181` 实现）。
    ('left_units_op_cost_aura',
     lambda text: re.match(r'^本单位左侧所有单位具有 *-1 *行动花费 *。?$', text) is not None),
    # `71st_zhytomyr`：`effects_damage_mods_batch` 输出向群体倍率（攻击方群体）。
    ('friendly_filtered_combat_damage_double',
     lambda text: re.match(r'^友方[^，。；]{1,10}单位造成的对战伤害翻倍 *。?$', text) is not None),
    # `67th_baranovichi`：`effects_batch_178` 静态词条光环（`auras` 的 keywords 槽）。
    ('friendly_keyword_aura_alpine',
     lambda text: re.match(r'^友方“[^”]+”具有山地 *。?$', text) is not None),
    # `nara_regiment`：`effects_restriction_batch` 群体「忽略」（消费点 `combat.Combat.attack` 的 face 分支）。
    # 轮 207：`bp43_armored_train`「无法攻击。」（消费点 `combat.Combat.attack`）
    # 轮 208：`162nd_regiment`「友方步兵受到的对战伤害至多为 2。」（消费点 `combat.Combat.attack`）
    ('friendly_infantry_combat_cap',
     lambda text: re.match(r'^友方步兵受到的对战伤害至多为 *\d+ *。?',
                           (text or '').replace('\r', ' ').strip()) is not None),
    # 轮 209：`black_prince`「前线至多有 2 个单位。」（消费点 `Actions.deploy`）
    ('frontline_capacity_limit',
     lambda text: re.match(r'^前线至多有 *\d+ *个单位 *。?',
                           (text or '').replace('\r', ' ').strip()) is not None),
    # 轮 209：`7th_scottish_borderers`「每溢出 1 情报，对敌方总部造成 1 点伤害。」
    ('intel_overflow_damage',
     lambda text: re.match(r'^每溢出 *1 *情报 *[，,] *对敌方总部造成 *1 *点伤害 *。?',
                           (text or '').replace('\r', ' ').strip()) is not None),
    ('cannot_attack_plain',
     lambda text: re.match(r'^无法攻击 *。', (text or '').replace('\r', ' ').strip()) is not None
     and '无法攻击敌方总部' not in (text or '')),
    ('group_lift_cannot_attack_hq',
     lambda text: re.match(r'^所有友方单位忽略 *[“"]? *无法攻击敌方总部 *[”"]? *。?$', text) is not None),
)


def recognized(text):
    """牌文命中的静态规则面（返回面名列表；空列表＝不认识）。"""
    raw = (text or '').replace('\r', ' ')
    return [name for name, check in FACE_CHECKS if check(raw)]
