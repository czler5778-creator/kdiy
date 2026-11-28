"""**「使用某类牌时/后」触发面**（goal 轮 82），服务 `the_holy_boys`／`thunder_division`。

牌文：
  · `the_holy_boys`「一回合一次，友方使用**中立**牌后，使所有友方单位获得 +1+1。」（EN: "…after you play a
    neutral card."）
  · `thunder_division`「一回合一次，友方使用**情报**牌时，使**其他**友方单位获得 +2+2。」（EN: "…when you play
    an Intel card, your **other** units get +2+2."）

数据依据（本轮实测）：**中立**＝卡池 `faction == 'Neutral'`（16 张）；**情报**＝`attributes` 里有 `intel1/2/3`
（24 张）。判定只用这两个**已有字段**，不猜。

触发时机：一张牌被"使用"（`play_order` / `deploy`）之后。正文单独编译执行；`使**其他**友方单位获得 +N+N`
按字面**排除观察者自身**（逐单位直接加面板修正，不借用会给自身也加的 `aoe_buff_friendly`）。
限频复用 `gs.once_per_turn`。
"""
import functools
import re

NEUTRAL_RE = re.compile(
    r'^(?:一回合一次[，,]\s*)?友方使用中立牌后[，,]\s*(?P<body>.+?)。?$')
INTEL_RE = re.compile(
    r'^(?:一回合一次[，,]\s*)?友方使用情报牌时[，,]\s*(?P<body>.+?)。?$')
OTHER_BUFF_RE = re.compile(r'^使其他友方单位获得 *(?P<atk>[+-]?\d+)(?P<def>[+-]\d+)。?$')
# goal 轮 86：**「使用海军牌时/后」**（`2_marine_division`／`fw_189`／`gifu_regiment`／`22nd_marines`／
# `5th_sasebo_snlf`）——「友方」前缀在 22nd_marines 上省略，故可选
NAVAL_RE = re.compile(r'^(?:一回合一次[，,]\s*)?(?:友方)?使用海军牌(?:时|后)[，,]\s*(?P<body>.+?)。?$')

# 轮 192：**天气牌**（`79th_infantry_regiment`「使用晴天牌时」、`162nd_regiment`「使用降雨牌时」）——
# 「使用X天牌」＝打出一张**设置该天气**的牌（`blue_sky`「将是晴天。」／`mist`「即将降雨。」／`gale`「风暴将至。」）。
WEATHER_RE = re.compile(
    r'^(?:一回合一次[，,]\s*)?友方使用(?P<kind>晴天|降雨|风暴)牌(?:时|后)[，,]\s*(?P<body>.+?)。?$')
WEATHER_WORD = {'晴天': 'sunny', '降雨': 'rain', '风暴': 'storm'}
WEATHER_SETTER_TEXT = {'sunny': '将是晴天。', 'rain': '即将降雨。', 'storm': '风暴将至。'}
# 轮 192：**协力牌**（`the_bleeders`／`london_irish_rifles`「使用协力牌时」）＝钳击牌（`pincer_rules.pincer_body` 非空）。
PINCER_RE = re.compile(r'^(?:一回合一次[，,]\s*)?友方使用协力牌(?:时|后)[，,]\s*(?P<body>.+?)。?$')
# 轮 192：**某国牌**（`jade_division`「使用 1 张日本牌时」）——国别按卡池 `faction`。
FACTION_RE = re.compile(r'^(?:一回合一次[，,]\s*)?友方使用 *(?:1 *张)?(?P<nation>日本|德国|英国|美国|苏联|法国|意大利|波兰)牌(?:时|后)[，,]\s*(?P<body>.+?)。?$')
NATION_FACTION = {'日本': 'Japan', '德国': 'Germany', '英国': 'Britain', '美国': 'United States',
                  '苏联': 'Soviet Union', '法国': 'France', '意大利': 'Italy', '波兰': 'Poland'}


ASSUMPTION = ('"中立"＝卡池 `faction == "Neutral"`；"情报"＝`attributes` 含 `intel1/2/3`（均为已有字段，不猜）；'
              '"其他友方单位"按字面排除观察者自身；限频为每实例每回合一次')


