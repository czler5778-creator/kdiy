"""「开发／限定抽取」族批：**筛选词池的开发**、**精英版随机加入**、**分别加入两处**、**多限定抽取**。

为什么单独成层：`effects_generate` 已接三类形状——「随机将 N 张<限定>加入手牌/支援阵线」
「抽 N 张<限定>」「从“A”、“B”…中开发 1 张」；`effects_develop_filtered` 接了
「从 3 张随机<国家>精英单位中选择 1 张加入手牌」。本层补同一族里**仍然落空**的写法
（实测全池只命中下列 6 张，且改前**全部为未命中**、改后**零其它牌改判**）：

  1. `develop_pool`「开发 N 张<限定>。」——不带「从…中」、也不点名的**筛选词池开发**：
     `15_aufklrung`「部署：开发 1 张德国反制。」／`ingenuity`「开发 1 张英国或美国轰炸机。」
     （英文牌文 "Develop a German countermeasure."／"Develop a British or US bomber."）；
  2. `random_add_elite_to_hand` / `random_add_elite_to_support`
     「随机将 N 张<含「精英」的限定>加入手牌／支援阵线」——「精英」是
     `effects_generate._parse_filter` 认不出、因而整条落空的**唯一**筛选维度，
     所以本层**要求筛选词含「精英」**，绝不与它重复命中同一张牌：
     `partnership`「随机将 1 个美国精英单位加入支援阵线。」（英文 "Add a random US Elite unit
     to your support line."；本批没有「加入手牌」的实例，该模板为形状成对而留）；
  3. `random_add_split_destinations`「分别随机将 N 张<限定>加入 A 和 B。」（两个落点）：
     `atlantic_convoy`「分别随机将 1 个花费不大于 3 的美国单位加入支援阵线和手牌。」
     （英文 "Add one random US unit with cost 3 or less to the support line **and another to hand**."）；
  4. `draw_filtered_multi`「抽 N 张<限定1>、<限定2>…和<限定k>。」：同一句里**多个限定**
     ——`gathering_storm`「抽 1 张步兵，坦克，炮兵和战斗机。」（日文「…をそれぞれ1枚ずつ」＝逐类各 1 张）
     与 `usaaf`「抽 1 张美国轰炸机和 1 张美国战斗机。」（英文 "Draw a US bomber and a US fighter"）。

**族标注提醒**：`partnership` 在 `artifacts/sim/full-pool-20261016/analysis.json` 里被分到
「数值缩放/计数/区间」、`gathering_storm`／`usaaf` 被分到「战斗/交战」，但三张的牌文形状都属于
本批；分析器给它们的 bucket 是「有意拒绝-需依据」，与 `effects_develop_filtered` 已接的 5 张
（`a_few_good_men` 等，同为 elite/IsCardReserved 形状）一致，故按所有者裁定 R21 接通。

## 筛选词的依据：**卡池字段能直接判定**才算（判不出就拒绝）

解析**复用 `effect_lang._parse_unit_filter`**（少数服从多数：项目里已有的那一份口径
＝所有者裁定 R21 的「精英」＋`TYPE_WORDS`＋`FACTION_WORDS`＋「和/或/、」并集），
本层只补两处它没覆盖的写法：

  · `<国家><精英>`（如「美国精英单位」）：`_parse_unit_filter` 的分词只认**整词**「精英」，
    拼接形解析不了 → 本层拆成「国家」＋「精英」，国家走 `_parse_filter_token`、
    「精英」按 R21＝`rarity == 'Elite'`；
  · 「指令」「反制」：不是兵种，但**是卡池 `type` 的字面值**（`order`／`countermeasure`，
    与 `effects_generate.TYPE_WORDS` 的登记一致）。

「花费不大于 N 的」「花费为 N 的」＝`effects_generate._parse_filter` 已有的定量口径；
「<国家>单位」的「单位」按**单位卡**（infantry/tank/artillery/fighter/bomber）求值，
不把指令/反制当单位（`_parse_unit_filter` 把「单位」剥掉后 types 为空，字面照抄会把
「美国单位」的池算成含美国指令 —— 那是**错池**，本层显式补回）。

**一律拒绝**：引号具名、否定式（非／除了／不）、`海军`（裁定 R22 是**卡名前缀**、
不是卡池字段）、`特种`（裁定 R26 是**id 名单**、不是字段）、`流亡`（有 `exile` 字段，
但本批唯一一张 `pzl_37_o` 的触发器「友方<筛选>被消灭时」未建模，见下）、
`研发／主国／构筑之外的／山地／中型或重型／突击队／明牌／复制／转换／敌方手牌`
（判不出），以及**多子句**牌文（命中片段之后到文本末尾只允许句号／分号／空白，不做半编译）。

**触发器不在本层的范围**：`pzl_37_o`「友方波兰空军被消灭时，随机将 1 张波兰流亡牌加入手牌。」
即使效果体能编译，派发层 `death_rules.DEATH_OBSERVER_RE` 只认「（其他）友方**单位**被消灭时」，
编译命中而永不触发＝只涨编译读数、不涨执行 —— 按"不近似"原则整条拒绝，留给触发族。

## 触发/条件前缀

子句头＝行首或 `：；`／空白之后；另接受「…时／后，」的**触发从句**前缀（掩码形态＝若干「〇」＋逗号），
但**条件从句**前缀（`若／如果／否则／改为`）拒绝：掩码只替换从句正文、保留逗号，
放行就会把「若是海军，开发 1 张…」当成无条件立刻开发（沿用 `effects_develop_counted`
第四十七批独立验证后的口径）。

## 结算与随机

  · 开发按 `data/mechanics/用户游戏词条规则-2026-10-04.md` 能力类 15＝**从卡池随机 3 张选 1 张**
    加入手牌 → `requires_choice=True`，没有显式 `choice` 时如实拒绝、零改动；N≠1 拒绝
    （「多次开发」的次序与去重未由裁定给出，与 `effects_generate.develop_named` 同口径）；
  · 随机源优先 `actions.rng`（测试注入的种子源），否则 `random_ops.effect_rng(actions)`
    （引擎/deck 的种子源，随状态深拷贝）——不用全局 `random`，同种子可复现（裁定 R2）；
  · 抽取按**牌库顺序**取前 N 张、不洗切（与 `effects_generate.draw_filtered` 同口径；
    客户端英文/日文把 `gathering_storm` 写成 "Draw a **random** …"、图上也有 `GetRandomCard`，
    这一点**未核实**，写进 `assumption`，不擅自改成随机）；
  · 只写既有写点：`gs.new_instance(card_id, side, HAND)`／`player.hand`／`player.place(inst, SUPPORT)`／
    `gs.log`；手牌上限＝`facts.HAND_LIMIT`，支撑阵线满位按 `effects_generate` 同口径部分落位。
"""
import re

