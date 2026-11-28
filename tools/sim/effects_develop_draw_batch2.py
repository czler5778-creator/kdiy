"""「开发／限定抽取」族余量批（batch2）：**限定目标移动**、**具名填入阵线**、**激活手牌反制**。

为什么单独成层：batch1（`effects_develop_draw_batch.py`）接完筛选词池的开发／精英随机加入／
分别加入／多限定抽取后，「开发/限定抽取」族仍未命中的 43 张里，多数是**未建模机制**
（复制／转换／明牌／研发／主国／海军／条件槽／观察者派发）。本层只挑**形状唯一、写点已存在**
的写法，且刻意避开同日已落地的兄弟族批（`effects_deck_top_batch` 卡组顶、`effects_zone_modifier_batch`
手牌/卡组区间修正）已经承接或明确拒绝的形状：

  1. `bounce_typed_to_hand`「（部署：）将 1 个敌方<兵种/国家>返回手牌。」
     · `fw_190_jagdbomber`「部署：将 1 个敌方陆军返回手牌。」
       （英文 "Deployment: Send an enemy ground unit to hand."；客户端 op
       `GetOppositeSide`＋`GetTargetedCard`＋`MoveUnitFromBoardToOwnersHand`）
     ——历史 `effect_lang.bounce_to_hand` 的正则**要求牌文里出现「单位/目标」二字**，
     本卡牌文写「敌方陆军」而省略了「单位」，因此整条落空；本层只补这一种写法
     （筛选词以「单位／目标」收尾时**返回 None**，仍让历史模板承接，不重复命中）。
  2. `steal_target_into_deck`「将 1 个敌方<限定>洗入<友方|敌方>卡组。」
     · `cobelligerents`「将 1 个敌方单位洗入友方卡组。」
       （英文 "Target enemy unit is shuffled into your deck."；客户端 op
       `GetOppositeSide`＋`GetTargetedCard`＋`StealCardFromBoardToDeck`）
     ——"洗入"沿用 `effect_lang.shuffle_named_into_deck` 的口径：加入牌库后用本局种子
     **洗切整副牌库**；接管（steal）用 `effects_control` 的既有写点 `inst.owner = 新归属`。
  3. `named_fill_support_until_full`「将数个“X”加入支援阵线，直到已满。」
     · `hms_hermes`「将数个“剑鱼 Mk I”加入支援阵线，直到已满。」
       （客户端 op `SpawnCardOnBattlefield`＋`GetSupportLineLocationBySide`）
     ——历史 `effect_lang.add_named_to_support` 只吃**数字**张数（`将 N 个“X”…`），
     「数个…直到已满」的量词与"填到满"语义都没接；本层按支援阵线剩余格数填满。
  4. `named_add_to_support_measure`「将 N **张**“X”加入支援阵线。」
     · `jger_battalion_2`「部署：将 1 张“游击队员”加入支援阵线。」
     ——**措辞加宽**（历史模板只吃量词「个」，本卡写「张」）。语义与
     `effect_lang.add_named_to_support` 完全一致；修共享文件（把「个」放宽为「[张个]」）
     更彻底，但本轮写入范围禁止改既有文件，故以本层模板承接并在此登记。
  5. `activate_random_hand_counter`「（友方回合结束时，）随机激活手牌中的 1 张反制。」
     · `fieseler_fi_156`「友方回合结束时，随机激活手牌中的 1 张反制。」
       （客户端 op `GetCardsInHandBySide`＋`GetRandomCard`＋`PlayCardDirectlyFromHand`）
     ——派发用**既有**通用回合结束执行器：模板声明 `needs_turn_end_hook=True`／
     `trigger_side='self'`，`turn_flow.end` ④ 段逐实例编译后调用 `run`（与
     `effects_transform_batch` 同一约定）；"激活"复用既有原语 `actions.activate_counter`
     （含支付其花费、置 `counter_activated`）。

## 判定与边界（宁可拒绝也不近似）

  · 筛选词只认**卡池字段能直接判定**的：`faction`／`type`（`effect_lang._parse_unit_filter`
    同一份口径）＋本层的目标归属词「敌方／友方」；`海军`（R22 卡名前缀）／`特种`（R26 id 名单）／
    `流亡`／`研发`／`主国`／`构筑之外的` 一律拒绝（无卡池字段或非本批形状）；
  · 子句头＝行首或 `：；`／空白之后，另接受「…时／后，」**触发**从句前缀与掩码形态「〇…，」；
    **条件**从句前缀（`若／如果／否则／改为`）拒绝——掩码只替换从句正文、保留逗号，
    放行会把条件当无条件（沿用 batch1／`effects_develop_counted` 第四十七批口径）；
  · 命中片段之后到文本末尾只允许句号／分号／空白（`_TAIL`）⇒ **多子句牌文一律不接**，不半编译；
  · 需要目标的模板声明 `requires_target=True`，`run` 在没有 target 时如实拒绝、零改动。

## 派发与消费者纪律

  实测执行路径只跑 `compile_effect` 选中的那一条模板（指令→`Actions.play_order`；
  部署→`deploy_effects.DeployEffectRule.apply`；回合结束->`turn_flow.end` ④/⑤ 段）。
  因此：①本层模板必须自己吃下整段牌文；②需要 `needs_turn_end_hook` 的牌（`fieseler_fi_156`）
  由 ④ 段按 `trigger_side` 派发，⑤ 段（`event_program.plan_turn_end`）会因为 ④ 已接手而跳过，
  不会双倍结算；③本层**不接**需要新观察者/条件槽的写法（例：`43_infantry_regiment`
  「友方回合结束时，若卡组顶是偶数花费的牌，将其抽取。」——`turn_flow` ④ 段有
  `_UNMODELED_COND_RE`（`若|如果|否则`）守卫会跳过、⑤ 段要求整句能落进
  `event_program.BODY_SHAPES`，两头都不通 ⇒ 整条拒绝，见交付报告）。

## 未核实口径（写进 `assumption`）

  · 「返回手牌」沿用 `effect_lang._bounce`：手牌上限 9 时**拒绝执行**（不改成弃牌）、
    不阻挡"无法撤退/山地"（返回手牌不是撤退）；
  · 「洗入」＝追加到牌库后**用本局种子洗切整副牌库**；"接管"后 `owner` 变更为施放者，
    该卡此后被消灭时进谁的弃牌堆**未核实**（沿用 `effects_control` 的 owner 改写写点，未入其控制台账）；
  · 「直到已满」按支援阵线**剩余格数**填满；已满时按 PLAYER-043 口径"效果仍结算、加入 0 张"；
  · 「激活」＝`actions.activate_counter`（支付该反制花费）；客户端图证据是
    `PlayCardDirectlyFromHand`，是否**免费**激活**未核实**（若所有者裁定免费，本模板需改一行）；
    指挥点不足或没有未激活的反制时如实拒绝、零改动；`随机`一律走引擎种子源（裁定 R2）。
"""
import re

