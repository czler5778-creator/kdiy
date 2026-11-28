# -*- coding: utf-8 -*-
r"""「卡组顶／手牌范围」簇批（ITEM-0091，2026-10-17；族批 sweep-decktop-scope）。

族＝**把卡组顶／手牌当作"范围"来读写的牌**：卡组顶的奇偶/兵种/国家判定、从卡组顶按数量移除、
手牌范围（弃掉最左／按花费筛选／全部）与"手牌→卡组顶／卡组顶→手牌"的搬运。
只通过 `effect_registry.pattern` 注册模板，由 `effect_registry.discover()` 按文件名自动发现
——**不修改任何既有文件**。

## 消费者纪律（本层的硬约束，上一批实测的教训）

两条既有执行路径都**只跑 `compile_effect` 选中的那一条模板**：
指令＝`Actions.play_order`（`tools/sim/actions.py`），部署＝`deploy_effects.DeployEffectRule.apply`。
因此本层：

  1. 只接**整句锚定**的形状（`^…$`，一个模板吃下整段牌文）并 `declare_combined`
     ——命中即让 `effect_lang._matches` 丢弃同文本的其它子句命中，避免"历史头模板只结算半句"；
  2. 只用**已有写点**：`player.hq`／`player.deck`／`player.hand`／`player.discard`／
     `inst.move_to`／`instance.cost_delta`／`instance.action_cost_delta`／
     `Deck.draw`／`damage.damage_unit`／`damage.destroy_unit`／`effect_lang._bounce`；
  3. 结算前**整条预检**（牌库不足／手牌为空／目标不合法 ⇒ 零改动拒绝），不产生"做了一半"的状态；
  4. 带 若/如果/否则 的指令在 `play_order` 由 `_UNMODELED_COND_RE` fail-closed
     （白名单 `_CONDITION_AWARE_TEMPLATES` 只有 `double_damage_conditional`）⇒ 本层**不接**含条件从句的牌；
  5. 说不清就 `None`，未核实口径写进 `assumption`；随机一律走引擎 RNG（本层实际不涉及随机）。

## 承接的真实牌（6 张；逐卡一句；测试逐卡 pin ＋ 端到端）

  1. `hq_defense_set_and_remove_deck_top` ——「使友方总部的防御力为 25。从卡组顶移除 10 张牌。」
       · `alpenfestung`（指令；改前**整卡未命中**）
     落点①＝总部防御力**绝对设定**（与 `effects_aura.defense_set` 同一口径：`player.hq = N`）；
     落点②＝牌库顶 N 张进**弃牌堆**（客户端 op `DiscardCardFromDeck`；写点与
     `effects_generate.draw_filtered`／`remove_deck_top_n` 同源）。
  2. `destroy_target_and_remove_deck_top_by_attack` ——「消灭 1 个单位，从卡组顶移除等同于其攻击力的卡牌。」
       · `costly_victory`（指令；改前胜出模板＝`destroy_target` ⇒ 第二句被静默丢掉）
     攻击力在**消灭前**读取（`Instance.current_stats`），先整条预检牌库张数再消灭＋移除。
  3. `return_enemy_hand_and_board_to_deck_top` ——「将敌方手中和场上所有花费不大于 5 的卡牌返回其卡组顶。」
       · `bletchley_park`（指令；改前整卡未命中）
     手牌部分＝`hand.remove` ＋ `deck.insert(0, …)` ＋ `move_to('deck')`；
     场上部分＝`effect_lang._bounce(inst, 'deck_top')`（历史 `put_on_deck_top` 同一写点）。
  4. `discard_leftmost_then_damage_equal_cost` ——「弃掉最左侧手牌。对 1 个单位造成等同于其花费的伤害。」
       · `forward_base`（指令；改前整卡未命中；需要玩家指定目标）
  5. `discard_hand_by_cost_then_draw` ——「弃掉手牌中所有花费不大于 2 的牌，抽 2 张牌。」
       · `special_delivery`（指令；改前胜出模板＝`draw` ⇒ 弃牌子句被静默丢掉）
  6. `discard_all_hand_then_add_named_per_card` ——「弃掉全部手牌。每弃 1 张，将 1 张“T-34 1942”
     加入手牌，使其行动花费为 1。」
       · `iron_victory`（指令；改前胜出模板＝`add_named_to_hand` ⇒ 弃牌子句被静默丢掉）

## 明确拒绝（逐条给原因；测试逐条钉住，见本层 `test_sim_decktop_scope_batch.py` 的 REFUSED）

  · **已由既有实现承担、抢它会打破既有 pin**（`test_sim_effects_hand` 的 POSITIVES 等）：
    `hmas_warramunga`／`women_at_work`／`night_patrol`／`thunderbolt`／`reorganize`／
    `175th_infantry_regiment`／`gordon_highlanders`／`pby_catalina`／`10th_recon`／
    `the_american_guard`／`kurmark_aufklrung`／`surveil`／`mayhem`／`eagle_day`／`scorching_sun`
    （`select_from_hand` 的通道＋后果已接线）；`queens_own`／`grounded`／`hms_belfast`
    （历史 `put_on_deck_top`）；`7th_brigade`（`promote` 观察者＋部署弃牌两句无法整句吃下）。
  · **`jet_prototype`**「部署：移除卡组顶 6 张牌。每有 1 张偶数花费的牌，获得 -1 行动花费。」：
    整句模板可做，但 `declare_combined` 会丢掉 `remove_deck_top_n` 的命中，而
    `tools/sim/test_sim_deck_top_batch.py`（上一批**既有文件**）把该卡冻结为
    "非选中但必须在 `compile_all` 里" ⇒ 接它会打破既有 pin。**需 Lead 同步该 pin 后**再接。
  · **缺消费者（共享文件）**：
    `43_infantry_regiment`「友方回合结束时，若卡组顶是偶数花费的牌，将其抽取。」——回合结束观察者由
    `event_program.BODY_SHAPES` **白名单**规划（`plan_body` 逐片段比对模板名），且"若卡组顶是偶数
    花费的牌"这个条件片段在该规划器里没有表达位；`4th_brigade_nz`——`condition_slot` 没有
    "手牌数小于 N"谓词；`me_bf_109_g_fi`——"从敌方卡组抽 1 张 ＋ 回合结束时弃掉**那一张**"需要
    "抽到的牌"账本与回合结束回收点（`drawn_card_effects` 只做"抽到即触发"）；
    `27_fsiliers`／`4th_guards_rifles`／`14th_brigade_nz`／`do_or_die`／`stz5_katyusha`／
    `jagdpanzer_iv`／`pz_befehlswagen_35t`／`partisans`——触发观察者/事件账本缺失。
  · **无字段依据**：`act_on_the_intel`／`infiltrate`／`orp_orze`／`punish`／`agency_africa`／
    `lysander_pl`／`7th_recon`（"明牌"是隐藏信息，卡池无字段——与本仓各层同一拒绝口径）；
    `1st_san_marco`／`22nd_marines_vet`／`blockade`／`u16`／`uss_fitch`／`uss_archerfish`／
    `lovat_scouts`／`betasom`／`rm_roma`／`atlantic_command`／`hms_belfast`（"海军"＝裁定 R22 的
    **卡名前缀**，不是卡池字段）。
  · **无读取方的常驻/范围**：`finnish_boys`（"手牌无法被弃掉"没有弃牌豁免消费者）／
    `sakura_regiment`（"若友方手牌数小于敌方"的条件面板被动没有消费者）／
    `pzl_p_11`／`big_red_one`／`your_courage`（手牌**花费光环**没有 `auras` 读取方）／
    `royal_scots`（随机目标改道）。
  · **说不清**：`colonial_dreams`（"手牌中单位数最多的玩家"并列口径未核实）／
    `monsoon_rain`（"手中和/或场上"二选一）／`irregular_recruits`（和/或 分配）／
    `seac`（构筑之外）／`uncle_sam`（复制没写落点）／`semper_fi`（转换）／
    `carrier_battle`（"造成 3 点伤害"无目标）／`repel_the_attack`（"若不是最右侧手牌，结束回合"）／
    `flight_to_oblivion`（"随机分配至所有敌方目标"＝`basis.random_distribution`：逐点/分摊细则
    未核实，与本仓"有意拒绝（随机分配细则未核实）"同口径）／复制·转换·引号授予类
    （`covert_operation`／`fog_of_war`／`sherwood_foresters`／`meteor`／`rescue_mission`／
    `pzl_37_o`／`retribution_j`／`ijn_yamato`／`victory_garden`／`way_of_subjects`／`corps_command`）。

## 未核实口径（写进每条返回值的 `assumption`）

  · 「花费」一律读**当前花费**（`Instance.current_cost`＝印刷花费＋实例修正），与"印刷花费"两种
    读法在存在减费时不同，差异未核实；「攻击力」读 `Instance.current_stats`（含实例修正与光环）；
  · "从卡组顶移除"进**弃牌堆**（客户端 op `DiscardCardFromDeck`；所有者裁定 R27 的"移除区"原文
    只针对**单位**，未做推广）；牌库不足所需张数时**整条拒绝、零改动**；
  · "最左侧手牌"＝`player.hand[0]`（与 `the_silent_seventh_vet` 的"最左侧手牌"同一读法）；
  · `bletchley_park` 多张卡入同一牌库顶的**相对顺序**＝先手牌（按手牌顺序）再场上（按阵线顺序），
    逐个 `insert(0, …)` ⇒ 最后处理的在最上面；官方未写明，未核实；
  · `iron_victory` 的"每弃 1 张"＝本次实际弃掉的张数；"使其行动花费为 1"＝
    `action_cost_delta = 1 − operation_cost`（与 `set_cost_zero`／`effects_adjacent_batch` 的
    "行动花费为 N"同一口径）；新加入的牌是**新建实例**（与 `add_named_to_hand` 同口径）。
"""
import re

