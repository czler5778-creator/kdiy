"""手牌／候选选择层：把"由玩家从手牌或候选里选 1 张"的句式编译成**输入通道**（T10）。

为什么单列一层：未命中的牌文里，"需要玩家选一个"是一整类句式——实测卡池里含"选择"的
真牌文共 39 张，其中 31 张是"从手牌／候选里选 1 张"（另 8 张见下"明确拒绝"），而历史模板
一条都不处理，也**不能**处理：选哪张只有玩家知道。既有各层把这类句式明确记成"需要玩家
选择输入，本层未建模"（见 effects_targeting 的拒绝清单：松江联队等），本层就是那条输入通道：

  1. 把句式**识别**出来并给出结构化请求（来源区／张数／限定词／后果原文）；
  2. 把"选哪张"变成**显式输入**：`run(actions, side, choice=...)`。

**铁律：没有玩家输入就拒绝，绝不替玩家挑牌。** `run` 未拿到 `choice` 时一律返回
`{'ok': False, 'reason': '需要玩家先选择…'}`，既不自己选一张，也不随机选。本层所有返回值
都带 `requires_choice=True` 与 `options`（可选项及其中间态下标），把"选哪张"完整交回玩家。

已编译（正例全部取自真实卡池原文，逐卡 pin 见 test_sim_effects_hand.py）：

  · `select_from_hand`：从**本方手牌**选 1 张
      第 175 步兵团「部署：选择 1 张手牌。将其返回卡组顶。」
      近卫海军步兵第 336 旅「部署：选择手中的 1 张花费不大于 3 的单位。将 1 个复制加入支援阵线。」
      松江联队「部署：选择并弃 1 张牌，获得等同于其花费的攻击力。」
  · `select_from_opponent_hand`：从**敌方手牌**选 1 张（隐藏信息，只回张数不列候选）
      美好时光「从敌方 3 张手牌中选择 1 张。将 1 张复制加入手中，将两者转换为"计划"。」
      毁坏「从敌方 3 张手牌中选择 1 张并弃掉，将 1 张复制加入友方手牌。」
  · `select_from_deck_top`：从**本方卡组顶 N 张**选 1 张并抽取，其余置于卡组底
      三号坦克 H 型／战利品「…从卡组顶的 3 张牌中选择 1 张并抽取，将其余 2 张置于卡组底。」

## 三条边界（宁可拒绝也不近似）

1. **限定词必须整串可解释**（`_parse_pick_qualifier`）。可解释的只有"花费不大于/不小于/为 N"
   与共享词表里的阵营＋兵种——词表**只有一份**（effects_generate 的 FACTION_WORDS／
   TYPE_WORDS），取不到就拒绝编译，不自己再抄一份。于是"选择并弃 1 张喷火"
   （紧急措施）、"选择并弃 1 张单位以抽 1 张牌"（金属废料）这类**整条不命中**。
   没有限定词（"选择 1 张手牌"）＝任意手牌可选。
2. **后果分两档**，并写进返回值 `consequence_modeled`／`consequence_kind`：
     · 已建模：`将其返回卡组顶`（第 175 步兵团／黑夜巡视／霹雳师）、
       `将其洗入卡组，抽 N 张牌`（搜索第十联队／调整）、
       `并抽取，将其余 N-1 张置于卡组底`（三号坦克 H 型／战利品）；
     · 未建模：其余全部（复制／转换／交换／移至最左侧／使其获得…／弃掉／加入战场…）。
   命中但后果未建模时，`run` 即使拿到合法 `choice` 也**只回执选择、不执行**，reason 里原样
   带出后果原文——不做半编译（"洗入"做了、"抽 1 张"没做就是错状态）。因此本层的命中要
   分两档读：`consequence_modeled=True` 的 7 张才算"选择＋后果都能跑"，其余 24 张只是
   "输入通道已就位"——不得当成这些牌的后果已实现。
3. **隐藏信息不列候选**：`select_from_opponent_hand` 只回 `pool_size`，不列 `options`，也不
   接受"执行器替玩家选"——对手手牌是否被揭示、揭示哪几张属于对局 UI，执行器不使用隐藏
   信息做决策（与 randomness 模块的可见性口径一致）。对手手牌不足牌文写的张数时如实报出。

明确拒绝的真实牌文（拒绝同样可核对，理由见测试 REFUSED）：
  · 好人寥寥／非洲军团／苏联英雄／皇家旨意／苇原之魂「从 3 张随机…精英单位中选择 1 张
    加入手牌。」："随机＋精英"未建模（卡池 attributes 没有精英字段），且不是手牌；
  · 扩大优势「…从卡组顶 3 张单位中选择 1 张，使其获得闪击且花费为 0，…」：池限定为单位、
    后果是"获得闪击"而非"抽取"，与已建模形状不同 → 整条不命中；
  · 试验飞行／紧急措施／金属废料：限定词整串无法解释。

## 本层在择优顺序里的位置

`PRIORITY`＝本层三条模板的定义顺序，由 `declare_priority` 交给注册表。三条都排在历史
PRIORITY 与既有各层之后：本层只在**别的模板都不命中**时才胜出，不得把既有牌选中的模板
抢走——由 test_sim_effects_hand 的逐卡漂移守卫（摘掉本层后逐卡比对）证明。

本层不使用随机（不涉及 rng），因此没有 Python 全局依赖；"洗入卡组"按 effect_lang 的
`shuffle_named_into_deck` 同口径，用整局牌库自带的种子洗切，同一 seed 可复现。
"""
import re

