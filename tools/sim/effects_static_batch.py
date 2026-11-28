# -*- coding: utf-8 -*-
"""静态被动族批量（轮 268 workerH / 共享任务 task-8）。

背景：执行尺剩余未接线里 **201 张是"静态/无触发头"**，`effects_static_spec.parse` 只解析出 8 张。
本层**扩大静态族**：为 5 类常见静态句式提供 `parse` + `apply`，并做到**真实引擎可观察**——
`apply` 只写**既有消费者已经在读的实例字段**（不新增消费者、不改 auras/passives/restriction 层）：

  | 类 | spec.class | 写入点 | 读取方（既有） |
  | -- | ---------- | ------ | -------------- |
  | ① 「本单位在前线时，…」 | `frontline_condition` | `attack_delta`／`defense_delta`／`granted_keywords`／`cost_delta`／`action_cost_delta` | `Instance.current_stats`／`facts.effective_attributes`／`Instance.current_cost`／`Actions.act` |
  | ② 「友方<筛选>具有 ±N…」 | `panel_aura` | 同上 | 同上 |
  | ③ 「敌方<筛选>具有 -N 攻击力」 | `enemy_attack_down` | 同上（写敌方实例） | 同上 |
  | ④ 「本单位无法被…」 | `restriction` | `protect_flags` | `effects_restriction_conjunction.has_restriction` |
  | ⑤ 「友方<筛选>具有/获得 ±N 行动花费/花费」 | `cost_modifier` | `action_cost_delta`／`cost_delta` | `Actions.act`／`Instance.current_cost` |

## 与 `effects_static_spec`（轮 253 workerA）的分工

  · 那一层是**纯解析**（`recognized()` 供 Lead 接进 `card_rule_channels` 认账），**不写状态**；
  · 本层是**解析＋执行**：`apply(actions, side, inst)` 真的把静态效果写到实例字段上，
    因此今天就能在真实引擎里观察（测试逐卡对比"有/无该卡"的同场景读数）。
    Lead 若要把整族接进每帧重算的 aura 通道，可直接用本层的 `parse` 产出的 spec 当规格。

## 为什么这些牌"模板层接不住"而本层能接

`effect_lang._matches` 有**统一触发从句守卫**：句首是「本单位在前线时，」这类从句时，
掩码后仍须命中才放行——静态光环因此被整条丢弃（`effects_aura` docstring 已记录该限制）。
本层**不是模板**（不 `@pattern`），走"直接 parse + apply"，所以这类**条件静态**能落地。
代价：本层的 `apply` 是**一次性快照**（写入实例 delta），不是每帧重算的 aura：
`assumption` 里明示"条件在 apply 时刻判定、不随后续移动/进出场重算"；Lead 若要动态语义，
把 spec 接进 `auras`（`board_auras` 的 attack/defense/cost/op_cost 槽）即可。

## 契约

  · `parse(text) -> spec|None`：逐句 fullmatch；`spec = {'class','consumer','targets','scope',
    'filter','condition','mods','flags','sentence','unhandled_sentences','assumption'}`；
    判不出（筛选词无卡池依据／数值词条／无消费者的禁制）一律 `None`（不猜）。
  · `apply(actions, side, inst, spec=None, text=None) -> receipt`：只写既有字段，回执 append 到
    `gs.static_batch_applied`；条件不成立／spec 为 None 时**零改动**并如实报原因。
  · `recognized(text, card_type=None)`：`card_rule_channels.recognized` 兼容形状（Lead 加一行认账）。

## 覆盖的真实卡（逐卡实测；测试逐卡 pin）

  ① `wolves_of_tuscany`「本单位在前线时，所有友方空军具有 +2 攻击力。」
     `m8_greyhound`「本单位在前线时，使友方支援阵线所有单位具有 +1 攻击力。」
     `39_panzergrenadier`「本单位在前线时，具有 +2 攻击力。部署：…」
     `brewster_f2a`「在前线时，具有 +1 攻击力。」
  ② `royal_west_kents`「其他友方守护单位具有 +2 攻击力和闪击。」
     `5th_medical_battalion`「其他友方单位具有 +1 攻击力，…」
     `panzer_ivh_vet`「所有攻击力不小于 4 的友方陆军具有闪击。」
  ③ 池内**没有**"敌方单位 -N 攻击力"的**静态/无触发头**真实卡（见"明确不接"）；形状与拒绝理由留档。
  ④ `252nd_rifles_vet`「无法被压制或被抑制。…」／`m4a1`「无法被敌方指令指向。…」
  ⑤ `for_the_emperor`（指令）「使所有友方日本单位具有 +1 攻击力和 -1 行动花费，直到回合结束。」
     `campaign_trail`（指令）「本回合，所有友方单位具有 -2 行动花费，…」
     `out_of_the_sun`（指令）「使所有友方空军获得 -1 行动花费。…」

## 明确不接（逐条给原因；测试钉住）

  · **无消费者的禁制**：`190th_guard_rifles`／`38th_independent`「无法攻击或移动。」、
    `bp43_armored_train`「无法攻击。」、`t3485_1945`「无法被抑制或失去冲击。」、
    `511th_regiment`「防御力无法降为 1 以下。」——引擎没有 `无法攻击/无法移动/无法失去冲击` 的读取方
    （`effects_static_spec._NO_CONSUMER` 同口径），写了就是假实现。
  · **数值词条**：`214th_amur`「+1 重甲」——`keywords` 只有词条集合，重甲的**数量**没有通道。
  · **派生类别/未登记筛选词**：`l4_grasshopper`（友方谢尔曼）／`raf_ground_crew`（友方喷火）——
    "谢尔曼/喷火"是卡名中缀不是卡名前缀，卡池无字段；`layforce`／`raf_mustang`（友方非英国**卡牌**）
    —— 作用于手牌/卡组，本层只做场上单位。
  · **每有/计数型**：`sdf`「每有 1 个友方守护单位，其他友方单位具有 +1 攻击力。」——计数在
    `auras._count` 里，本层一次性 apply 会锁死计数值 ⇒ 不接（留给 aura 通道）。
  · **抉择/反制/临时（非静态）**：`barrage`（抉择）／`lost_convoy`（部署反制）／
    `scatter_tactics`（攻击时反制）——它们在别的机制里，不是静态族。
  · `5th_medical_battalion` 的第二句（回合结束修复）与 `campaign_trail`／`out_of_the_sun` 的
    条件第二句不在本层：回执用 `unhandled_sentences` **如实列出**，不静默丢。
"""
import re

