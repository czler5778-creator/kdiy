"""筛选词消费方（行动侧）：把"只差一个筛选词"的卡接到 `card_word_filters.matches_word` 上。

**为什么单独成层**：`card_word_filters`（上一轮）把 `精英／海军／流亡／特种／突击队／老兵／
闪击／山地／…` 的判定收成了单一入口（返回 `True/False/None`，`None`＝依据不足）。此前成批的
行动侧卡因为"筛选词判不出来"整条落空；本层只补**判定通道**，不重写任何原语：

  1. `move_random_word_cards_to_deck_top`「随机将卡组中的 N 张<词>卡牌移到卡组顶。」
     · `atlantic_command`「随机将卡组中的 2 张海军卡牌移到卡组顶。」
       （**海军＝R22 卡名前缀**，含 `hms_talbot` 的明文排除；客户端 op `AdjustCardPositionInDeck`
       ＋`GetDeckByside`＋`GetRandomCard`）
  2. `damage_all_word_filtered`「对所有[非]<词>单位造成 N 点伤害。」
     · `maelstrom`「对所有**非老兵**单位造成 4 点伤害。」
       （**老兵＝R15**，`VeteranOf:` 词条；「所有」按 **R3**＝双方单位；否定「非」＝取反，
       `matches_word` 为 `None` 的实例**不得命中**——判不出 ≠ 命中）
  3. `draw_filtered_by_word`「（友方回合结束时，）抽 N 张<词>牌。」
     · `resourcefulness`「抽 1 张突击队。」（**突击队＝R26 括注的 6 张**；指令，打出即结算）
     · `sunderland_mk_v`「友方回合结束时，抽 1 张海军牌。」（单位；回合结束派发走**既有**
       `turn_flow.end` ④ 段：模板声明 `needs_turn_end_hook=True`／`trigger_side='self'`）

## 依据与边界（宁可拒绝也不近似）

  · 筛选词**必须**在 `card_word_filters.RESOLVED` 里（有卡池字段／裁定依据）；
    其余一律**编译期返回 None**：`研发／明牌／构筑之外的／相近` 是 `UNRESOLVED`、
    `主国` 是构筑级（R24，需上下文）而本层没有上下文 ⇒ 都不猜；
  · 逐实例判定时 `matches_word` 返回 `None` 的实例**一律不命中**（既不算命中也不算反例）；
    若因此整批候选为空，则**如实拒绝、零改动**（`play_order` 对 `ok=False` 不扣费也不弃牌）；
  · **多子句牌不接**（不做半编译）：`bpf`（两次开发需要两次 `choice`，`play_order` 只传一个）、
    `betasom`（第二句"算作是海军"是带时长的状态标记）、`pzl_37_o`（触发器未建模）、
    `lovat_scouts`／`22nd_marines_vet`／`blockade`（卡组顶状态与条件，不是筛选词消费）、
    `agency_africa`／`act_on_the_intel`／`infiltrate`／`2nd_west_africa`（`UNRESOLVED` 词）
    ⇒ 见文件末尾 `REFUSED`；
  · 随机一律 `random_ops.effect_rng(actions)`（裁定 R2），同种子可复现；
  · 只写既有写点：`player.deck`（索引 0＝牌库顶，`Deck.draw` 从表头取）、`player.hand`、
    `damage.damage_unit`＋`death_rules.begin_death_batch/end_death_batch`（与 `aoe_damage_all`
    同一批结算口径）、`actions.mutations`／`gs.log`／`event_hooks.notify_draw`。

## 未核实口径（写进 `assumption`）

  · 「移到卡组顶」两张之间的**相对顺序**未核实 ⇒ 用引擎 RNG 打乱后置顶（同种子可复现）；
  · 抽牌按**牌库顺序**取前 N 张、取牌后不洗切（与 `effects_generate.draw_filtered` 同口径）；
  · `damage_all_word_filtered` 的伤害顺序＝`(施法方, 对手)` 两侧各自的 `units_on_board()` 顺序
    （与 `aoe_damage_all` 一致）；「非」只取反**该词**，不改变「所有＝双方」的口径（R3）。
"""
import re