from effect_lang import FILTER_NEGATION_PREFIXES, _parse_filter_token, _parse_unit_filter
from effect_registry import declare_priority, pattern
from facts import HAND, HAND_LIMIT, SUPPORT

declare_priority(('develop_pool', 'random_add_elite_to_hand', 'random_add_elite_to_support',
                  'random_add_split_destinations', 'draw_filtered_multi'))

UNIT_TYPES = ('infantry', 'tank', 'artillery', 'fighter', 'bomber')
# 不是兵种、但是卡池 type 的字面值（与 effects_generate.TYPE_WORDS 登记一致）
EXTRA_CATEGORY_WORDS = {'指令': ('order',), '反制': ('countermeasure',)}
ELITE_WORD = '精英'
DEVELOP_SHOW = 3          # 开发＝卡池随机 3 张中选 1 张（词条规则能力类 15）
_QUOTE_RE = re.compile(r'[“”"‘’]')
_CONDITION_LEAD_RE = re.compile(r'(?:若|如果|否则|改为)')
# `_parse_unit_filter` 会剥掉这些后缀；「单位」要记下来单独补 types
_UNIT_SUFFIXES = ('单位',)
# 有裁定但**卡池无字段**（R22 卡名前缀／R26 id 名单）或本批形状对不上的维度 → 拒绝
REFUSED_SPEC_KEYS = ('navy', 'special', 'exile')

