# -*- coding: utf-8 -*-
"""「复制」族批（ITEM-0091，2026-10-16；族批 sweep-copy-family）。

本层只接**牌文形状唯一、复制对象与落点都写在牌文里**的复制句，四条模板：

  1. `copy_self_to_support`「（本单位）…时，将 1 个复制加入支援阵线。」
       · `60th_infantry_regiment`「被完全修复时，将 1 个复制加入支援阵线。」
       · `iosef_stalin_ii`「本单位被返回手中时，将 1 个复制加入支援阵线。」
     复制对象＝**触发从句的主语本单位**（自指，`self_instance`）；落点＝所有者支援阵线
     首个空格，写入口径与既有 `effects_hand_consequence.select_hand_copy_into_support`
     完全一致（`gs.new_instance` ＋ `Player.place` ＋ `deployed_turn`＝当前回合）。
     触发观察者（"被完全修复时"／"被返回手中时"）**尚未接线**，欠账如实写在报告里，
     本层不假装已触发（与 goal 第 3 批 `sb2c_helldiver` 的处理同一口径）。

  2. `copy_last_dead_friendly_to_hand`「将上 1 个被消灭的友方单位的复制加入手牌。」
       · `special_reinforcements`（指令，打出即结算 ⇒ 本层编译＋执行都可复现）。
     读取口径＝`copy_ops.dead_this_turn`（死亡账本 `gs.dead_by_turn` 的唯一读取器），
     按回合号**从当前回合向回合 1 回溯**取最近一笔 ⇒ 支持跨回合的"上一个被消灭的"。

  3. `copy_random_hand_order_into_deck`「随机将手牌中的 1 张指令的复制洗入卡组。」
       · `double_strength`（指令）。
     随机源＝`random_ops.effect_rng`（所有者裁定 R2：引擎种子化 RNG、同种子可复现）；
     "洗入卡组"复用 `effect_lang.shuffle_named_into_deck` 的洗切口径（`Deck.rng.shuffle`）。

  4. `draw_one_unit_then_copy_to_hand`「抽 1 张<限定>，将 1 张复制加入手牌。」
       · `parade`「抽 1 张单位，将 1 张复制加入手牌。」
     抽取子句**整段委派**给既有 `draw_filtered`（限定词词表不复制第二份），
     复制对象＝刚抽到的那一张（牌文里唯一可指的先行宾语）。

拒绝（说不清／无依据，一律返回 None，不猜）：
  · `75th_rifle_regiment`「…将 1 个复制加入友方总部相邻处。」——"总部相邻处"未建模
    （与 `effects_spawn` 拒绝 `decisive_defense` 同一理由：HQ 是标量 `player.hq`，不是格位）；
  · `uncle_sam`「随机复制手牌中的 1 张单位。」／`hell_on_wheels`「复制 1 个友方坦克…」
    ——只写"复制"，**没写复制体去哪儿**；
  · `agency_africa`「随机将 1 张敌方明牌的复制加入手牌。」——"明牌"是隐藏信息，未建模；
  · `seac`「抽 1 张**构筑之外**的牌。…」——"构筑之外"在卡池里没有对应字段；
  · `colossus`／`covert_operation`／`fog_of_war`／`meteor`／`sherwood_foresters`／
    `second_front`／`38th_independent`／`qf_40mm_mk_iii`／`rescue_mission`（后者已在
    `actions.resolve_friendly_death_counters` 的反制路径上接线，不走本层）。

约束：本层**不修改任何既有文件**；`declare_priority` 只声明本层自己的四条模板，
**不用** `declare_priority_head`（那会改动既有层的上位顺序，见 effects_copy 同口径）。
"""
import re

from actions import Mutation
from copy_ops import copy_to_hand, dead_this_turn
from effect_registry import build, declare_priority, pattern
from facts import DECK, SUPPORT

declare_priority(('copy_self_to_support',
                  'copy_last_dead_friendly_to_hand',
                  'copy_random_hand_order_into_deck',
                  'draw_one_unit_then_copy_to_hand'))

