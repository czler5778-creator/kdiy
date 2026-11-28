# -*- coding: utf-8 -*-
r"""卡组顶操作族批（ITEM-0091，2026-10-16；族批 sweep-deck-top）。

族＝**卡组顶操作**：从卡组顶按限定取牌（→手牌／→支援阵线）、置于卡组顶、从卡组顶移除、
手牌洗入卡组。只通过 `effect_registry.pattern` 注册模板，由 `effect_registry.discover()`
按文件名自动发现——**不修改任何既有文件**（尤其 `effect_lang.py`）。

同族但**已由既有实现承担**、本层不重复的写法：

  · 「将 N 张“X”洗入卡组。」→ `effect_lang.shuffle_named_into_deck`（实测已接通
    `18th_bersaglieri`／`5th_bersaglieri`／`9th_bersaglieri`／`414th_rifles`／`n1k1_kyofu`／
    `stirling_mk_iii`／`kikka`／`last_rites` 等，`compile_class=complete`，**不是掩码/前缀问题**）；
  · 「从卡组顶 3 张里选 1 张并抽取，其余置底」→ `effects_hand.select_from_deck_top`
    （`panzer_iiih`／`spoils_of_war`）；
  · 「选择 1 张手牌并将其返回卡组顶」→ `effects_hand.select_from_hand` 的 `deck_top` 后果
    （`175th_infantry_regiment`／`night_patrol`／`thunderbolt`／`reorganize`…）；
  · 「将 1 个单位返回其所有者卡组顶」→ 历史 `put_on_deck_top`（`queens_own`／`grounded`…）。

## 承接的真实牌（逐卡一句；测试逐卡 pin）

  1. `draw_deck_top_filtered`「抽取卡组顶<限定>。」／「抽 1 张卡组顶的<限定>。」
       · `free_french_navy`「抽取卡组顶行动花费为 3 的单位。使友方总部获得 +3 防御力。」
         （"行动花费"读卡池 `operation_cost` 字段；客户端 op `getTotalOperationCost`）
       · `surprise_engagement`「…随机消灭 1 个敌方单位。**抽 1 张卡组顶的单位。**」
       · `defend_the_nation`「抽取卡组顶的**非法国牌**，洗切卡组。」（"非"＝`faction != France`）
  2. `take_deck_top_to_support`「将卡组顶的 1 张<限定>加入支援阵线。」
       · `machines_of_war`「将卡组顶的 1 张苏联步兵加入支援阵线。」
       · `western_allies`「将卡组顶的 1 张非法国单位加入支援阵线。」
       （客户端 op：`DiscardCardFromDeck`＋`SpawnCardOnBattlefield`＋`EnumCompareFaction`）
  3. `named_to_deck_top`「将 N 张“X”置于卡组顶。」
       · `imperial_weapon_no_2`「将 4 张“试制橘花”置于卡组顶。使其花费和行动花费为 0。」
       · `air_strips`「将 1 张“布雷达 Ba.65”加入手中，**将 1 张“RM 罗马号”置于卡组顶**。」
       （客户端 op `SpawnCardInDeckBySide` ⇒ **新建**实例；不洗切、同名相对顺序不可观测）
  4. `remove_deck_top_n`「从卡组顶移除 N 张牌。」／「移除卡组顶 N 张牌。」
       · `jet_prototype`「部署：移除卡组顶 6 张牌。每有 1 张偶数花费的牌，获得 -1 行动花费。」
  5. `remove_deck_top_typed`「移除卡组顶的 N 张<兵种>。」
       · 无接通卡：唯一同形牌 `flight_to_oblivion` 的**第二子句**
         「造成等同于其攻击力的伤害，随机分配至所有敌方目标。」没有任何模板承接
         （实测 `compile_all` 为空）⇒ 按下面的"整卡守卫"整条拒绝，模板保留待该子句落地。
  6. `shuffle_hand_into_deck_draw`「将所有手牌洗入卡组，抽取<数量>卡牌。」
       · `redeployment`「将所有手牌洗入卡组，抽取**洗入数量加 1** 的卡牌。」

## 整卡守卫：不许半编译（本层的核心口径）

每条模板命中后，**匹配区间之外的内容必须也"已进整卡执行计划"**（`_rest_is_planned`）：
其余句只允许是①纯触发/条件从句（含统一守卫的等长 `〇` 掩码），或②能被**别的**模板承接、
**且该模板在整卡文本上也命中**（＝真的会进 `compile_all` 的执行步骤）。否则整条返回 None。

理由：2026-10-16 批 22-23 刚给 `effect_lang._defense_delta` 加了同口径的"多子句整条拒绝"守卫
（`synthetic_rubber` 此前只执行前半句＝静默漏结算）。本层不制造新的半编译：

  · `alpenfestung`「使友方总部的防御力为 25。从卡组顶移除 10 张牌。」——第二句能编译，
    但**第一句的 `defense_set` 在整卡文本上不命中**（`effects_aura._sole_effect_match` 的整卡守卫
    因尾句未建模而拒绝它）⇒ 若本层接手第二句，整卡会显示 complete 而实际只执行一半
    ⇒ **整条拒绝**（这是需要 Lead 在共享文件里定夺的既有死结，见交付报告）；
  · `flight_to_oblivion`／`costly_victory`／`the_tide_turns` 同理（其余子句无模板承接）。

## 说不清而**故意不接**（返回 None，测试逐条钉住）

  · `2nd_west_africa`「部署：抽取花费最低的指令。**若是构筑之外的牌，重复此效果。**」／
    `regia_marina`「抽取花费最高的卡牌。若是构筑之外的牌，重复此效果。」——"构筑之外"在卡池里
    没有对应字段（`collectible=false` 是否等价**未核实**，`effects_generate._parse_filter`／
    `effects_copy_batch` 已按同一理由拒绝 `seac`），且尾句无模板承接 ⇒ 两处都不接；
  · `atlantic_command`「随机将卡组中的 2 张海军卡牌移到卡组顶。」——"海军"＝所有者裁定 R22 的
    **卡名前缀**，不是卡池字段（`_parse_filter_token` 返回 `('navy', True)`，`tools/sim` 里没有
    判定器）⇒ 拒绝；`lovat_scouts`／`betasom`／`rm_roma` 的"算作海军"同因；
  · `take_liberty`「双方将所有手牌洗入卡组，抽 4 张牌。」／`tropical_storm`「双方…抽取等同于
    最大洗入数量的卡牌。」——"双方"写法下**抽牌主语说不清**（双方都抽？只有施放者抽？）⇒ 拒绝；
  · `edge_of_the_empire`「将所有手牌洗入卡组。回合结束时，抽 3 张牌。」——第二句是延迟触发，
    需回合结束观察者；`ijn_akagi` 的"使其…"先行词说不清 ⇒ 拒绝；
  · `imperial_weapon_no_2` 之外的「将 4 张“X”置于卡组顶」变体（如 `fog_of_war`「将 2 张复制置于
    所有者卡组顶。」）——"复制"落点/对象在复制族，不在本层；
  · 「若卡组顶是<某类>牌，…」一类**卡组顶条件**（`43_infantry_regiment`／`1st_san_marco`／
    `22nd_marines_vet`／`blockade`／`u16`／`uss_fitch`／`uss_archerfish`／`p38h_lightning`…）——
    条件槽 + 卡组顶读取属条件族，本层不做；
  · `covert_operation`（隐蔽＋复制）／`semper_fi`（前 8 张中 4 张"转换"）／
    `sherwood_foresters`（复制返回卡组顶）／`bletchley_park`（敌方手牌＋场上返回卡组顶）／
    `km_prinz_eugen`（反制＋"转换为生产"）／`mi5`（敌方随机手牌）／`atlantic_command` 之外
    的"随机移到卡组顶"——各自缺机制，逐条记在报告里。

## 触发/条件前缀

句首锚定＝文本头或 `。；`／换行之后；效果前缀（`部署：`／`亡计：`／`钳击：`／`揭示：`／`指令：`／
`战吼：`）可单独出现，也可再接一个**触发**从句（以"时/后"收尾，或统一守卫留下的等长 `〇`＋逗号）。
**不用**宽前缀 `[^，。]{0,20}[，,]`：那会把「若本单位在支援阵线时，…」这类**条件**从句当成无条件
执行（与 `effects_develop_draw_batch`／`effects_scaling_batch` 同一取舍）；条件前缀由 `_lead_ok`
在**原文**那次调用里拦下（掩码形态看不出条件，靠 `effect_lang._matches` 的"原文∧掩码都要命中"）。

## 写入口径（只写既有写点，不发明新格式）

  · 取牌：`player.deck.remove(inst)` ＋ 目标区 `append` ＋ `inst.move_to(区)`（与
    `effects_generate.draw_filtered`／`effects_hand.select_from_deck_top` 同口径）；
  · 落位：`player.place(inst, SUPPORT)`（支援阵线第一个空格），记 `deployed_turn = gs.turn`
    （召唤失调，与 `spawn_ops.spawn_unit`／`effects_copy_batch.copy_self_to_support` 同口径）；
  · 新建实例一律 `gs.new_instance(...)`（不自己拼实例号）；
  · 洗切一律 `actions.deck.rng.shuffle(...)`（整局牌库自带的种子源，同一 seed 可复现，裁定 R2）；
  · 抽牌一律复用 `Deck.draw`（手牌上限／疲劳／抽牌事件同一实现）；
  · 每次状态迁移都记 `Mutation` ＋ `gs.log`；未核实口径一律写进返回值 `assumption`。
"""
import re