# 子句头：行首，或紧跟 ：；／空白；另接受「…时／后，」触发从句与掩码形态「〇…，」前缀
_HEAD = r'(?:^|[：；\s])'
_LEAD = r'(?P<lead>(?:[^，。]{1,24}?[时后][，,]\s*|〇+[，,]\s*)?)'
_TAIL = r'(?:[。；\s])*$'
_DEVELOP_RE = re.compile(_HEAD + _LEAD + r'开发 *(?P<count>\d+) *张 *(?P<filter>[^，。；]{1,24}?)'
                         + _TAIL)
_ELITE_RE = re.compile(_HEAD + _LEAD + r'随机将 *(?P<count>\d+) *(?:张|个) *(?P<filter>[^，。；]{1,24}?)'
                       r'加入(?P<dest>手牌|手中|支援阵线)' + _TAIL)
_SPLIT_RE = re.compile(_HEAD + _LEAD + r'分别随机将 *(?P<count>\d+) *(?:张|个) *'
                       r'(?P<filter>[^，。；]{1,24}?)'
                       r'加入(?P<first>手牌|手中|支援阵线)和(?P<second>手牌|手中|支援阵线)' + _TAIL)
# 「抽 N 张<限定1>、<限定2>…和<限定k>」整句：按 ，、/和 切分后**每一段**都要是一个限定
_DRAW_RE = re.compile(_HEAD + _LEAD + r'抽 *(?P<body>[^。；]{1,90}?)' + _TAIL)
_DRAW_SEGMENT_RE = re.compile(r'^(?:(?P<count>\d+) *张 *)?(?P<filter>.+)$')
_ALIAS = {'手牌': 'hand', '手中': 'hand', '支援阵线': 'support'}

POOL_ASSUMPTION = ('池＝卡池中满足筛选词且 collectible 的卡（与 tools/mvp/derive.py 的可确定筛选、'
                   'effects_generate 同口径）；是否应含 collectible=false 的衍生/晋升形态未核实')
DEVELOP_ASSUMPTION = ('开发＝从特定卡池中的随机 3 张牌中选择 1 张加入手牌'
                      '（data/mechanics/用户游戏词条规则-2026-10-04.md 能力类 15）；'
                      '未被选中的候选留在卡池（是否置底未核实）；'
                      '必须由调用方给出显式 choice，否则零改动拒绝')
RNG_ASSUMPTION = ('随机源＝actions.rng（若注入）否则 random_ops.effect_rng（引擎种子源，'
                  '随状态深拷贝），不用全局 random，同种子可复现（裁定 R2）')
SPLIT_ASSUMPTION = ('「分别」按"每个落点各 N 张"实现，落点顺序照牌文从左到右（英文牌文 '
                    '"…to the support line and another to hand" 一致）')
DRAW_ASSUMPTION = ('按牌库顺序取前 N 张、取牌后不洗切（与 effects_generate.draw_filtered 同口径）；'
                   '客户端英文/日文把 gathering_storm 写成随机抽取（图上 GetRandomCard），'
                   '本实现未按随机、差异未核实；多个限定的抽取次序＝牌文从左到右')


