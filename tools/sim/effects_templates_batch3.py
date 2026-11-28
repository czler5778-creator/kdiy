"""P3 编译批 3（task-12 / worker L）：**unmatched 最短卡**的第三组模板层。

写域：本文件 ＋ `test_effects_templates_batch3.py` ＋ `scratch/r271-workerL.json`；
**不改**任何既有文件／既有测试／pin（共享文件里的派发点全部**已存在或已登记**，本层只补模板）。

## 覆盖的 7 张真实卡（审计 `audit_uncredited.py` ③ 段 unmatched 最短列表）

| 卡号 | 牌文（EN 佐证） | 模板 | 执行路径（本层不改共享文件） |
|---|---|---|---|
| `5th_wilno_brigade` | 部署：将本单位转换为 1 个单位。（Deployment: Convert this unit into target unit.） | `self_convert_to_target_unit` | **既有部署执行器**：模板声明 `player_target`＋`requires_source`，`deploy_effects` 既有分支把玩家选的目标与被部署本体传进来；转化动作**委托** `effects_recursive_ref.plan_self_convert_target`（R59／R49 唯一口径） |
| `t28` | 钳击：本单位被消灭时，返回所有者卡组顶。（Pincer: When this unit is destroyed, put it on top of owner's deck.） | `pincer_self_death_to_owner_deck_top` | run(source=本单位) 真把牌移到所有者牌库顶（`pincer_gated=True` 过门控）；派发需钳击死亡生产者（见 `dispatch_ref`） |
| `type_95_hago` | 双方使用指令时，对其总部造成 1 点伤害。（When an order is given, deal 1 damage to the HQ of the player giving the order.） | `bilateral_order_hq_damage` | run(played_side=…) 真对**出令方**总部造成 1 点（`damage.damage_hq`）；`event_hooks.on_order_played` 现有正则只认「友方/敌方使用指令时」⇒ 需 Lead 加「双方」一支并把 `played_side` 传入 |
| `type_89_chiro` | 总部获得防御力时，改为受到等量伤害。（When a HQ gains defense, it takes that much damage instead.） | `hq_defense_gain_to_self_damage` | run(side, amount) 真对**获得防御力的那一方**总部造成等量伤害；"改为"（取消原增益）需**增益前拦截点**，现只有事后派发点 `event_hooks.on_hq_defense_gained` |
| `4th_guards_rifles` | 若在手牌中，敌方每抽 1 张牌，获得 -1 花费。（If in your hand, reduce cost by 1 each time the enemy draws a card.） | `in_hand_cost_delta_per_enemy_draw` | run(source=手牌本体, drawn=N) 真改 `source.cost_delta`；派发需 `event_hooks.on_cards_drawn` 扫手牌并登记模板名（现只扫场上＋按名表） |
| `pz_befehlswagen_35t` | 友方占领前线时，若本单位在手中，将其加入前线。（If this unit is in hand, add it to the frontline when you take it.） | `hand_self_to_frontline_on_claim` | run(source=本单位) 真做到"占线＋落位前线"（`claim_frontline`＋`place`）；派发需占领前线事件生产者 |
| `wirbelwind` | 本单位在前线时，敌方空军进入战场时会被压制。（While in frontline, enemy air units enter the battlefield pinned.） | `pin_enemy_air_on_deploy_while_frontline` | run(source=本单位, target=进场的敌方空军) 真压制（`Instance.pin`）；派发需部署观察者＋`dispatch_verified` 白名单登记 |

## 掩码形态（硬要求）

`effect_lang._matches` 会把句首触发/条件从句掩成 `〇+` 后再跑一遍同一模板：**原文命中 ⇒ 掩码后也必须命中**。
本层七条正则都显式接受 `〇+[，,]` 掩码头（有的卡有两段从句 ⇒ 接受多段），测试逐卡用
`effect_lang._matches` 断言原文形态与 `mask_trigger_clauses` 后的形态都能命中。

## 不吞近邻（硬要求）

测试对**全池 1553 张**做改前/改后快照比对：只有这 7 张的选中模板发生变化（None → 本层模板），
其余一张不变（`test_no_neighbour_is_swallowed` 用本层注册前后的 `compile_effect` 逐卡比对）。

## 未核实口径（写进 `assumption`）

  · `t28` 的"返回所有者卡组顶"从**弃牌堆**取出（被消灭后牌在弃牌堆）；若实例仍在场上则先离场；
  · `type_95_hago` 的"其"＝**出令方**（英文 "the player giving the order"）；
  · `type_89_chiro` 只实现"等量伤害"，**不**取消原防御力增益（缺增益前拦截点）；
  · `wirbelwind` 的"会被压制"＝`pin`（与 `suppress_target` 同写点），不额外抑制；
  · `4th_guards_rifles` 的减费无下限（牌文未写"至少为 1"）。
"""
import re

