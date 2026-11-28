# -*- coding: utf-8 -*-
"""「复制」＋「身份改写」族**余量**批（ITEM-0091，2026-10-16；族批 sweep-copy-transform-batch2）。

上一批（`effects_copy_batch`／`effects_transform_batch`）已覆盖的形状一律跳过；本层只接
**形状唯一、写点已存在**的四张：

  1. `copy_unit_onto_owner_deck_top`
       `sherwood_foresters`「部署：将 1 个单位的复制返回其所有者卡组顶。」
       —— 既有 `put_on_deck_top`（`effect_lang`）**显式排除**「的复制」（返回 None），
       所以这是一条真缺口。写点：`gs.new_instance` ＋ `player.deck.insert(0, copy)`
       （卡组顶口径＝`effect_lang._put_deck_top`／`effects_deck_top_batch` 同一条：
       `Deck.draw` 从表头取牌 ⇒ 表头就是"卡组顶"）；**原件留在场上**，只有复制进卡组。
       目标是**任意单位**（牌文"1 个单位"，未写友/敌）⇒ 由玩家选靶；复制进**其所有者**的卡组顶
       （选敌方单位＝把复制塞给对手，按牌文如实执行）。
  2. `remove_unit_copy_two_onto_owner_deck_top`
       `fog_of_war`「移除 1 个单位。将 2 张复制置于所有者卡组顶。」
       —— **同卡两句**，必须原子做（只做第一句＝半编译）：先 `removal_rules.remove_unit`
       （移除区的唯一写点，`RETURN_NEVER`＝牌文没写返回），再按**被移除者的卡号/所有者**
       造 N 份白板复制置于其卡组顶。两句一起由本模板执行 ⇒ 声明 `declare_combined`。
  3. `take_deck_top_covert_and_copy_to_support`
       `covert_operation`「将卡组顶的 1 张隐蔽单位和 1 个复制加入支援阵线。」
       —— 「隐蔽」是已登记词条（`keywords.attribute_for_word('隐蔽') == 'covert'`），
       按**卡组顶向下找第一张**（与 `effects_deck_top_batch.draw_deck_top_filtered` 同一
       未核实口径）取出该实例搬进支援阵线，再为它造 1 份白板复制放进支援阵线；
       **需要 2 个空位**，不足则整条拒绝、零改动（不半放）。
  4. `convert_owner_units_into_target`
       `victory_banners`「指向 1 个单位。将其所有者的所有单位转换为此单位。」
       —— 「此单位」＝被指向的那个单位自己；转换写点**复用** `effects_transform_batch._convert`
       （同卡位换全新实例、旧实例进 `removed`、伤害/增益/计数一律不继承、发 `convert` 事件），
       本层不另写一套转化。目标自身已经是"此单位"⇒ 跳过（`convert_*` 层既有口径），
       其余单位逐个替换；两句一起执行 ⇒ `declare_combined`。

## 明确不接（宁可拒绝，不半编译）

  · `meteor`（攻击后移除 ＋ **双倍面板**的复制入卡组）／`colossus`（随机敌方卡组 3 张指令的复制
    洗入 ＋ 引号授予亡计）／`agency_africa`（敌方明牌）／`uncle_sam`（只写"复制"没写落点）／
    `seac`（构筑之外）／`75th_rifle_regiment`（总部相邻处）／`second_front`（跨回合返回并复制）／
    `retribution_j`（限制写在引号授予里 ⇒ 模板收不到）／`qf_40mm_mk_iii`（条件＋落点未写）／
    `38th_independent`（多子句、复制数未建模）：各缺机制或半句，上一批已逐条记录，本层不接。
  · `jagdpanzer_iv`（随机敌方手牌＝隐藏信息）／`out_with_the_old`（要先触发亡计）／
    `semper_fi`（前 8 张中 4 张要选牌 ＋ 算作海军）／`123s`（"此单位"回指触发主体并继承其效果）／
    `5th_wilno_brigade`（转化后的卡名没写）／`savoia_cavalleria`·`lovat_scouts`·`betasom`·
    `40_royal_marine`（「算作是海军/坦克」＝归属改写，卡池无字段、`effects_deck_top_batch` 已同因拒绝）。

约束：本层**不修改任何既有文件**；`declare_priority`／`declare_combined` 只声明本层自己的四条模板，
**不用** `declare_priority_head`。转化写点与复制体口径全部复用既有实现：
`gs.new_instance`（实例号唯一来源）、`effects_transform_batch._convert`（转化唯一写点）、
`removal_rules.remove_unit`（移除唯一写点）、`player.place`／`deck.insert(0, …)`（落位口径）。
"""
import re