from effect_lang import (FILTER_NEGATION_PREFIXES, _bounce, _parse_unit_filter)
from effect_registry import declare_priority, pattern
from facts import DECK, SUPPORT

declare_priority(('bounce_typed_to_hand', 'steal_target_into_deck',
                  'named_fill_support_until_full', 'named_add_to_support_measure',
                  'activate_random_hand_counter'))

SIDE_WORDS = {'敌方': 'opp', '友方': 'self'}
DEST_WORDS = {'友方': 'self', '自身': 'self', '敌方': 'opp'}
_QUOTE_RE = re.compile(r'[“”"‘’]')
_CONDITION_LEAD_RE = re.compile(r'(?:若|如果|否则|改为)')
_UNIT_TAIL_RE = re.compile(r'(?:单位|目标)$')

_HEAD = r'(?:^|[：；\s])'
_LEAD = r'(?P<lead>(?:[^，。]{1,24}?[时后][，,]\s*|〇+[，,]\s*)?)'
_TAIL = r'(?:[。；\s])*$'

_BOUNCE_RE = re.compile(_HEAD + _LEAD + r'将 *(?P<count>\d+) *个 *(?P<filter>[^，。；]{1,16}?)'
                        r'返回 *(?:其?所有者)?手[中牌]' + _TAIL)
_STEAL_RE = re.compile(_HEAD + _LEAD + r'将 *(?P<count>\d+) *个 *(?P<filter>[^，。；]{1,16}?)'
                       r'洗入 *(?P<dest>友方|敌方|自身)?卡组' + _TAIL)
_FILL_RE = re.compile(_HEAD + _LEAD + r'将 *(?P<count>数个|数张) *[“"](?P<name>[^”"]+)[”"] *'
                      r'加入支援阵线 *[，,] *直到已满' + _TAIL)