from actions import Mutation
from damage import damage_unit, destroy_unit
from effect_lang import _bounce
from effect_registry import declare_combined, declare_priority, pattern
from facts import DISCARD, DECK, HAND, HAND_LIMIT, ON_BOARD

TEMPLATES = ('hq_defense_set_and_remove_deck_top',
             'destroy_target_and_remove_deck_top_by_attack',
             'return_enemy_hand_and_board_to_deck_top',
             'discard_leftmost_then_damage_equal_cost',
             'discard_hand_by_cost_then_draw',
             'discard_all_hand_then_add_named_per_card')
declare_priority(TEMPLATES)
# 六条都**整句锚定**（^…$）：命中＝整段牌文已被本层完整解释 ⇒ 声明整句形态，
# 让 `_matches` 丢弃同文本上的子句命中（否则历史头模板会只结算前半句）。
declare_combined(TEMPLATES)

_TAIL = r'[。；]?\s*$'
_QUOTE_RE = re.compile(r'[“”"‘’]')
# 只接"打出即结算"的指令：句首不得有从句/前缀
_HQ_SET_DECK_RE = re.compile(
    r'^使友方总部的防御力为 *(?P<hq>\d+)[。]\s*从卡组顶移除 *(?P<count>\d+) *张牌' + _TAIL)