from effect_registry import declare_priority, pattern
from facts import DECK, HAND, HAND_LIMIT

import card_word_filters
import random_ops

declare_priority(('move_random_word_cards_to_deck_top', 'damage_all_word_filtered',
                  'draw_filtered_by_word'))

RNG_ASSUMPTION = ('随机源＝random_ops.effect_rng(actions)（引擎种子源，所有者裁定 R2'
                  '「同种子可复现即可」）')
WORD_ASSUMPTION = ('筛选词判定＝card_word_filters.matches_word（True/False/None）；'
                   'None＝依据不足 ⇒ 该实例不命中（判不出 ≠ 命中），全部候选为空则整条拒绝零改动')

_HEAD = r'^(?:指令：|部署：|战吼：|亡计：)*(?P<lead>(?:[^，。]{1,24}?[时后][，,]\s*|〇+[，,]\s*)?)'
_TAIL = r'(?:[。；\s])*$'

_MOVE_RE = re.compile(_HEAD + r'随机将卡组中的 *(?P<count>\d+) *张 *(?P<word>[^，。；]{1,8}?) *'
                      r'移到卡组顶' + _TAIL)
_DAMAGE_RE = re.compile(_HEAD + r'对所有 *(?P<neg>非)? *(?P<word>[^，。；]{1,8}?) *单位造成 *'
                        r'(?P<value>\d+) *点伤害' + _TAIL)
_DRAW_RE = re.compile(_HEAD + r'抽 *(?P<count>\d+) *张 *(?P<word>[^，。；]{1,8}?)' + _TAIL)


def _word_of(raw):
    """`海军卡牌`／`海军牌`／`突击队` → 词（只削度量词，不做别的猜测）。"""
    text = (raw or '').strip()
    for suffix in ('卡牌', '牌'):
        if text.endswith(suffix) and len(text) > len(suffix):
            return text[:-len(suffix)].strip()
    return text


def _resolved_word(raw):
    """词必须在 `RESOLVED` 里；`UNRESOLVED`／需上下文的 `主国`／未登记词 ⇒ None（整条拒绝）。"""
    word = _word_of(raw)
    if not word or word not in card_word_filters.RESOLVED:
        return None
    return word


def _trigger_hook(text):
    """牌文**首个子句**含「回合结束时」⇒ 交由 `turn_flow.end` ④ 段派发。返回 (hook, side)。"""
    head = (text or '').strip()
    first = re.split(r'[，,]', head, 1)[0]
    if '回合结束时' not in first:
        return False, 'any'
    if '友方' in first:
        return True, 'self'
    if '敌方' in first:
        return True, 'opp'
    return True, 'any'


def _has_context(actions_):
    return actions_ is not None and getattr(actions_, 'gs', None) is not None


def _no_context(reason):
    return {'ok': False, 'reason': reason, 'assumption': WORD_ASSUMPTION}