from actions import Mutation
from effect_lang import _parse_filter_token, _parse_unit_filter
from effect_registry import BY_NAME, PATTERNS, declare_priority, pattern
from facts import DECK, DISCARD, HAND, HAND_LIMIT, SUPPORT

PRIORITY = ('draw_deck_top_filtered',
            'take_deck_top_to_support',
            'named_to_deck_top',
            'remove_deck_top_n',
            'remove_deck_top_typed',
            'shuffle_hand_into_deck_draw')
declare_priority(PRIORITY)
MINE = frozenset(PRIORITY)

# ── 句首锚定：文本头／句号／分号／换行之后（另含空行缩进）────────────────
_SENTENCE_HEAD = r'(?:^|[。；]|\n|\s{2,})\s*'
# 触发从句前缀（真从句以"时/后"收尾，或统一守卫的等长 `〇` 掩码）；**条件**从句前缀
# （若/如果/否则/改为）由 `_lead_ok` 在**原文**那次调用里拦下（掩码形态看不出条件，
# 与 effects_develop_draw_batch._lead_ok 同一口径）。
_LEAD = r'(?P<lead>(?:(?:[^，。〇]{2,44}?[时后])|(?:〇+))[，,]\s*)'
# 效果前缀（「部署：」「亡计：」…）可单独出现，也可再接一个句首从句（`_LEAD` 只能出现一次：
# 命名组不允许在同一正则里重复；这里写成"可选效果前缀 ＋ 可选从句前缀"）
_EFFECT_PREFIX = r'(?:部署：|亡计：|钳击：|揭示：|指令：|战吼：)'
_PREFIX = _SENTENCE_HEAD + r'(?:' + _EFFECT_PREFIX + r')?' + _LEAD + r'?'
# 子句必须**止于**句读处或文本末（不许把"…张牌，然后…"这样的半句吃掉）
_CLAUSE_END = r'(?=[。；]|$)'
_CONDITION_LEAD_RE = re.compile(r'若|如果|否则|改为')

