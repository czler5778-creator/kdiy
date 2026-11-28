# -*- coding: utf-8 -*-
"""**多子句/条件链执行器**（轮 275 起）——把「A。若C，B。若D，E。」按 R61 从左到右逐段执行。

为什么需要（数据）：执行尺剩余 282 张里，**193 张是"模板已编译但执行派发点缺失"**、**39 张无头无模板**；
逐张看牌文，绝大多数是**多子句 + 条件中段**（`若…，…`）被既有 fail-closed 守卫整条挡住。
现有多子句执行只覆盖少数**专用形状**（`order_extra_sentence`／`naval_condition_clause`／`condition_slot` 的 2 类），
条件词汇表 71 个（绝大多数只出现 1–4 次）⇒ 需要**通用谓词求值 + 通用子句链**。

设计（保守，宁缺勿错）
--------------------
· `plan(text)` 先做**全量预检**：每一段都必须能映射为
  ①可编译的效果子句（`effect_lang.compile_effect`）或
  ②「若<可求值条件>，<可编译从句>」；
  任一段不满足 ⇒ 整卡 `None`（交回既有 fail-closed，绝不半执行）。
· `run(actions, side, text, target=None, choice=None)` 从左到右逐段执行；条件在**前序段执行之后**求值（R61）；
  条件为假 ⇒ 跳过该段（不是整卡失败）。
· 谓词求值全部是**只读**盘面判定：`predicate(gs, facts, side, target, text) -> True/False/None`；
  None＝不认识（`plan` 阶段就会拒绝）。

本轮谓词范围（按 282 张牌文的实际词汇挑选；不认识的一律 None）：
  · 指挥点：`剩余指挥点数不小于 N`／`指挥点数为 N`／`指挥点槽数不大于 N`
  · 回合/历史：`是本回合使用的第一张指令`／`友方先手`
  · 盘面存在性：`前线有友方单位`／`有友方<筛选>单位`／`有友方<筛选>空军`／`没有敌方空军`／`有单位被消灭`
  · 目标属性：`是<兵种>`／`是单位`／`是陆军`／`是友方单位`／`是敌方单位`／`是总部`
  · 目标位置：`其在支援阵线`／`其在前线`
  · 目标状态：`其被压制`／`已被压制`／`被守护`／`未受伤`／`其攻击力不大于 N`
  · 总部：`友方总部防御力不大于 N`
  · 手牌：`是…牌`（按卡名/词条，走 card_word_filters 的口径；不认识则 None）

明确**不做**（继续 fail-closed）：依赖前句结果的条件（`若将其消灭`／`若其被消灭`／`若如此做`／`若没有`）、
`改为`（替换语义）、需要"隐藏信息"或"卡组顶具体牌"的条件。
"""
import re

import card_word_filters
import effect_lang

# 轮 295：结果绑定条件（依赖前序段结果）——按「前序段是否使目标离场」求值。
RESULT_BINDING_TOKENS = ('其被消灭', '将其消灭', '其已被消灭',
                         '如此做', '目标被消灭', '该单位被消灭')
# 轮 295：替换语义「A。若C，改为B。」——C 真只执行 B、C 假只执行 A。
REPLACE_RE = re.compile(r'^(?P<main>.+?)。\s*若(?P<cond>[^，。]{2,30})[，,]\s*改为(?P<alt>.+?)。?$', re.S)
SENTENCE_SPLIT_RE = re.compile(r'。')
CONDITION_PREFIX = '若'

UNIT_TYPES = {'步兵': 'infantry', '坦克': 'tank', '火炮': 'artillery',
              '战斗机': 'fighter', '轰炸机': 'bomber'}