_DESTROY_TOP_RE = re.compile(
    r'^消灭 *1 *个单位，从卡组顶移除等同于其攻击力的卡牌' + _TAIL)
_ENEMY_RETURN_RE = re.compile(
    r'^将敌方手中和场上所有花费不大于 *(?P<max>\d+) *的卡牌返回其卡组顶' + _TAIL)
_LEFTMOST_DAMAGE_RE = re.compile(
    r'^弃掉最左侧手牌。对 *1 *个单位造成等同于其花费的伤害' + _TAIL)
_DISCARD_COST_DRAW_RE = re.compile(
    r'^弃掉手牌中所有花费不大于 *(?P<max>\d+) *的牌，抽 *(?P<count>\d+) *张牌' + _TAIL)
_DISCARD_ALL_ADD_RE = re.compile(
    r'^弃掉全部手牌。每弃 *1 *张，将 *1 *张[“"](?P<name>[^”"]+)[”"]加入手牌，'
    r'使其行动花费为 *(?P<action>\d+)' + _TAIL)

HQ_ASSUMPTION = (
    '总部防御力＝**绝对设定**（`player.hq = N`，与 effects_aura.defense_set 同口径）；'
    '"从卡组顶移除 N 张牌"＝牌库顶 N 张进**弃牌堆**（客户端 op DiscardCardFromDeck；'
    '所有者裁定 R27 的"移除区"原文只针对单位，未做推广）；牌库不足 N 张时**整条拒绝、零改动**')
