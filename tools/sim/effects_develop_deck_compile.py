# -*- coding: utf-8 -*-
"""**编译模板层**：10 张「开发／牌库」族卡的整卡编译（task-41）。

本层只补 `@pattern` 模板（由 `effect_registry.discover()` 自动注册），让这 10 张卡的**整卡文本**
能编译出 plans 且 `compile_effect` 选中本层模板；结算**复用既有原语**（不重写、不 play 牌）：

  | 卡 | 模板 | run 的执行口径 |
  | -- | ---- | -------------- |
  | `baker_street_irregulars` | `devdeck_baker_develop_then_commando_order` | 委托 `develop_capture.run`（开发 1 张英国特种单位；有突击队再开发 1 张英国指令） |
  | `bpf` | `devdeck_named_then_british_naval` | 委托 `develop_capture.run`（“爆破/计划/生产”＋英国海军牌） |
  | `the_rock_of_gibraltar` | `devdeck_enemy_then_own_deck` | 委托 `develop_capture.run`（敌方卡组→友方卡组） |
  | `pilot_escape` | `devdeck_main_faction_air_with_cost_mods` | 委托 `develop_capture.run`（主国空军＋-1 花费/-1 行动花费） |
  | `colossus` | `devdeck_enemy_order_copies_into_friendly_deck` | 委托 `copy_family_round2.run`（随机 3 张敌方指令**复制**洗入友方卡组＋授予「抽 1 张牌。」） |
  | `flight_to_oblivion` | `devdeck_remove_top_air_damage_split` | 取**卡组顶第一张空军**移出对局，`random_ops.split_damage_random` 把等同于其攻击力的伤害随机分配至敌方目标 |
  | `27_fsiliers` | `devdeck_german_join_hand_cost_floor` | 登记观察者标记（`gs.devdeck_marks`）：德国单位加入手牌 ⇒ -1 花费、下限 1；**触发点需共享层调用** |
  | `front_and_homeland` | `devdeck_odd_cost_german_discount` | 立即对卡组内**奇数花费德国牌**写 `cost_delta -= 1`（既有字段/既有读点 `Instance.current_cost`） |
  | `home_defense` | `devdeck_hq_low_add_named_pair` | 总部防御力 ≤10 时，经 `spawn_ops.resolve_named_unit`/`spawn_unit` 把「三式中战车」「D3A2 九九舰爆」加入支援阵线（条件不成立 ⇒ 拒绝、零改动） |
  | `ijn_yamato` | `devdeck_japan_deathrattle_hq_damage` | 给**手中/卡组/场上**所有友方日本单位登记亡计（`gs.granted_deathrattles`，既有 `death_rules.resolve_death` 正是唯一读取方）＋ `granted_ability_text` |

## 匹配口径（窄）

每个模板**只认自己那张卡的整卡文本**：期望文本首次调用时从卡池读（模块级 `CardFacts` 惰性单例，
代码不手抄牌面），并接受 `effect_lang.mask_trigger_clauses` 的**掩码形态**（`_matches` 用原文与
掩码各调一次；实测 `baker_street_irregulars`／`27_fsiliers`／`home_defense` 会被掩码）以及
`\\r\\n` 归一化变体。⇒ 逐字相等，天然不会命中别的卡。

## assumption（写进每次返回值）

  · 开发＝"从对应卡池随机 3 张选 1 张"（词条规则能力类 15），执行口径完全沿用 `develop_capture`；
  · 「主国」按卡组里出现最多的阵营（`develop_capture` 既有口径）；「海军」按 R22 卡名前缀（`card_word_filters`）；
  · `flight_to_oblivion` 的"卡组顶吧空军"按**从卡组顶向下找第一张**空军（与 `effects_deck_top_batch` 同口径）；
    伤害分配沿用 `random_ops.split_damage_random`（逐点均匀随机、目标清空后剩余不生效）；
  · `27_fsiliers` 的"加入手牌时"观察者本层**只登记标记**（`gs.devdeck_marks`），触发点需共享层读取；
  · `home_defense` 的「花费为 4」只登记 `cost_override=4`（不排队改打出费用）；
  · `ijn_yamato` 的授予登记到 `gs.granted_deathrattles`（唯一读取方 `death_rules.resolve_death`，pop 一次）。
"""
import re

from effect_registry import declare_priority, pattern

TEMPLATE_NAMES = (
    'devdeck_baker_develop_then_commando_order',
    'devdeck_named_then_british_naval',
    'devdeck_enemy_then_own_deck',
    'devdeck_main_faction_air_with_cost_mods',
    'devdeck_enemy_order_copies_into_friendly_deck',
    'devdeck_remove_top_air_damage_split',
    'devdeck_german_join_hand_cost_floor',
    'devdeck_odd_cost_german_discount',
    'devdeck_hq_low_add_named_pair',
    'devdeck_japan_deathrattle_hq_damage',
)
declare_priority(TEMPLATE_NAMES)