from effect_lang import FACTION_WORDS, TYPE_WORDS, _parse_unit_filter
from facts import FRONTLINE, ON_BOARD, SUPPORT

STATIC_CLASSES = ('frontline_condition', 'panel_aura', 'enemy_attack_down',
                  'restriction', 'cost_modifier')

ASSUMPTION = ('本层不新增消费者：apply 只写既有读取方已在读的实例字段（attack_delta／defense_delta／'
              'granted_keywords／cost_delta／action_cost_delta／protect_flags）。代价：apply 是'
              '**一次性快照**——条件（如"本单位在前线时"）在 apply 时刻判定，不随后续移动/进出场重算；'
              '要动态语义请把本层 parse 出的 spec 接进 auras 的 board_auras 槽（attack/defense/cost/op_cost）。'
              '未写「其他」的光环含来源自身（R39-a：无「其他」＝含自己）')
_NO_CONSUMER_WORDS = ('无法移动', '无法攻击', '无法失去冲击', '无法获得防御力',
                      '防御力无法', '无法被攻击', '不能攻击', '不能移动')
# 禁制 → 既有消费者（`effects_restriction_conjunction.has_restriction` 的闭集）
RESTRICTION_CONSUMERS = {
    '无法被压制': 'facts.Instance.pin',
    '无法被抑制': 'effect_lang._apply_inhibit',
    '无法撤退': 'actions.Actions.retreat',
    '无法攻击敌方总部': 'combat.Combat.attack（face 分支）',
    '无法被敌方指令指向': 'actions.Actions.play_order（选靶预检）',
}
_MOD_SEP = re.compile(r'\s*(?:和|、|与)\s*')
_STAT_RE = re.compile(r'(?P<sign>[+-])\s*(?P<n>\d+)\s*(?:点)?\s*(?P<field>攻击力|防御力)')
_AB_RE = re.compile(r'\+\s*(?P<a>\d+)\s*\+\s*(?P<d>\d+)')
_COST_RE = re.compile(r'(?P<sign>[+-])\s*(?P<n>\d+)\s*(?:点)?\s*(?P<field>行动花费|花费)')
_FLOOR_RE = re.compile(r'[，,]\s*至少为\s*(?P<n>\d+)\s*$')
_UNTIL_RE = re.compile(r'[，,]\s*(?:直到回合结束|直到下个友方回合开始|本回合)\s*$')
_SENTENCE_SPLIT = re.compile(r'(?:[。；])')
_LEADING_PREFIX = re.compile(r'^(?:部署：|亡计：|指令：|使)\s*')
_THIS_TURN = re.compile(r'^本回合[，,]\s*')