from actions import Mutation
from effect_registry import declare_priority, pattern
from facts import DISCARD, HAND, HAND_LIMIT

# 本层三条模板的择优顺序（＝定义顺序；文件末尾交给注册表）
PRIORITY = ('select_from_hand', 'select_from_opponent_hand', 'select_from_deck_top')

# 结算时机前缀：不是效果本身，允许出现在效果句首（与 effects_targeting 同口径）
EFFECT_PREFIXES = ('部署：', '亡计：', '指令：')

# 数量词：真实牌文只出现"1"；写成中文也要能读。其余数量本层一律拒绝（多次选择未建模）
COUNT_WORDS = {'一': 1, '二': 2, '两': 2, '三': 3}

# 位置词：可写在"张"之前（"选择手中的 1 张…"），也可写在"张"之后（"选择 1 张手牌"）
LOCATION_WORDS = ('手中的', '手牌中的', '手中', '手牌')

# 选择从句里出现这些主体词 → 不是**本方**手牌（例如"选择敌方 1 张手牌"），本层不代其选择
OTHER_HAND_SUBJECTS = ('敌方', '对方', '其所有者', '玩家')

# "后果"的起点标记：在"1 张<限定>"之后取**最早**出现的这个标记，把"选哪张"与"选完做什么"
# 切开。标记本身是各真实牌文里后果动词／标点的前缀集合，不做语义判断。
CONSEQUENCE_MARKERS = ('并将其', '将其', '并使', '使其', '使', '洗入', '加入', '移至',
                       '转换为', '转化为', '获得', '消灭', '随机', '抽取', '抽', '对',
                       '，', '。', '；')

# 句子／分句起点：选择必须出现在句首或分句首，避免命中"从敌方 3 张手牌中选择"这类
# 由另一条模板负责的写法（那条的"选择"不在分句首）。
_SENTENCE_HEAD = r'(?:^|[。；，])\s*(?:%s)?' % '|'.join(EFFECT_PREFIXES)

SELECT_FROM_HAND_RE = re.compile(
    _SENTENCE_HEAD + r'选择(?P<discard>并弃)?\s*'
    r'(?P<loc>手中的|手牌中的|手中|手牌)?\s*(?P<count>[0-9一二两三]+)\s*张')

SELECT_FROM_OPPONENT_HAND_RE = re.compile(
    _SENTENCE_HEAD + r'从敌方\s*(?P<count>\d+)\s*张手牌中选择\s*'
    r'(?P<pick>[0-9一二两三]+)\s*张(?P<rest>.*)$', re.S)