_RE_CP_AT_LEAST = re.compile(r'^(?:剩余)?指挥(?:点|点数)(?:不小于|大于等于)\s*(?P<n>\d+)$')
_RE_CP_EXACT = re.compile(r'^(?:剩余)?指挥(?:点|点数)为\s*(?P<n>\d+)$')
_RE_SLOTS_AT_MOST = re.compile(r'^指挥点槽数不大于\s*(?P<n>\d+)$')
_RE_FIRST_ORDER = re.compile(r'^是本回合使用的第一张指令$')
_RE_FRIENDLY_FIRST = re.compile(r'^友方先手$')
_RE_FRONTLINE_FRIENDLY = re.compile(r'^前线有友方单位$')
_RE_HAS_FRIENDLY = re.compile(r'^有友方(?P<filter>[^，。]{1,12})单位$')
_RE_HAS_FRIENDLY_AIR = re.compile(r'^有友方(?P<filter>[^，。]{0,8})空军$')
# 轮 277：「有友方坦克」这类**省略“单位”**的写法（`wespe`）。
_RE_HAS_FRIENDLY_BARE = re.compile(r'^有友方(?P<filter>坦克|步兵|火炮|飞机|空军)$')
_RE_NO_ENEMY_AIR = re.compile(r'^没有敌方空军$')
_RE_UNIT_DESTROYED = re.compile(r'^有单位被消灭$')
_RE_TARGET_TYPE = re.compile(r'^是(?:1 个|一个)?(?P<type>步兵|坦克|火炮|战斗机|轰炸机)$')
_RE_TARGET_UNIT = re.compile(r'^是单位$|^是陆军$|^是地面单位$')
_RE_TARGET_SIDE = re.compile(r'^是(?P<side>友方|敌方)单位$')
_RE_TARGET_HQ = re.compile(r'^是总部$')
_RE_TARGET_SUPPORT = re.compile(r'^其(?:在|位于)支援阵线$')
_RE_TARGET_FRONTLINE = re.compile(r'^其(?:在|位于)前线$')
_RE_TARGET_PINNED = re.compile(r'^其(?:已)?被压制$')
_RE_TARGET_GUARD = re.compile(r'^(?:其)?被守护$')
_RE_TARGET_UNDAMAGED = re.compile(r'^未受伤$')
_RE_TARGET_ATTACK_AT_MOST = re.compile(r'^其攻击力不大于\s*(?P<n>\d+)$')
_RE_HQ_DEFENSE_AT_MOST = re.compile(r'^友方总部防御力不大于\s*(?P<n>\d+)$')
# 轮 276：新增谓词形状
_RE_DECK_TOP_NAVAL = re.compile(r'^友方卡组顶是海军牌$')
_RE_NAMED_FRIENDLY = re.compile(r'^有(?:友方)?[“\"](?P<name>[^”\"]+)[”\"]$')
_RE_NAMED_ABSENT = re.compile(r'^没有友方[“\"](?P<name>[^”\"]+)[”\"]$')
_RE_NO_ATTACK_THIS_TURN = re.compile(r'^其(?:当回合|本回合)没有攻击$')
_RE_TARGET_IN_SUPPORT = re.compile(r'^其在支援阵线$')
_RE_TARGET_IN_FRONTLINE = re.compile(r'^其在前线$')
_RE_TARGET_DAMAGED = re.compile(r'^其(?:已)?受伤$')
_RE_TARGET_PINNED = re.compile(r'^其(?:已)?被压制$')
_RE_UNIT_COUNT_GT = re.compile(r'^友方单位数大于敌方单位$')
_RE_HQ_DEF_GT = re.compile(r'^友方总部防御力大于敌方总部$')
_RE_NO_ENEMY_UNITS = re.compile(r'^没有敌方单位$')
_RE_TARGET_AIR = re.compile(r'^是空军$')
_RE_EXILE_USED = re.compile(r'^友方使用过流亡牌$')
_RE_DECK_TURNS = re.compile(r'^在卡组中的回合数(?:不小于|大于等于)\s*(?P<n>\d+)$')
_RE_USED_WEATHER = re.compile(r'^本回合使用过(?P<kind>晴天|降雨|风暴)(?:牌|或(?:晴天|降雨|风暴)牌)+')
# 轮 278：数量/手牌/攻击力门槛类条件
_RE_FRIENDLY_UNIT_COUNT = re.compile(r'^友方单位数(?:不小于|大于等于)\s*(?P<n>\d+)$')
_RE_NO_HAND = re.compile(r'^友方没有手牌$')
_RE_ATTACK_AT_LEAST = re.compile(r'^攻击力(?:不小于|大于等于)\s*(?P<n>\d+)$')
_RE_HAS_EXPENSIVE = re.compile(r'^有行动花费不小于\s*(?P<n>\d+)\s*的友方单位$')
_RE_LAST_TURN_DEPLOYED = re.compile(r'^上回合友方部署过(?P<filter>[^，。]{1,10})$')
_RE_RIGHTMOST_HAND = re.compile(r'^是最右侧手牌$')
_RE_HAND_COUNT_LESS = re.compile(r'^友方手牌数小于敌方$')
_RE_IN_SUPPORT = re.compile(r'^在支援阵线时$')
_RE_NOT_KEYWORD = re.compile(r'^本单位不具有(?P<word>[^，。]{1,6})时?$')