@pattern('move_random_word_cards_to_deck_top')
def _move_random_word_cards_to_deck_top(actions, side, text, card_id):
    """「随机将卡组中的 N 张<词>卡牌移到卡组顶。」→ 从本方牌库随机取 N 张命中该词的牌置顶。"""
    match = _MOVE_RE.match((text or '').strip())
    if match is None:
        return None
    count = int(match.group('count'))
    if count < 1:
        return None
    word = _resolved_word(match.group('word'))
    if word is None:
        return None
    hook, trigger_side = _trigger_hook(text)

    def run(actions_, side_, target=None, **_ignored):
        if not _has_context(actions_):
            return _no_context('缺少对局上下文，无法移动牌库')
        gs = actions_.gs
        player = gs.players[side_]
        base = {'word': word, 'count': count, 'deck_size': len(player.deck),
                'assumption': WORD_ASSUMPTION + '；' + RNG_ASSUMPTION +
                              '；两张之间的相对顺序未核实（用引擎 RNG 打乱后置顶）'}
        judged = [(inst, card_word_filters.matches_word(gs.facts, inst, word, context={'gs': gs}))
                  for inst in player.deck]
        candidates = [inst for inst, value in judged if value is True]
        undecided = [inst.inst for inst, value in judged if value is None]
        if len(candidates) < count:
            return dict(base, ok=False, moved=[], undecided=undecided,
                        reason='牌库里没有满足「%s」的 %d 张牌（实际 %d 张）⇒ 整条拒绝零改动'
                               % (word, count, len(candidates)))
        rng = random_ops.effect_rng(actions_)
        picked = list(rng.shuffle(rng.pick(candidates, count)))
        for inst in picked:
            player.deck.remove(inst)
        player.deck[0:0] = picked
        from actions import Mutation
        moved = []
        for offset, inst in enumerate(picked):
            actions_.mutations.append(Mutation('move_random_word_cards_to_deck_top', inst,
                                               by=side_, zone=DECK, index=offset))
            gs.log.append(('move_random_word_cards_to_deck_top', side_, inst.inst,
                           inst.card_id, offset))
            moved.append({'inst': inst.inst, 'card_id': inst.card_id, 'index': offset})
        return dict(base, ok=True, moved=moved, undecided=undecided,
                    top=[inst.card_id for inst in player.deck[:count]])

    return {'name': 'move_random_word_cards_to_deck_top', 'count': count, 'word': word,
            'run': run, 'requires_target': False,
            'needs_turn_end_hook': hook, 'trigger_side': trigger_side,
            'assumption': WORD_ASSUMPTION + '；' + RNG_ASSUMPTION}


@pattern('damage_all_word_filtered')
def _damage_all_word_filtered(actions, side, text, card_id):
    """「对所有[非]<词>单位造成 N 点伤害。」（「所有」＝双方单位，R3）"""
    match = _DAMAGE_RE.match((text or '').strip())
    if match is None:
        return None
    word = _resolved_word(match.group('word'))
    if word is None:
        return None
    negated = bool(match.group('neg'))
    value = int(match.group('value'))
    if value < 0:
        return None
    hook, trigger_side = _trigger_hook(text)

    def run(actions_, side_, target=None, **_ignored):
        if not _has_context(actions_):
            return _no_context('缺少对局上下文，无法结算伤害')
        gs = actions_.gs
        victim = 'opp' if side_ == 'self' else 'self'
        base = {'word': word, 'negated': negated, 'value': value,
                'assumption': WORD_ASSUMPTION + '；所有＝双方单位（R3）；'
                              '伤害顺序＝两侧各自的 units_on_board()（与 aoe_damage_all 一致）；'
                              '判定为 None 的实例不命中'}
        hits, skipped, actual = [], [], {}
        import death_rules as _dr
        from damage import damage_unit
        from actions import Mutation
        _dr.begin_death_batch(gs)
        try:
            for victim_side in (side_, victim):
                for inst in list(gs.players[victim_side].units_on_board()):
                    judged = card_word_filters.matches_word(gs.facts, inst, word, context={'gs': gs})
                    if judged is None:
                        skipped.append(inst.inst)
                        continue
                    if (not negated and judged is not True) or (negated and judged is not False):
                        continue
                    actual[inst.inst] = damage_unit(actions_, inst, value)
                    hits.append(inst.inst)
                    actions_.mutations.append(Mutation('damage_all_word_filtered', inst,
                                                       value=value, word=word,
                                                       negated=negated))
                    gs.log.append(('damage_all_word_filtered', side_, inst.inst, value, word))
        finally:
            _dr.end_death_batch(gs)
        return dict(base, ok=True, hits=hits, skipped=skipped, actual_damage=actual,
                    damage=value, sides=[side_, victim])

    return {'name': 'damage_all_word_filtered', 'word': word, 'negated': negated,
            'value': value, 'run': run, 'requires_target': False,
            'needs_turn_end_hook': hook, 'trigger_side': trigger_side,
            'assumption': WORD_ASSUMPTION}