SELECT_FROM_DECK_TOP_RE = re.compile(
    _SENTENCE_HEAD + r'从卡组顶(?:的)?\s*(?P<count>\d+)\s*张牌中选择\s*'
    r'(?P<pick>[0-9一二两三]+)\s*张(?P<rest>.*)$', re.S)

# 后果 1：将其返回卡组顶
_DECK_TOP_CONSEQUENCE_RE = re.compile(r'^将其返回卡组顶\s*。?\s*$')
# 后果 2：将其洗入卡组（可带"抽 N 张牌"）
_SHUFFLE_CONSEQUENCE_RE = re.compile(r'^(?:将其)?洗入卡组(?:，抽 *(\d+) *张牌)?\s*。?\s*$')
# 后果 3：并抽取，将其余 N-1 张置于卡组底
_STEAL_TOP_CONSEQUENCE_RE = re.compile(r'^并抽取，将其余 *(\d+) *张置于卡组底\s*。?\s*$')

# 限定词："花费不大于／不小于／为 N 的"（"等于"按牌文变体收下）
_COST_QUALIFIER_RE = re.compile(r'^花费(不大于|不小于|为|等于) *(\d+) *的(.*)$')

# 未说明项（写进每次返回值，不当作已核实）
CHOICE_ASSUMPTION = ('选择由玩家输入提供（choice＝本模板返回的 options 下标）；'
                     '本层不替玩家挑牌、也不随机挑，没有 choice 就拒绝')
HIDDEN_HAND_ASSUMPTION = ('对手手牌是隐藏信息：本模板不替玩家挑牌、不列候选、也不代替玩家从'
                          '隐藏信息里选（与 randomness 模块的可见性口径一致）；'
                          '不足牌文张数时的官方行为未核实')
DECK_TOP_ORDER_ASSUMPTION = '其余牌按原卡组顶顺序追加到卡组底（官方未写"其余牌"顺序，未核实）'
SHUFFLE_ASSUMPTION = ('洗入＝加入牌库后用本局种子洗切整副牌库'
                      '（与 effect_lang.shuffle_named_into_deck 同口径）')
DECK_SHORT_ASSUMPTION = '卡组顶不足牌文写的张数时的官方行为未核实，本层拒绝执行'


def _vocab():
    """惰性取共享的阵营／兵种词表（唯一一份在 effects_generate）；取不到返回 None。

    取不到时调用方必须**拒绝编译**：宁可不命中，也不在这里再抄一份词表造成两处口径漂移
    （与 effects_targeting 取不到 effect_lang 过滤器时的做法一致）。
    """
    try:
        import effects_generate
    except ImportError:
        return None
    return {'factions': effects_generate.FACTION_WORDS,
            'types': effects_generate.TYPE_WORDS}


def _count_value(raw):
    """数量词 → 整数；读不出返回 None（调用方拒绝）。"""
    if raw is None:
        return None
    if raw.isdigit():
        return int(raw)
    return COUNT_WORDS.get(raw)


def _split_selection(text, end):
    """把"1 张<限定>"之后切成 (限定词原文, 后果原文)。

    切点是 `CONSEQUENCE_MARKERS` 里最早出现的标记：限定词只能是一段名词短语，
    后果从动词／标点起算。切不出来时限定词＝剩余全部（随后多半解析失败而拒绝）。
    """
    tail = text[end:]
    cut = len(tail)
    for marker in CONSEQUENCE_MARKERS:
        found = tail.find(marker)
        if 0 <= found < cut:
            cut = found
    return tail[:cut].strip(), tail[cut:]