def plan(text):
    """触发面 → `{'filter': (...), 'body': str, 'once_per_turn': bool}`；没有则 None。"""
    if not text:
        return None
    for sentence in [s.strip() for s in text.split('。') if s.strip()]:
        once = sentence.startswith('一回合一次')
        match = NEUTRAL_RE.match(sentence + '。')
        if match is not None:
            return {'filter': ('faction', 'Neutral'), 'body': match.group('body').strip() + '。',
                    'once_per_turn': once}
        match = INTEL_RE.match(sentence + '。')
        if match is not None:
            return {'filter': ('attribute', 'intel'), 'body': match.group('body').strip() + '。',
                    'once_per_turn': once}
        # goal 轮 86：**海军牌**（判定集中在 `naval_rules`，含"算作海军"的授予）
        match = NAVAL_RE.match(sentence + '。')
        if match is not None:
            return {'filter': ('naval', True), 'body': match.group('body').strip() + '。',
                    'once_per_turn': once}
        # 轮 192：天气牌／协力牌／某国牌
        match = WEATHER_RE.match(sentence + '。')
        if match is not None:
            return {'filter': ('weather', WEATHER_WORD[match.group('kind')]),
                    'body': match.group('body').strip() + '。', 'once_per_turn': once}
        match = PINCER_RE.match(sentence + '。')
        if match is not None:
            return {'filter': ('pincer', True), 'body': match.group('body').strip() + '。',
                    'once_per_turn': once}
        match = FACTION_RE.match(sentence + '。')
        if match is not None:
            return {'filter': ('faction', NATION_FACTION[match.group('nation')]),
                    'body': match.group('body').strip() + '。', 'once_per_turn': once}
    return None


def body_clauses(body):
    """正文按「，」切子句（模块内真实执行口径，供测试与回执复用）。

    轮 194：**条件从句不拆散**——「若<条件>，<效果>」合并为单一子句（由模板内部判条件），
    否则会被切成「若…」＋「<效果>」两段，效果被**无条件执行**（`jade_division` 实测）。
    """
    raw = [c.strip() for c in (body or '').replace('。', '，').split('，') if c.strip()]
    merged = []
    index = 0
    while index < len(raw):
        clause = raw[index]
        if clause.startswith(('若', '如果')) and index + 1 < len(raw):
            merged.append(clause + '，' + raw[index + 1])
            index += 2
            continue
        merged.append(clause)
        index += 1
    return merged


@functools.lru_cache(maxsize=None)
def _fully_covered_cached(text):
    """`fully_covered` 的记忆化实现（纯文本；回执全池扫描时每张卡只算一次）。"""
    import effect_lang as _el2
    plan_ = plan(text)
    if plan_ is None:
        return None
    for clause in body_clauses(plan_['body']):
        compiled_text = clause if clause.endswith('。') else clause + '。'
        if _el2.compile_effect(compiled_text) is None:
            return None
    covered_sentence = None
    for sentence in [s.strip() for s in (text or '').split('。') if s.strip()]:
        if plan(sentence + '。') is not None:
            covered_sentence = sentence
            continue
        # 轮 208：**静态规则句**（如 `162nd_regiment` 的「友方步兵受到的对战伤害至多为 2」）
        # 由 `static_rule_faces` 的消费者承担，不算本层未覆盖；否则会因"第一句无模板"拒整卡，
        # 导致同卡第二句（降雨⇒完全修复）永远不执行（半执行）。
        try:
            import static_rule_faces as _srf_ucf
            if _srf_ucf.recognized(sentence):
                continue
        except Exception:                            # noqa: BLE001
            pass
        for sub in [c.strip() for c in sentence.split('，') if c.strip()]:
            if _el2.compile_effect(sub + '。') is None:
                return None
    if covered_sentence is None:
        return None
    return plan_


def fully_covered(facts, text):
    """该牌文是否**整卡**由本层承担（触发面可识别＋正文每子句可编译＋其余句子也逐子句可编译）。

    回执认账用：只要有任何一句既不是触发面、也编译不出 ⇒ 返回 None（不认账，避免半执行）。
    轮 191：改为记忆化实现（回执全池扫描每卡只算一次；此前把 compute() 拖到 145s）。
    """
    return _fully_covered_cached(text)


def _matches_filter(gs, played, spec):
    """被使用的牌是否满足过滤条件（`faction` / `attribute` 前缀）。"""
    kind, want = spec
    facts = gs.facts
    if kind == 'naval':
        import naval_rules
        return naval_rules.is_naval_instance(gs, played)
    if kind == 'weather':
        text = ((facts.get(played.card_id) or {}).get('effect') or '').strip()
        return text == WEATHER_SETTER_TEXT.get(want)
    if kind == 'pincer':
        import pincer_rules
        text = (facts.get(played.card_id) or {}).get('effect') or ''
        return pincer_rules.pincer_body(text) is not None
    if kind == 'faction':
        return (facts.get(played.card_id) or {}).get('faction') == want
    attrs = (facts.get(played.card_id) or {}).get('attributes') or []
    return any(str(a).startswith(want) for a in attrs)