def sentences(text):
    return [part.strip() for part in _SENTENCE_SPLIT.split(text or '') if part.strip()]


def _strip_lead(body):
    out = (body or '').strip()
    changed = True
    while changed:
        changed = False
        match = _LEADING_PREFIX.match(out)
        if match is not None:
            out = out[match.end():].strip()
            changed = True
    return out


def _mods(raw):
    """「+2 攻击力和闪击」→ mods dict；判不出返回 None。

    只接受：`±N 攻击力`／`±N 防御力`／`±N 花费`／`±N 行动花费`／`+A+D`／已登记词条词。
    `+N 重甲` 这类**数值词条**一律拒绝（keywords 只有集合通道，没有数量）。
    """
    import keywords
    text = (raw or '').strip()
    floor = None
    found = _FLOOR_RE.search(text)
    if found is not None:
        floor = int(found.group('n'))
        text = text[:found.start()].strip()
    until = False
    found = _UNTIL_RE.search(text)
    if found is not None:
        until = True
        text = text[:found.start()].strip()
    tail = []
    if '，' in text:
        parts = [part.strip() for part in text.split('，')]
        text = parts[0]
        tail = [part for part in parts[1:] if part]
    out = {'attack': 0, 'defense': 0, 'keywords': (), 'cost': 0, 'op_cost': 0,
           'until_turn_end': until, 'cost_floor': floor, 'tail': tuple(tail)}
    keywords_out = []
    for piece in _MOD_SEP.split(text):
        piece = piece.strip()
        if not piece:
            return None
        match = _AB_RE.fullmatch(piece)
        if match is not None:
            out['attack'] += int(match.group('a'))
            out['defense'] += int(match.group('d'))
            continue
        match = _STAT_RE.fullmatch(piece)
        if match is not None:
            value = int(match.group('n')) * (-1 if match.group('sign') == '-' else 1)
            out['attack' if match.group('field') == '攻击力' else 'defense'] += value
            continue
        match = _COST_RE.fullmatch(piece)
        if match is not None:
            value = int(match.group('n')) * (-1 if match.group('sign') == '-' else 1)
            out['op_cost' if match.group('field') == '行动花费' else 'cost'] += value
            continue
        if re.fullmatch(r'[+-]\s*\d+\s*\S+', piece):
            return None                     # 「+1 重甲」这类数值词条：无数量通道 ⇒ 拒绝
        attribute = keywords.attribute_for_word(piece)
        if attribute is None:
            return None
        keywords_out.append(attribute)
    out['keywords'] = tuple(dict.fromkeys(keywords_out))
    if not any((out['attack'], out['defense'], out['keywords'], out['cost'], out['op_cost'])):
        return None
    return out


def filter_spec(raw):
    """筛选段 → {'types','factions','not_faction','attribute','attack_min','name_prefix'}；判不出 None。"""
    import keywords
    text = (raw or '').strip()
    if not text:
        return {'types': (), 'factions': (), 'not_faction': None, 'attribute': None,
                'attack_min': None, 'name_prefix': None}
    spec = {'types': (), 'factions': (), 'not_faction': None, 'attribute': None,
            'attack_min': None, 'name_prefix': None}
    match = re.match(r'攻击力不小于\s*(?P<n>\d+)\s*的', text)
    if match is not None:
        spec['attack_min'] = int(match.group('n'))
        text = text[match.end():].strip()
    if text.endswith('单位') or text.endswith('卡牌') or text.endswith('牌'):
        text = re.sub(r'(?:单位|卡牌|牌)$', '', text).strip()
    if not text:
        return spec
    if text.startswith('非') and len(text) > 1:
        code = FACTION_WORDS.get(text[1:].strip())
        if code is None:
            return None
        spec['not_faction'] = code
        return spec
    parsed = _parse_unit_filter(text)
    if parsed is not None:
        spec['types'] = tuple(parsed.get('types') or ())
        factions = parsed.get('factions') or ()
        if not factions and parsed.get('faction'):
            factions = (parsed['faction'],)
        spec['factions'] = tuple(factions)
        return spec
    attribute = keywords.attribute_for_word(text)
    if attribute is not None:
        spec['attribute'] = attribute
        return spec
    # 牌名前缀：只认**卡池里真有这个前缀**的写法（T-34 ✓；谢尔曼/喷火 是卡名中缀 ⇒ 拒绝）
    if _name_prefix_ok(text):
        spec['name_prefix'] = text
        return spec
    return None