from actions import Mutation
from effect_registry import declare_combined, declare_priority, pattern
from facts import DECK, ON_BOARD, SUPPORT

TEMPLATES = ('remove_unit_copy_two_onto_owner_deck_top',
             'take_deck_top_covert_and_copy_to_support',
             'convert_owner_units_into_target',
             'copy_unit_onto_owner_deck_top')
declare_priority(TEMPLATES)
# 四条都**锚定整句**：命中即整张牌的效果已被本模板完整解释 ⇒ 丢弃同文本的其它（子句）命中，
# 避免"历史头模板只结算半句"（语义见 `effect_registry.declare_combined`）。
declare_combined(TEMPLATES)

COPY_ASSUMPTION = ('复制体＝同卡号全新白板实例（所有者裁定 PLAYER-018）；'
                   '不发 deploy 事件（牌文写"复制/置于"，不写"部署"）')
DECK_TOP_NOTE = '卡组顶＝`player.deck[0]`（`Deck.draw` 从表头取牌，与 put_on_deck_top 同口径）'
CONVERT_ASSUMPTION = ('转化写点复用 `effects_transform_batch._convert`（同口径）：同卡位换全新实例、'
                      '旧实例进 removed 区、伤害/增益/关键词/行动计数一律不继承、'
                      '新实例 deployed_turn＝当前回合、并派发 convert 事件')

# ── 形状正则（整句锚定；这四张牌文都没有句首触发从句 ⇒ 掩码形态＝原文，见测试）──
DECK_TOP_COPY_RE = re.compile(
    r'^(?:部署：|亡计：|指令：|战吼：)?\s*将 *1 *个单位的复制返回其所有者卡组顶。?\s*$')
REMOVE_COPY_RE = re.compile(
    r'^移除 *1 *个单位。\s*将 *(?P<count>\d+) *张复制置于(?:其)?所有者卡组顶。?\s*$')
COVERT_DECK_TOP_RE = re.compile(
    r'^将卡组顶的 *1 *张(?P<word>[^，。：“”]{1,6}?)单位和 *1 *个复制加入支援阵线。?\s*$')
CONVERT_ALL_INTO_TARGET_RE = re.compile(
    r'^(?:指向|指定) *1 *个单位。\s*将其所有者的所有单位转换为此单位。?\s*$')


def _card_keyword_word(word):
    """牌文里的能力词 → 卡池属性键；认不出来返回 None（调用方据此拒绝，不猜）。"""
    import keywords
    return keywords.attribute_for_word(word)


def _owner_deck_push(gs, owner, card_id, count):
    """把 `count` 份 `card_id` 的全新白板实例置于 `owner` 卡组顶（表头）。返回实例列表。"""
    player = gs.players[owner]
    made = []
    for _ in range(count):
        copy = gs.new_instance(card_id, owner, DECK)
        player.deck.insert(0, copy)          # 卡组顶＝表头（Deck.draw 从表头取）
        made.append(copy)
    return made


@pattern('copy_unit_onto_owner_deck_top')
def _copy_unit_onto_owner_deck_top(actions, side, text, card_id):
    """「部署：将 1 个单位的复制返回其所有者卡组顶。」→ 复制进**该单位所有者**的卡组顶。"""
    if DECK_TOP_COPY_RE.match((text or '').strip()) is None:
        return None
    assumption = ('目标＝牌文"1 个单位"（未写友/敌）⇒ 玩家选靶；复制进**其所有者**的卡组顶'
                  '（选到敌方单位就是把复制塞给对手，按牌文如实执行）；原件留在场上；'
                  + COPY_ASSUMPTION + '；' + DECK_TOP_NOTE)

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        base = {'name': 'copy_unit_onto_owner_deck_top', 'assumption': assumption}
        if target is None:
            return dict(base, ok=False, made=[], reason='该效果需要指定 1 个单位')
        if getattr(target, 'zone', None) not in ON_BOARD:
            return dict(base, ok=False, made=[], reason='目标不在场上（zone=%r）' % (target.zone,))
        owner = target.owner
        made = _owner_deck_push(gs, owner, target.card_id, 1)
        copy = made[0]
        actions_.mutations.append(Mutation('copy_unit_onto_owner_deck_top', copy, by=side_,
                                           source=target.inst, zone=DECK, owner=owner))
        gs.log.append(('copy_unit_onto_owner_deck_top', owner, copy.inst, copy.card_id,
                       target.inst))
        return dict(base, ok=True, made=[copy.inst], copy=copy.inst, card_id=copy.card_id,
                    source=target.inst, owner=owner, deck_size=len(gs.players[owner].deck),
                    shortfall=0)

    return {'name': 'copy_unit_onto_owner_deck_top', 'run': run,
            'requires_target': True, 'player_target': True, 'count': 1,
            'assumption': assumption}