ASSUMPTION = (
    '本层只补**编译模板**（整卡文本能编译、semantics_complete 为真、compile_effect 选中本层），'
    '不重写结算、不 play 牌：开发类委托 `develop_capture.run`，colossus 委托 `copy_family_round2.run`，'
    '其余复用既有原语（random_ops 随机分配／spawn_ops 召唤／cost_delta 字段／granted_deathrattles 授予账本）。'
    '匹配＝卡池整卡文本逐字（含 mask_trigger_clauses 掩码形态与 \\r\\n 归一化），不会命中别的卡。'
    '27_fsiliers 的"加入手牌时"触发点、home_defense 的"花费为 4"费用改写只做登记，消费点在共享层。')

AIR_TYPES = ('fighter', 'bomber')
_MASKED_CARDS = ('baker_street_irregulars', '27_fsiliers', 'home_defense')

# 卡号 → (模板名, run 口径 kind)
SPECS = (
    {'card_id': 'baker_street_irregulars',
     'name': 'devdeck_baker_develop_then_commando_order', 'kind': 'develop_delegate'},
    {'card_id': 'bpf',
     'name': 'devdeck_named_then_british_naval', 'kind': 'develop_delegate'},
    {'card_id': 'the_rock_of_gibraltar',
     'name': 'devdeck_enemy_then_own_deck', 'kind': 'develop_delegate'},
    {'card_id': 'pilot_escape',
     'name': 'devdeck_main_faction_air_with_cost_mods', 'kind': 'develop_delegate'},
    {'card_id': 'colossus',
     'name': 'devdeck_enemy_order_copies_into_friendly_deck', 'kind': 'copy_delegate'},
    {'card_id': 'flight_to_oblivion',
     'name': 'devdeck_remove_top_air_damage_split', 'kind': 'remove_top_air'},
    {'card_id': '27_fsiliers',
     'name': 'devdeck_german_join_hand_cost_floor', 'kind': 'join_hand_mark'},
    {'card_id': 'front_and_homeland',
     'name': 'devdeck_odd_cost_german_discount', 'kind': 'odd_cost_discount'},
    {'card_id': 'home_defense',
     'name': 'devdeck_hq_low_add_named_pair', 'kind': 'low_hq_add_named'},
    {'card_id': 'ijn_yamato',
     'name': 'devdeck_japan_deathrattle_hq_damage', 'kind': 'japan_deathrattle'},
)
_BY_CARD = {spec['card_id']: spec for spec in SPECS}

_QUOTED_RE = re.compile(r'[：:]\s*[“"]([^”"]+)[”"]')
_NAME_LIST_RE = re.compile(r'将(?P<names>(?:[“"][^”"]+[”"]、?)+)加入支援阵线')
_FACTS = None
_TEXTS = {}
_ACCEPTED = {}


def _facts():
    """卡池惰性单例（只在编译期解析牌文时构造；run 路径一律用 actions.gs.facts）。"""
    global _FACTS
    if _FACTS is None:
        from facts import CardFacts
        _FACTS = CardFacts()
    return _FACTS


def _raw_text(card_id):
    if card_id not in _TEXTS:
        _TEXTS[card_id] = (_facts().get(card_id)['effect'] or '').strip()
    return _TEXTS[card_id]


def _normalized(text):
    """把 \\r\\n 归一化，供"整卡逐字"比较（卡池里 front_and_homeland 带 \\r\\n）。"""
    return (text or '').replace('\r\n', '\n').replace('\r', '\n').strip()


def _accepted(card_id):
    """该卡可接受的整卡文本集合。

    `compile_all`/`compile_effect` 先 `strip_granted_abilities` 再调模板（colossus／ijn_yamato 的
    引号授予段会被剥成「…获得：」），而集成方也可能把**原文**传进来 ⇒ 两种都收；每种再收
    `mask_trigger_clauses` 的掩码形态与 `\\r\\n` 归一化变体。
    """
    if card_id not in _ACCEPTED:
        import effect_lang
        raw = _raw_text(card_id)
        stripped = effect_lang.strip_granted_abilities(raw).strip()
        forms = set()
        for form in (raw, stripped):
            if not form:
                continue
            for variant in (form, effect_lang.mask_trigger_clauses(form).strip()):
                for norm in (variant, variant.replace('\r\n', '\n'),
                             variant.replace('\r\n', ' ')):
                    if norm.strip():
                        forms.add(_normalized(norm))
        _ACCEPTED[card_id] = frozenset(forms)
    return _ACCEPTED[card_id]


def _log(gs, *row):
    gs.log.append(row)