def _parse_pick_qualifier(raw, vocab):
    """解析"可选牌"的限定词；整串解释不了返回 None（调用方拒绝整条模板）。

    可解释：空（任意手牌）／"牌"／"手牌"（只是位置词，不限内容）／
    "花费不大于|不小于|为 N"／共享词表里的阵营（可省）＋兵种（可省）。
    其余（"喷火"／"单位以"／并列兵种／未登记阵营）一律 None —— 不猜。
    """
    text = (raw or '').strip()
    spec = {'faction': None, 'types': None,
            'cost_le': None, 'cost_ge': None, 'cost_eq': None}
    if not text:
        return spec
    for word in LOCATION_WORDS:
        if text.endswith(word):
            text = text[:-len(word)].strip()
            break
    if not text or text == '牌':
        return spec
    match = _COST_QUALIFIER_RE.match(text)
    if match:
        kind, value = match.group(1), int(match.group(2))
        text = match.group(3).strip()
        if kind == '不大于':
            spec['cost_le'] = value
        elif kind == '不小于':
            spec['cost_ge'] = value
        else:
            spec['cost_eq'] = value
    for word in sorted(vocab['factions'], key=len, reverse=True):
        if text.startswith(word):
            spec['faction'] = vocab['factions'][word]
            text = text[len(word):].strip()
            break
    for word in sorted(vocab['types'], key=len, reverse=True):
        if text.startswith(word):
            spec['types'] = vocab['types'][word]
            text = text[len(word):].strip()
            break
    if text == '牌':
        text = ''
    if text:
        return None
    return spec


def _card_ok(facts, card_id, spec):
    """该卡是否满足限定词（阵营／兵种／花费）。"""
    card = facts.get(card_id)
    if spec['faction'] and card['faction'] != spec['faction']:
        return False
    if spec['types'] and card['type'] not in spec['types']:
        return False
    cost = card['cost']
    if spec['cost_le'] is not None and not (type(cost) is int and cost <= spec['cost_le']):
        return False
    if spec['cost_ge'] is not None and not (type(cost) is int and cost >= spec['cost_ge']):
        return False
    if spec['cost_eq'] is not None and cost != spec['cost_eq']:
        return False
    return True


def _option(actions_, index, inst):
    card = actions_.gs.facts.get(inst.card_id)
    return {'index': index, 'inst': inst.inst, 'card_id': inst.card_id,
            'name': card['name'], 'cost': card['cost']}


def _hand_candidates(actions_, side_, spec):
    """本方手牌里满足限定的牌（含手牌下标，供 UI 直接回传）。"""
    out = []
    for index, inst in enumerate(actions_.gs.players[side_].hand):
        if _card_ok(actions_.gs.facts, inst.card_id, spec):
            out.append(_option(actions_, index, inst))
    return out


def _deck_top_candidates(actions_, side_, count):
    """本方卡组顶 count 张（牌文要求玩家看到它们，否则无法"选择"）。"""
    return [_option(actions_, index, inst)
            for index, inst in enumerate(actions_.gs.players[side_].deck[:count])]


def _need_gs(actions_, what):
    if actions_ is None or getattr(actions_, 'gs', None) is None:
        return {'ok': False, 'reason': '缺少对局上下文，无法%s' % what}
    return None


def _need_selection(what, options):
    if not options:
        return '需要玩家先选择 %s，但当前没有可选的牌' % what
    return ('需要玩家先选择 %s（choice＝options 下标 0~%d，或 chosen＝所选牌的实例号）'
            % (what, len(options) - 1))


def _resolve_selection(choice, chosen, options, what):
    """把玩家给的输入解析成 options 下标；返回 (下标, 拒绝原因)。

    两条输入通道等价：`choice`＝options 下标（UI 直接回传），`chosen`＝所选牌的**实例号**
    （UI 只知道点的是哪张牌时用）。两个都给、或给的值不在候选里，一律拒绝——不猜玩家选了哪张。
    """
    if chosen is not None and choice is not None:
        return None, 'choice 与 chosen 只能给一个（收到 choice=%r，chosen=%r）' % (choice, chosen)
    if chosen is not None:
        for position, item in enumerate(options):
            if item['inst'] == chosen:
                return position, None
        return None, ('所选牌（实例 %r）不在可选牌里：它可能已离开手牌，或不符合牌文限定'
                      % (chosen,))
    if choice is None:
        return None, _need_selection(what, options)
    if type(choice) is not int or not 0 <= choice < len(options):
        return None, '选择必须是 options 的下标 0~%d（收到 %r）' % (len(options) - 1, choice)
    return choice, None