_MEASURE_RE = re.compile(_HEAD + _LEAD + r'将 *(?P<count>\d+) *张 *[“"](?P<name>[^”"]+)[”"] *'
                         r'加入支援阵线' + _TAIL)
_COUNTER_RE = re.compile(_HEAD + _LEAD + r'随机激活手牌中的 *(?P<count>\d+) *张 *反制' + _TAIL)

BOUNCE_ASSUMPTION = ('「返回手牌」复用 effect_lang._bounce：其所有者手牌达上限 9 时拒绝执行'
                     '（官方：达到上限后无法增加手牌），不擅自改成弃牌；"无法撤退/山地"不阻挡'
                     '返回手牌（未核实）')
STEAL_ASSUMPTION = ('洗入＝追加到牌库后用**本局种子**洗切整副牌库（与 shuffle_named_into_deck 同口径）；'
                    '"接管"改写 inst.owner（与 effects_control 同一写点）但**未入其控制台账**，'
                    '该卡此后被消灭时进谁的弃牌堆未核实')
FILL_ASSUMPTION = ('「数个…直到已满」按支援阵线**剩余格数**填满；已满时按 PLAYER-043 口径'
                   '效果仍结算、加入 0 张；同名多张取卡池迭代第一张（与 add_named_to_support 同口径）')
MEASURE_ASSUMPTION = ('本模板是 effect_lang.add_named_to_support 的**措辞加宽**（量词「张」），'
                      '语义完全一致；同名多张取卡池迭代第一张（未核实）')
COUNTER_ASSUMPTION = ('「激活」复用 actions.activate_counter（支付该反制花费并置 counter_activated）；'
                      '客户端图证据 PlayCardDirectlyFromHand 是否表示**免费**激活未核实；'
                      '随机取一张走引擎种子源（裁定 R2）；指挥点不足／无未激活反制时如实拒绝、零改动')
COUNTER_NOTE = '回合结束派发＝turn_flow.end ④ 段（模板声明 needs_turn_end_hook=True）'


def _lead_ok(match):
    """触发从句前缀可以（掩码形态是「〇」），条件从句前缀不行（条件槽未建模 → 拒绝）。"""
    lead = (match.groupdict().get('lead') or '').replace('〇', '').strip()
    return _CONDITION_LEAD_RE.search(lead) is None


def _rng(actions_):
    rng = getattr(actions_, 'rng', None)
    if rng is not None:
        return rng
    import random_ops
    return random_ops.effect_rng(actions_)


def _parse_target_filter(raw, allow_bare_unit=False):
    """`<友方|敌方>?<国家>?<兵种>` → {'side','types','factions'}；判不出返回 None。

    `allow_bare_unit=True` 时允许「…单位」这种**只有归属词**的写法（洗入形状）；
    返回手牌形状要求至少一个兵种／阵营维度（否则留给历史 `bounce_to_hand`）。
    """
    text = (raw or '').strip()
    if not text or _QUOTE_RE.search(text) or text.startswith(FILTER_NEGATION_PREFIXES):
        return None
    side = None
    for word, value in SIDE_WORDS.items():
        if text.startswith(word):
            side, text = value, text[len(word):]
            break
    if not text or _UNIT_TAIL_RE.search(text):
        if not allow_bare_unit or side is None:
            return None
        return {'side': side, 'types': None, 'factions': ()}
    parsed = _parse_unit_filter(text)
    if parsed is None or parsed.get('navy') or parsed.get('exile') or parsed.get('special'):
        return None
    factions = tuple(parsed.get('factions') or ())
    if not factions and parsed.get('faction'):
        factions = (parsed['faction'],)
    if not (parsed.get('types') or factions):
        return None
    return {'side': side, 'types': parsed.get('types'), 'factions': factions}


def _target_ok(actions_, side_, target, spec):
    """目标校验：必须在场上、归属符合限定词、兵种／阵营符合限定词。"""
    gs = actions_.gs
    if target is None:
        return '该效果需要指定目标'
    owner = target.owner
    if owner not in gs.players or target not in gs.players[owner].units_on_board():
        return '该单位不在场上'
    if spec.get('side') and owner != spec['side']:
        return '目标阵营不符'
    card = gs.facts.get(target.card_id)
    if spec.get('types') and card['type'] not in spec['types']:
        return '目标兵种不符'
    if spec.get('factions') and card['faction'] not in spec['factions']:
        return '目标国家不符'
    return None