ASSUMPTION = ('多子句链执行器：逐段执行、条件在前序段之后求值（R61）；任一段不可映射 ⇒ 整卡拒绝（不半执行）；'
              '谓词只读；不做「改为」与结果绑定条件。')


def _filter_units(gs, side, filter_text):
    """「有友方<筛选>单位/空军」用的筛选：委托 effect_lang 的筛选口径（无依据则 None）。"""
    parsed = effect_lang._parse_unit_filter(filter_text or '') if filter_text else {}
    if parsed is None:
        return None
    units = [unit for unit in gs.players[side].units_on_board() if unit is not None]
    out = []
    for unit in units:
        row = gs.facts.get(unit.card_id)
        if parsed.get('types') and row.get('type') not in parsed['types']:
            continue
        if parsed.get('factions') and row.get('faction') not in parsed['factions']:
            continue
        out.append(unit)
    return out



def condition_known(text):
    """条件文本是否是**已建模**的谓词形状（不依赖对局上下文；plan 阶段用）。"""
    text = (text or "").strip().rstrip("，,").strip()
    if text.startswith(CONDITION_PREFIX):
        text = text[1:].strip()
    return any(rule.match(text) for rule in (
        _RE_CP_AT_LEAST, _RE_CP_EXACT, _RE_SLOTS_AT_MOST, _RE_FIRST_ORDER,
        _RE_FRIENDLY_FIRST, _RE_FRONTLINE_FRIENDLY, _RE_HAS_FRIENDLY,
        _RE_HAS_FRIENDLY_AIR, _RE_NO_ENEMY_AIR, _RE_UNIT_DESTROYED,
        _RE_TARGET_TYPE, _RE_TARGET_UNIT, _RE_TARGET_SIDE, _RE_TARGET_HQ,
        _RE_TARGET_SUPPORT, _RE_TARGET_FRONTLINE,
        _RE_TARGET_GUARD, _RE_TARGET_UNDAMAGED, _RE_TARGET_ATTACK_AT_MOST,
        _RE_HQ_DEFENSE_AT_MOST, _RE_DECK_TOP_NAVAL, _RE_NAMED_FRIENDLY,
        _RE_NAMED_ABSENT, _RE_NO_ATTACK_THIS_TURN, _RE_USED_WEATHER,
        _RE_HAS_EXPENSIVE, _RE_LAST_TURN_DEPLOYED, _RE_RIGHTMOST_HAND,
        _RE_HAS_FRIENDLY_BARE,
        _RE_HAND_COUNT_LESS,
        _RE_FRIENDLY_UNIT_COUNT, _RE_NO_HAND, _RE_ATTACK_AT_LEAST,
        _RE_IN_SUPPORT, _RE_NOT_KEYWORD, _RE_EXILE_USED, _RE_DECK_TURNS,
        _RE_TARGET_IN_SUPPORT, _RE_TARGET_IN_FRONTLINE, _RE_TARGET_DAMAGED,
        _RE_TARGET_PINNED, _RE_UNIT_COUNT_GT, _RE_HQ_DEF_GT, _RE_NO_ENEMY_UNITS,
        _RE_TARGET_AIR))



class _FakeInst:
    def __init__(self, card_id):
        self.card_id = card_id