def _unmodeled_reason(selected, consequence):
    return ('已收到选择（%s，手牌第 %d 张），但后果“%s”未建模：本层只提供选择输入通道，'
            '不执行未建模后果'
            % (selected['name'], selected['index'], consequence.strip()))


def _classify_own_hand_consequence(raw):
    """后果原文 → (kind, 附加参数)；未建模返回 (None, None)。

    切点可能落在"并将其"这类连词标记上，所以先去掉前导标点与一个"并"：
    "选择 1 张手牌并将其返回卡组顶。" 的后果是"将其返回卡组顶"，不是"并将其…"。
    """
    text = (raw or '').strip().lstrip('，。；')
    if text.startswith('并'):
        text = text[1:].strip()
    if _DECK_TOP_CONSEQUENCE_RE.match(text):
        return 'deck_top', 0
    match = _SHUFFLE_CONSEQUENCE_RE.match(text)
    if match:
        return 'shuffle_deck', int(match.group(1) or 0)
    return None, None


@pattern('select_from_hand')
def _select_from_hand(actions, side, text, card_id):
    """从本方手牌选 1 张（选择由玩家给；后果只在已建模时执行）。

    只命中"选择"出现在句首／分句首、且能看出是**本方手牌**的写法：明写"手牌／手中"，
    或写了"并弃"（弃牌的来源在本项目既有口径里就是手牌，见 effect_lang.enemy_discard）。
    限定词整串解释不了、或一次要选多张，则整条不命中。
    """
    match = SELECT_FROM_HAND_RE.search(text or '')
    if not match:
        return None
    count = _count_value(match.group('count'))
    if count != 1:
        return None
    discard = bool(match.group('discard'))
    qualifier_raw, consequence = _split_selection(text, match.end())
    head = (text or '')[match.start():match.end()] + qualifier_raw
    if any(word in head for word in OTHER_HAND_SUBJECTS):
        return None                      # "选择敌方…手牌"不是本方手牌（本层不代它选）
    if not (discard or '手牌' in head or '手中' in head):
        return None
    vocab = _vocab()
    if vocab is None:
        return None
    spec = _parse_pick_qualifier(qualifier_raw, vocab)
    if spec is None:
        return None
    kind, draw_count = _classify_own_hand_consequence(consequence)

    def run(actions_, side_, target=None, *, choice=None, chosen=None):
        missing = _need_gs(actions_, '判定手牌')
        if missing is not None:
            return missing
        options = _hand_candidates(actions_, side_, spec)
        base = {'source': 'own_hand', 'count': 1, 'discard': discard,
                'qualifier': qualifier_raw or None, 'qualifier_spec': dict(spec),
                'consequence': consequence.strip(),
                'consequence_kind': kind, 'consequence_modeled': kind is not None,
                'options': options, 'assumption': CHOICE_ASSUMPTION}
        if not options:
            return dict(base, ok=False, reason=_need_selection('1 张符合条件的己方手牌', options))
        position, error = _resolve_selection(choice, chosen, options,
                                             '1 张符合条件的己方手牌')
        if error is not None:
            return dict(base, ok=False, reason=error)
        picked = options[position]
        if kind is None:
            return dict(base, ok=False, selected=picked,
                        reason=_unmodeled_reason(picked, consequence))
        player = actions_.gs.players[side_]
        inst = next(item for item in player.hand if item.inst == picked['inst'])
        if kind == 'deck_top':
            player.hand.remove(inst)
            player.deck.insert(0, inst)
            inst.move_to('deck')
            actions_.mutations.append(Mutation('select_hand_to_deck_top', inst, by=side_))
            actions_.gs.log.append(('select_hand_to_deck_top', side_, inst.inst, inst.card_id))
            return dict(base, ok=True, selected=picked, destination='deck_top',
                        deck_size=len(player.deck), assumption=DECK_TOP_ORDER_ASSUMPTION)
        # kind == 'shuffle_deck'
        deck = getattr(actions_, 'deck', None)
        if deck is None or getattr(deck, 'gs', None) is not actions_.gs:
            return dict(base, ok=False,
                        reason='未接入整局牌库上下文，无法按牌文洗切')
        player.hand.remove(inst)
        player.deck.append(inst)
        inst.move_to('deck')
        player.deck = deck.rng.shuffle(player.deck)
        drawn = (deck.draw(side_, draw_count, actions_) if draw_count
                 else {'drawn': [], 'fatigue_damage': 0})   # 第三十八批：带 actions
        actions_.mutations.append(Mutation('select_hand_shuffle_into_deck', inst,
                                           by=side_, draw=draw_count))
        actions_.gs.log.append(('select_hand_shuffle_into_deck', side_, inst.inst,
                                inst.card_id, draw_count))
        return dict(base, ok=True, selected=picked, destination='deck', shuffled=True,
                    drawn=drawn['drawn'], fatigue_damage=drawn['fatigue_damage'],
                    hand_size=len(player.hand), deck_size=len(player.deck),
                    assumption=SHUFFLE_ASSUMPTION)

    return {'name': 'select_from_hand', 'count': 1, 'discard': discard,
            'qualifier': qualifier_raw or None, 'qualifier_spec': dict(spec),
            'consequence': consequence.strip(),
            'consequence_kind': kind, 'consequence_modeled': kind is not None,
            'run': run, 'requires_target': False, 'requires_choice': True,
            'assumption': CHOICE_ASSUMPTION}