@pattern('bounce_typed_to_hand')
def _bounce_typed(actions, side, text, card_id):
    """（部署：）将 1 个敌方<兵种/国家>返回手牌——牌文省略「单位」二字的写法。"""
    match = _BOUNCE_RE.search(text or '')
    if not match or not _lead_ok(match):
        return None
    if int(match.group('count')) != 1:
        return None
    raw = match.group('filter').strip()
    if _UNIT_TAIL_RE.search(raw):
        # 「将 1 个敌方单位返回手牌」＝历史 bounce_to_hand 的形状，让给它（不重复命中）
        return None
    spec = _parse_target_filter(raw)
    if spec is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文', 'assumption': BOUNCE_ASSUMPTION}
        bad = _target_ok(actions_, side_, target, spec)
        if bad:
            return {'ok': False, 'reason': bad, 'assumption': BOUNCE_ASSUMPTION}
        result = dict(_bounce(actions_, target, 'hand'))
        result['assumption'] = BOUNCE_ASSUMPTION
        return result

    return {'name': 'bounce_typed_to_hand', 'filter': raw, 'side': spec['side'],
            'types': list(spec['types']) if spec['types'] else None,
            'factions': list(spec['factions']), 'run': run, 'requires_target': True,
            'assumption': BOUNCE_ASSUMPTION}


@pattern('steal_target_into_deck')
def _steal_into_deck(actions, side, text, card_id):
    """将 1 个敌方<限定>洗入<友方|敌方>卡组（接管归属后洗入整副牌库）。"""
    match = _STEAL_RE.search(text or '')
    if not match or not _lead_ok(match):
        return None
    if int(match.group('count')) != 1:
        return None
    dest_word = match.group('dest')
    if not dest_word:
        return None
    raw = match.group('filter').strip()
    spec = _parse_target_filter(raw, allow_bare_unit=True)
    if spec is None or spec['side'] is None:
        # 没有归属词的洗入写法（「将 1 个单位洗入卡组」）说不清从谁那里拿 → 拒绝
        return None
    dest = DEST_WORDS[dest_word]

    def run(actions_, side_, target=None, **_ignored):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文', 'assumption': STEAL_ASSUMPTION}
        gs = actions_.gs
        deck = getattr(actions_, 'deck', None)
        if deck is None or getattr(deck, 'gs', None) is not gs:
            return {'ok': False, 'reason': '未接入整局牌库上下文，无法按牌文洗切',
                    'assumption': STEAL_ASSUMPTION}
        bad = _target_ok(actions_, side_, target, spec)
        if bad:
            return {'ok': False, 'reason': bad, 'assumption': STEAL_ASSUMPTION}
        to_side = side_ if dest == 'self' else ('opp' if side_ == 'self' else 'self')
        from_side = target.owner
        source = gs.players[from_side]
        receiver = gs.players[to_side]
        if source.remove_from_board(target) is None:
            return {'ok': False, 'reason': '该单位不在场上', 'assumption': STEAL_ASSUMPTION}
        target.owner = to_side
        receiver.deck.append(target)
        target.move_to(DECK)
        receiver.deck = deck.rng.shuffle(receiver.deck)
        from actions import Mutation
        actions_.mutations.append(Mutation('steal_target_into_deck', target, by=side_,
                                           zone=DECK, to_side=to_side, from_side=from_side))
        gs.log.append(('steal_target_into_deck', side_, target.inst, target.card_id, to_side))
        return {'ok': True, 'stolen': target.inst, 'card_id': target.card_id,
                'from_side': from_side, 'to_side': to_side, 'deck_size': len(receiver.deck),
                'assumption': STEAL_ASSUMPTION}

    return {'name': 'steal_target_into_deck', 'filter': raw, 'side': spec['side'],
            'types': list(spec['types']) if spec['types'] else None,
            'factions': list(spec['factions']), 'destination_side': dest, 'run': run,
            'requires_target': True, 'assumption': STEAL_ASSUMPTION}


def _resolve_named(facts, name):
    """按卡名取全部同名卡号（卡池迭代顺序）。"""
    return [cid for cid, card in facts.catalog.cards.items() if card.get('name') == name]