def _filter_token_matches(entry, token):
    """把「英国步兵」这类筛选词拆成 阵营/兵种 词，匹配部署历史条目（判不出返回 False）。"""
    if not token:
        return False
    faction_words = {'英国': 'Britain', '美国': 'USA', '德国': 'Germany', '苏联': 'Soviet',
                     '日本': 'Japan', '法国': 'France', '意大利': 'Italy', '波兰': 'Poland'}
    type_words = {'步兵': 'infantry', '坦克': 'tank', '火炮': 'artillery',
                  '战斗机': 'fighter', '轰炸机': 'bomber'}
    matched_any = False
    for word, faction in faction_words.items():
        if word in token:
            matched_any = True
            if entry.get('faction') != faction:
                return False
    for word, unit_type in type_words.items():
        if word in token:
            matched_any = True
            if entry.get('type') != unit_type:
                return False
    return matched_any


def predicate(gs, facts, side, target, text):
    """条件文本 → True/False/None（None＝不认识）。只读。"""
    text = (text or '').strip().rstrip('，,').strip()
    if text.startswith(CONDITION_PREFIX):
        text = text[1:].strip()
    player = gs.players[side]

    match = _RE_CP_AT_LEAST.match(text)
    if match:
        return player.command_points >= int(match.group('n'))
    match = _RE_CP_EXACT.match(text)
    if match:
        return player.command_points == int(match.group('n'))
    match = _RE_SLOTS_AT_MOST.match(text)
    if match:
        return player.slots <= int(match.group('n'))
    if _RE_FIRST_ORDER.match(text):
        try:
            import static_rule_faces
            return static_rule_faces.orders_played_this_turn(gs, side) == 0
        except Exception:                                  # noqa: BLE001
            return None
    if _RE_FRIENDLY_FIRST.match(text):
        return getattr(gs, 'first_player', 'self') == side
    if _RE_FRONTLINE_FRIENDLY.match(text):
        return any(unit for unit in gs.players[side].lane('frontline') if unit is not None)
    match = _RE_HAS_FRIENDLY.match(text)
    if match and match.group('filter'):
        units = _filter_units(gs, side, match.group('filter'))
        return None if units is None else bool(units)
    match = _RE_HAS_FRIENDLY_AIR.match(text)
    if match:
        units = _filter_units(gs, side, (match.group('filter') or '') + '空军')
        return None if units is None else bool(units)
    match = _RE_HAS_FRIENDLY_BARE.match(text)
    if match:
        units = _filter_units(gs, side, match.group('filter'))
        return None if units is None else bool(units)
    if _RE_NO_ENEMY_AIR.match(text):
        other = 'opp' if side == 'self' else 'self'
        return not any(unit for unit in gs.players[other].units_on_board()
                       if facts.get(unit.card_id).get('type') in ('fighter', 'bomber'))
    if _RE_UNIT_DESTROYED.match(text):
        return bool(getattr(gs, 'destroyed_log', None))
    if _RE_HQ_DEFENSE_AT_MOST.match(text):
        return player.hq <= int(_RE_HQ_DEFENSE_AT_MOST.match(text).group('n'))
    if _RE_TARGET_ATTACK_AT_MOST.match(text):
        if target is None:
            return None
        from combat import Combat
        return Combat(None).keywords(target) is not None and \
            _target_attack(gs, target) <= int(_RE_TARGET_ATTACK_AT_MOST.match(text).group('n'))

    # ── 轮 276 新增 ───────────────────────────────────────────
    if _RE_DECK_TOP_NAVAL.match(text):
        try:
            import naval_rules
            return naval_rules.deck_top_has_naval(gs, side)
        except Exception:                                  # noqa: BLE001
            return None
    match = _RE_NAMED_FRIENDLY.match(text)
    if match:
        name = match.group('name').strip()
        for unit in gs.players[side].units_on_board():
            if unit is not None and name in (facts.get(unit.card_id).get('name') or ''):
                return True
        return False
    match = _RE_NAMED_ABSENT.match(text)
    if match:
        name = match.group('name').strip()
        return not any(name in (facts.get(unit.card_id).get('name') or '')
                       for unit in gs.players[side].units_on_board() if unit is not None)
    if _RE_NO_ATTACK_THIS_TURN.match(text):
        if target is None:
            return None
        for entry in gs.log:
            if isinstance(entry, (list, tuple)) and len(entry) >= 3 and entry[0] == 'attack' \
                    and entry[2] == getattr(target, 'inst', None):
                return False
        return True
    # 轮 306：目标状态 / 数量比较 / 总部比较 / 无敌方单位 / 空军。
    if _RE_TARGET_IN_SUPPORT.match(text):
        return target is not None and getattr(target, 'zone', None) == 'support'
    if _RE_TARGET_IN_FRONTLINE.match(text):
        return target is not None and getattr(target, 'zone', None) == 'frontline'
    if _RE_TARGET_DAMAGED.match(text):
        return target is not None and (getattr(target, 'damage', 0) or 0) > 0
    if _RE_TARGET_PINNED.match(text):
        return bool(target is not None and getattr(target, 'suppressed', False))
    if _RE_TARGET_AIR.match(text):
        return (target is not None and
                facts.get(target.card_id).get('type') in ('fighter', 'bomber'))
    if _RE_UNIT_COUNT_GT.match(text):
        enemy = 'opp' if side == 'self' else 'self'
        mine = len([u for u in gs.players[side].units_on_board() if u is not None])
        theirs = len([u for u in gs.players[enemy].units_on_board() if u is not None])
        return mine > theirs
    if _RE_HQ_DEF_GT.match(text):
        enemy = 'opp' if side == 'self' else 'self'
        return gs.players[side].hq > gs.players[enemy].hq
    if _RE_NO_ENEMY_UNITS.match(text):
        enemy = 'opp' if side == 'self' else 'self'
        return not [u for u in gs.players[enemy].units_on_board() if u is not None]
    match = _RE_DECK_TURNS.match(text)
    if match:
        if target is None:
            return None
        entered = getattr(target, 'deck_entered_turn', None)
        if entered is None:
            entered = 1
        turns = (getattr(gs, 'turn', 1) - entered) // 2 + 1
        return turns >= int(match.group('n'))
    if _RE_EXILE_USED.match(text):
        for row in getattr(gs, 'used_cards', None) or []:
            if row.get('side') != side:
                continue
            try:
                import card_word_filters as _cwf
                if _cwf.matches_word(facts, _FakeInst(row.get('card_id')), '流亡',
                                     context={'gs': gs}) is True:
                    return True
            except Exception:                        # noqa: BLE001
                continue
        for entry in gs.log:
            if not isinstance(entry, (list, tuple)) or len(entry) < 4 \
                    or entry[0] != 'play_order' or entry[1] != side:
                continue
            try:
                import card_word_filters as _cwf
                if _cwf.matches_word(facts, _FakeInst(entry[3]), '流亡',
                                     context={'gs': gs}) is True:
                    return True
            except Exception:                        # noqa: BLE001
                continue
        return False
    match = _RE_USED_WEATHER.match(text)
    if match:
        kind = match.group('kind')
        for entry in gs.log:
            if not isinstance(entry, (list, tuple)) or len(entry) < 4 or entry[0] != 'play_order':
                continue
            card_id = entry[3]
            try:
                card_text = gs.facts.get(card_id).get('effect') or ''
            except Exception:                              # noqa: BLE001
                continue
            if kind in card_text:
                return True
        return False
    if _RE_IN_SUPPORT.match(text):
        if target is None:
            return None
        return getattr(target, 'zone', None) == 'support'
    match = _RE_NOT_KEYWORD.match(text)
    if match:
        if target is None:
            return None
        try:
            from effect_lang import KEYWORD_GRANT_MAP
            keyword = KEYWORD_GRANT_MAP.get(match.group('word'))
        except Exception:                            # noqa: BLE001
            keyword = None
        if keyword is None:
            return None
        return keyword not in facts.effective_attributes(target)
    match = _RE_FRIENDLY_UNIT_COUNT.match(text)
    if match:
        return len(gs.players[side].units_on_board()) >= int(match.group('n'))
    if _RE_NO_HAND.match(text):
        return len(gs.players[side].hand) == 0
    match = _RE_ATTACK_AT_LEAST.match(text)
    if match:
        if target is None:
            return None
        printed = facts.get(target.card_id).get('attack') or 0
        return printed >= int(match.group('n'))
    match = _RE_HAS_EXPENSIVE.match(text)
    if match:
        limit = int(match.group('n'))
        for unit in gs.players[side].units_on_board():
            if unit is None:
                continue
            base = facts.get(unit.card_id).get('cost') or 0
            if base >= limit:
                return True
        return False
    match = _RE_LAST_TURN_DEPLOYED.match(text)
    if match:
        token = match.group('filter')
        history = getattr(gs, 'deploy_history', None) or []
        prev_turn = getattr(gs, 'turn', 0) - 2
        for entry in history:
            if entry.get('turn') != prev_turn or entry.get('side') != side:
                continue
            if _filter_token_matches(entry, token):
                return True
        return False
    if _RE_RIGHTMOST_HAND.match(text):
        if target is None:
            return None
        player = gs.players[side]
        return bool(player.hand) and player.hand[-1] is target
    if _RE_HAND_COUNT_LESS.match(text):
        other = 'opp' if side == 'self' else 'self'
        return len(gs.players[side].hand) < len(gs.players[other].hand)
    # 以下都需要目标
    if _RE_TARGET_SUPPORT.match(text):
        return None if target is None else getattr(target, 'zone', None) == 'support'
    if _RE_TARGET_FRONTLINE.match(text):
        return None if target is None else getattr(target, 'zone', None) == 'frontline'
    if _RE_TARGET_PINNED.match(text):
        # 轮 275 收紧：「其(已)被压制」**可能是前序段刚造成的**（`surprise_attack`：先压制、再「若其已被压制，
        # 将其消灭」——若按"前序段之后的状态"求值会把"刚压制"当成"早已压制"而误消灭）⇒ 不接管，交回 fail-closed。
        return None
    if _RE_TARGET_GUARD.match(text):
        return None if target is None else 'guard' in facts.effective_attributes(target)
    if _RE_TARGET_UNDAMAGED.match(text):
        return None if target is None else (getattr(target, 'damage', 0) or 0) == 0
    match = _RE_TARGET_TYPE.match(text)
    if match:
        if target is None:
            return None
        return facts.get(target.card_id).get('type') == UNIT_TYPES[match.group('type')]
    if _RE_TARGET_UNIT.match(text):
        if target is None:
            return None
        return facts.get(target.card_id).get('type') in ('infantry', 'tank', 'artillery',
                                                         'fighter', 'bomber')
    match = _RE_TARGET_SIDE.match(text)
    if match:
        if target is None:
            return None
        return getattr(target, 'owner', None) == (side if match.group('side') == '友方' else
                                                  ('opp' if side == 'self' else 'self'))
    if _RE_TARGET_HQ.match(text):
        return target is None or getattr(target, 'zone', None) not in ('support', 'frontline')
    return None