def _name_prefix_ok(token):
    """牌名前缀只认**含 ASCII/数字**的写法（T-34／M4…）。

    「喷火」「谢尔曼」这类中文词是卡名中缀或跨卡族歧义词（"喷火坦克" vs "喷火"战斗机），
    卡池没有字段可判 ⇒ 拒绝（不猜）。
    """
    import engine
    token = (token or '').strip()
    if not token or not any(ch.isascii() or ch.isdigit() for ch in token):
        return False
    catalog = engine.Catalog()
    return any((card.get('name') or '').startswith(token) for card in catalog.cards.values())


def _filter_ok(facts, inst, spec):
    card = facts.get(inst.card_id)
    if spec.get('types') and card['type'] not in spec['types']:
        return False
    if spec.get('factions') and card['faction'] not in spec['factions']:
        return False
    if spec.get('not_faction') and card['faction'] == spec['not_faction']:
        return False
    if spec.get('attribute') and spec['attribute'] not in facts.effective_attributes(inst):
        return False
    if spec.get('attack_min') is not None:
        stats = inst.current_stats(facts, None)
        attack = stats['attack'] if isinstance(stats, dict) else stats[0]
        if attack < spec['attack_min']:
            return False
    if spec.get('name_prefix'):
        import engine
        name = engine.Catalog().cards.get(inst.card_id, {}).get('name') or ''
        if not name.startswith(spec['name_prefix']):
            return False
    return True


# ── 五个形状解析器 ──────────────────────────────────────────────────────
_FRONTLINE_SELF_RE = re.compile(
    r'^(?:本单位)?(?:在|位于)前线时[，,]\s*(?:具有|获得)\s*(?P<mods>.+?)。?$')
_FRONTLINE_PANEL_RE = re.compile(
    r'^(?:本单位)?(?:在|位于)前线时[，,]\s*(?:使)?(?P<scope>所有|其他|全体|全部)?'
    r'(?:攻击力不小于\s*\d+\s*的)?友方(?P<zone>支援阵线|前线)?(?:所有)?'
    r'(?P<filter>[^，。；]{0,14}?)具有\s*(?P<mods>.+?)。?$')
_BARE_FRONTLINE_RE = re.compile(r'^在前线时[，,]\s*(?:具有|获得)\s*(?P<mods>.+?)。?$')
_PANEL_RE = re.compile(
    r'^(?:使)?(?P<scope>所有|其他|全体|全部)?(?P<attack_min>攻击力不小于\s*\d+\s*的)?'
    r'友方(?P<zone>支援阵线|前线)?(?:所有)?(?P<filter>[^，。；]{0,14}?)'
    r'具有\s*(?P<mods>.+?)。?$')
_ENEMY_DOWN_RE = re.compile(
    r'^(?:使)?(?P<scope>所有|其他|全体|全部)?敌方(?P<filter>[^，。；]{0,14}?)'
    r'(?:具有|获得)\s*(?P<sign>[+-])\s*(?P<n>\d+)\s*(?:点)?\s*攻击力'
    r'(?P<until>，直到回合结束)?。?$')
_RESTRICTION_RE = re.compile(r'^(?:部署：)?(?P<body>(?:本单位)?(?:无法|不能)[^。；]{2,30})。?$')
_COST_MOD_RE = re.compile(
    r'^(?P<duration>本回合，)?(?:使)?(?P<scope>所有|其他|全体|全部)?'
    r'(?P<attack_min>攻击力不小于\s*\d+\s*的)?友方(?P<zone>支援阵线|前线)?(?:所有)?'
    r'(?P<filter>[^，。；]{0,14}?)(?:具有|获得)\s*(?P<mods>.+?)。?$')


def _panel_filter(match):
    """面板/费用形状的筛选段：合并「攻击力不小于 N 的」前置与普通筛选词。"""
    spec = filter_spec(match.groupdict().get('filter'))
    if spec is None:
        return None
    prefix = match.groupdict().get('attack_min')
    if prefix:
        found = re.search(r'(\d+)', prefix)
        if found is not None:
            spec['attack_min'] = int(found.group(1))
    return spec