DESTROY_TOP_ASSUMPTION = (
    '攻击力在**消灭之前**读取（`Instance.current_stats`，含实例修正与光环）；'
    '先整条预检牌库张数，不足则**零改动拒绝**（不产生"已消灭但没移除"的半截状态）；'
    '移除去向＝弃牌堆（同 DiscardCardFromDeck 口径）')
ENEMY_RETURN_ASSUMPTION = (
    '"花费不大于 N"按**当前花费**（Instance.current_cost）判定；多张入同一牌库顶的相对顺序＝'
    '先手牌（按手牌顺序）再场上（按阵线顺序）逐个 insert(0, …) ⇒ 最后处理的在最上面，官方未写明、'
    '未核实；场上单位离场复用 `effect_lang._bounce`（不排空 leave_board，与历史 put_on_deck_top 同口径）')
SELF_EXCLUDE_NOTE = (
    '；本方手牌范围**排除正在结算的这张指令**（play_order 在结算后才把它移出手牌；'
    '不排除会让 play_order 的 `hand.remove` 抛 ValueError——上一批 redeployment 的实测缺陷）；'
    '排除口径＝与本次命中的牌文逐字相同的手牌实例，同卡多份全部排除（取舍未核实）')
LEFTMOST_ASSUMPTION = (
    '"最左侧手牌"＝`player.hand[0]`（与 the_silent_seventh_vet 的"最左侧手牌"同一读法）；'
    '伤害值＝那张牌的**当前花费**；伤害用既有 `damage.damage_unit` 结算（免疫/重甲/死亡触发同一实现）；'
    '手牌为空或目标不在场上/不是单位时**整条拒绝、零改动**' + SELF_EXCLUDE_NOTE)
DISCARD_COST_DRAW_ASSUMPTION = (
    '"花费不大于 N"按**当前花费**判定；弃牌写点与 `effect_lang._enemy_discard` 同源'
    '（hand.remove ＋ move_to(DISCARD) ＋ discard.append ＋ Mutation）；抽牌复用 `Deck.draw`'
    '（手牌上限 9／疲劳／抽牌事件同一实现）；未接入整局牌库上下文时**整条拒绝、零改动**'
    + SELF_EXCLUDE_NOTE)
DISCARD_ALL_ADD_ASSUMPTION = (
    '"每弃 1 张"＝本次实际弃掉的张数；"使其行动花费为 N"＝`action_cost_delta = N − operation_cost`'
    '（与 set_cost_zero／effects_adjacent_batch 的"行动花费为 N"同一口径）；按卡名取卡池**同名第一张**、'
    '新加入的是**新建实例**（与 add_named_to_hand 同口径，不发抽牌事件）；卡名不在卡池或该卡没有官方'
    '行动花费时**整条拒绝、零改动**' + SELF_EXCLUDE_NOTE)


def _need_gs(actions_):
    if actions_ is None or getattr(actions_, 'gs', None) is None:
        return {'ok': False, 'reason': '缺少对局上下文，无法结算'}
    return None


def _deck_context(actions_):
    deck = getattr(actions_, 'deck', None)
    if deck is None or getattr(deck, 'gs', None) is not getattr(actions_, 'gs', None):
        return None
    return deck


def _norm_text(value):
    return re.sub(r'\s+', '', (value or '').replace('\r', ''))


def _hand_range(actions_, player, own_text):
    """本方的「手牌范围」：**排除正在结算的这张指令**。

    为什么要排除（实测缺陷）：`Actions.play_order` 在**结算之后**才
    `player.hand.remove(inst)`（`actions.py` 的结算尾巴），所以结算这一刻这张指令**仍在手牌里**；
    若"全部手牌／最左侧手牌"的写法把它一并弃掉/洗走，`play_order` 的移除就会抛
    `ValueError: list.remove(x): x not in list`（上一批 `redeployment` 的实测复现）。
    排除口径＝与**本次命中的牌文逐字相同**的手牌实例（同卡多份全部排除——取舍未核实，
    写进 assumption；换来的是"绝不把结算中的那张挪走"）。
    """
    own = _norm_text(own_text)
    if not own:
        return list(player.hand)
    return [inst for inst in player.hand
            if _norm_text(actions_.gs.facts.effective_text(inst)) != own]


def _to_discard(actions_, player, inst, kind, **detail):
    """进弃牌堆的唯一写法（同 `_enemy_discard`／`draw_filtered` 的落点）。"""
    player.discard.append(inst)
    inst.move_to(DISCARD)
    actions_.mutations.append(Mutation(kind, inst, **detail))
    actions_.gs.log.append((kind, inst.owner, inst.inst, inst.card_id))