@pattern('remove_unit_copy_two_onto_owner_deck_top')
def _remove_unit_copy_two_onto_owner_deck_top(actions, side, text, card_id):
    """「移除 1 个单位。将 N 张复制置于所有者卡组顶。」→ 移除者卡号 N 份白板复制入其卡组顶。"""
    match = REMOVE_COPY_RE.match((text or '').strip())
    if match is None:
        return None
    count = int(match.group('count'))
    assumption = ('两句**同一次结算**里原子执行：先移除（`removal_rules.remove_unit`，'
                  '牌文没写返回 ⇒ RETURN_NEVER），再按**被移除者**的卡号/所有者造 %d 份白板复制'
                  '置于其卡组顶（%s）；' % (count, DECK_TOP_NOTE)
                  + COPY_ASSUMPTION + '；N 份复制之间的相对顺序不可观测（假设不影响语义）')

    def run(actions_, side_, target=None, **_ignored):
        import removal_rules
        gs = actions_.gs
        base = {'name': 'remove_unit_copy_two_onto_owner_deck_top', 'count': count,
                'assumption': assumption}
        if target is None:
            return dict(base, ok=False, made=[], reason='该效果需要指定 1 个单位')
        if getattr(target, 'zone', None) not in ON_BOARD:
            return dict(base, ok=False, made=[], reason='目标不在场上（zone=%r）' % (target.zone,))
        owner = target.owner
        victim_card = target.card_id
        removed = removal_rules.remove_unit(actions_, target, return_rule=removal_rules.RETURN_NEVER,
                                            source='fog_of_war', reason='移除')
        if not removed.get('ok'):
            return dict(base, ok=False, made=[], reason=removed.get('reason'))
        made = _owner_deck_push(gs, owner, victim_card, count)
        for copy in made:
            actions_.mutations.append(Mutation('remove_unit_copy_two_onto_owner_deck_top', copy,
                                               by=side_, source=removed.get('removed'),
                                               card_id=victim_card, owner=owner, zone=DECK))
        gs.log.append(('remove_unit_copy_two_onto_owner_deck_top', owner, removed.get('removed'),
                       victim_card, [c.inst for c in made]))
        return dict(base, ok=True, made=[c.inst for c in made], card_id=victim_card,
                    removed_unit=removed.get('removed'), owner=owner,
                    deck_size=len(gs.players[owner].deck),
                    removal_record=removed.get('record'))

    return {'name': 'remove_unit_copy_two_onto_owner_deck_top', 'run': run,
            'requires_target': True, 'player_target': True, 'count': count,
            'assumption': assumption}