# 牌文里「复制」的**出口口径**（所有者裁定 PLAYER-018）：复制体是同卡号的全新白板实例，
# 不保留原效果、保留自身效果。三条落点（支援阵线／手牌／卡组）都按此造实例。
COPY_ASSUMPTION = '复制体＝同卡号全新白板实例（PLAYER-018）；"加入"不发 deploy 事件'
# 掩码形态容忍：编译前句首触发从句被 `effect_lang.mask_trigger_clauses` 换成等长 `〇`。
# 前缀**必须仍像触发从句**（以"时/后"收尾）或整段 `〇`——否则「部署：将 1 个复制加入支援阵线。」
# 这种"没有触发从句、复制对象说不清"的写法也会被吃进来（见测试反例）。
TRIGGER_CLAUSE_PREFIX = r'^(?:(?:[^，。]{0,20}[时后])|(?:〇+))[，,]\s*'
SELF_SUPPORT_RE = re.compile(TRIGGER_CLAUSE_PREFIX + r'将 *1 *个复制加入支援阵线。?$')
LAST_DEAD_RE = re.compile(r'^将上 *1 *个被消灭的(?P<who>友方|敌方)单位的复制加入手牌。?$')
RANDOM_HAND_ORDER_RE = re.compile(r'^随机将手牌中的 *1 *张指令的复制洗入卡组。?$')
DRAW_COPY_RE = re.compile(r'^(?P<draw>抽 *\d+ *张[^，,。]{1,16}?)[，,]\s*将 *1 *张复制加入手牌。?$')
SUPPORT_FULL_NOTE = '支援阵线已满，按 select_hand_copy_into_support 同口径不加入（零改动）'


def _last_dead_row(gs, owner):
    """该方**最近一次**被消灭的记录（`dead_by_turn` 按回合自键 ⇒ 从当前回合回溯）。"""
    for turn in range(int(getattr(gs, 'turn', 1)), 0, -1):
        rows = dead_this_turn(gs, side=owner, turn=turn)
        if rows:
            return rows[-1], turn
    return None, None


@pattern('copy_self_to_support')
def _copy_self_to_support(actions, side, text, card_id):
    """「（本单位）…时，将 1 个复制加入支援阵线。」→ 自指复制落支援阵线。"""
    if SELF_SUPPORT_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '需要本单位实例（自指约定）'}
        gs = actions_.gs
        owner = target.owner
        player = gs.players[owner]
        base = {'name': 'copy_self_to_support', 'source': target.inst,
                'card_id': target.card_id, 'zone': SUPPORT}
        if player.free_slots(SUPPORT) <= 0:
            return dict(base, ok=True, made=[], shortfall=1, not_added=1,
                        reason=SUPPORT_FULL_NOTE, assumption=COPY_ASSUMPTION)
        copy = gs.new_instance(target.card_id, owner, SUPPORT)
        slot = player.place(copy, SUPPORT)
        if slot is None:                       # 复核后不可达（上面刚查过 free_slots）
            return dict(base, ok=False, reason='支援阵线在置入时已满，复制失败')
        copy.deployed_turn = gs.turn            # 召唤失调口径（同 select_hand_copy_into_support）
        actions_.mutations.append(Mutation('copy_self_to_support', copy, by=owner,
                                           source=target.inst, zone=SUPPORT, slot=slot))
        gs.log.append(('copy_self_to_support', owner, copy.inst, copy.card_id,
                       target.inst, slot))
        return dict(base, ok=True, made=[copy.inst], copy=copy.inst, slot=slot,
                    shortfall=0, assumption=COPY_ASSUMPTION)

    return {'name': 'copy_self_to_support', 'run': run, 'requires_target': False,
            'self_instance': True, 'subject': '本单位',
            'assumption': COPY_ASSUMPTION}


@pattern('copy_last_dead_friendly_to_hand')
def _copy_last_dead_friendly_to_hand(actions, side, text, card_id):
    """「将上 1 个被消灭的<友方|敌方>单位的复制加入手牌。」→ 最近一笔死亡账本入手。"""
    match = LAST_DEAD_RE.match((text or '').strip())
    if match is None:
        return None
    who = match.group('who')
    assumption = ('"上 1 个被消灭的"＝死亡账本里最近一笔（可按回合回溯，跨回合也成立）；'
                  + COPY_ASSUMPTION)

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        owner = side_ if who == '友方' else ('opp' if side_ == 'self' else 'self')
        row, turn = _last_dead_row(gs, owner)
        base = {'name': 'copy_last_dead_friendly_to_hand', 'filter': {'side': owner},
                'source': None, 'source_turn': turn, 'assumption': assumption}
        if row is None:
            return dict(base, ok=True, made=[], count=0, shortfall=0,
                        reason='本局还没有%s单位被消灭的记录' % ('友方' if who == '友方' else '敌方'))
        result = copy_to_hand(gs, row['card_id'], side_, mutations=actions_.mutations,
                              reason='copy_last_dead')
        out = dict(base, ok=True)
        out.update(result)
        out.update(source=row['inst'], card_id=row['card_id'], count=len(result['made']))
        return out

    return {'name': 'copy_last_dead_friendly_to_hand', 'run': run, 'requires_target': False,
            'side_relative': who, 'count': 1, 'assumption': assumption}