from effect_registry import declare_priority, pattern
from facts import DECK, FRONTLINE, HAND, ON_BOARD, SUPPORT

PRIORITY = ('self_convert_to_target_unit',
            'pincer_self_death_to_owner_deck_top',
            'bilateral_order_hq_damage',
            'hq_defense_gain_to_self_damage',
            'in_hand_cost_delta_per_enemy_draw',
            'hand_self_to_frontline_on_claim',
            'pin_enemy_air_on_deploy_while_frontline')
declare_priority(PRIORITY)

MINE = frozenset(PRIORITY)

MASK = r'〇+[，,]'
# 句首从句（原文或掩码）可重复出现：`若本单位在手中`/`本单位被消灭时`/掩码头
HEAD = r'(?:(?:[^，。]{1,18}?[时后]|若本单位在手中|若在手牌中|若在手中|本单位在前线时|〇+)[，,]\s*)'
AIR_TYPES = ('fighter', 'bomber')

BRIDGE_NOTE = ('本模板让**整卡牌文**可编译；执行点由 `dispatch_ref` 指名的既有模块承担。'
               '直接调用 run 时按下方说明处理（真写状态，不退化为空操作）')


def _other(side):
    return 'opp' if side == 'self' else 'self'


def _is_masked(text):
    """句首从句已被掩成 `〇+，`（掩码形态）时，形状词可能不在文本里。"""
    return re.match(r'^' + MASK, (text or '').strip()) is not None


def _need_gs(actions_):
    if actions_ is None or getattr(actions_, 'gs', None) is None:
        return {'ok': False, 'reason': '缺少对局上下文'}
    return None


def _log(actions_, *row):
    actions_.gs.log.append(row)


def _mut(actions_, kind, inst, **detail):
    from actions import Mutation
    actions_.mutations.append(Mutation(kind, inst, **detail))


# ── ① 5th_wilno_brigade：部署：将本单位转换为 1 个单位（R59）──────────────
SELF_CONVERT_RE = re.compile(r'^(?:部署：)?\s*将本单位转换为 *1 *个单位。?$')


@pattern('self_convert_to_target_unit')
def _self_convert_to_target_unit(actions, side, text, card_id):
    """整卡「部署：将本单位转换为 1 个单位。」→ 委托 R59 计划器（指向任意单位后转化）。"""
    stripped = (text or '').strip()
    if SELF_CONVERT_RE.match(re.sub(r'^' + MASK + r'\s*', '', stripped)) is None:
        return None
    import effects_recursive_ref as recursive
    plan = recursive.plan_self_convert_target(stripped)
    if plan is None:
        return None
    return {'name': 'self_convert_to_target_unit', 'run': plan['run'],
            'requires_target': True, 'player_target': True, 'requires_source': True,
            'dispatch_ref': 'deploy_effects（player_target＋requires_source 既有分支）',
            'basis': 'R59：部署时指向场上任意单位（可含敌方）再转化为该单位；R49：换新实例',
            'assumption': plan['assumption']}


# ── ② t28：钳击：本单位被消灭时，返回所有者卡组顶 ────────────────────────
PINCER_DEATH_TOP_RE = re.compile(
    r'^(?:钳击：)?\s*' + HEAD + r'返回所有者卡组顶。?$')