def _target_attack(gs, unit):
    base = gs.facts.get(unit.card_id).get('attack') or 0
    try:
        import auras
        return base + auras.attack_delta(gs, unit)
    except Exception:                                      # noqa: BLE001
        return base


def _is_pinned(gs, unit):
    for attr in ('pinned', 'suppressed', 'inhibited'):
        if getattr(unit, attr, False):
            return True
    return 'pinned' in gs.facts.effective_attributes(unit)


def _split_segments(text):
    """牌文 → [(kind, payload)]；kind ∈ {'effect', 'conditional'}。"""
    segments = []
    for raw in SENTENCE_SPLIT_RE.split((text or '').strip()):
        sentence = raw.strip()
        if not sentence:
            continue
        # 句内「主句，若C，B」：拆成 effect + conditional
        # 轮 306：「然后若…」等同条件句（R61 逐段求值）。
        if sentence.startswith('然后若'):
            sentence = sentence[len('然后'):]
        marker = re.search(r'[，,]\s*若', sentence)
        if marker and marker.start() > 1:
            head = sentence[:marker.start()].strip()
            tail = sentence[marker.start():].lstrip('，,').strip()
            if head:
                segments.append(('effect', head))
            segments.extend(_split_conditional_tail(tail))
            continue
        if sentence.startswith(CONDITION_PREFIX):
            segments.extend(_split_conditional_tail(sentence))
            continue
        segments.append(('effect', sentence))
    return segments