def _parse_extra(text):
    """`<国家><精英>`／`<国家><指令|反制>`／裸 `指令|反制`——`_parse_unit_filter` 覆盖不到的拼接形。

    只做这三种（其余一律 None）；国家必须能由 `_parse_filter_token` 解析为**单一**阵营。
    """
    for word in sorted(EXTRA_CATEGORY_WORDS, key=len, reverse=True):
        if text == word:
            return {'types': tuple(EXTRA_CATEGORY_WORDS[word])}
        if text.endswith(word):
            head = text[:-len(word)]
            if not head:
                continue
            parsed = _parse_filter_token(head)
            if parsed is not None and parsed[0] == 'faction':
                return {'factions': (parsed[1],), 'types': tuple(EXTRA_CATEGORY_WORDS[word])}
    if text.endswith(ELITE_WORD) and len(text) > len(ELITE_WORD):
        parsed = _parse_filter_token(text[:-len(ELITE_WORD)])
        if parsed is not None and parsed[0] == 'faction':
            return {'factions': (parsed[1],), 'rarity': ('Elite',)}
    return None


def _parse_filter(raw):
    """筛选词 → spec（types/factions/rarity/cost_le/cost_eq）；判不出返回 None（整条不编译）。"""
    text = (raw or '').strip()
    spec = {'types': None, 'factions': (), 'rarity': None, 'cost_le': None, 'cost_eq': None}
    match = re.match(r'花费不大于 *(\d+) *的', text)
    if match:
        spec['cost_le'] = int(match.group(1))
        text = text[match.end():]
    else:
        match = re.match(r'花费为 *(\d+) *的', text)
        if match:
            spec['cost_eq'] = int(match.group(1))
            text = text[match.end():]
    if text.endswith('卡牌') and len(text) > 2:
        text = text[:-2]
    elif text.endswith('牌') and len(text) > 1:
        text = text[:-1]
    if not text or _QUOTE_RE.search(text) or text.startswith(FILTER_NEGATION_PREFIXES):
        return None
    is_unit = text.endswith(_UNIT_SUFFIXES)
    if is_unit:
        text = text[:-len('单位')]
    if not text:
        return None
    parsed = _parse_unit_filter(text)
    if parsed is None:
        parsed = _parse_extra(text)
    if parsed is None:
        return None
    if any(parsed.get(key) for key in REFUSED_SPEC_KEYS):
        return None
    spec['types'] = parsed.get('types')
    if parsed.get('factions'):
        spec['factions'] = tuple(parsed['factions'])
    elif parsed.get('faction'):
        spec['factions'] = (parsed['faction'],)
    spec['rarity'] = parsed.get('rarity')
    if is_unit and not spec['types']:
        # 「<国家>单位」＝**单位卡**（不含指令/反制）：_parse_unit_filter 剥掉「单位」后
        # types 为空，照抄会把指令算进池
        spec['types'] = UNIT_TYPES
    if not (spec['types'] or spec['factions'] or spec['rarity']):
        return None
    return spec


def _pool(facts, spec):
    """从**真实卡池**筛出候选（只取 collectible，卡号字典序保证未注入 rng 时也可复现）。"""
    out = []
    for card_id, row in facts.catalog.cards.items():
        if not row.get('collectible'):
            continue
        card = facts.get(card_id)
        if not card:
            continue
        if spec['factions'] and card['faction'] not in spec['factions']:
            continue
        if spec['types'] and card['type'] not in spec['types']:
            continue
        if spec['rarity'] and (row.get('rarity') or '') not in spec['rarity']:
            continue
        cost = card['cost']
        if spec['cost_le'] is not None and not (type(cost) is int and cost <= spec['cost_le']):
            continue
        if spec['cost_eq'] is not None and cost != spec['cost_eq']:
            continue
        out.append(card_id)
    return sorted(out)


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


def _spec_note(spec):
    return {'types': list(spec['types']) if spec['types'] else None,
            'factions': list(spec['factions']), 'rarity': list(spec['rarity'] or ()) or None,
            'cost_le': spec['cost_le'], 'cost_eq': spec['cost_eq']}


def _base(raw, spec, extra=None):
    out = {'filter': raw, 'spec': _spec_note(spec), 'assumption': POOL_ASSUMPTION}
    if extra:
        out.update(extra)
    return out