def _tail_of(mods):
    return list((mods or {}).get('tail') or ())


def _zones(zone_word):
    if zone_word == '支援阵线':
        return (SUPPORT,)
    if zone_word == '前线':
        return (FRONTLINE,)
    return ON_BOARD


def _spec(cls, consumer, spec, sentence, unhandled, assumption=''):
    return {'class': cls, 'consumer': consumer, 'sentence': sentence,
            'unhandled_sentences': unhandled,
            'assumption': ASSUMPTION + ('；' + assumption if assumption else ''), **spec}


def _shape_frontline_condition(text):
    for sentence in sentences(text):
        body = _strip_lead(sentence)
        for regex, panel in ((_FRONTLINE_SELF_RE, False), (_FRONTLINE_PANEL_RE, True),
                             (_BARE_FRONTLINE_RE, False)):
            match = regex.match(body)
            if match is None:
                continue
            mods = _mods(match.group('mods'))
            if mods is None:
                continue
            extra = _tail_of(mods)
            if not panel:
                spec = {'targets': 'self', 'scope': 'all', 'condition': 'source_on_frontline',
                        'filter': filter_spec(''), 'zones': (FRONTLINE,), 'mods': mods,
                        'flags': ()}
            else:
                filt = _panel_filter(match)
                if filt is None:
                    continue
                spec = {'targets': 'friendly',
                        'scope': 'other' if match.group('scope') == '其他' else 'all',
                        'condition': 'source_on_frontline', 'filter': filt,
                        'zones': _zones(match.group('zone')), 'mods': mods, 'flags': ()}
            return _spec('frontline_condition',
                         'Instance.current_stats／effective_attributes／current_cost／Actions.act',
                         spec, sentence, _unhandled(text, sentence) + extra,
                         '条件（本单位在前线）在 apply 时刻判定；「其他」排除来源自身')
    return None


def _shape_panel_aura(text):
    for sentence in sentences(text):
        body = _strip_lead(sentence)
        match = _PANEL_RE.match(body)
        if match is None:
            continue
        raw_filter = match.group('filter') or ''
        if raw_filter.endswith(('卡牌', '牌')):
            continue                       # 作用于手牌/卡组里的"牌"，不是场上单位 ⇒ 不接
        mods = _mods(match.group('mods'))
        if mods is None:
            continue
        filt = _panel_filter(match)
        if filt is None:
            continue
        spec = {'targets': 'friendly',
                'scope': 'other' if match.group('scope') == '其他' else 'all',
                'condition': None, 'filter': filt, 'zones': _zones(match.group('zone')),
                'mods': mods, 'flags': ()}
        extra = _tail_of(mods)
        return _spec('panel_aura',
                     'Instance.current_stats／effective_attributes／current_cost／Actions.act',
                     spec, sentence, _unhandled(text, sentence) + extra)
    return None


def _shape_enemy_attack_down(text):
    for sentence in sentences(text):
        body = _strip_lead(sentence)
        match = _ENEMY_DOWN_RE.match(body)
        if match is None:
            continue
        value = int(match.group('n')) * (-1 if match.group('sign') == '-' else 1)
        if value >= 0:
            continue                              # 只有"降攻击力"是这形状
        mods = {'attack': value, 'defense': 0, 'keywords': (), 'cost': 0, 'op_cost': 0,
                'until_turn_end': match.group('until') is not None, 'cost_floor': None}
        filt = filter_spec(match.group('filter'))
        if filt is None:
            continue
        spec = {'targets': 'enemy', 'scope': 'all', 'condition': None, 'filter': filt,
                'zones': ON_BOARD, 'mods': mods, 'flags': ()}
        return _spec('enemy_attack_down', 'Instance.current_stats（写敌方实例的 attack_delta）',
                     spec, sentence, _unhandled(text, sentence))
    return None