_EFFECT_PREFIX_RE = re.compile(r'^(?:部署：|亡计：|钳击：|揭示：|指令：|战吼：|抉择：)+')
_LEAD_CLAUSE_RE = re.compile(
    r'^(?:[^，。〇]{2,44}?[时后][，,]|(?:若|如果)[^，。]{0,40}[，,]|〇+[，,])\s*')
_QUOTE_RE = re.compile(r'[“”"‘’]')

UNIT_TYPES = ('infantry', 'tank', 'artillery', 'fighter', 'bomber')
# 不是兵种、但**是卡池 `type` 的字面值**（与 effects_generate.TYPE_WORDS 的登记一致）
EXTRA_TYPE_WORDS = {'指令': ('order',), '反制': ('countermeasure',)}
# 有裁定但**卡池无可用字段**（R22 卡名前缀／R23 流亡词条在单位上／R26 id 名单）⇒ 拒绝
NO_FIELD_KEYS = ('navy', 'special', 'exile')
NEGATION = '非'

DRAW_ASSUMPTION = (
    '从卡组顶**向下找第一张**满足限定的牌（跳过不满足的牌）；官方未写明是"只看牌库顶那一张"'
    '还是"向下检索"，未核实；"行动花费"读卡池 operation_cost 字段（客户端 op getTotalOperationCost）；'
    '取牌后是否洗切**照牌文**（牌文写了"洗切卡组"才洗，走 Deck.rng，同种子可复现）')
TAKE_ASSUMPTION = (
    '卡组顶那张牌**离开卡组**成为支援阵线单位（同一实例搬家）；客户端 op 为 '
    'DiscardCardFromDeck＋SpawnCardOnBattlefield，"是否应改为新建同名实例"未核实；'
    '落位＝支援阵线第一个空格（与 add_named_to_support／spawn_ops 同口径），记 deployed_turn＝当前回合')
NAMED_TOP_ASSUMPTION = (
    '按卡名在卡池取**同名第一张**（与 add_named_to_hand／shuffle_named_into_deck 同口径）；'
    '**新建** N 个实例置于卡组顶（客户端 op SpawnCardInDeckBySide），不洗切；'
    'N 张同名时它们之间的相对顺序不可观测（假设不影响语义）')
REMOVE_ASSUMPTION = (
    '"移除"按"离开卡组进**弃牌堆**"实现（客户端 op 名为 DiscardCardFromDeck；所有者裁定 R27 的'
    '"移除区"原文只针对**单位**，未覆盖卡组牌，本项目不做推广⇒"进移除区"这一读法未核实、未采用）；'
    '牌库不足所需张数时**整条拒绝、零改动**（沿用 draw_filtered／random_destroy_multi 的整句预检口径）')
REMOVE_TYPED_ASSUMPTION = REMOVE_ASSUMPTION + (
    '；按兵种词在卡组顶向下找**第一张**该兵种的牌；返回值带其攻击力（供后续'
    '"造成等同于其攻击力的伤害"子句取用）')
SHUFFLE_HAND_ASSUMPTION = (
    '本方所有手牌加入牌库后按 Deck.rng **整副洗切**（与 shuffle_named_into_deck 同口径）；'
    '抽牌张数＝洗入张数（"加 1"则 +1）在结算时读取；抽牌复用 Deck.draw'
    '（手牌上限 9／疲劳／抽牌事件同一实现）；"双方"写法不在本层（抽牌主语说不清）')