@pattern('select_from_opponent_hand')
def _select_from_opponent_hand(actions, side, text, card_id):
    """从敌方手牌选 1 张：**只提供输入通道**，不列候选、不执行。

    对手手牌是隐藏信息：本模板连"有哪些候选"都不回（只回牌文写的张数与对手实际手牌数），
    更不接受执行器替玩家选。两个正例的后果（复制／转换"计划"／弃掉）也未建模，
    因此 `run` 在任何输入下都返回拒绝，并把缺什么输入写清楚。
    """
    match = SELECT_FROM_OPPONENT_HAND_RE.search(text or '')
    if not match:
        return None
    if _count_value(match.group('pick')) != 1:
        return None
    count = int(match.group('count'))
    if count < 1:
        return None
    consequence = match.group('rest')

    def run(actions_, side_, target=None, *, choice=None, chosen=None):
        missing = _need_gs(actions_, '判定对手手牌')
        if missing is not None:
            return missing
        opponent = 'opp' if side_ == 'self' else 'self'
        actual = len(actions_.gs.players[opponent].hand)
        base = {'source': 'opponent_hand', 'pool_size': count,
                'opponent_hand_size': actual, 'options': None,
                'consequence': consequence.strip(), 'consequence_modeled': False,
                'assumption': HIDDEN_HAND_ASSUMPTION}
        if actual < count:
            return dict(base, ok=False,
                        reason='对手手牌只有 %d 张，不足牌文写的 %d 张；'
                               '不足时的官方行为未核实，无法提供候选' % (actual, count))
        if chosen is not None:
            return dict(base, ok=False,
                        reason='对手手牌是隐藏信息：不接受 chosen（牌面实例）输入，'
                               '请用 choice 下标；且后果“%s”未建模'
                               % consequence.strip())
        if choice is None:
            return dict(base, ok=False,
                        reason='需要玩家先选择 1 张敌方手牌（候选是对局 UI 的隐藏信息，'
                               '本层不列、也不代选）')
        if type(choice) is not int or not 0 <= choice < count:
            return dict(base, ok=False,
                        reason='选择必须是 0~%d 的下标（收到 %r）' % (count - 1, choice))
        return dict(base, ok=False, selected_index=choice,
                    reason='已收到第 %d 项选择，但后果“%s”未建模，且对手手牌是隐藏信息：'
                           '本层只提供输入通道，不执行未建模后果'
                           % (choice, consequence.strip()))

    return {'name': 'select_from_opponent_hand', 'count': count,
            'consequence': consequence.strip(), 'consequence_modeled': False,
            'run': run, 'requires_target': False, 'requires_choice': True,
            'assumption': HIDDEN_HAND_ASSUMPTION}