def _no_context(reason='缺少对局上下文，无法判定卡池'):
    return {'ok': False, 'reason': reason, 'assumption': POOL_ASSUMPTION}


def _place(actions_, side_, player, picked, destination):
    """按落点加入手牌／支援阵线；返回实例（阵线满位返回 None）。"""
    if destination == 'hand':
        inst = actions_.gs.new_instance(picked, side_, HAND)
        player.hand.append(inst)
        return inst
    inst = actions_.gs.new_instance(picked, side_, SUPPORT)
    if player.place(inst, SUPPORT) is None:
        return None
    return inst


def _has_room(player, destination, count):
    if destination == 'hand':
        return len(player.hand) + count <= HAND_LIMIT.value
    return player.free_slots(SUPPORT) >= count


@pattern('develop_pool')
def _develop_pool(actions, side, text, card_id):
    """开发 N 张<限定>：按筛选词池随机 3 张选 1 张加入手牌（N≠1 拒绝）。"""
    match = _DEVELOP_RE.search(text or '')
    if not match or not _lead_ok(match):
        return None
    if int(match.group('count')) != 1:
        # N≠1：「多次开发」的次序与去重未由裁定给出（与 effects_generate.develop_named 同口径）
        return None
    spec = _parse_filter(match.group('filter'))
    if spec is None:
        return None
    raw = match.group('filter').strip()

    def run(actions_, side_, target=None, choice=None, options=None, **_ignored):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法判定开发池',
                    'assumption': DEVELOP_ASSUMPTION}
        pool = _pool(actions_.gs.facts, spec)
        base = _base(raw, spec, {
            'pool_size': len(pool),
            'rng': 'actions.rng' if getattr(actions_, 'rng', None) else 'effect_rng',
            'assumption': POOL_ASSUMPTION + '；' + DEVELOP_ASSUMPTION})
        if not pool:
            return dict(base, ok=False, reason='卡池里没有满足「%s」的卡' % raw)
        if options is None:
            options = list(_rng(actions_).pick(pool, min(DEVELOP_SHOW, len(pool))))
        else:
            options = list(options)
        if type(choice) is not int or not 0 <= choice < len(options):
            return dict(base, ok=False, options=options,
                        reason='必须显式选择开发候选 0~%d' % (len(options) - 1))
        picked = options[choice]
        player = actions_.gs.players[side_]
        if len(player.hand) >= HAND_LIMIT.value:
            return dict(base, ok=False, options=options, developed=picked, reason='手牌已满')
        inst = actions_.gs.new_instance(picked, side_, HAND)
        player.hand.append(inst)
        actions_.gs.log.append(('develop_pool', side_, inst.inst, picked, choice))
        return dict(base, ok=True, options=options, developed=picked, hand=inst.inst)

    return {'name': 'develop_pool', 'count': 1, 'filter': raw, 'spec': _spec_note(spec),
            'run': run, 'requires_target': False, 'requires_choice': True,
            'assumption': POOL_ASSUMPTION + '；' + DEVELOP_ASSUMPTION}


def _compile_elite(text, destination):
    """「随机将 N 张<含精英的限定>加入手牌/支援阵线」；不含「精英」→ None（让给 effects_generate）。"""
    match = _ELITE_RE.search(text or '')
    if not match or not _lead_ok(match):
        return None
    if _ALIAS[match.group('dest')] != destination:
        return None
    spec = _parse_filter(match.group('filter'))
    if spec is None or not spec['rarity']:
        return None
    count = int(match.group('count'))
    if count < 1:
        return None
    raw = match.group('filter').strip()
    name = 'random_add_elite_to_hand' if destination == 'hand' else 'random_add_elite_to_support'

    def run(actions_, side_, target=None, **_ignored):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return _no_context()
        pool = _pool(actions_.gs.facts, spec)
        base = _base(raw, spec, {
            'pool_size': len(pool),
            'rng': 'actions.rng' if getattr(actions_, 'rng', None) else 'effect_rng'})
        if not pool:
            return dict(base, ok=False, reason='卡池里没有满足「%s」的卡' % raw)
        rng = _rng(actions_)
        player = actions_.gs.players[side_]
        made = []
        for _ in range(count):
            if not _has_room(player, destination, 1):
                break  # PLAYER-043：普通加入满支援阵线/满手牌时不加入，不取消整个效果
            inst = _place(actions_, side_, player, rng.choose(pool), destination)
            if inst is None:
                raise AssertionError('预检后支援阵线空位消失')
            made.append(inst.inst)
        key = 'added' if destination == 'hand' else 'placed'
        return dict(base, ok=True, **{key: made, 'not_added': count - len(made)})

    return {'name': name, 'count': count, 'filter': raw, 'spec': _spec_note(spec),
            'destination': destination, 'run': run, 'requires_target': False,
            'assumption': POOL_ASSUMPTION + '；' + RNG_ASSUMPTION}