@pattern('hq_defense_set_and_remove_deck_top')
def _hq_defense_set_and_remove_deck_top(actions, side, text, card_id):
    """「使友方总部的防御力为 N。从卡组顶移除 M 张牌。」（alpenfestung）。"""
    match = _HQ_SET_DECK_RE.match((text or '').strip())
    if match is None:
        return None
    value, count = int(match.group('hq')), int(match.group('count'))

    def run(actions_, side_, target=None, **_ignored):
        missing = _need_gs(actions_)
        if missing is not None:
            return missing
        gs = actions_.gs
        player = gs.players[side_]
        base = {'name': 'hq_defense_set_and_remove_deck_top', 'hq_value': value,
                'count': count, 'destination': DISCARD, 'assumption': HQ_ASSUMPTION}
        if count < 1:
            return dict(base, ok=False, reason='移除张数必须为正')
        if len(player.deck) < count:
            return dict(base, ok=False, removed=[],
                        reason='牌库不足（需要 %d 张，实际 %d 张）：整条拒绝、零改动'
                               % (count, len(player.deck)))
        before_hq = player.hq
        player.hq = value
        top = list(player.deck[:count])
        for inst in top:
            player.deck.remove(inst)
            _to_discard(actions_, player, inst, 'hq_defense_set_and_remove_deck_top',
                        by=side_, zone=DISCARD)
        return dict(base, ok=True, hq={'before': before_hq, 'after': player.hq},
                    removed=[inst.inst for inst in top],
                    card_ids=[inst.card_id for inst in top],
                    deck_size=len(player.deck))

    return {'name': 'hq_defense_set_and_remove_deck_top', 'hq_value': value, 'count': count,
            'run': run, 'requires_target': False, 'assumption': HQ_ASSUMPTION}


@pattern('destroy_target_and_remove_deck_top_by_attack')
def _destroy_target_and_remove_deck_top_by_attack(actions, side, text, card_id):
    """「消灭 1 个单位，从卡组顶移除等同于其攻击力的卡牌。」（costly_victory）。"""
    if _DESTROY_TOP_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        missing = _need_gs(actions_)
        if missing is not None:
            return missing
        gs = actions_.gs
        facts = gs.facts
        player = gs.players[side_]
        base = {'name': 'destroy_target_and_remove_deck_top_by_attack',
                'destination': DISCARD, 'assumption': DESTROY_TOP_ASSUMPTION}
        if target is None:
            return dict(base, ok=False, reason='该效果需要指定目标')
        if not facts.is_unit(target.card_id) or getattr(target, 'zone', None) not in ON_BOARD:
            return dict(base, ok=False, reason='目标不在场上或不是单位：整条拒绝、零改动')
        attack = target.current_stats(facts, gs)['attack']
        if len(player.deck) < attack:
            return dict(base, ok=False, removed=[], attack=attack,
                        reason='牌库不足（需要 %d 张，实际 %d 张）：整条拒绝、零改动'
                               % (attack, len(player.deck)))
        destroyed = destroy_unit(actions_, target, reason='costly_victory')
        top = list(player.deck[:attack])
        for inst in top:
            player.deck.remove(inst)
            # 轮 335：`35th_mountain_rifles`「被从卡组中移除时，改为加入战场」。
            _rejoin = None
            try:
                import residual_family_f as _rff_deck3
                _rejoin = _rff_deck3.on_removed_from_deck(actions_, side_, inst)
            except Exception:                    # noqa: BLE001
                _rejoin = None
            if _rejoin and _rejoin.get('ok'):
                continue
            _to_discard(actions_, player, inst, 'destroy_target_and_remove_deck_top_by_attack',
                        by=side_, zone=DISCARD)
        return dict(base, ok=True, attack=attack, destroyed=destroyed,
                    removed=[inst.inst for inst in top],
                    card_ids=[inst.card_id for inst in top],
                    deck_size=len(player.deck))

    return {'name': 'destroy_target_and_remove_deck_top_by_attack', 'run': run,
            'requires_target': True, 'assumption': DESTROY_TOP_ASSUMPTION}