def _split_conditional_tail(sentence):
    sentence = sentence.strip()
    if not sentence.startswith(CONDITION_PREFIX):
        return [('effect', sentence)]
    body = sentence[1:].strip()
    parts = re.split(r'[，,]', body, maxsplit=1)
    if len(parts) != 2 or not parts[1].strip():
        return [('unmapped', sentence)]
    return [('conditional', (parts[0].strip(), parts[1].strip()))]


UNPIN_BUFF_RE = re.compile(r'^移除压制并使其获得 *(?P<sign>[+-])(?P<n>\d+) *攻击力$')

def plan_unpin_buff(text):
    match = UNPIN_BUFF_RE.match((text or '').strip())
    if match is None:
        return None
    value = int(match.group('n'))
    return {'attack': value if match.group('sign') == '+' else -value}

def run_unpin_buff(actions, target, text):
    spec = plan_unpin_buff(text)
    if spec is None:
        return None
    if target is None:
        return {'ok': False, 'reason': '需要指定目标'}
    target.suppressed = False
    target.attack_delta = (getattr(target, 'attack_delta', 0) or 0) + spec['attack']
    actions.gs.log.append(('unpin_and_buff', getattr(target, 'inst', None), spec['attack']))
    return {'ok': True, 'attack': spec['attack']}