@pattern('take_deck_top_covert_and_copy_to_support')
def _take_deck_top_covert_and_copy_to_support(actions, side, text, card_id):
    """「将卡组顶的 1 张<词条>单位和 1 个复制加入支援阵线。」→ 取出该实例 ＋ 其复制一起落位。"""
    match = COVERT_DECK_TOP_RE.match((text or '').strip())
    if match is None:
        return None
    word = match.group('word').strip()
    key = _card_keyword_word(word)
    if key is None:                    # 能力词没有卡池属性键 ⇒ 整条拒绝（不猜）
        return None
    assumption = ('「%s」按已登记词条判定（`keywords.attribute_for_word` → %r，'
                  '`keywords.has_word` 读实例属性；判不出来就整条不匹配）；'
                  '"卡组顶的 1 张"按**从卡组顶向下找第一张**满足词条的牌（与 '
                  'effects_deck_top_batch.draw_deck_top_filtered 同一未核实口径）；'
                  '取出后**同一实例**搬进支援阵线（记 deployed_turn＝当前回合），'
                  '另造 1 份白板复制进支援阵线；支援阵线不足 2 个空位 ⇒ 整条拒绝、零改动；'
                  % (word, key) + COPY_ASSUMPTION)

    def run(actions_, side_, target=None, **_ignored):
        import keywords
        gs = actions_.gs
        player = gs.players[side_]
        base = {'name': 'take_deck_top_covert_and_copy_to_support', 'keyword': key,
                'keyword_word': word, 'assumption': assumption}
        found = next((inst for inst in player.deck
                      if keywords.has_word(gs.facts, inst, word)), None)
        if found is None:
            return dict(base, ok=True, made=[], count=0,
                        reason='卡组里没有「%s」单位（零改动）' % word)
        free = [index for index, cell in enumerate(player.lane(SUPPORT)) if cell is None]
        if len(free) < 2:
            return dict(base, ok=False, made=[], count=0,
                        reason='支援阵线不足 2 个空位（余 %d，零改动）' % len(free))
        player.deck.remove(found)
        slot = player.place(found, SUPPORT, free[0])
        if slot is None:               # 预检后不可达；真出现就放回卡组，保证零改动
            player.deck.insert(0, found)
            return dict(base, ok=False, made=[], reason='支援阵线在置入时已满，已回滚')
        found.deployed_turn = gs.turn
        copy = gs.new_instance(found.card_id, side_, SUPPORT)
        copy_slot = player.place(copy, SUPPORT, free[1])
        if copy_slot is None:          # 复核后不可达
            player.remove_from_board(found)
            player.deck.insert(0, found)
            return dict(base, ok=False, made=[], reason='支援阵线的复制格在置入时不可用，已回滚')
        copy.deployed_turn = gs.turn
        actions_.mutations.append(Mutation('take_deck_top_covert_and_copy_to_support', copy,
                                           by=side_, source=found.inst, zone=SUPPORT,
                                           slot=copy_slot, moved_slot=slot))
        gs.log.append(('take_deck_top_covert_and_copy_to_support', side_, found.inst,
                       found.card_id, copy.inst, slot, copy_slot))
        return dict(base, ok=True, made=[found.inst, copy.inst], count=1,
                    moved=found.inst, copy=copy.inst, card_id=found.card_id,
                    slots=[slot, copy_slot], deck_size=len(player.deck), shortfall=0)

    return {'name': 'take_deck_top_covert_and_copy_to_support', 'run': run,
            'requires_target': False, 'keyword': key, 'assumption': assumption}


@pattern('convert_owner_units_into_target')
def _convert_owner_units_into_target(actions, side, text, card_id):
    """「指向 1 个单位。将其所有者的所有单位转换为此单位。」→ 该方单位逐个换成目标的卡号。"""
    if CONVERT_ALL_INTO_TARGET_RE.match((text or '').strip()) is None:
        return None
    assumption = ('「此单位」＝被指向的那**一个**单位本身（本模板的 target）；'
                  '目标自身已经是该卡 ⇒ 跳过（与 convert_* 层"已是目标卡则跳过"同口径）；'
                  '转换对象＝该方**场上**其余单位，逐个原地替换（格位不变）；' + CONVERT_ASSUMPTION)

    def run(actions_, side_, target=None, **_ignored):
        import effects_transform_batch as _transform
        gs = actions_.gs
        base = {'name': 'convert_owner_units_into_target', 'assumption': assumption}
        if target is None:
            return dict(base, ok=False, converted=[], skipped=[],
                        reason='该效果需要指定 1 个单位')
        if getattr(target, 'zone', None) not in ON_BOARD:
            return dict(base, ok=False, converted=[], skipped=[],
                        reason='目标不在场上（zone=%r）' % (target.zone,))
        owner = target.owner
        new_card_id = target.card_id
        others = [unit for unit in gs.players[owner].units_on_board() if unit is not target]
        converted, skipped = [], []
        for unit in others:                     # 先快照再逐个替换（格位不变，快照仍有效）
            if unit.card_id == new_card_id:
                skipped.append(unit.inst)
                continue
            outcome = _transform._convert(actions_, unit, new_card_id, source=None)
            if outcome.get('ok'):
                converted.append(outcome['new'])
            else:
                skipped.append(unit.inst)
        reason = '' if converted else '该方其余单位都已经是「此单位」或无法转化（零改动）'
        return dict(base, ok=True, converted=converted, skipped=skipped,
                    count=len(converted), source=target.inst, card_id=new_card_id,
                    owner=owner, shortfall=len(skipped), reason=reason)

    return {'name': 'convert_owner_units_into_target', 'run': run,
            'requires_target': True, 'player_target': True,
            'assumption': assumption}