@pattern('copy_random_hand_order_into_deck')
def _copy_random_hand_order_into_deck(actions, side, text, card_id):
    """「随机将手牌中的 1 张指令的复制洗入卡组。」→ 随机取一张手牌指令，复制洗入本方卡组。"""
    if RANDOM_HAND_ORDER_RE.match((text or '').strip()) is None:
        return None
    assumption = ('随机＝本局种子化 RNG（所有者裁定 R2，同种子可复现）；'
                  '"洗入卡组"＝置入牌库后按同一牌库 RNG 整副洗切（与 shuffle_named_into_deck 同口径）；'
                  + COPY_ASSUMPTION)

    def run(actions_, side_, target=None, **_ignored):
        from random_ops import effect_rng
        gs = actions_.gs
        facts = gs.facts
        player = gs.players[side_]
        base = {'name': 'copy_random_hand_order_into_deck', 'assumption': assumption}
        pool = sorted((card for card in player.hand if facts.is_order(card.card_id)),
                      key=lambda card: card.inst)
        if not pool:
            return dict(base, ok=True, made=[], count=0, reason='手牌里没有指令（零改动）')
        chosen = effect_rng(actions_).choose(pool)
        copy = gs.new_instance(chosen.card_id, side_, DECK)
        player.deck.append(copy)
        deck = getattr(actions_, 'deck', None)
        if deck is None or getattr(deck, 'gs', None) is not gs:
            player.deck.remove(copy)
            return dict(base, ok=False, reason='未接入整局牌库上下文，无法按牌文洗切',
                        added_without_shuffle=[])
        player.deck = deck.rng.shuffle(player.deck)
        actions_.mutations.append(Mutation('copy_random_hand_order_into_deck', copy,
                                           by=side_, source=chosen.inst, zone=DECK))
        gs.log.append(('copy_random_hand_order_into_deck', side_, copy.inst,
                       copy.card_id, chosen.inst))
        return dict(base, ok=True, made=[copy.inst], count=1, card_id=copy.card_id,
                    source=chosen.inst, deck_size=len(player.deck))

    return {'name': 'copy_random_hand_order_into_deck', 'run': run, 'requires_target': False,
            'pick': 1, 'filter': {'type': 'order', 'zone': 'hand'}, 'assumption': assumption}


@pattern('draw_one_unit_then_copy_to_hand')
def _draw_one_unit_then_copy_to_hand(actions, side, text, card_id):
    """「抽 1 张<限定>，将 1 张复制加入手牌。」→ 委派 draw_filtered 抽取，再复制那一张。"""
    match = DRAW_COPY_RE.match((text or '').strip())
    if match is None:
        return None
    draw_text = match.group('draw').strip() + '。'
    inner = build('draw_filtered', None, None, draw_text, card_id)
    if inner is None or inner.get('name') != 'draw_filtered':
        return None
    if inner.get('count') != 1:                # 抽多张时"复制哪一张"说不清 ⇒ 整条拒绝
        return None
    assumption = ('先按限定检索抽 1 张（复用 draw_filtered），再为**刚抽到的那张**造 1 份白板'
                  '复制加入手牌；' + COPY_ASSUMPTION)

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        base = {'name': 'draw_one_unit_then_copy_to_hand', 'assumption': assumption}
        plan = build('draw_filtered', actions_, side_, draw_text, None)
        drawn = plan['run'](actions_, side_)
        if not drawn.get('ok'):
            return dict(base, ok=False, reason=drawn.get('reason'), draw=drawn)
        source = gs.find(drawn['drawn'][0])
        if source is None:
            return dict(base, ok=False, reason='抽到的牌无法在状态里定位（不猜）', draw=drawn)
        result = copy_to_hand(gs, source.card_id, side_, mutations=actions_.mutations,
                              reason='copy_drawn')
        out = dict(base, ok=True, drawn=list(drawn['drawn']),
                   source=source.inst, card_id=source.card_id)
        out.update(result)
        out['count'] = len(result['made'])
        return out

    return {'name': 'draw_one_unit_then_copy_to_hand', 'run': run, 'requires_target': False,
            'draw': draw_text, 'count': 1, 'assumption': assumption}