@pattern('pincer_self_death_to_owner_deck_top')
def _pincer_self_death_to_owner_deck_top(actions, side, text, card_id):
    """钳击＋本单位被消灭时：把本单位放到**所有者**牌库顶。"""
    stripped = (text or '').strip()
    if not stripped.startswith('钳击：') and not stripped.startswith('〇'):
        return None
    if PINCER_DEATH_TOP_RE.match(stripped) is None:
        return None

    def run(actions_, side_, target=None, source=None, **_ignored):
        missing = _need_gs(actions_)
        if missing:
            return missing
        gs = actions_.gs
        me = source if source is not None else target
        base = {'name': 'pincer_self_death_to_owner_deck_top',
                'dispatch_ref': 'pincer 死亡派发（pincer_rules／death 层；本层不接线）',
                'assumption': '「返回所有者卡组顶」＝从弃牌堆（被消灭后）移回所有者牌库顶；'
                              '若实例仍在场上则先离场；不洗切'}
        if me is None:
            return dict(base, ok=False, reason='需要本单位实例（source=被消灭的本单位）')
        owner = getattr(me, 'owner', None)
        player = getattr(gs, 'players', {}).get(owner)
        if player is None:
            return dict(base, ok=False, reason='本单位归属方不明')
        if me in player.deck:
            return dict(base, ok=False, reason='本单位已在牌库（零改动）')
        origin = player.remove_from_board(me)
        if origin is None:
            for zone in (player.discard, player.hand):
                if me in zone:
                    zone.remove(me)
                    origin = 'discard' if zone is player.discard else HAND
                    break
        if origin is None:
            return dict(base, ok=False, reason='本单位不在场上/弃牌堆/手牌（零改动）')
        player.deck.insert(0, me)
        me.move_to(DECK)
        _mut(actions_, 'pincer_self_death_to_owner_deck_top', me, zone=DECK, origin=origin)
        _log(actions_, 'pincer_self_death_to_owner_deck_top', side_, me.inst, me.card_id)
        return dict(base, ok=True, target=me.inst, card_id=me.card_id, origin=origin,
                    deck_size=len(player.deck))

    return {'name': 'pincer_self_death_to_owner_deck_top', 'run': run,
            'requires_target': False, 'self_instance': True, 'pincer_gated': True,
            'dispatch_ref': 'pincer 死亡派发（pincer_rules／death 层；本层不接线）',
            'assumption': '从弃牌堆移回所有者牌库顶（不洗切）；需钳击配对生效'}


# ── ③ type_95_hago：双方使用指令时，对其总部造成 1 点伤害 ─────────────────
BILATERAL_ORDER_DAMAGE_RE = re.compile(
    r'^' + HEAD + r'对其总部造成 *1 *点伤害。?$')


@pattern('bilateral_order_hq_damage')
def _bilateral_order_hq_damage(actions, side, text, card_id):
    """任一方给出指令时，对**出令方**总部造成 1 点伤害。"""
    stripped = (text or '').strip()
    if BILATERAL_ORDER_DAMAGE_RE.match(stripped) is None:
        return None
    # 近邻守卫：`shibata_regiment`「敌方使用指令时，…」已有模板（damage_enemy_hq_on_enemy_order），
    # 本模板只吃「双方」；掩码形态由 `_matches` 的原文优先判定保护（原文不命中即不入候选）。
    if '双方' not in stripped and not _is_masked(stripped):
        return None

    def run(actions_, side_, target=None, played_side=None, **_ignored):
        missing = _need_gs(actions_)
        if missing:
            return missing
        gs = actions_.gs
        from damage import damage_hq
        base = {'name': 'bilateral_order_hq_damage', 'value': 1,
                'dispatch_ref': 'event_hooks.on_order_played（需接受「双方使用指令时」'
                                '并把 played_side 传入）',
                'assumption': '「其」＝给出指令的那一方（英文 the player giving the order）'}
        if played_side not in ('self', 'opp'):
            return dict(base, ok=False, reason='需要 played_side=出令方（否则「其」说不清，零改动）')
        dealt = damage_hq(actions_, played_side, 1, source='使用指令反伤')
        _mut(actions_, 'bilateral_order_hq_damage', None)
        _log(actions_, 'bilateral_order_hq_damage', side_, played_side, dealt)
        return dict(base, ok=True, played_side=played_side, dealt=dealt)

    return {'name': 'bilateral_order_hq_damage', 'value': 1, 'run': run,
            'requires_target': False,
            'dispatch_ref': 'event_hooks.on_order_played（需接受「双方使用指令时」并传 played_side）',
            'assumption': '「其」＝出令方'}


# ── ④ type_89_chiro：总部获得防御力时，改为受到等量伤害 ───────────────────
HQ_GAIN_TO_DAMAGE_RE = re.compile(r'^' + HEAD + r'改为受到等量伤害。?$')