def _shape_restriction(text):
    for sentence in sentences(text):
        body = sentence.strip()
        match = _RESTRICTION_RE.match(body)
        if match is None:
            continue
        raw = match.group('body').strip()
        flags = []
        for piece in re.split(r'\s*(?:或|和|、)\s*', raw):
            piece = piece.strip()
            clause = piece if piece.startswith(('无法', '不能')) else '无法' + piece
            if any(word in clause for word in _NO_CONSUMER_WORDS):
                return None                        # 无消费者的禁制 ⇒ 整条拒绝
            consumer = RESTRICTION_CONSUMERS.get(clause)
            if consumer is None:
                return None
            if clause not in flags:
                flags.append(clause)
        if not flags:
            return None
        spec = {'targets': 'self', 'scope': 'all', 'condition': None,
                'filter': filter_spec(''), 'zones': ON_BOARD, 'mods': None, 'flags': tuple(flags)}
        return _spec('restriction',
                     'effects_restriction_conjunction.has_restriction（Instance.pin／'
                     'Actions.retreat／Combat.attack face／play_order 选靶）',
                     spec, sentence, _unhandled(text, sentence),
                     '标志写 protect_flags；牌文本身也常驻（消费者按标志∪牌文判定）')
    return None


def _shape_cost_modifier(text):
    for sentence in sentences(text):
        body = _strip_lead(sentence)
        duration = None
        match_duration = re.match(r'^(本回合)[，,]\s*', body)
        if match_duration is not None:
            duration = 'this_turn'
            body = body[match_duration.end():].strip()
        match = _COST_MOD_RE.match(body)
        if match is None:
            continue
        raw_filter = match.group('filter') or ''
        if raw_filter.endswith(('卡牌', '牌')):
            continue                       # 作用于手牌/卡组里的"牌" ⇒ 不接
        mods = _mods(match.group('mods'))
        if mods is None:
            continue
        if duration or match.group('duration'):
            mods['until_turn_end'] = True
        if not (mods['cost'] or mods['op_cost']):
            continue                              # 本类只收费用修正
        filt = _panel_filter(match)
        if filt is None:
            continue
        spec = {'targets': 'friendly',
                'scope': 'other' if match.group('scope') == '其他' else 'all',
                'condition': None, 'filter': filt, 'zones': _zones(match.group('zone')),
                'mods': mods, 'flags': ()}
        extra = _tail_of(mods)
        return _spec('cost_modifier',
                     'Actions.act（行动费）／Instance.current_cost（部署费）',
                     spec, sentence, _unhandled(text, sentence) + extra)
    return None


def _unhandled(text, matched):
    return [sentence for sentence in sentences(text) if sentence != matched]


_PARSERS = (('frontline_condition', _shape_frontline_condition),
            ('cost_modifier', _shape_cost_modifier),
            ('panel_aura', _shape_panel_aura),
            ('enemy_attack_down', _shape_enemy_attack_down),
            ('restriction', _shape_restriction))


def parse_all(text, card_type=None):
    """逐类解析结果（诊断用）。"""
    out = []
    for _cls, parser in _PARSERS:
        hit = parser((text or '').strip())
        if hit is not None:
            out.append(hit)
    return out


def parse(text, card_type=None):
    """牌文 → 静态 spec 或 None（逐句 fullmatch；判不出不猜）。"""
    if not (text or '').strip():
        return None
    for _cls, parser in _PARSERS:
        hit = parser((text or '').strip())
        if hit is not None:
            return hit
    return None


def recognized(text, card_type=None):
    """`card_rule_channels.recognized` 兼容形状（Lead 加一行即可认账）。"""
    hit = parse(text, card_type)
    if hit is None:
        return None
    return {'channel': 'static_batch', 'class': hit['class'], 'planner': hit['consumer'],
            'spec': {key: value for key, value in hit.items()
                     if key not in ('assumption', 'unhandled_sentences', 'consumer',
                                    'class', 'sentence')},
            'assumption': hit['assumption']}


# ── 执行 ────────────────────────────────────────────────────────────────
def _receipts(gs):
    store = getattr(gs, 'static_batch_applied', None)
    if store is None:
        store = []
        gs.static_batch_applied = store
    return store


def _apply_mods(inst, mods):
    """把 mods 写到实例字段（沿用既有读取方），返回写入摘要。"""
    written = {}
    if mods.get('attack'):
        inst.attack_delta += mods['attack']
        written['attack_delta'] = (inst.attack_delta - mods['attack'], inst.attack_delta)
    if mods.get('defense'):
        inst.defense_delta += mods['defense']
        written['defense_delta'] = (inst.defense_delta - mods['defense'], inst.defense_delta)
    if mods.get('keywords'):
        before = set(inst.granted_keywords)
        inst.granted_keywords.update(mods['keywords'])
        written['granted_keywords'] = (sorted(before), sorted(inst.granted_keywords))
    if mods.get('cost'):
        inst.cost_delta += mods['cost']
        written['cost_delta'] = (inst.cost_delta - mods['cost'], inst.cost_delta)
    if mods.get('op_cost'):
        inst.action_cost_delta += mods['op_cost']
        written['action_cost_delta'] = (inst.action_cost_delta - mods['op_cost'],
                                        inst.action_cost_delta)
    return written