# ── 整卡守卫：其余内容必须已进整卡执行计划 ────────────────────────────────
_GUARD_DEPTH = []


def _clause_body(sentence):
    """剥掉效果前缀与句首从句（真从句或统一守卫的 `〇` 掩码），返回正文。"""
    body = (sentence or '').strip()
    while True:
        new = _EFFECT_PREFIX_RE.sub('', body).strip()
        found = _LEAD_CLAUSE_RE.match(new)
        if found:
            new = new[found.end():].strip()
        if new == body:
            return body
        body = new


def _is_clause_only(sentence):
    """整句只是一个从句（或它的等长 `〇` 掩码）——不携带独立结算。"""
    body = _clause_body(sentence)
    if not body:
        return True
    return set(body) <= {'〇', '，', ',', '。', '；', ' '}


def _lead_ok(match):
    """触发从句前缀可以（掩码形态是「〇」），**条件**从句前缀不行（条件槽未建模 → 拒绝）。

    掩码只替换从句正文、保留逗号，于是「若是海军，…」的掩码形态看不出条件——
    必须由**原文**那次调用拦下（`effect_lang._matches` 要求原文与掩码两次都命中）。
    """
    lead = (match.groupdict().get('lead') or '').replace('〇', '').strip()
    return _CONDITION_LEAD_RE.search(lead) is None


def _other_template_hits(text):
    """整卡文本上命中的**其它**模板名（不含本层）。

    重入保护：本层模板在守卫里会调用别家构造器，若别家构造器又回调本层（换名调用链），
    此时返回空＝按"未命中"处理（fail-closed，外层那次调用仍会走完整守卫）。
    """
    if _GUARD_DEPTH:
        return []
    _GUARD_DEPTH.append(1)
    try:
        out = []
        for name, builder in PATTERNS:
            if name in MINE:
                continue
            if builder(None, None, text, None):
                out.append(name)
        return out
    finally:
        _GUARD_DEPTH.pop()


def _hits_named(name, text):
    builder = BY_NAME.get(name)
    return bool(builder is not None and builder(None, None, text, None))


def _rest_is_planned(full_text, start, end):
    """匹配区间（start,end）之外的内容是否都"已进整卡执行计划"。

    只允许两类：①纯从句／`〇` 掩码；②能被**别的**模板承接，且该模板在**整卡文本**上也命中
    （＝会真的进 `compile_all` 的执行步骤）。其余一律 False ⇒ 整条模板不命中（不许半编译）。
    """
    rest = full_text[:start] + '。' + full_text[end:]
    others = _other_template_hits(full_text)
    for sentence in re.split(r'[。；]', rest):
        if not sentence.strip():
            continue
        if _is_clause_only(sentence):
            continue
        if not others:
            return False
        if not any(_hits_named(name, sentence) for name in others):
            return False
    return True


# ── 限定词解析（卡池字段可判才算）──────────────────────────────────────────
def _parse_extra_type(text):
    """裸「指令／反制」与「<国家>指令／反制」——`_parse_unit_filter` 覆盖不到的拼接形。"""
    for word in sorted(EXTRA_TYPE_WORDS, key=len, reverse=True):
        if text == word:
            return {'types': tuple(EXTRA_TYPE_WORDS[word])}
        if text.endswith(word) and len(text) > len(word):
            parsed = _parse_filter_token(text[:-len(word)])
            if parsed is not None and parsed[0] == 'faction':
                return {'factions': (parsed[1],), 'types': tuple(EXTRA_TYPE_WORDS[word])}
    return None