# ── run 口径 ────────────────────────────────────────────────────────────
def _develop_delegate(actions, side, spec, target=None, choice=None, card_inst=None):
    import develop_capture
    result = develop_capture.run(actions, side, spec['text'], target=target,
                                 choice=choice, card_inst=card_inst)
    if result is None:
        return {'ok': False, 'reason': 'develop_capture 未识别该牌文'}
    return dict(result, via='develop_capture.run', template=spec['name'])


def _copy_delegate(actions, side, spec, target=None, choice=None, card_inst=None):
    import copy_family_round2
    result = copy_family_round2.run(actions, side, spec['text'], target=target,
                                    choice=choice, card_inst=card_inst)
    if result is None:
        return {'ok': False, 'reason': 'copy_family_round2 未识别该牌文'}
    return dict(result, via='copy_family_round2.run', template=spec['name'])


def _remove_top_air(actions, side, spec, **_kw):
    gs = actions.gs
    player = gs.players[side]
    index = next((i for i, inst in enumerate(player.deck)
                  if gs.facts.get(inst.card_id).get('type') in AIR_TYPES), None)
    if index is None:
        return {'ok': False, 'reason': '卡组里没有空军（条件不成立，零改动）',
                'template': spec['name']}
    card = player.deck.pop(index)
    printed = gs.facts.get(card.card_id).get('attack')
    damage = int(printed) if type(printed) is int else 0
    card.move_to('removed')
    assigned = 0
    if damage > 0:
        import random_ops
        spread = random_ops.split_damage_random(actions, side, damage)
        assigned = int(spread.get('assigned') or 0)
    _log(gs, 'devdeck_remove_top_air', side, card.card_id, damage, assigned)
    return {'ok': True, 'removed': card.inst, 'card_id': card.card_id, 'damage': damage,
            'assigned': assigned, 'zone': 'removed', 'template': spec['name'],
            'assumption': ASSUMPTION}


def _join_hand_mark(actions, side, spec, **_kw):
    gs = actions.gs
    store = getattr(gs, 'devdeck_marks', None)
    if store is None:
        store = []
        gs.devdeck_marks = store
    turn = getattr(gs, 'turn', 0)
    entry = {'card_id': spec['card_id'], 'side': side, 'turn': turn,
             'condition': '德国单位加入手牌时', 'marks': {'cost_delta': -1, 'cost_floor': 1},
             'trigger_owner': 'shared layer（加入手牌观察者）'}
    store[:] = [row for row in store if not (row.get('card_id') == spec['card_id']
                                             and row.get('side') == side)]
    store.append(entry)
    _log(gs, 'devdeck_mark', spec['card_id'], side, turn)
    return {'ok': True, 'registered': dict(entry['marks']), 'ledger': 'gs.devdeck_marks',
            'template': spec['name'], 'trigger_pending': True, 'assumption': ASSUMPTION}


def _odd_cost_discount(actions, side, spec, **_kw):
    gs = actions.gs
    player = gs.players[side]
    discounted = []
    for inst in list(player.deck):
        card = gs.facts.get(inst.card_id)
        cost = card.get('cost')
        if card.get('faction') != 'Germany' or type(cost) is not int or cost % 2 == 0:
            continue
        inst.cost_delta -= 1
        discounted.append({'inst': inst.inst, 'card_id': inst.card_id, 'cost': cost,
                           'cost_delta': inst.cost_delta})
    _log(gs, 'devdeck_odd_cost_discount', side, len(discounted))
    return {'ok': True, 'discounted': discounted, 'count': len(discounted),
            'template': spec['name'], 'assumption': ASSUMPTION}


def _low_hq_add_named(actions, side, spec, **_kw):
    gs = actions.gs
    hq = gs.players[side].hq
    if hq > 10:
        return {'ok': False, 'reason': '友方总部防御力 %s > 10：条件不成立（零改动）' % hq,
                'hq': hq, 'template': spec['name'], 'cost_override': None}
    import spawn_ops
    segment = re.search(r'将(?P<seg>[^。]*?)加入支援阵线', spec['text'])
    names = re.findall(r'[“"]([^”"]+)[”"]', segment.group('seg')) if segment else []
    placed, missing = [], []
    for name in names:
        request = spawn_ops.resolve_named_unit(gs.facts, name)
        if not request.ok:
            missing.append({'name': name, 'reason': request.reason})
            continue
        result = spawn_ops.spawn_unit(actions, side, request.card_id)
        if result.get('ok'):
            placed.append({'name': name, 'card_id': request.card_id,
                           'inst': result.get('inst')})
        else:
            missing.append({'name': name, 'reason': result.get('reason')})
    if not placed:
        return {'ok': False, 'reason': '两张具名单位都没能加入（%s）' % missing,
                'hq': hq, 'missing': missing, 'template': spec['name'], 'cost_override': 4}
    return {'ok': True, 'hq': hq, 'placed': placed, 'missing': missing,
            'cost_override': 4, 'template': spec['name'], 'assumption': ASSUMPTION}