@pattern('hq_defense_gain_to_self_damage')
def _hq_defense_gain_to_self_damage(actions, side, text, card_id):
    """某方总部获得防御力时，改为对该总部造成等量伤害（"改为"的取消增益部分未建模）。"""
    stripped = (text or '').strip()
    if '总部获得防御力' not in stripped and not stripped.startswith('〇'):
        return None
    if HQ_GAIN_TO_DAMAGE_RE.match(stripped) is None:
        return None

    def run(actions_, side_, target=None, amount=None, gained_side=None, **_ignored):
        missing = _need_gs(actions_)
        if missing:
            return missing
        base = {'name': 'hq_defense_gain_to_self_damage',
                'dispatch_ref': 'event_hooks.on_hq_defense_gained（需把该头纳入'
                                'HQ_EVENT_HEADS／HQ_DEFENSE_WATCHERS 并把 amount 传入）',
                'assumption': '只实现"等量伤害"；**不取消**原防御力增益（缺增益前拦截点）；'
                              '默认 side＝获得防御力的一方'}
        if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
            return dict(base, ok=False, reason='需要 amount=本次获得的防御力（正整数，零改动）')
        victim = gained_side if gained_side in ('self', 'opp') else side_
        from damage import damage_hq
        dealt = damage_hq(actions_, victim, amount, source='总部获得防御力改为伤害')
        _mut(actions_, 'hq_defense_gain_to_self_damage', None, value=amount)
        _log(actions_, 'hq_defense_gain_to_self_damage', side_, victim, dealt)
        return dict(base, ok=True, victim=victim, dealt=dealt, value=amount)

    return {'name': 'hq_defense_gain_to_self_damage', 'run': run,
            'requires_target': False, 'needs_event_amount': True,
            'dispatch_ref': 'event_hooks.on_hq_defense_gained（头表扩展＋amount 传入）',
            'assumption': '只实现等量伤害；不取消原增益（缺增益前拦截点）'}


# ── ⑤ 4th_guards_rifles：若在手牌中，敌方每抽 1 张牌，获得 -1 花费 ─────────
IN_HAND_DRAW_COST_RE = re.compile(
    r'^' + HEAD + r'敌方每抽 *1 *张牌[，,]\s*获得 *-1 *花费。?$')


@pattern('in_hand_cost_delta_per_enemy_draw')
def _in_hand_cost_delta_per_enemy_draw(actions, side, text, card_id):
    """在手牌中：敌方每抽 1 张牌，本牌 -1 花费。"""
    stripped = (text or '').strip()
    if '敌方每抽' not in stripped:
        return None
    if IN_HAND_DRAW_COST_RE.match(stripped) is None:
        return None

    def run(actions_, side_, target=None, source=None, drawn=1, **_ignored):
        missing = _need_gs(actions_)
        if missing:
            return missing
        base = {'name': 'in_hand_cost_delta_per_enemy_draw', 'per_draw': -1,
                'dispatch_ref': 'event_hooks.on_cards_drawn（需扫手牌并登记模板名）',
                'assumption': '「若在手牌中」＝效果体在手牌实例上；减费无下限（牌文未写至少为 1）'}
        me = source if source is not None else target
        if me is None:
            return dict(base, ok=False, reason='需要手牌本体实例（source=在手牌中的本单位）')
        if getattr(me, 'zone', None) != HAND or me not in actions_.gs.players[me.owner].hand:
            return dict(base, ok=False, reason='本单位不在手牌（零改动）')
        if isinstance(drawn, bool) or not isinstance(drawn, int) or drawn <= 0:
            return dict(base, ok=False, reason='需要 drawn=本次抽牌张数（正整数，零改动）')
        delta = -drawn
        me.cost_delta += delta
        _mut(actions_, 'in_hand_cost_delta_per_enemy_draw', me, value=delta)
        _log(actions_, 'in_hand_cost_delta_per_enemy_draw', me.owner, me.inst, delta)
        return dict(base, ok=True, source=me.inst, delta=delta, cost_delta=me.cost_delta)

    return {'name': 'in_hand_cost_delta_per_enemy_draw', 'per_draw': -1, 'run': run,
            'requires_target': False,
            'dispatch_ref': 'event_hooks.on_cards_drawn（手牌扫描）',
            'assumption': '减费无下限'}


# ── ⑥ pz_befehlswagen_35t：友方占领前线时，若本单位在手中，将其加入前线 ────
HAND_TO_FRONTLINE_RE = re.compile(r'^' + HEAD + HEAD + r'将其加入前线。?$')