# ── 动态每帧求值（供 auras 调用；**只读**：不写实例字段、不缓存、不叠加）──────
def _zero_mods():
    return {'attack': 0, 'defense': 0, 'cost': 0, 'op_cost': 0, 'keywords': ()}


def _copy_mods(mods):
    return {'attack': int(mods.get('attack') or 0),
            'defense': int(mods.get('defense') or 0),
            'cost': int(mods.get('cost') or 0),
            'op_cost': int(mods.get('op_cost') or 0),
            'keywords': tuple(mods.get('keywords') or ())}


def on_board(gs, inst):
    """该实例**此刻真在场上**（不只信 `inst.zone`：`Player.remove_from_board` 只清格位）。"""
    if inst is None:
        return False
    owner = getattr(inst, 'owner', None)
    zone = getattr(inst, 'zone', None)
    if owner is None or zone not in ON_BOARD:
        return False
    player = gs.players.get(owner) if hasattr(gs, 'players') else None
    if player is None:
        return False
    return inst in player.lane(zone)


def standing_spec(gs, inst, spec=None):
    """该实例**当前是否作为常驻静态来源**（必须在场上）＋它的 spec。

    指令/反制在手上、弃牌堆里都不算常驻来源（它们的效果由打出时的一次性 apply 负责）；
    判不出静态 spec 也返回 None。
    """
    if not on_board(gs, inst):
        return None
    if spec is not None:
        return spec
    return parse(gs.facts.effective_text(inst) or '')


def dynamic_mods(gs, side, source, target, spec=None):
    """当前场面下，`source` 这条静态规则**这一帧**给 `target` 的修正。

    · `side`＝被评估单位所属方（应当等于 `target.owner`；传 None 则不校验）；
    · `spec` 可显式传入（auras 侧缓存用；缺省＝按 `source` 当前牌文现解析）；
    · **纯函数**：不写任何实例字段、不追加回执、不叠加；条件不满足一律返回零修正。
    · `restriction` 类不产生数值修正（用 `dynamic_flags`）。
    """
    out = _zero_mods()
    if source is None or target is None:
        return out
    if side is not None and getattr(target, 'owner', None) != side:
        return out
    payload = standing_spec(gs, source, spec)
    if payload is None or payload['class'] == 'restriction':
        return out
    if payload['targets'] == 'self':
        if getattr(target, 'inst', None) != getattr(source, 'inst', None):
            return out
    else:
        same_owner = getattr(target, 'owner', None) == getattr(source, 'owner', None)
        if payload['targets'] == 'friendly' and not same_owner:
            return out
        if payload['targets'] == 'enemy' and same_owner:
            return out
        if payload.get('scope') == 'other' and \
                getattr(target, 'inst', None) == getattr(source, 'inst', None):
            return out
        if getattr(target, 'zone', None) not in payload['zones']:
            return out
        if not _filter_ok(gs.facts, target, payload['filter']):
            return out
    if payload.get('condition') == 'source_on_frontline' and source.zone != FRONTLINE:
        return out
    return _copy_mods(payload['mods'])


def dynamic_flags(gs, source, spec=None):
    """常驻禁制：`source` 在当前场面下给自己挂的 flags（不在场 ⇒ 空）。"""
    payload = standing_spec(gs, source, spec)
    if payload is None or payload['class'] != 'restriction':
        return ()
    return tuple(payload['flags'])


def dynamic_total(gs, side, target, spec_of=None):
    """把所有**常驻**静态来源（双方场上单位）对 `target` 的修正合并（只读、不叠加）。

    返回 `(total, sources)`：`total` 形同 `dynamic_mods`；`sources` 是逐来源明细
    `[{'source','card_id','owner','mods'}]`，供回执/审计看"这 +2 是谁给的"。
    """
    total = _zero_mods()
    sources = []
    if target is None:
        return total, sources
    for owner, player in gs.players.items():
        for inst in player.units_on_board():
            if inst is None:
                continue
            payload = spec_of(inst) if spec_of is not None else None
            mods = dynamic_mods(gs, side, inst, target, spec=payload)
            if not any((mods['attack'], mods['defense'], mods['cost'], mods['op_cost'],
                        mods['keywords'])):
                continue
            total['attack'] += mods['attack']
            total['defense'] += mods['defense']
            total['cost'] += mods['cost']
            total['op_cost'] += mods['op_cost']
            total['keywords'] = tuple(dict.fromkeys(total['keywords'] + mods['keywords']))
            sources.append({'source': inst.inst, 'card_id': inst.card_id,
                            'owner': owner, 'mods': mods})
    return total, sources