def _parse_deck_filter(raw):
    """牌库限定词 → spec；判不出返回 None（整条不编译）。

    spec 键：types／factions／not_factions／not_types／rarity／cost_eq／cost_le／op_cost_eq。
    「非X」只实现 `field != X`（与 `effects_scaling_batch` 的"非坦克读作 type != 'tank'"同口径），
    且只接受**单个**阵营词或兵种词；其余（引号卡名、海军/特种/流亡、并列、否定并列）一律拒绝。
    """
    text = (raw or '').strip()
    if not text or _QUOTE_RE.search(text):
        return None
    spec = {'types': None, 'factions': (), 'not_factions': (), 'not_types': (),
            'rarity': None, 'cost_eq': None, 'cost_le': None, 'op_cost_eq': None}
    match = re.match(r'(行动花费|花费)为 *(\d+) *的', text)
    if match:
        if match.group(1) == '行动花费':
            spec['op_cost_eq'] = int(match.group(2))
        else:
            spec['cost_eq'] = int(match.group(2))
        text = text[match.end():]
    # 正则回退可能把「卡组顶**的**X」里的「的」带进限定词串：先剥掉前导「的」
    text = text.strip()
    if text.startswith('的'):
        text = text[1:].strip()
    negated = text.startswith(NEGATION)
    if negated:
        text = text[len(NEGATION):]
    is_unit = text.endswith('单位')
    if is_unit:
        text = text[:-len('单位')]
    elif text.endswith('卡牌'):
        text = text[:-len('卡牌')]
    elif text.endswith('牌'):
        text = text[:-len('牌')]
    text = text.strip()
    if negated:
        if not text:
            return None
        parsed = _parse_filter_token(text)
        if parsed is None:
            return None
        if parsed[0] == 'faction':
            spec['not_factions'] = (parsed[1],)
        elif parsed[0] == 'types':
            spec['not_types'] = tuple(parsed[1])
        else:
            return None
        if is_unit and not spec['not_types']:
            spec['types'] = UNIT_TYPES
        return spec
    if not text:
        # 裸「N 张牌／N 个单位」：只允许有花费/行动花费限定，否则形状说不清
        if is_unit:
            spec['types'] = UNIT_TYPES
        if spec['op_cost_eq'] is None and spec['cost_eq'] is None and spec['types'] is None:
            return None
        return spec
    parsed = _parse_unit_filter(text)
    if parsed is None:
        parsed = _parse_extra_type(text)
    if parsed is None:
        return None
    if any(parsed.get(key) for key in NO_FIELD_KEYS):
        return None
    spec['types'] = parsed.get('types')
    if parsed.get('factions'):
        spec['factions'] = tuple(parsed['factions'])
    elif parsed.get('faction'):
        spec['factions'] = (parsed['faction'],)
    spec['rarity'] = parsed.get('rarity')
    if is_unit and not spec['types']:
        spec['types'] = UNIT_TYPES
    if not (spec['types'] or spec['factions'] or spec['rarity']
            or spec['cost_eq'] is not None or spec['op_cost_eq'] is not None):
        return None
    return spec


def _spec_note(spec):
    return {'types': list(spec['types']) if spec['types'] else None,
            'factions': list(spec['factions']) or None,
            'not_factions': list(spec['not_factions']) or None,
            'not_types': list(spec['not_types']) or None,
            'rarity': list(spec['rarity']) if spec['rarity'] else None,
            'cost_eq': spec['cost_eq'], 'cost_le': spec['cost_le'],
            'op_cost_eq': spec['op_cost_eq']}


def _card_matches(facts, card_id, spec):
    card = facts.get(card_id)
    if spec['factions'] and card['faction'] not in spec['factions']:
        return False
    if spec['not_factions'] and card['faction'] in spec['not_factions']:
        return False
    if spec['types'] and card['type'] not in spec['types']:
        return False
    if spec['not_types'] and card['type'] in spec['not_types']:
        return False
    if spec['rarity'] and (facts.catalog.cards[card_id].get('rarity') or '') not in spec['rarity']:
        return False
    cost = card['cost']
    if spec['cost_eq'] is not None and cost != spec['cost_eq']:
        return False
    if spec['cost_le'] is not None and not (type(cost) is int and cost <= spec['cost_le']):
        return False
    if spec['op_cost_eq'] is not None and card['operation_cost'] != spec['op_cost_eq']:
        return False
    return True


def _deck_context(actions_):
    """整局牌库上下文（洗切/抽牌的唯一入口）；没接入返回 None（fail-closed）。"""
    deck = getattr(actions_, 'deck', None)
    if deck is None or getattr(deck, 'gs', None) is not getattr(actions_, 'gs', None):
        return None
    return deck


def _need_gs(actions_):
    if actions_ is None or getattr(actions_, 'gs', None) is None:
        return {'ok': False, 'reason': '缺少对局上下文，无法判定牌库'}
    return None


def _first_matching(player, facts, spec):
    """本方牌库**从顶向下**第一张满足限定的实例。"""
    for inst in player.deck:
        if _card_matches(facts, inst.card_id, spec):
            return inst
    return None


# ── 1. 从卡组顶按限定抽取 ──────────────────────────────────────────────────
_DRAW_TOP_RE = re.compile(
    _PREFIX + r'(?:抽取卡组顶的?(?P<raw1>[^，。；]{1,20}?)'
              r'|抽 *(?P<count>\d+) *张卡组顶的?(?P<raw2>[^，。；]{1,20}?))'
              r'(?P<shuffle>[，,]\s*洗切卡组)?' + _CLAUSE_END)