@pattern('random_add_elite_to_hand')
def _random_add_elite_to_hand(actions, side, text, card_id):
    """随机将 N 张<含精英的限定>加入手牌（不含「精英」时让给 effects_generate）。"""
    return _compile_elite(text, 'hand')


@pattern('random_add_elite_to_support')
def _random_add_elite_to_support(actions, side, text, card_id):
    """随机将 N 张<含精英的限定>加入支援阵线（不含「精英」时让给 effects_generate）。"""
    return _compile_elite(text, 'support')


@pattern('random_add_split_destinations')
def _random_add_split_destinations(actions, side, text, card_id):
    """分别随机将 N 张<限定>加入 A 和 B：每个落点各 N 张，落点顺序照牌文。"""
    match = _SPLIT_RE.search(text or '')
    if not match or not _lead_ok(match):
        return None
    first, second = _ALIAS[match.group('first')], _ALIAS[match.group('second')]
    if first == second:
        return None
    count = int(match.group('count'))
    if count < 1:
        return None
    spec = _parse_filter(match.group('filter'))
    if spec is None:
        return None
    raw = match.group('filter').strip()
    destinations = (first, second)

    def run(actions_, side_, target=None, **_ignored):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return _no_context()
        pool = _pool(actions_.gs.facts, spec)
        base = _base(raw, spec, {
            'pool_size': len(pool), 'destinations': list(destinations),
            'rng': 'actions.rng' if getattr(actions_, 'rng', None) else 'effect_rng'})
        if not pool:
            return dict(base, ok=False, reason='卡池里没有满足「%s」的卡' % raw)
        rng = _rng(actions_)
        player = actions_.gs.players[side_]
        result = {}
        for destination in destinations:
            made = []
            for _ in range(count):
                if not _has_room(player, destination, 1):
                    break
                inst = _place(actions_, side_, player, rng.choose(pool), destination)
                if inst is None:
                    raise AssertionError('预检后支援阵线空位消失')
                made.append(inst.inst)
            result[destination] = made
        return dict(base, ok=True, hand=result['hand'], support=result['support'],
                    not_added=count * 2 - len(result['hand']) - len(result['support']))

    return {'name': 'random_add_split_destinations', 'count': count, 'filter': raw,
            'destinations': list(destinations), 'spec': _spec_note(spec), 'run': run,
            'requires_target': False,
            'assumption': POOL_ASSUMPTION + '；' + RNG_ASSUMPTION + '；' + SPLIT_ASSUMPTION}