def _japan_deathrattle(actions, side, spec, **_kw):
    gs = actions.gs
    quoted = _QUOTED_RE.search(spec['text'])
    if quoted is None:
        return {'ok': False, 'reason': '牌文里没有引号授予段（不猜）', 'template': spec['name']}
    ability = quoted.group(1).strip()
    inner = ability[len('亡计：'):].strip() if ability.startswith('亡计：') else ability
    store = getattr(gs, 'granted_deathrattles', None)
    if store is None:
        store = {}
        gs.granted_deathrattles = store
    player = gs.players[side]
    granted = []
    pools = (list(player.hand), list(player.deck), list(player.units_on_board()))
    for pool in pools:
        for inst in pool:
            if gs.facts.get(inst.card_id).get('faction') != 'Japan':
                continue
            rows = store.setdefault(inst.inst, [])
            if any(row.get('inner') == inner for row in rows):
                continue
            rows.append({'inner': inner, 'template': 'damage_hq',
                         'source': spec['card_id']})
            granted_text = getattr(inst, 'granted_ability_text', None)
            if granted_text is None:
                granted_text = []
                inst.granted_ability_text = granted_text
            mark = '亡计：' + inner
            if mark not in granted_text:
                granted_text.append(mark)
            granted.append(inst.inst)
    _log(gs, 'devdeck_japan_deathrattle', side, len(granted), inner)
    return {'ok': True, 'granted': granted, 'count': len(granted), 'inner': inner,
            'ledger': 'gs.granted_deathrattles', 'template': spec['name'],
            'assumption': ASSUMPTION}


_RUNNERS = {'develop_delegate': _develop_delegate, 'copy_delegate': _copy_delegate,
            'remove_top_air': _remove_top_air, 'join_hand_mark': _join_hand_mark,
            'odd_cost_discount': _odd_cost_discount, 'low_hq_add_named': _low_hq_add_named,
            'japan_deathrattle': _japan_deathrattle}


def run(actions, side, text, target=None, choice=None, card_inst=None):
    """整卡文本 → 执行；未识别返回 None。返回 dict 必含 `ok`（拒绝给 `reason`）。"""
    spec = _match(text)
    if spec is None:
        return None
    gs = getattr(actions, 'gs', None) if actions is not None else None
    if gs is None:
        return {'ok': False, 'reason': '缺少对局上下文（actions.gs）',
                'template': spec['name'], 'assumption': ASSUMPTION}
    runner = _RUNNERS[spec['kind']]
    result = runner(actions, side, spec, target=target, choice=choice,
                    card_inst=card_inst)
    return dict({'ok': False, 'template': spec['name']}, **result)


def _match(text):
    body = _normalized(text)
    if not body:
        return None
    for card_id, spec in _BY_CARD.items():
        try:
            accepted = _accepted(card_id)
        except Exception:                                    # noqa: BLE001
            continue
        if body in accepted:
            return dict(spec, text=_raw_text(card_id), card_type=None)
    return None


def plan(text):
    """公开解析入口（Lead 集成用）：整卡文本 → `{'kind','card_id','template'}` 或 None。"""
    spec = _match(text)
    if spec is None:
        return None
    return {'kind': spec['kind'], 'card_id': spec['card_id'],
            'template': spec['name']}


def _make_builder(spec):
    def builder(actions, side, text, card_id):
        body = _normalized(text)
        if not body:
            return None
        try:
            accepted = _accepted(spec['card_id'])
        except Exception:                                    # noqa: BLE001
            return None
        if body not in accepted:
            return None

        def _run(actions_, side_, target=None, **kw):
            if actions_ is None or getattr(actions_, 'gs', None) is None:
                return {'ok': False, 'reason': '缺少对局上下文（actions.gs）',
                        'template': spec['name'], 'assumption': ASSUMPTION}
            runner = _RUNNERS[spec['kind']]
            result = runner(actions_, side_,
                            dict(spec, text=_raw_text(spec['card_id'])),
                            target=target, choice=kw.get('choice'),
                            card_inst=kw.get('card_inst'))
            return dict({'ok': False, 'template': spec['name']}, **result)

        return {'name': spec['name'], 'run': _run, 'requires_target': False,
                'kind': 'develop_deck', 'card_id': spec['card_id'],
                'assumption': ASSUMPTION}
    builder.__name__ = '_' + spec['name']
    return builder


for _spec in SPECS:
    pattern(_spec['name'])(_make_builder(_spec))