@pattern('draw_deck_top_filtered')
def _draw_deck_top_filtered(actions, side, text, card_id):
    """「抽取卡组顶<限定>。」／「抽 1 张卡组顶的<限定>。」→ 卡组顶向下第一张满足者入手。"""
    full = text or ''
    match = _DRAW_TOP_RE.search(full)
    if match is None or not _lead_ok(match):
        return None
    raw = (match.group('raw1') or match.group('raw2') or '').strip()
    count = match.group('count')
    if count is not None and int(count) != 1:
        return None
    shuffle = bool(match.group('shuffle'))
    spec = _parse_deck_filter(raw)
    if spec is None:
        return None
    if not _rest_is_planned(full, match.start(), match.end()):
        return None

    def run(actions_, side_, target=None, **_ignored):
        missing = _need_gs(actions_)
        if missing is not None:
            return missing
        gs = actions_.gs
        facts = gs.facts
        player = gs.players[side_]
        base = {'name': 'draw_deck_top_filtered', 'filter': raw, 'filter_spec': _spec_note(spec),
                'count': 1, 'shuffle_after': shuffle, 'assumption': DRAW_ASSUMPTION}
        if shuffle and _deck_context(actions_) is None:
            return dict(base, ok=False, reason='未接入整局牌库上下文，无法按牌文洗切')
        found = _first_matching(player, facts, spec)
        if found is None:
            return dict(base, ok=False, drawn=[],
                        reason='牌库里没有满足“%s”的牌（整条拒绝、零改动）' % raw)
        if len(player.hand) >= HAND_LIMIT.value:
            return dict(base, ok=False, drawn=[], reason='手牌已满',
                        detail='余 %d 位' % (HAND_LIMIT.value - len(player.hand)))
        player.deck.remove(found)
        player.hand.append(found)
        found.move_to(HAND)
        actions_.mutations.append(Mutation('draw_deck_top_filtered', found, by=side_, zone=HAND))
        gs.log.append(('draw_deck_top_filtered', side_, found.inst, found.card_id))
        from event_hooks import notify_draw
        notify_draw(actions_, side_, 1, cards=[found.inst])
        out = dict(base, ok=True, drawn=[found.inst], card_id=found.card_id,
                   deck_size=len(player.deck))
        if shuffle:
            player.deck = _deck_context(actions_).rng.shuffle(player.deck)
            out['shuffled'] = True
        return out

    return {'name': 'draw_deck_top_filtered', 'count': 1, 'filter': raw,
            'filter_spec': _spec_note(spec), 'shuffle_after': shuffle,
            'run': run, 'requires_target': False, 'assumption': DRAW_ASSUMPTION}


# ── 2. 卡组顶那张牌加入支援阵线 ────────────────────────────────────────────
_TAKE_TOP_RE = re.compile(
    _PREFIX + r'将 *卡组顶的? *1 *张(?P<raw>[^，。；]{1,20}?)加入支援阵线' + _CLAUSE_END)


@pattern('take_deck_top_to_support')
def _take_deck_top_to_support(actions, side, text, card_id):
    """「将卡组顶的 1 张<限定>加入支援阵线。」→ 从顶向下第一张满足者入场（不扣费）。"""
    full = text or ''
    match = _TAKE_TOP_RE.search(full)
    if match is None or not _lead_ok(match):
        return None
    raw = match.group('raw').strip()
    spec = _parse_deck_filter(raw)
    if spec is None:
        return None
    if not _rest_is_planned(full, match.start(), match.end()):
        return None

    def run(actions_, side_, target=None, **_ignored):
        missing = _need_gs(actions_)
        if missing is not None:
            return missing
        gs = actions_.gs
        facts = gs.facts
        player = gs.players[side_]
        base = {'name': 'take_deck_top_to_support', 'filter': raw, 'filter_spec': _spec_note(spec),
                'destination': SUPPORT, 'assumption': TAKE_ASSUMPTION}
        found = _first_matching(player, facts, spec)
        if found is None:
            return dict(base, ok=False, placed=[],
                        reason='牌库里没有满足“%s”的牌（整条拒绝、零改动）' % raw)
        if player.free_slots(SUPPORT) <= 0:
            return dict(base, ok=False, placed=[], reason='支援阵线已满（整条拒绝、零改动）')
        player.deck.remove(found)
        slot = player.place(found, SUPPORT)
        if slot is None:                      # 预检后不可达；真出现就如实报错
            return dict(base, ok=False, placed=[], reason='支援阵线在置入时已满，加入失败')
        found.deployed_turn = gs.turn          # 召唤失调口径（同 spawn_ops.spawn_unit）
        actions_.mutations.append(Mutation('take_deck_top_to_support', found, by=side_,
                                           zone=SUPPORT, slot=slot))
        gs.log.append(('take_deck_top_to_support', side_, found.inst, found.card_id, slot))
        return dict(base, ok=True, placed=[found.inst], card_id=found.card_id, slot=slot,
                    deck_size=len(player.deck))

    return {'name': 'take_deck_top_to_support', 'count': 1, 'filter': raw,
            'filter_spec': _spec_note(spec), 'destination': SUPPORT,
            'run': run, 'requires_target': False, 'assumption': TAKE_ASSUMPTION}


# ── 3. 将 N 张“X”置于卡组顶 ────────────────────────────────────────────────
_NAMED_TOP_RE = re.compile(
    _PREFIX + r'将 *(?P<count>\d+) *张[“"](?P<name>[^”"]+)[”"]置于卡组顶' + _CLAUSE_END)
# 同句**尾子句**形态（`air_strips`「将 1 张“A”加入手中，将 1 张“B”置于卡组顶。」）：
# 前面那半句必须另有模板承接（由 `_rest_is_planned` 逐句核）。
_NAMED_TOP_TAIL_RE = re.compile(
    r'[，,]\s*将 *(?P<count>\d+) *张[“"](?P<name>[^”"]+)[”"]置于卡组顶' + _CLAUSE_END)