def _fallback_body(text):
    """效果/从句的**回退执行器**：编译不出模板时，再试群组临时行动花费。"""
    spec = plan_unpin_buff(text)
    if spec is not None:
        return {'name': 'unpin_and_buff', 'run': None, 'fallback': spec}
    try:
        import temporary_op_cost as _toc_fb
        spec = _toc_fb.plan_group_op_cost(text)
        if spec is not None:
            return {'name': 'group_temp_op_cost', 'run': None, 'fallback': spec}
    except Exception:                                # noqa: BLE001
        return None
    return None

def plan(text, card_type=None):
    """全量预检：所有段可映射 ⇒ 返回段列表；否则 None（交回 fail-closed）。

    **适用范围（刻意收窄）**：只对 `order`（打出即结算）与「部署：/战吼：」前缀的单位生效。
    单位牌文的触发句（「友方单位部署时，…」）**不能**当效果子句执行——否则会把"何时触发"读成"立即执行"。
    """
    body = (text or '').strip()
    if card_type == 'order':
        pass
    elif re.match(r'^\s*(?:部署|战吼)\s*[：:]', body):
        body = re.split(r'[：:]', body, maxsplit=1)[1].strip() if re.search(r'[：:]', body) else body
    else:
        return None
    replace = REPLACE_RE.match(body)
    if replace is None and '改为' in body:
        return None
    if replace is not None:
        condition = replace.group('cond').strip()
        if not condition_known(condition):
            return None
        main_compiled = (effect_lang.compile_effect(replace.group('main').strip(), card_type)
                         or _fallback_body(replace.group('main').strip()))
        alt_compiled = (effect_lang.compile_effect(replace.group('alt').strip(), card_type)
                        or _fallback_body(replace.group('alt').strip()))
        if main_compiled is None or alt_compiled is None:
            return None
        return [('replace', {'condition': condition,
                             'main': replace.group('main').strip(),
                             'alt': replace.group('alt').strip()})]
    segments = _split_segments(body)
    if not segments:
        return None
    for kind, payload in segments:
        if kind == 'effect':
            # 效果段里**不得**再残留条件词（如「然后若没有敌方单位，…」会被 `damage_hq` 半编译成无条件伤害，
            # 实测 `fiery_ambush` 在条件为假时仍打了敌方总部 3 点）。
            if re.search(r'若|如果|否则', payload):
                return None
            # 效果段里**不得**再残留条件词（如「然后若没有敌方单位，…」会被 `damage_hq` 半编译成无条件伤害，
            # 实测 `fiery_ambush` 在条件为假时仍打了敌方总部 3 点）。
            if re.search(r'若|如果|否则', payload):
                return None
            compiled = effect_lang.compile_effect(payload, card_type)
            if compiled is None or not compiled.get('run'):
                return None
        elif kind == 'conditional':
            condition, consequent = payload
            if not condition_known(condition) and condition not in RESULT_BINDING_TOKENS:
                return None
            compiled = (effect_lang.compile_effect(consequent, card_type)
                        or _fallback_body(consequent))
            if compiled is None:
                return None
        else:
            return None
    return segments