def main_hook(actions, side, played):
    """一张牌被使用（打出/部署）后调用。返回回执列表。"""
    gs = actions.gs
    # 轮 290：`katzmann_regiment`「友方使用卡牌时，获得 +1 行动花费，直到回合结束」——
    # 观察者在场上，唯一记账点＝牌被使用的公共入口。
    try:
        import temporary_op_cost as _toc_katzmann
        _toc_katzmann.note_card_used(gs, side)
    except Exception:                                # noqa: BLE001
        pass
    # 轮 297（R55）：**构筑之外**的使用牌观察者（`the_tigers`：友方使用构筑之外的牌时 +1+1）。
    try:
        import build_external_family as _bef_used
        _bef_used.note_card_used(gs, side, played)
    except Exception:                                # noqa: BLE001
        pass
    # 轮 285：**事件型晋升**（天气牌后 / 友方部署时 ⇒ 升为老兵）——两个 producer 入口之一。
    try:
        import promotion_producers as _pp_used
        _pp_used.on_played(gs, side, played)
    except Exception:                                # noqa: BLE001
        pass
    # 轮 291：**使用过的卡账本**（按「本回合使用过X牌」求值的条件读它；
    # `main_hook` 是「一张牌被使用」的公共入口，部署/打出都会经过）。
    try:
        _used = getattr(gs, 'used_cards', None)
        if _used is None:
            _used = []
            gs.used_cards = _used
        _used.append({'turn': gs.turn, 'side': side,
                      'card_id': getattr(played, 'card_id', None)})
    except Exception:                                # noqa: BLE001
        pass
    # 轮 282：**协力牌**（钳击牌）被使用 ⇒ 手牌被动（`the_pompadours`）记账。
    try:
        import effects_hand_passive as _hp_coop
        import pincer_rules as _pincer
        if _pincer.pincer_body(actions.gs.facts.effective_text(played) or ''):
            _hp_coop.note(actions.gs, 'friendly_coop_played', side)
    except Exception:                                # noqa: BLE001
        pass
    import effect_lang as _el
    receipts = []
    # goal 轮 166：**对手的"敌方使用明牌"观察者**（`lysander_pl`）——复用同一"牌被使用后"派发点；
    # 观察者在**对手**场上，故单独走一层（因此不必修改 actions.py）。
    try:
        import effects_revealed_observer_batch as _observer
        receipts.extend(_observer.observer_hook(actions, side, played))
    except Exception:                                    # noqa: BLE001
        pass
    for inst in gs.players[side].units_on_board():
        plan_ = plan(gs.facts.effective_text(inst) or '')
        if plan_ is None:
            continue
        if not _matches_filter(gs, played, plan_['filter']):
            continue
        limit = getattr(gs, 'once_per_turn', None)
        if limit is None:
            limit = {}
            gs.once_per_turn = limit
        key = '%s|used_card_face' % inst.inst
        if plan_['once_per_turn'] and limit.get(key) == gs.turn:
            receipts.append({'card_id': inst.card_id, 'source': inst.inst,
                             'skipped': 'once_per_turn'})
            gs.log.append(('used_card_face_limited', inst.inst, gs.turn))
            continue
        other = OTHER_BUFF_RE.match(plan_['body'])
        if other is not None:
            atk, defense = int(other.group('atk')), int(other.group('def'))
            touched = []
            for unit in gs.players[inst.owner].units_on_board():
                if unit.inst == inst.inst:
                    continue                      # 「**其他**友方单位」
                unit.attack_delta += atk
                unit.defense_delta += defense
                touched.append(unit.inst)
            limit[key] = gs.turn
            gs.log.append(('used_card_face_fired', inst.inst, 'aoe_buff_other'))
            receipts.append({'card_id': inst.card_id, 'source': inst.inst,
                             'template': 'aoe_buff_other', 'templates': ['aoe_buff_other'],
                             'touched': touched,
                             'attack': atk, 'defense': defense, 'assumption': ASSUMPTION})
            continue
        # goal 轮 86：正文可能是**复合句**（`gifu_regiment`「获得冲击，抽 1 张牌。」、
        # `22nd_marines`「升为老兵，抽 1 张牌。」）——按「，」逐句编译执行；
        # 「升为老兵」这类是**自指**子句 ⇒ 把本单位实例当 target 传入。
        clauses = body_clauses(plan_['body'])
        if not clauses:
            clauses = [plan_['body'].replace('。', '').strip()]
        runs = []
        for clause in clauses:
            text = clause if clause.endswith('。') else clause + '。'
            compiled = _el.compile_effect(text)
            if compiled is None or not compiled.get('run'):
                runs.append({'clause': text, 'uncompiled': True})
                gs.log.append(('used_card_face_uncompiled', inst.inst, text[:24]))
                continue
            kwargs = {}
            if compiled.get('requires_target') or '升为老兵' in text or text.startswith('本单位'):
                kwargs['target'] = inst
            try:
                out = compiled['run'](actions, inst.owner, **kwargs)
            except TypeError:
                out = compiled['run'](actions, inst.owner)
            except Exception as exc:                      # noqa: BLE001
                out = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
            runs.append({'clause': text, 'template': compiled['name'], 'result': out})
        limit[key] = gs.turn
        gs.log.append(('used_card_face_fired', inst.inst, len(runs)))
        receipts.append({'card_id': inst.card_id, 'source': inst.inst,
                         'runs': runs, 'templates': [r.get('template') for r in runs],
                         'played': getattr(played, 'inst', None), 'assumption': ASSUMPTION})
    return receipts