@pattern('named_to_deck_top')
def _named_to_deck_top(actions, side, text, card_id):
    """「将 N 张“X”置于卡组顶。」→ 新建 N 个同名实例放到牌库顶（不洗切）。"""
    full = text or ''
    match = _NAMED_TOP_RE.search(full) or _NAMED_TOP_TAIL_RE.search(full)
    if match is None:
        return None
    if 'lead' in match.groupdict() and not _lead_ok(match):
        return None
    count = int(match.group('count'))
    name = match.group('name').strip()
    if count < 1 or not name:
        return None
    if not _rest_is_planned(full, match.start(), match.end()):
        return None

    def run(actions_, side_, target=None, **_ignored):
        missing = _need_gs(actions_)
        if missing is not None:
            return missing
        gs = actions_.gs
        facts = gs.facts
        found = [cid for cid, raw in facts.catalog.cards.items() if raw.get('name') == name]
        base = {'name': 'named_to_deck_top', 'card_name': name, 'count': count,
                'destination': 'deck_top', 'assumption': NAMED_TOP_ASSUMPTION}
        if not found:
            return dict(base, ok=False, placed=[], reason='卡池里没有“%s”' % name)
        player = gs.players[side_]
        made = [gs.new_instance(found[0], side_, DECK) for _ in range(count)]
        player.deck[0:0] = made
        for inst in made:
            actions_.mutations.append(Mutation('named_to_deck_top', inst, by=side_, zone=DECK))
            gs.log.append(('named_to_deck_top', side_, inst.inst, inst.card_id))
        return dict(base, ok=True, placed=[inst.inst for inst in made], card_id=found[0],
                    deck_size=len(player.deck))

    return {'name': 'named_to_deck_top', 'count': count, 'card_name': name,
            'run': run, 'requires_target': False, 'assumption': NAMED_TOP_ASSUMPTION}


# ── 4. 从卡组顶移除 N 张牌 ─────────────────────────────────────────────────
_REMOVE_TOP_RE = re.compile(
    _PREFIX + r'(?:从卡组顶移除|移除卡组顶) *(?P<count>\d+) *张牌' + _CLAUSE_END)


@pattern('remove_deck_top_n')
def _remove_deck_top_n(actions, side, text, card_id):
    """「从卡组顶移除 N 张牌。」／「移除卡组顶 N 张牌。」→ 牌库顶 N 张进弃牌堆。"""
    full = text or ''
    match = _REMOVE_TOP_RE.search(full)
    if match is None or not _lead_ok(match):
        return None
    count = int(match.group('count'))
    if count < 1:
        return None
    if not _rest_is_planned(full, match.start(), match.end()):
        return None

    def run(actions_, side_, target=None, **_ignored):
        missing = _need_gs(actions_)
        if missing is not None:
            return missing
        gs = actions_.gs
        player = gs.players[side_]
        base = {'name': 'remove_deck_top_n', 'count': count, 'destination': DISCARD,
                'assumption': REMOVE_ASSUMPTION}
        if len(player.deck) < count:
            return dict(base, ok=False, removed=[],
                        reason='牌库不足（需要 %d 张，实际 %d 张）：整条拒绝、零改动'
                               % (count, len(player.deck)))
        top = list(player.deck[:count])
        for inst in top:
            player.deck.remove(inst)
            # 轮 335：`35th_mountain_rifles`「被从卡组中移除时，改为加入战场」。
            _rejoin = None
            try:
                import residual_family_f as _rff_deck
                _rejoin = _rff_deck.on_removed_from_deck(actions_, side_, inst)
            except Exception:                    # noqa: BLE001
                _rejoin = None
            if _rejoin and _rejoin.get('ok'):
                continue
            player.discard.append(inst)
            inst.move_to(DISCARD)
            actions_.mutations.append(Mutation('remove_deck_top_n', inst, by=side_,
                                               zone=DISCARD))
            gs.log.append(('remove_deck_top_n', side_, inst.inst, inst.card_id))
        return dict(base, ok=True, removed=[inst.inst for inst in top],
                    card_ids=[inst.card_id for inst in top], deck_size=len(player.deck),
                    discard_size=len(player.discard))

    return {'name': 'remove_deck_top_n', 'count': count, 'destination': DISCARD,
            'run': run, 'requires_target': False, 'assumption': REMOVE_ASSUMPTION}


# ── 5. 移除卡组顶的 N 张<兵种> ─────────────────────────────────────────────
_REMOVE_TOP_TYPED_RE = re.compile(
    _PREFIX + r'移除卡组顶的? *(?P<count>\d+) *张(?P<kind>空军|陆军|步兵|坦克|炮兵|战斗机|轰炸机)'
    + _CLAUSE_END)