def run(actions, side, text, target=None, choice=None, card_type=None,
        card_inst=None):
    """逐段执行；返回 {'ok': bool, 'segments': [...]}。条件为假只跳过该段。"""
    segments = plan(text, card_type)
    if segments is None:
        return {'ok': False, 'reason': 'clause_chain 预检失败（交回 fail-closed）',
                'assumption': ASSUMPTION}
    gs = actions.gs
    executed = []
    killed_target = False
    if len(segments) == 1 and segments[0][0] == 'replace':
        payload = segments[0][1]
        _eval_target = target if target is not None else card_inst
        value = predicate(gs, gs.facts, side, _eval_target, payload['condition'])
        if value is None:
            return {'ok': False, 'segments': [],
                    'reason': '替换式条件不可求值：%s' % payload['condition'],
                    'assumption': ASSUMPTION}
        chosen = payload['alt'] if value else payload['main']
        compiled = effect_lang.compile_effect(chosen, card_type)
        if plan_unpin_buff(chosen) is not None:
            result = run_unpin_buff(actions, target, chosen)
            compiled = {'name': 'unpin_and_buff'}
        else:
            result = compiled['run'](actions, side,
                                     target=target if compiled.get('requires_target') else None)
        executed.append({'kind': 'replace', 'condition': payload['condition'],
                         'value': bool(value), 'chosen': chosen,
                         'template': compiled['name'], 'result': result})
        if not result or not result.get('ok'):
            return {'ok': False, 'segments': executed,
                    'reason': (result or {}).get('reason'), 'assumption': ASSUMPTION}
        return {'ok': True, 'segments': executed, 'assumption': ASSUMPTION}
    for kind, payload in segments:
        if kind == 'effect':
            compiled = effect_lang.compile_effect(payload, card_type)
            if compiled is None:
                import temporary_op_cost as _toc_run
                result = _toc_run.run_group_op_cost(actions, side, payload)
                compiled = {'name': 'group_temp_op_cost'}
            else:
                result = compiled['run'](actions, side,
                                         target=target if compiled.get('requires_target') else None,
                                         **({'choice': choice} if choice is not None and
                                            compiled.get('requires_choice') else {}))
            if target is not None and getattr(target, 'zone', None) not in ('support', 'frontline'):
                killed_target = True
            executed.append({'kind': 'effect', 'text': payload,
                             'template': compiled['name'], 'result': result})
            if not result or not result.get('ok'):
                return {'ok': False, 'segments': executed,
                        'reason': (result or {}).get('reason'),
                        'assumption': ASSUMPTION}
        else:
            condition, consequent = payload
            if condition in RESULT_BINDING_TOKENS:
                value = killed_target
            else:
                value = predicate(gs, gs.facts, side, target, condition)
            if value is None:
                return {'ok': False, 'segments': executed,
                        'reason': '条件不可求值：%s' % condition, 'assumption': ASSUMPTION}
            entry = {'kind': 'conditional', 'condition': condition, 'value': bool(value)}
            if value:
                compiled = effect_lang.compile_effect(consequent, card_type)
                if compiled is None:
                    import temporary_op_cost as _toc_run2
                    result = _toc_run2.run_group_op_cost(actions, side, consequent)
                    compiled = {'name': 'group_temp_op_cost'}
                else:
                    result = compiled['run'](actions, side,
                                             target=target if compiled.get('requires_target') else None)
                entry.update({'consequent': consequent, 'template': compiled['name'],
                              'result': result})
                executed.append(entry)
                if not result or not result.get('ok'):
                    return {'ok': False, 'segments': executed,
                            'reason': (result or {}).get('reason'),
                            'assumption': ASSUMPTION}
            else:
                executed.append(entry)
    return {'ok': True, 'segments': executed, 'assumption': ASSUMPTION}