def _draw_wanted(body):
    """把「N 张<限定1>、<限定2>…」正文解析成 [(限定, 张数, spec)]；判不出返回 None。

    两种写法：同 N 的多限定（`gathering_storm`「抽 1 张步兵，坦克，炮兵和战斗机。」）
    与逐项自带张数（`usaaf`「抽 1 张美国轰炸机和 1 张美国战斗机。」）。每段都必须解析出
    至少一个限定维度，且**总段数 ≥ 2**（单限定让给 `effects_generate.draw_filtered`）。
    """
    segments = [part.strip() for part in re.split(r'[，,、和]', body or '') if part.strip()]
    if len(segments) < 2:
        return None
    wanted, base_count = [], None
    for segment in segments:
        match = _DRAW_SEGMENT_RE.match(segment)
        if not match:
            return None
        count = match.group('count')
        count = int(count) if count else None
        spec = _parse_filter(match.group('filter'))
        if spec is None:
            return None
        if count is None:
            if base_count is None:
                return None
            count = base_count
        elif base_count is None:
            base_count = count
        if count < 1:
            return None
        wanted.append((match.group('filter').strip(), count, spec))
    return wanted


@pattern('draw_filtered_multi')
def _draw_filtered_multi(actions, side, text, card_id):
    """抽 N 张<限定1>、<限定2>…：从**本方牌库**按牌库顺序为每个限定各取 N 张加入手牌。

    整句预检：任一限定在牌库里不够张数、或手牌空位不足**总张数**时，一张都不移动
    （与 `effects_generate.draw_filtered` 的整句预检同口径，绝不半结算）。
    """
    match = _DRAW_RE.search(text or '')
    if not match or not _lead_ok(match):
        return None
    wanted = _draw_wanted(match.group('body'))
    if wanted is None:
        return None
    total = sum(item[1] for item in wanted)

    def run(actions_, side_, target=None, **_ignored):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法检索牌库',
                    'assumption': DRAW_ASSUMPTION}
        facts = actions_.gs.facts
        player = actions_.gs.players[side_]
        base = {'filters': [item[0] for item in wanted], 'counts': [item[1] for item in wanted],
                'assumption': DRAW_ASSUMPTION}
        candidates = []
        for raw, count, spec in wanted:
            found = [inst for inst in player.deck if _in_spec(facts, inst.card_id, spec)]
            if len(found) < count:
                return dict(base, ok=False, drawn=[],
                            reason='牌库里没有满足「%s」的牌（需要 %d 张，实际 %d 张）'
                                   % (raw, count, len(found)))
            candidates.append((raw, count, spec))
        if len(player.hand) + total > HAND_LIMIT.value:
            return dict(base, ok=False, drawn=[], reason='手牌已满',
                        detail='余 %d 位，需要 %d 张' % (HAND_LIMIT.value - len(player.hand), total))
        moved = []
        for raw, count, spec in candidates:
            for _ in range(count):
                inst = next((item for item in player.deck
                             if _in_spec(facts, item.card_id, spec)), None)
                if inst is None:
                    return dict(base, ok=False, drawn=moved,
                                reason='牌库里没有满足「%s」的牌' % raw)
                player.deck.remove(inst)
                player.hand.append(inst)
                inst.move_to(HAND)
                moved.append(inst.inst)
                actions_.gs.log.append(('draw_filtered_multi', side_, inst.inst, inst.card_id))
        from event_hooks import notify_draw
        notify_draw(actions_, side_, len(moved), cards=moved)
        return dict(base, ok=True, drawn=moved)

    return {'name': 'draw_filtered_multi', 'filters': [item[0] for item in wanted],
            'counts': [item[1] for item in wanted], 'run': run, 'requires_target': False,
            'assumption': DRAW_ASSUMPTION}


def _in_spec(facts, card_id, spec):
    """该卡号是否落在 spec（与 `_pool` 同一判据，但逐张判、不含 collectible 限制）。"""
    card = facts.get(card_id)
    row = facts.catalog.cards.get(card_id) or {}
    if not card:
        return False
    if spec['factions'] and card['faction'] not in spec['factions']:
        return False
    if spec['types'] and card['type'] not in spec['types']:
        return False
    if spec['rarity'] and (row.get('rarity') or '') not in spec['rarity']:
        return False
    cost = card['cost']
    if spec['cost_le'] is not None and not (type(cost) is int and cost <= spec['cost_le']):
        return False
    if spec['cost_eq'] is not None and cost != spec['cost_eq']:
        return False
    return True