@pattern('return_enemy_hand_and_board_to_deck_top')
def _return_enemy_hand_and_board_to_deck_top(actions, side, text, card_id):
    """「将敌方手中和场上所有花费不大于 N 的卡牌返回其卡组顶。」（bletchley_park）。"""
    match = _ENEMY_RETURN_RE.match((text or '').strip())
    if match is None:
        return None
    max_cost = int(match.group('max'))

    def run(actions_, side_, target=None, **_ignored):
        missing = _need_gs(actions_)
        if missing is not None:
            return missing
        gs = actions_.gs
        facts = gs.facts
        opponent = 'opp' if side_ == 'self' else 'self'
        player = gs.players[opponent]
        base = {'name': 'return_enemy_hand_and_board_to_deck_top', 'owner': opponent,
                'max_cost': max_cost, 'destination': 'deck_top',
                'assumption': ENEMY_RETURN_ASSUMPTION}
        moved = []
        for inst in list(player.hand):
            if inst.current_cost(facts) > max_cost:
                continue
            player.hand.remove(inst)
            player.deck.insert(0, inst)
            inst.move_to(DECK)
            actions_.mutations.append(Mutation('return_enemy_hand_and_board_to_deck_top', inst,
                                               by=side_, owner=opponent, zone=DECK))
            gs.log.append(('return_enemy_hand_and_board_to_deck_top', side_, inst.inst,
                           inst.card_id, 'hand'))
            moved.append({'inst': inst.inst, 'card_id': inst.card_id, 'from': 'hand'})
        for inst in list(player.units_on_board()):
            if inst.current_cost(facts) > max_cost:
                continue
            bounced = _bounce(actions_, inst, 'deck_top')
            if not bounced.get('ok'):
                continue
            moved.append({'inst': inst.inst, 'card_id': inst.card_id, 'from': inst.zone})
            gs.log.append(('return_enemy_hand_and_board_to_deck_top', side_, inst.inst,
                           inst.card_id, 'board'))
        return dict(base, ok=True, moved=moved, count=len(moved),
                    hand_size=len(player.hand), deck_size=len(player.deck))

    return {'name': 'return_enemy_hand_and_board_to_deck_top', 'max_cost': max_cost,
            'run': run, 'requires_target': False, 'assumption': ENEMY_RETURN_ASSUMPTION}


@pattern('discard_leftmost_then_damage_equal_cost')
def _discard_leftmost_then_damage_equal_cost(actions, side, text, card_id):
    """「弃掉最左侧手牌。对 1 个单位造成等同于其花费的伤害。」（forward_base）。"""
    full = (text or '').strip()
    if _LEFTMOST_DAMAGE_RE.match(full) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        missing = _need_gs(actions_)
        if missing is not None:
            return missing
        gs = actions_.gs
        facts = gs.facts
        player = gs.players[side_]
        base = {'name': 'discard_leftmost_then_damage_equal_cost',
                'assumption': LEFTMOST_ASSUMPTION}
        if target is None:
            return dict(base, ok=False, reason='该效果需要指定目标')
        if not facts.is_unit(target.card_id) or getattr(target, 'zone', None) not in ON_BOARD:
            return dict(base, ok=False, reason='目标不在场上或不是单位：整条拒绝、零改动')
        hand = _hand_range(actions_, player, full)
        if not hand:
            return dict(base, ok=False, discarded=None,
                        reason='手牌为空（结算中的这张之外没有手牌）：整条拒绝、零改动')
        leftmost = hand[0]
        cost = leftmost.current_cost(facts)
        player.hand.remove(leftmost)
        _to_discard(actions_, player, leftmost, 'discard_leftmost_then_damage_equal_cost',
                    by=side_)
        dealt = damage_unit(actions_, target, cost, source='forward_base')
        return dict(base, ok=True, discarded=leftmost.inst, card_id=leftmost.card_id,
                    cost=cost, damage=dealt, target=target.inst,
                    hand_size=len(player.hand))

    return {'name': 'discard_leftmost_then_damage_equal_cost', 'run': run,
            'requires_target': True, 'assumption': LEFTMOST_ASSUMPTION}