@pattern('hand_self_to_frontline_on_claim')
def _hand_self_to_frontline_on_claim(actions, side, text, card_id):
    """本方占线时：若本单位在手牌，登记占线并把它放到前线。"""
    stripped = (text or '').strip()
    if '将其加入前线' not in stripped:
        return None
    if '占领前线' not in stripped and not _is_masked(stripped):
        return None
    if HAND_TO_FRONTLINE_RE.match(stripped) is None:
        return None

    def run(actions_, side_, target=None, source=None, **_ignored):
        missing = _need_gs(actions_)
        if missing:
            return missing
        gs = actions_.gs
        base = {'name': 'hand_self_to_frontline_on_claim',
                'dispatch_ref': '需要"占领前线事件"生产者（全仓暂无 Event("frontline_claimed")）',
                'assumption': '落位＝claim_frontline（占线）＋place(FRONTLINE)；前线被对方占据时不加入（零改动）'}
        me = source if source is not None else target
        if me is None:
            return dict(base, ok=False, reason='需要本单位实例（source=在手牌中的本单位）')
        player = gs.players[me.owner]
        if me not in player.hand:
            return dict(base, ok=False, reason='本单位不在手牌（零改动）')
        index = next((i for i, cell in enumerate(player.frontline) if cell is None), None)
        if index is None:
            return dict(base, ok=False, reason='前线已满（零改动）')
        ok, why = gs.claim_frontline(me.owner, index)
        if not ok:
            return dict(base, ok=False, reason='无法占线：%s（零改动）' % why)
        player.hand.remove(me)
        slot = player.place(me, FRONTLINE, index)
        if slot is None:                                   # 预检后不可达
            return dict(base, ok=False, reason='前线在置入时已满（零改动）')
        me.deployed_turn = gs.turn
        _mut(actions_, 'hand_self_to_frontline_on_claim', me, zone=FRONTLINE, slot=slot)
        _log(actions_, 'hand_self_to_frontline_on_claim', side_, me.inst, slot)
        return dict(base, ok=True, target=me.inst, slot=slot,
                    claim='已占线' if player.occupied_frontline else '占线标记未落')

    return {'name': 'hand_self_to_frontline_on_claim', 'run': run,
            'requires_target': False,
            'dispatch_ref': '需要"占领前线事件"生产者',
            'assumption': 'claim_frontline＋place；对方占线时零改动'}


# ── ⑦ wirbelwind：本单位在前线时，敌方空军进入战场时会被压制 ──────────────
PIN_ENEMY_AIR_RE = re.compile(
    r'^' + HEAD + r'敌方空军进入战场时会被压制。?$')


@pattern('pin_enemy_air_on_deploy_while_frontline')
def _pin_enemy_air_on_deploy_while_frontline(actions, side, text, card_id):
    """本单位在前线时：进场的敌方空军被压制（pin）。"""
    stripped = (text or '').strip()
    if '敌方空军进入战场时会被压制' not in stripped:
        return None
    if PIN_ENEMY_AIR_RE.match(stripped) is None:
        return None

    def run(actions_, side_, target=None, source=None, **_ignored):
        missing = _need_gs(actions_)
        if missing:
            return missing
        gs = actions_.gs
        base = {'name': 'pin_enemy_air_on_deploy_while_frontline',
                'dispatch_ref': '需要部署观察者（敌方空军进场）＋dispatch_verified 白名单',
                'assumption': '「会被压制」＝pin（与 suppress_target 同写点）；不额外抑制；'
                              '本单位必须在前线'}
        me = source if source is not None else None
        if me is None:
            return dict(base, ok=False, reason='需要本模板来源实例（source=本单位）')
        if getattr(me, 'zone', None) != FRONTLINE:
            return dict(base, ok=False, reason='本单位不在前线（零改动）')
        if target is None:
            return dict(base, ok=False, reason='需要进场的目标（target=敌方空军单位）')
        owner = getattr(target, 'owner', None)
        if owner == me.owner:
            return dict(base, ok=False, reason='目标是友方单位（零改动）')
        card = gs.facts.get(target.card_id)
        if card.get('type') not in AIR_TYPES:
            return dict(base, ok=False, reason='目标不是空军（零改动）')
        if getattr(target, 'suppressed', False):
            return dict(base, ok=False, reason='目标已被压制（零改动）')
        target.pin(gs)
        _mut(actions_, 'pin_enemy_air_on_deploy_while_frontline', target, source=me.inst)
        _log(actions_, 'pin_enemy_air_on_deploy_while_frontline', side_, me.inst, target.inst)
        return dict(base, ok=True, source=me.inst, target=target.inst,
                    pinned=bool(getattr(target, 'suppressed', False)))

    return {'name': 'pin_enemy_air_on_deploy_while_frontline', 'run': run,
            'requires_target': True, 'requires_source': True,
            'dispatch_ref': '需要部署观察者＋dispatch_verified 白名单',
            'assumption': '压制＝pin'}