def dynamic_reading(gs, side, target, spec_of=None):
    """`auras` 侧要的**本帧有效读数**：既有消费者读数 ＋ 动态静态修正（只读）。

    · attack/defense：`Instance.current_stats` ＋ 动态修正
    · cost：`Instance.current_cost` ＋ 动态部署费修正
    · op_cost_delta：实例 `action_cost_delta` ＋ 动态行动费修正（`Actions.act` 再叠既有光环）
    · keywords：`facts.effective_attributes` ∪ 动态词条
    """
    facts = gs.facts
    stats = target.current_stats(facts, gs)
    attack = stats['attack'] if isinstance(stats, dict) else stats[0]
    defense = stats['defense'] if isinstance(stats, dict) else stats[1]
    total, sources = dynamic_total(gs, side, target, spec_of=spec_of)
    keywords = tuple(dict.fromkeys(tuple(facts.effective_attributes(target))
                                  + total['keywords']))
    return {'attack': attack + total['attack'], 'defense': defense + total['defense'],
            'cost': target.current_cost(facts) + total['cost'],
            'op_cost_delta': target.action_cost_delta + total['op_cost'],
            'keywords': keywords, 'mods': total, 'sources': sources}


def apply(actions, side, inst, spec=None, text=None):
    """把静态 spec 写到实例字段（真实引擎可观察）；返回回执并 append 到 `gs.static_batch_applied`。"""
    gs = getattr(actions, 'gs', None)
    if gs is None or inst is None:
        return {'ok': False, 'reason': '缺少对局上下文或实例'}
    facts = gs.facts
    payload = spec
    if payload is None:
        payload = parse(text if text is not None else (facts.effective_text(inst) or ''))
    receipt = {'class': None, 'card_id': getattr(inst, 'card_id', None),
               'source': getattr(inst, 'inst', None), 'owner': getattr(inst, 'owner', None),
               'side': side, 'applied': [], 'skipped': None, 'ok': False,
               'assumption': ASSUMPTION}
    store = _receipts(gs)
    if payload is None:
        receipt['skipped'] = 'parse_none'
        store.append(receipt)
        return receipt
    receipt['class'] = payload['class']
    receipt['unhandled_sentences'] = list(payload.get('unhandled_sentences') or [])
    if payload['class'] == 'restriction':
        if getattr(inst, 'zone', None) not in ON_BOARD:
            receipt['skipped'] = 'source_not_on_board'
            store.append(receipt)
            return receipt
        before = set(inst.protect_flags)
        for flag in payload['flags']:
            inst.protect_flags.add(flag)
        receipt['applied'] = [{'inst': inst.inst, 'flags': sorted(inst.protect_flags - before)}]
        receipt['ok'] = True
        gs.log.append(('static_batch_apply', inst.inst, payload['class'],
                       tuple(sorted(inst.protect_flags - before))))
        store.append(receipt)
        return receipt
    condition = payload.get('condition')
    if condition == 'source_on_frontline' and getattr(inst, 'zone', None) != FRONTLINE:
        receipt['skipped'] = 'condition_not_met（本单位不在前线）'
        store.append(receipt)
        return receipt
    if payload['targets'] == 'self':
        targets = [inst]
    else:
        owner = inst.owner if payload['targets'] == 'friendly' else (
            'opp' if inst.owner == 'self' else 'self')
        player = gs.players[owner]
        targets = []
        for zone in payload['zones']:
            for unit in player.lane(zone) if zone in (SUPPORT, FRONTLINE) else []:
                if unit is None:
                    continue
                if payload['scope'] == 'other' and unit.inst == inst.inst:
                    continue
                if not _filter_ok(facts, unit, payload['filter']):
                    continue
                targets.append(unit)
    for unit in targets:
        written = _apply_mods(unit, payload['mods'])
        receipt['applied'].append({'inst': unit.inst, 'card_id': unit.card_id, 'written': written})
        gs.log.append(('static_batch_apply', unit.inst, payload['class']))
    receipt['ok'] = True
    store.append(receipt)
    return receipt