@pattern('discard_hand_by_cost_then_draw')
def _discard_hand_by_cost_then_draw(actions, side, text, card_id):
    """「弃掉手牌中所有花费不大于 N 的牌，抽 M 张牌。」（special_delivery）。"""
    full = (text or '').strip()
    match = _DISCARD_COST_DRAW_RE.match(full)
    if match is None:
        return None
    max_cost, count = int(match.group('max')), int(match.group('count'))

    def run(actions_, side_, target=None, **_ignored):
        missing = _need_gs(actions_)
        if missing is not None:
            return missing
        gs = actions_.gs
        facts = gs.facts
        player = gs.players[side_]
        base = {'name': 'discard_hand_by_cost_then_draw', 'max_cost': max_cost,
                'draw_count': count, 'assumption': DISCARD_COST_DRAW_ASSUMPTION}
        deck = _deck_context(actions_)
        if deck is None:
            return dict(base, ok=False, reason='未接入整局牌库上下文，无法按牌文抽牌')
        discarded = [inst for inst in _hand_range(actions_, player, full)
                     if inst.current_cost(facts) <= max_cost]
        for inst in discarded:
            player.hand.remove(inst)
            _to_discard(actions_, player, inst, 'discard_hand_by_cost_then_draw', by=side_)
        drawn = deck.draw(side_, count, actions=actions_)
        return dict(base, ok=True, discarded=[inst.inst for inst in discarded],
                    discarded_cards=[inst.card_id for inst in discarded],
                    drawn=list(drawn['drawn']), draw_count=count,
                    fatigue_damage=drawn['fatigue_damage'], overflow=drawn['overflow'],
                    hand_size=len(player.hand), deck_size=len(player.deck))

    return {'name': 'discard_hand_by_cost_then_draw', 'max_cost': max_cost, 'count': count,
            'run': run, 'requires_target': False, 'assumption': DISCARD_COST_DRAW_ASSUMPTION}


@pattern('discard_all_hand_then_add_named_per_card')
def _discard_all_hand_then_add_named_per_card(actions, side, text, card_id):
    """「弃掉全部手牌。每弃 1 张，将 1 张“X”加入手牌，使其行动花费为 N。」（iron_victory）。"""
    full = (text or '').strip()
    match = _DISCARD_ALL_ADD_RE.match(full)
    if match is None:
        return None
    name = match.group('name').strip()
    action_value = int(match.group('action'))
    if not name:
        return None

    def run(actions_, side_, target=None, **_ignored):
        missing = _need_gs(actions_)
        if missing is not None:
            return missing
        gs = actions_.gs
        facts = gs.facts
        player = gs.players[side_]
        found = [cid for cid, raw in facts.catalog.cards.items() if raw.get('name') == name]
        base = {'name': 'discard_all_hand_then_add_named_per_card', 'card_name': name,
                'action_cost': action_value, 'assumption': DISCARD_ALL_ADD_ASSUMPTION}
        if not found:
            return dict(base, ok=False, added=[], reason='卡池里没有“%s”' % name)
        operation_cost = facts.get(found[0])['operation_cost']
        if type(operation_cost) is not int:
            return dict(base, ok=False, added=[],
                        reason='“%s”没有官方行动花费，无法"使其行动花费为 N"' % name)
        discarded = _hand_range(actions_, player, full)
        if len(discarded) > HAND_LIMIT.value:
            return dict(base, ok=False, added=[], reason='弃牌张数超出常规手牌上限，不猜')
        for inst in discarded:
            player.hand.remove(inst)
            _to_discard(actions_, player, inst, 'discard_all_hand_then_add_named_per_card',
                        by=side_)
        made = []
        for _ in range(len(discarded)):
            inst = gs.new_instance(found[0], side_, HAND)
            inst.action_cost_delta = action_value - operation_cost
            player.hand.append(inst)
            made.append(inst.inst)
            actions_.mutations.append(Mutation('discard_all_hand_then_add_named_per_card',
                                               inst, by=side_, zone=HAND,
                                               action_cost_delta=inst.action_cost_delta))
            gs.log.append(('discard_all_hand_then_add_named_per_card', side_, inst.inst,
                           inst.card_id, inst.action_cost_delta))
        return dict(base, ok=True, discarded=[inst.inst for inst in discarded],
                    added=made, card_id=found[0],
                    action_cost_final=action_value, hand_size=len(player.hand))

    return {'name': 'discard_all_hand_then_add_named_per_card', 'card_name': name,
            'action_cost': action_value, 'run': run, 'requires_target': False,
            'assumption': DISCARD_ALL_ADD_ASSUMPTION}