@pattern('select_from_deck_top')
def _select_from_deck_top(actions, side, text, card_id):
    """从本方卡组顶 N 张选 1 张并**抽取**，其余置卡组底（后果已建模，可执行）。

    形状收紧到"并抽取，将其余 N-1 张置于卡组底"整句到此结束：卡组顶**可见**（牌文要求玩家
    在 N 张里选，等于要求看到这 N 张），因此候选照实列出。同形但不抽取的写法
    （扩大优势："从卡组顶 3 张单位中选择 1 张，使其获得闪击且花费为 0，…"）
    整条不命中——不半编译。
    """
    match = SELECT_FROM_DECK_TOP_RE.search(text or '')
    if not match:
        return None
    if _count_value(match.group('pick')) != 1:
        return None
    count = int(match.group('count'))
    if count < 2:
        return None
    rest = match.group('rest').strip().lstrip('，。；')
    consequence = _STEAL_TOP_CONSEQUENCE_RE.match(rest)
    if not consequence:
        return None
    if int(consequence.group(1)) != count - 1:
        return None

    def run(actions_, side_, target=None, *, choice=None, chosen=None):
        missing = _need_gs(actions_, '判定卡组顶')
        if missing is not None:
            return missing
        player = actions_.gs.players[side_]
        options = _deck_top_candidates(actions_, side_, count)
        base = {'source': 'own_deck_top', 'count': count, 'pick': 1,
                'consequence': match.group('rest').strip(),
                'consequence_modeled': True, 'options': options,
                'assumption': CHOICE_ASSUMPTION}
        if len(options) < count:
            return dict(base, ok=False,
                        reason='卡组顶不足 %d 张（实际 %d 张）：%s'
                               % (count, len(options), DECK_SHORT_ASSUMPTION))
        position, error = _resolve_selection(choice, chosen, options,
                                             '卡组顶 %d 张中的 1 张' % count)
        if error is not None:
            return dict(base, ok=False, reason=error)
        picked = options[position]
        taken = next(item for item in player.deck[:count] if item.inst == picked['inst'])
        rest_inst = [item for item in player.deck[:count] if item is not taken]
        player.deck = list(player.deck[count:]) + rest_inst
        overflow = []
        if len(player.hand) >= HAND_LIMIT.value:
            # 官方：抽到的牌若手牌已满，多出的被弃置（与 deck.Deck.draw 同口径）
            player.discard.append(taken)
            taken.move_to(DISCARD)
            overflow.append(taken.inst)
        else:
            player.hand.append(taken)
            taken.move_to(HAND)
        actions_.mutations.append(Mutation('select_deck_top', taken, by=side_,
                                           drawn=not overflow))
        actions_.gs.log.append(('select_deck_top', side_, taken.inst, taken.card_id,
                                'discard' if overflow else 'hand'))
        if not overflow:
            # 第三十八批：这一张真的进了手牌 → 统一通知（抽牌惩罚入口之一）
            from event_hooks import notify_draw
            notify_draw(actions_, side_, 1, cards=[taken.inst])
        return dict(base, ok=True, selected=picked,
                    drawn=[] if overflow else [taken.inst],
                    overflow_discarded=overflow,
                    rest_to_bottom=[item.inst for item in rest_inst],
                    hand_size=len(player.hand), deck_size=len(player.deck),
                    assumption=DECK_TOP_ORDER_ASSUMPTION)

    return {'name': 'select_from_deck_top', 'count': count, 'pick': 1,
            'consequence': match.group('rest').strip(), 'consequence_modeled': True,
            'run': run, 'requires_target': False, 'requires_choice': True,
            'assumption': CHOICE_ASSUMPTION}


# 本层在全局择优顺序里的位置：顺序＝定义顺序（见模块 docstring 末节）
declare_priority(PRIORITY)