@pattern('named_fill_support_until_full')
def _fill_support_until_full(actions, side, text, card_id):
    """将数个“X”加入支援阵线，直到已满——按剩余格数填满。"""
    match = _FILL_RE.search(text or '')
    if not match or not _lead_ok(match):
        return None
    name = match.group('name').strip()
    if not name:
        return None

    def run(actions_, side_, target=None, **_ignored):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文', 'assumption': FILL_ASSUMPTION}
        gs = actions_.gs
        found = _resolve_named(gs.facts, name)
        if not found:
            return {'ok': False, 'reason': '卡池里没有“%s”' % name, 'placed': [],
                    'assumption': FILL_ASSUMPTION}
        player = gs.players[side_]
        room = player.free_slots(SUPPORT)
        placed = []
        for _ in range(room):
            inst = gs.new_instance(found[0], side_, SUPPORT)
            if player.place(inst, SUPPORT) is None:
                raise AssertionError('预检后支援阵线空位消失')
            placed.append(inst.inst)
        gs.log.append(('named_fill_support_until_full', side_, name, len(placed)))
        return {'ok': True, 'placed': placed, 'name': name, 'card_id': found[0],
                'filled': len(placed), 'room': room, 'candidates': len(found),
                'assumption': FILL_ASSUMPTION}

    return {'name': 'named_fill_support_until_full', 'card_name': name, 'run': run,
            'requires_target': False, 'assumption': FILL_ASSUMPTION}


@pattern('named_add_to_support_measure')
def _named_add_measure(actions, side, text, card_id):
    """将 N 张“X”加入支援阵线（量词加宽：历史模板只吃「个」）。"""
    match = _MEASURE_RE.search(text or '')
    if not match or not _lead_ok(match):
        return None
    count = int(match.group('count'))
    if count < 1:
        return None
    name = match.group('name').strip()
    if not name:
        return None

    def run(actions_, side_, target=None, **_ignored):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文', 'assumption': MEASURE_ASSUMPTION}
        gs = actions_.gs
        found = _resolve_named(gs.facts, name)
        if not found:
            return {'ok': False, 'reason': '卡池里没有“%s”' % name, 'placed': [],
                    'assumption': MEASURE_ASSUMPTION}
        player = gs.players[side_]
        placed = []
        for _ in range(count):
            if player.free_slots(SUPPORT) <= 0:
                break  # PLAYER-043：已满则不加入，效果本身仍结算
            inst = gs.new_instance(found[0], side_, SUPPORT)
            if player.place(inst, SUPPORT) is None:
                raise AssertionError('预检后支援阵线空位消失')
            placed.append(inst.inst)
        gs.log.append(('named_add_to_support_measure', side_, name, len(placed)))
        return {'ok': True, 'placed': placed, 'name': name, 'card_id': found[0],
                'not_added': count - len(placed), 'assumption': MEASURE_ASSUMPTION}

    return {'name': 'named_add_to_support_measure', 'count': count, 'card_name': name,
            'run': run, 'requires_target': False, 'assumption': MEASURE_ASSUMPTION}


@pattern('activate_random_hand_counter')
def _activate_random_counter(actions, side, text, card_id):
    """（友方回合结束时，）随机激活手牌中的 1 张反制——由 turn_flow.end ④ 段派发。"""
    match = _COUNTER_RE.search(text or '')
    if not match or not _lead_ok(match):
        return None
    if int(match.group('count')) != 1:
        # N≠1 时"激活哪几张"与失败回滚未核实（与 batch1 的 develop_pool 同口径）
        return None

    def run(actions_, side_, target=None, **_ignored):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文', 'assumption': COUNTER_ASSUMPTION}
        gs = actions_.gs
        player = gs.players[side_]
        candidates = sorted([inst for inst in player.hand
                             if gs.facts.get(inst.card_id).get('type') == 'countermeasure'
                             and not inst.counter_activated], key=lambda inst: inst.inst)
        if not candidates:
            return {'ok': False, 'reason': '手牌里没有未激活的反制', 'activated': [],
                    'assumption': COUNTER_ASSUMPTION}
        picked = _rng(actions_).choose(candidates)
        result = actions_.activate_counter(side_, picked)
        if not result.get('ok'):
            return {'ok': False, 'reason': result.get('reason'), 'picked': picked.inst,
                    'activated': [], 'assumption': COUNTER_ASSUMPTION}
        return {'ok': True, 'picked': picked.inst, 'card_id': picked.card_id,
                'cost': result.get('cost'), 'activated': [picked.inst], 'note': COUNTER_NOTE,
                'assumption': COUNTER_ASSUMPTION}

    return {'name': 'activate_random_hand_counter', 'count': 1, 'run': run,
            'requires_target': False, 'needs_turn_end_hook': True, 'trigger_side': 'self',
            'assumption': COUNTER_ASSUMPTION}