@pattern('remove_deck_top_typed')
def _remove_deck_top_typed(actions, side, text, card_id):
    """「移除卡组顶的 N 张<兵种>。」→ 从顶向下第一张该兵种的牌进弃牌堆（返回其攻击力）。"""
    full = text or ''
    match = _REMOVE_TOP_TYPED_RE.search(full)
    if match is None or not _lead_ok(match):
        return None
    count = int(match.group('count'))
    if count != 1:
        return None
    kind = match.group('kind')
    spec = _parse_deck_filter(kind)
    if spec is None:
        return None
    if not _rest_is_planned(full, match.start(), match.end()):
        return None

    def run(actions_, side_, target=None, **_ignored):
        missing = _need_gs(actions_)
        if missing is not None:
            return missing
        gs = actions_.gs
        facts = gs.facts
        player = gs.players[side_]
        base = {'name': 'remove_deck_top_typed', 'kind': kind, 'count': 1,
                'destination': DISCARD, 'assumption': REMOVE_TYPED_ASSUMPTION}
        found = _first_matching(player, facts, spec)
        if found is None:
            return dict(base, ok=False, removed=[],
                        reason='牌库里没有%s（整条拒绝、零改动）' % kind)
        attack = facts.get(found.card_id)['attack']
        player.deck.remove(found)
        # 轮 335：`35th_mountain_rifles` 的卡组移除改加入战场。
        _rejoin2 = None
        try:
            import residual_family_f as _rff_deck2
            _rejoin2 = _rff_deck2.on_removed_from_deck(actions_, side_, found)
        except Exception:                        # noqa: BLE001
            _rejoin2 = None
        if _rejoin2 and _rejoin2.get('ok'):
            return dict(base, ok=True, removed=[found.inst], card_id=found.card_id,
                        attack=attack, deck_size=len(player.deck), rejoined=True)
        player.discard.append(found)
        found.move_to(DISCARD)
        actions_.mutations.append(Mutation('remove_deck_top_typed', found, by=side_,
                                           zone=DISCARD))
        gs.log.append(('remove_deck_top_typed', side_, found.inst, found.card_id))
        return dict(base, ok=True, removed=[found.inst], card_id=found.card_id,
                    attack=attack, deck_size=len(player.deck))

    return {'name': 'remove_deck_top_typed', 'kind': kind, 'count': 1,
            'destination': DISCARD, 'run': run, 'requires_target': False,
            'assumption': REMOVE_TYPED_ASSUMPTION}


# ── 6. 所有手牌洗入卡组后抽牌 ──────────────────────────────────────────────
_SHUFFLE_HAND_RE = re.compile(
    _PREFIX + r'将所有手牌洗入卡组，抽取 *(?P<spec>洗入数量加 *1|等量|等同于洗入数量) *的? *卡牌'
    + _CLAUSE_END)
_PLUS_ONE_RE = re.compile(r'加 *1')


@pattern('shuffle_hand_into_deck_draw')
def _shuffle_hand_into_deck_draw(actions, side, text, card_id):
    """「将所有手牌洗入卡组，抽取<洗入数量[加 1]>的卡牌。」→ 洗回整副后按数量抽牌。"""
    full = text or ''
    match = _SHUFFLE_HAND_RE.search(full)
    if match is None or not _lead_ok(match):
        return None
    plus_one = bool(_PLUS_ONE_RE.search(match.group('spec')))
    if not _rest_is_planned(full, match.start(), match.end()):
        return None

    def run(actions_, side_, target=None, resolving=None, **_ignored):
        missing = _need_gs(actions_)
        if missing is not None:
            return missing
        gs = actions_.gs
        player = gs.players[side_]
        base = {'name': 'shuffle_hand_into_deck_draw', 'plus_one': plus_one,
                'assumption': SHUFFLE_HAND_ASSUMPTION}
        deck = _deck_context(actions_)
        if deck is None:
            return dict(base, ok=False, reason='未接入整局牌库上下文，无法按牌文洗切')
        # goal 第 36 批：**排除正在结算的这张指令**（由 `play_order` 以 `resolving` 传入）。
        # 否则它会被洗进卡组，而 `play_order` 结算后仍要从手牌移除它 ⇒ ValueError。
        moved = [inst for inst in player.hand if inst is not resolving]
        for inst in moved:
            player.hand.remove(inst)
            player.deck.append(inst)
            inst.move_to(DECK)
            actions_.mutations.append(Mutation('shuffle_hand_into_deck', inst, by=side_,
                                               zone=DECK))
            gs.log.append(('shuffle_hand_into_deck', side_, inst.inst, inst.card_id))
        player.deck = deck.rng.shuffle(player.deck)
        count = len(moved) + (1 if plus_one else 0)
        drawn = deck.draw(side_, count, actions=actions_)
        return dict(base, ok=True, shuffled=len(moved), shuffled_in=[i.inst for i in moved],
                    draw_count=count, drawn=list(drawn['drawn']),
                    fatigue_damage=drawn['fatigue_damage'], overflow=drawn['overflow'],
                    deck_size=len(player.deck), hand_size=len(player.hand))

    return {'name': 'shuffle_hand_into_deck_draw', 'run': run, 'requires_target': False,
            'plus_one': plus_one, 'assumption': SHUFFLE_HAND_ASSUMPTION}