@pattern('draw_filtered_by_word')
def _draw_filtered_by_word(actions, side, text, card_id):
    """「（友方回合结束时，）抽 N 张<词>牌。」→ 从本方牌库按牌库顺序取前 N 张命中该词的牌。"""
    match = _DRAW_RE.match((text or '').strip())
    if match is None:
        return None
    count = int(match.group('count'))
    if count < 1:
        return None
    word = _resolved_word(match.group('word'))
    if word is None:
        return None
    hook, trigger_side = _trigger_hook(text)
    assumption = (WORD_ASSUMPTION + '；按牌库顺序取前 N 张、取牌后不洗切'
                  '（与 effects_generate.draw_filtered 同口径）')

    def run(actions_, side_, target=None, **_ignored):
        if not _has_context(actions_):
            return _no_context('缺少对局上下文，无法检索牌库')
        gs = actions_.gs
        player = gs.players[side_]
        base = {'word': word, 'count': count, 'deck_size': len(player.deck),
                'assumption': assumption}
        judged = [(inst, card_word_filters.matches_word(gs.facts, inst, word, context={'gs': gs}))
                  for inst in player.deck]
        candidates = [inst for inst, value in judged if value is True]
        undecided = [inst.inst for inst, value in judged if value is None]
        if len(candidates) < count:
            return dict(base, ok=False, drawn=[], undecided=undecided,
                        reason='牌库里没有满足「%s」的 %d 张牌（实际 %d 张）⇒ 整条拒绝零改动'
                               % (word, count, len(candidates)))
        if len(player.hand) + count > HAND_LIMIT.value:
            return dict(base, ok=False, drawn=[], undecided=undecided, reason='手牌已满',
                        detail='余 %d 位，需要 %d 张'
                               % (HAND_LIMIT.value - len(player.hand), count))
        moved = []
        for _ in range(count):
            found = None
            for inst in player.deck:
                if card_word_filters.matches_word(gs.facts, inst, word, context={'gs': gs}) is True:
                    found = inst
                    break
            if found is None:                                   # 预检后不可达
                return dict(base, ok=False, drawn=moved,
                            reason='牌库里没有满足「%s」的牌' % word)
            player.deck.remove(found)
            player.hand.append(found)
            found.move_to(HAND)
            moved.append(found.inst)
            gs.log.append(('draw_filtered_by_word', side_, found.inst, found.card_id, word))
        from event_hooks import notify_draw
        notify_draw(actions_, side_, len(moved), cards=moved)
        return dict(base, ok=True, drawn=moved, undecided=undecided)

    return {'name': 'draw_filtered_by_word', 'count': count, 'word': word, 'run': run,
            'requires_target': False, 'needs_turn_end_hook': hook, 'trigger_side': trigger_side,
            'assumption': assumption}


# ── 明确拒绝（逐条写明缺什么；测试逐条钉住）─────────────────────────────────
REFUSED = (
    ('bpf', '两次开发需要两次 choice：play_order 只传一个 choice ⇒ 无接口，拒绝（不半编译）'),
    ('betasom', '第二句「使卡组顶的牌算作是海军，直到下个友方回合结束」＝带时长的状态标记，未建模'),
    ('pzl_37_o', '触发器「友方波兰空军被消灭时」未建模（效果体可编译但永不触发）'),
    ('lovat_scouts', '「卡组顶的牌算作是海军」＝状态标记，不是筛选词消费'),
    ('22nd_marines_vet', '「若卡组顶是海军牌」＝条件＋卡组顶读取（条件族），非筛选词消费'),
    ('blockade', '同上；且前半句已由 aoe_damage_all 承接'),
    # goal 轮 163/166：明牌三件套**已接通**（新层 `effects_revealed_batch.py`／`effects_revealed_observer_batch.py`，
    # 明牌账本 `revealed_state.py`）——`agency_africa`/`act_on_the_intel` 轮 163 转正，`infiltrate` 轮 166 转正
    # （「突击队」依据＝`card_word_filters` 的 R26 六张 `*_commando`）。从拒绝清单移出。
    ('2nd_west_africa', '「构筑之外的牌」＝UNRESOLVED（卡池无对应字段）⇒ 拒绝'),
    ('baker_street_irregulars', '「英国特种单位」可判定，但第二句是条件＋二次开发（同 bpf）'),
    ('pzl_p_11', '「使手牌中所有流亡牌获得 -1 花费」＝手牌花费光环（无读取方），非本层形状'),
)
