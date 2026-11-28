# -*- coding: utf-8 -*-
"""静态子族批 2（轮 271 workerK / 共享任务 task-11）。

`effects_static_batch`（轮 268）覆盖了前线条件／友方面板／敌方减攻／禁制／费用 5 类；本层补
**3 类新子族**，只挑「形状唯一、写点已存在、读数可观察」的真实卡（判不出就 `parse=None`）：

## ① 揭示／隐蔽条件静态（3 张）

  · `394th_infantry_regiment`「揭示：若在前线，获得 +2+2。」→ `reveal_oneshot`
  · `kawanishi_e7k`「揭示：若是友方回合，获得 +2 攻击力。」→ `reveal_oneshot`
  · `186th_recon_company`「友方隐蔽单位被揭示时，使所有友方单位获得 +1+1。」→ `reveal_observer`
  揭示本身在引擎里**没有事件**（`choice_program` 已记「揭示未建模」）⇒ 本层不伪造触发，提供
  `apply_reveal(actions, side, inst)` 与 `apply_reveal_observer(actions, side, revealed_inst)`：
  **由揭示动作的调用方（Lead 接入口）在揭示时调一次**；条件（在前线／友方回合）在调用时求值，
  不成立 ⇒ 零改动。明确拒绝（近邻但判不出）：`103rd_cavalry_recon`／`38th_guard_rifles`（要
  「处于隐蔽的回合数」，引擎无该账本）、`92nd_naval_brigade`（延迟到「下个友方回合开始」）、
  `115th_separate_btn`／`133rd_ironman`（隐蔽／前线回合计数）、`grumman_goose`（「敌方总部被攻击时」观察者）。

## ② 计数型光环（2 张，**每帧重算、不写字段**）

  · `sdf`「每有 1 个友方守护单位，其他友方单位具有 +1 攻击力。」→ `count_aura`
  · `daring_strike`「每有 1 个友方流亡单位，具有 -2 花费。对 1 个目标造成 2 点伤害。」→ `count_aura`
    （self_only 费用光环；第二句「对 1 个目标造成 2 点伤害」**不进本层**，写进 `unhandled_sentences`）

  `dynamic_total(gs, side, target, spec_of=None)` 是**纯函数**：每个来源每帧按当前场面重算计数，
  不写 `attack_delta/defense_delta/cost_delta`，不适配 auras 的现有槽（attack/defense/cost/op_cost）。
  **同形卡已接线，本层不重复接**（重复会双计）：`112th/26th/3inch_m5/3rd_yokosuka/78th_yongsan/
  220th_rifles/aichi_d3a2/panzer_iiil/122nd_korsun/a20b/48th_armored_infantry/m6` —— 它们的
  `auras._compiled_auras` 非空（或走 `keyword_scaling_aura`），近邻清单由测试逐张钉住。

## ③ 「部署：…」静态组合（4 张，**部署后一次性原子执行所有分句**）

  · `332nd_engineer_regiment`「部署：额外获得 1 个指挥点槽。使友方总部获得 +2 防御力。」
    现状：`DeployEffectRule` 只跑 `grant_cp_slot`（槽 +1），**HQ 防御力那句被丢**。
  · `654th_rifles`「部署：将 1 个“T-70”加入支援阵线。使其获得冲击。」
    现状：只跑 `add_named_to_support`，**「使其获得冲击」被丢**。
  · `barracuda`「部署：对 1 个敌方目标造成 2 点伤害。若是单位，将其压制。」
    ／`blackburn_skua_mk_ii`「…1 点伤害…」：现状 `deploy_effects` 因含「若」**fail-closed 零执行**。

  `apply_deploy(actions, side, inst, target=None, spec=None)`：逐分句复用**既有模板**
  （`compile_effect(分句)` ＋ `run`），**先全量预检再执行**：任一分句编译不出或缺必需目标 ⇒
  整条零改动；条件分句（「若是单位」）在目标上求值，条件假只跳过该分句（不是半编译）。
  合并点：Lead 在 `deploy_effects` 前判 `parse` 命中 `deploy_combo` 时改调本函数、**不要**再跑
  选中模板（否则第一句会双结算）。

## 契约

  · `parse(text) -> spec|None`；`spec = {'class','sentence','unhandled_sentences','assumption',...}`
  · `dynamic_total(gs, side, target, spec_of=None) -> (total, sources)`（纯函数；`spec_of(inst)` 可选）
  · `apply_reveal`／`apply_reveal_observer`／`apply_deploy`：真实写点执行，回执 append 到
    `gs.static_batch2_applied`；拒绝路径**零改动**。
  · 本层**不是模板层**（不 `@pattern`）⇒ 不改任何编译读数/pin；走"直接 parse + 执行/每帧求值"。
"""
import re

import effects_static_batch as _base

STATIC2_CLASSES = ('covert_static_cost', 'reveal_oneshot', 'reveal_observer',
                   'count_aura', 'deploy_combo')

ASSUMPTION = ('本层不新增模板/不改编译读数：parse 只产出规格，执行走既有写点。'
              '①揭示类：揭示动作在引擎里没有事件 ⇒ 由调用方在揭示时调 apply_reveal／'
              'apply_reveal_observer（条件在调用时求值，假则零改动）；'
              '②计数型：dynamic_total 纯函数每帧重算，不写实例字段（与 auras 的 attack/defense/'
              'cost/op_cost 槽同形）；'
              '③部署组合：一次性原子执行所有分句，任一分句预检失败则整条零改动')
_LEAD = re.compile(r'^(?:部署：|战吼：|揭示：)?\s*')
_SENT_SPLIT = re.compile(r'[。；]')
_MODS = _base._mods
_FILTER = _base.filter_spec


def sentences(text):
    return [part.strip() for part in _SENT_SPLIT.split(text or '') if part.strip()]


def _unhandled(text, matched):
    return [s for s in sentences(text) if s != matched]


# ── ① 揭示形态 ──────────────────────────────────────────────────────────
REVEAL_SELF_RE = re.compile(
    r'^揭示：若(?P<cond>在前线|是友方回合|是敌方回合)[，,]\s*获得\s*(?P<mods>.+?)。?$')
REVEAL_OBSERVER_RE = re.compile(
    r'^友方(?P<filter>[^，。]{0,8}?)单位被揭示时[，,]\s*使(?P<scope>所有|其他|全体)?友方单位'
    r'获得\s*(?P<mods>.+?)。?$')
_COVERT_FILTER_RE = re.compile(
    r'^(?:使)?(?P<scope>所有|其他|全体)?友方(?P<filter>隐蔽|隐秘)?单位具有\s*(?P<mods>.+?)。?$')


def _shape_reveal_oneshot(text):
    for sentence in sentences(text):
        body = _LEAD.sub('', sentence).strip()
        match = REVEAL_SELF_RE.match(sentence.strip())
        if match is None:
            continue
        cond = match.group('cond')
        mods = _MODS(match.group('mods'))
        if mods is None:
            return None
        condition = ({'frontline': True} if cond == '在前线'
                     else {'phase': 'friendly' if cond == '是友方回合' else 'enemy'})
        return {'class': 'reveal_oneshot', 'sentence': sentence,
                'unhandled_sentences': _unhandled(text, sentence),
                'condition': condition, 'mods': mods,
                'assumption': ASSUMPTION + '；揭示时的条件在 apply_reveal 调用时求值'}
    return None


def _shape_reveal_observer(text):
    for sentence in sentences(text):
        match = REVEAL_OBSERVER_RE.match(sentence.strip())
        if match is None:
            continue
        mods = _MODS(match.group('mods'))
        if mods is None:
            return None
        return {'class': 'reveal_observer', 'sentence': sentence,
                'unhandled_sentences': _unhandled(text, sentence),
                'observed_filter': _FILTER(match.group('filter')),
                'scope': match.group('scope') or 'all', 'mods': mods,
                'assumption': ASSUMPTION + '；被观察单位须为**友方**且满足筛选词（隐蔽）'}
    return None


def _shape_covert_static_cost(text):
    for sentence in sentences(text):
        match = _COVERT_FILTER_RE.match(sentence.strip())
        if match is None:
            continue
        word = match.group('filter') or ''
        if not word:
            continue
        import keywords
        attribute = keywords.attribute_for_word(word)
        if attribute is None:
            return None
        mods = _MODS(match.group('mods'))
        if mods is None or not mods.get('cost'):
            continue
        spec = {'class': 'covert_static_cost', 'sentence': sentence,
                'unhandled_sentences': _unhandled(text, sentence),
                'targets': 'friendly', 'scope': match.group('scope') or 'all',
                'filter': {'attribute': attribute}, 'mods': mods,
                'assumption': ASSUMPTION + '；按目标**已有**该词条筛选（隐蔽＝covert）'}
        # 已被编译光环覆盖（the_deuce 走 auras）⇒ 本层不重复实现（否则双计）
        import auras
        if auras._compiled_auras(text):
            return {'class': 'covert_static_cost', 'sentence': sentence,
                    'unhandled_sentences': [], 'covered_by': 'auras._compiled_auras',
                    'targets': 'friendly', 'filter': {'attribute': attribute},
                    'mods': mods, 'assumption': ASSUMPTION}
        return spec
    return None


# ── ② 计数型光环 ────────────────────────────────────────────────────────
# 「每有 1 个友方<筛选>，[其他]友方单位具有 ±X…」／「每有 1 个友方<筛选>，具有 -N 花费。」
COUNT_AURA_RE = re.compile(
    r'^每有 *1 *个友方(?P<cfilter>[^，。]{0,14}?)[，,]\s*'
    r'(?P<scope>其他|其他友方)?(?:友方单位)?具有\s*(?P<mods>.+?)。?$')


def _count_filter(raw):
    """计数的筛选段 → 计数规格（attribute / word / faction / type / name）。判不出 None。"""
    import keywords
    text = re.sub(r'(?:单位|卡牌|牌)$', '', (raw or '').strip()).strip()
    if not text:
        return None
    attribute = keywords.attribute_for_word(text)
    if attribute is not None:
        return {'kind': 'friendly_attribute', 'attribute': attribute}
    from effect_lang import FACTION_WORDS
    if text in FACTION_WORDS:
        return {'kind': 'friendly_faction', 'factions': (FACTION_WORDS[text],)}
    return {'kind': 'friendly_word', 'word': text}


def _shape_count_aura(text):
    for sentence in sentences(text):
        match = COUNT_AURA_RE.match(sentence.strip())
        if match is None:
            continue
        count = _count_filter(match.group('cfilter'))
        if count is None:
            return None
        mods = _MODS(match.group('mods'))
        if mods is None:
            return None
        # 已被编译光环覆盖（同形卡都已接线）⇒ 返回 covered_by 规格，dynamic_total 对其贡献 0
        import auras
        if auras._compiled_auras(text):
            return {'class': 'count_aura', 'sentence': sentence,
                    'unhandled_sentences': [], 'covered_by': 'auras._compiled_auras',
                    'count': count, 'mods': mods, 'assumption': ASSUMPTION}
        self_only = '友方单位' not in sentence and '其他' not in sentence
        spec = {'class': 'count_aura', 'sentence': sentence,
                'unhandled_sentences': _unhandled(text, sentence),
                'targets': 'self_only' if self_only else 'friendly',
                'exclude_source': bool(match.group('scope')),
                'filter': _FILTER(''), 'count': count, 'mods': mods,
                'assumption': ASSUMPTION + '；计数每帧按当前场面重算（R39-a：牌文没写「其他」'
                              '的「友方」计数含来源自身）'}
        return spec
    return None


# ── ③ 部署组合 ──────────────────────────────────────────────────────────
CONDITIONAL_CLAUSE_RE = re.compile(
    r'^(?P<cond>若是单位|若是坦克|若是友方单位|若是敌方单位|若如此做)[，,]\s*(?P<body>.+?)。?$')
SUPPORTED_CONDITIONS = ('若是单位', '若是坦克', '若是友方单位', '若是敌方单位', '若如此做')
# 分句里出现**新的触发头** ⇒ 那句不属于「部署：」这一次结算（是亡计/回合开始/攻击后…）⇒ 整条拒绝。
_FOREIGN_TRIGGER_RE = re.compile(r'亡计：|回合开始时|回合结束时|攻击后|被消灭时|使用时|'
                                 r'加入时|离场时|被揭示时|被攻击时')


def _deploy_clauses(body):
    out = []
    for sentence in [part.strip() for part in _SENT_SPLIT.split(body) if part.strip()]:
        cond = None
        match = CONDITIONAL_CLAUSE_RE.match(sentence)
        if match is not None:
            cond = match.group('cond')
            if cond not in SUPPORTED_CONDITIONS:
                return None
            sentence = match.group('body').strip()
            if not sentence.endswith('。'):
                sentence += '。'
        out.append({'text': sentence, 'condition': cond})
    return out


_UNMODELED_CLAUSE_RE = re.compile(r'若|如果|否则|改为|每有|每 *1')


def _shape_deploy_combo(text):
    stripped = (text or '').strip()
    if not (stripped.startswith('部署：') or stripped.startswith('战吼：')):
        return None
    body = _LEAD.sub('', stripped).strip()
    if _FOREIGN_TRIGGER_RE.search(body):
        return None                      # 含亡计/回合开始/攻击后…的新触发头 ⇒ 不是单次部署组合
    clauses = _deploy_clauses(body)
    if not clauses or len(clauses) < 2:
        return None
    import effect_lang
    for clause in clauses:
        if _UNMODELED_CLAUSE_RE.search(clause['text']):
            return None                  # 脱掉条件后仍有未建模的若/每有 ⇒ 整条拒绝（不半执行）
        plan = effect_lang.compile_effect(clause['text'], 'order')
        if plan is None:
            return None                      # 任一分句编译不出 ⇒ 整条拒绝（不半编译）
        if plan.get('requires_choice'):
            return None                      # 分句要玩家选择 ⇒ 部署时无法给出 ⇒ 整条拒绝
        clause['template'] = plan['name']
        clause['requires_target'] = bool(plan.get('requires_target'))
        # 「使其获得冲击」＝前一分句刚加入的那个单位（同句回指）
        clause['target_from'] = ('previous_added'
                                 if clause['text'].startswith('使其') else None)
    return {'class': 'deploy_combo', 'sentence': stripped,
            'unhandled_sentences': [], 'clauses': clauses,
            'assumption': ASSUMPTION + '；「使其…」回指前一分句刚加入的单位'}


_PARSERS = (('reveal_oneshot', _shape_reveal_oneshot),
            ('reveal_observer', _shape_reveal_observer),
            ('covert_static_cost', _shape_covert_static_cost),
            ('count_aura', _shape_count_aura),
            ('deploy_combo', _shape_deploy_combo))


def parse(text, card_type=None):
    """牌文 → 本层 spec 或 None（逐句整段锚定；判不出不猜）。"""
    if not (text or '').strip():
        return None
    for _name, parser in _PARSERS:
        hit = parser((text or '').strip())
        if hit is not None:
            return hit
    return None


# ── ② 每帧求值（纯函数）──────────────────────────────────────────────────
def _count_friendly(gs, source, count):
    """按当前场面数**来源方**满足计数规格的单位（每帧调用；只读）。"""
    player = gs.players.get(getattr(source, 'owner', None))
    if player is None:
        return 0
    kind = count.get('kind')
    total = 0
    for unit in player.units_on_board():
        card = gs.facts.get(unit.card_id)
        if kind == 'friendly_attribute':
            if count.get('attribute') not in gs.facts.effective_attributes(unit):
                continue
        elif kind == 'friendly_faction':
            if card.get('faction') not in tuple(count.get('factions') or ()):
                continue
        elif kind == 'friendly_word':
            import card_word_filters
            if card_word_filters.matches_word(gs.facts, unit, count.get('word'),
                                              context={'gs': gs}) is not True:
                continue
        else:
            return 0
        total += 1
    return total


def dynamic_total(gs, side, target, spec_of=None):
    """把场上所有静态来源对 `target` 的**本帧**修正合并（纯函数，不写状态、不缓存）。

    返回 `(total, sources)`；`total` 形如 `effects_static_batch.dynamic_mods`。
    只处理 `count_aura`／`covert_static_cost`；其余类（揭示一次性／部署组合）不产生常驻修正。
    """
    total = _base._zero_mods()
    sources = []
    if gs is None or target is None:
        return total, sources

    def _add(source_inst, owner, payload, value):
        mods = {key: int(payload['mods'].get(key) or 0) * value
                for key in ('attack', 'defense', 'cost', 'op_cost')}
        mods['keywords'] = tuple(payload['mods'].get('keywords') or ())
        if not any((mods['attack'], mods['defense'], mods['cost'], mods['op_cost'],
                    mods['keywords'])):
            return
        total['attack'] += mods['attack']
        total['defense'] += mods['defense']
        total['cost'] += mods['cost']
        total['op_cost'] += mods['op_cost']
        total['keywords'] = tuple(dict.fromkeys(total['keywords'] + mods['keywords']))
        sources.append({'source': getattr(source_inst, 'inst', None),
                        'card_id': getattr(source_inst, 'card_id', None),
                        'owner': owner, 'count': value, 'mods': mods})

    # ① 目标**自身**牌文的 self_only 计数光环（在手牌里也要算：daring_strike 的花费）
    own = spec_of(target) if spec_of is not None else None
    if own is None:
        own = parse(gs.facts.effective_text(target) or '')
    if own is not None and own.get('covered_by') is None and \
            own['class'] == 'count_aura' and own.get('targets') == 'self_only':
        value = _count_friendly(gs, target, own['count'])
        if value > 0:
            _add(target, getattr(target, 'owner', None), own, value)
    # ② 场上来源的计数／隐蔽条件光环
    for owner, player in gs.players.items():
        for inst in player.units_on_board():
            payload = spec_of(inst) if spec_of is not None else None
            if payload is None:
                payload = parse(gs.facts.effective_text(inst) or '')
            if payload is None or payload.get('covered_by'):
                continue
            if payload['class'] not in ('count_aura', 'covert_static_cost'):
                continue
            if getattr(target, 'owner', None) != getattr(inst, 'owner', None):
                continue
            if payload['class'] == 'count_aura':
                if payload.get('targets') == 'self_only':
                    continue                 # 已在 ① 按目标自身牌文处理
                if payload.get('exclude_source') and \
                        getattr(target, 'inst', None) == getattr(inst, 'inst', None):
                    continue
                value = _count_friendly(gs, inst, payload['count'])
                if value <= 0:
                    continue
                _add(inst, owner, payload, value)
            else:
                attribute = (payload.get('filter') or {}).get('attribute')
                if attribute is None or \
                        attribute not in gs.facts.effective_attributes(target):
                    continue
                _add(inst, owner, payload, 1)
    return total, sources


# ── 执行（写点全部复用既有原语）─────────────────────────────────────────
def _receipts(gs):
    store = getattr(gs, 'static_batch2_applied', None)
    if store is None:
        store = []
        gs.static_batch2_applied = store
    return store


def _write_mods(inst, mods):
    written = {}
    if mods.get('attack'):
        inst.attack_delta += mods['attack']
        written['attack_delta'] = mods['attack']
    if mods.get('defense'):
        inst.defense_delta += mods['defense']
        written['defense_delta'] = mods['defense']
    if mods.get('keywords'):
        inst.granted_keywords.update(mods['keywords'])
        written['granted_keywords'] = list(mods['keywords'])
    return written


def _condition_ok(gs, condition, inst):
    if not condition:
        return True
    if condition.get('frontline'):
        return getattr(inst, 'zone', None) == 'frontline'
    phase = condition.get('phase')
    if phase:
        active = getattr(gs, 'active', None)
        owner = getattr(inst, 'owner', None)
        if phase == 'friendly':
            return active == owner
        if phase == 'enemy':
            return active != owner
    return False


def apply_reveal(actions, side, inst, spec=None):
    """① 揭示一次性效果：条件在**调用时**求值；条件不成立／spec 非本类 ⇒ 零改动。"""
    gs = getattr(actions, 'gs', None)
    receipt = {'class': 'reveal_oneshot', 'card_id': getattr(inst, 'card_id', None),
               'source': getattr(inst, 'inst', None), 'ok': False, 'applied': None,
               'assumption': ASSUMPTION}
    store = _receipts(gs)
    if gs is None or inst is None:
        receipt['reason'] = '缺少对局上下文或实例'
        store.append(receipt)
        return receipt
    payload = spec if spec is not None else parse(gs.facts.effective_text(inst) or '')
    if payload is None or payload['class'] != 'reveal_oneshot':
        receipt['reason'] = '不是揭示一次性形状（parse=None 或其它类）'
        store.append(receipt)
        return receipt
    if _base.on_board(gs, inst) is False:
        receipt['reason'] = '来源不在场上'
        store.append(receipt)
        return receipt
    if not _condition_ok(gs, payload.get('condition'), inst):
        receipt['reason'] = '揭示条件不成立（%r）：零改动' % (payload.get('condition'),)
        store.append(receipt)
        return receipt
    receipt['applied'] = _write_mods(inst, payload['mods'])
    receipt['ok'] = True
    gs.log.append(('static_batch2_reveal', inst.inst, tuple(receipt['applied'])))
    store.append(receipt)
    return receipt


def apply_reveal_observer(actions, side, revealed, spec=None, source=None):
    """① 揭示观察者：**友方隐蔽单位**被揭示时，使所有友方单位获得修正。

    `revealed`＝被揭示的那个单位；`source`＝持该效果的在场单位（缺省时按同一方场上搜）。
    """
    gs = getattr(actions, 'gs', None)
    receipt = {'class': 'reveal_observer', 'card_id': None, 'source': None, 'ok': False,
               'revealed': getattr(revealed, 'inst', None), 'targets': [],
               'assumption': ASSUMPTION}
    store = _receipts(gs)
    if gs is None or revealed is None:
        receipt['reason'] = '缺少对局上下文或被揭示单位'
        store.append(receipt)
        return receipt
    owner = getattr(revealed, 'owner', None)
    holder = source
    if holder is None:
        holder = next((unit for unit in gs.players[owner].units_on_board()
                       if (parse(gs.facts.effective_text(unit) or '') or {}).get('class')
                       == 'reveal_observer'), None)
    if holder is None:
        receipt['reason'] = '该方场上没有「友方…被揭示时」来源'
        store.append(receipt)
        return receipt
    payload = spec if spec is not None else parse(gs.facts.effective_text(holder) or '')
    if payload is None or payload['class'] != 'reveal_observer':
        receipt['reason'] = '来源牌文不是揭示观察者形状'
        store.append(receipt)
        return receipt
    receipt['source'] = holder.inst
    receipt['card_id'] = holder.card_id
    filter_spec = payload.get('observed_filter') or {}
    card = gs.facts.get(revealed.card_id)
    if owner != getattr(holder, 'owner', None):
        receipt['reason'] = '被揭示单位不是友方'
        store.append(receipt)
        return receipt
    attribute = filter_spec.get('attribute')
    if attribute and attribute not in gs.facts.effective_attributes(revealed):
        receipt['reason'] = '被揭示单位不满足筛选词（%r）' % (attribute,)
        store.append(receipt)
        return receipt
    if filter_spec.get('types') and card.get('type') not in filter_spec['types']:
        receipt['reason'] = '被揭示单位兵种不匹配'
        store.append(receipt)
        return receipt
    applied = []
    for unit in gs.players[getattr(holder, 'owner', None)].units_on_board():
        if payload.get('scope') == '其他' and unit.inst == holder.inst:
            continue
        written = _write_mods(unit, payload['mods'])
        if written:
            applied.append({'inst': unit.inst, 'written': written})
    receipt.update(ok=True, applied=applied)
    gs.log.append(('static_batch2_reveal_observer', holder.inst, len(applied)))
    store.append(receipt)
    return receipt


def _clause_target(gs, side, clause, target, previous_added):
    if clause.get('target_from') == 'previous_added':
        return previous_added
    return target


def _clause_condition_ok(gs, side, clause, target, previous_ok):
    cond = clause.get('condition')
    if not cond:
        return True
    if cond == '若如此做':
        return bool(previous_ok)
    if target is None:
        return False
    if cond == '若是单位':
        return getattr(target, 'zone', None) in ('support', 'frontline')
    if cond == '若是坦克':
        return gs.facts.get(target.card_id).get('type') == 'tank'
    if cond == '若是友方单位':
        return getattr(target, 'owner', None) == side
    if cond == '若是敌方单位':
        return getattr(target, 'owner', None) != side
    return False


def apply_deploy(actions, side, inst, target=None, spec=None):
    """③ 部署组合：**先全量预检再执行**；任一分句编译不出／缺必需目标 ⇒ 整条零改动。"""
    gs = getattr(actions, 'gs', None)
    receipt = {'class': 'deploy_combo', 'card_id': getattr(inst, 'card_id', None),
               'source': getattr(inst, 'inst', None), 'ok': False, 'clauses': [],
               'assumption': ASSUMPTION}
    store = _receipts(gs)
    if gs is None or inst is None:
        receipt['reason'] = '缺少对局上下文或实例'
        store.append(receipt)
        return receipt
    import effect_lang
    payload = spec if spec is not None else parse(gs.facts.effective_text(inst) or '')
    if payload is None or payload['class'] != 'deploy_combo':
        receipt['reason'] = '不是部署组合形状（parse=None 或其它类）'
        store.append(receipt)
        return receipt
    # ── 预检：编译每个分句、检查必需目标 ──
    prepared = []
    for clause in payload['clauses']:
        plan = effect_lang.compile_effect(clause['text'], 'order')
        if plan is None:
            receipt['reason'] = '分句编译不出（不半执行）：%s' % clause['text']
            store.append(receipt)
            return receipt
        if clause.get('target_from') is None and plan.get('requires_target') \
                and target is None:
            receipt['reason'] = '分句需要目标但未给出（不半执行）：%s' % clause['text']
            store.append(receipt)
            return receipt
        prepared.append((clause, plan))
    # ── 执行（全部通过预检后才动手）──
    results = []
    previous_added = None
    previous_ok = True
    for clause, plan in prepared:
        clause_target = _clause_target(gs, side, clause, target, previous_added)
        if not _clause_condition_ok(gs, side, clause, clause_target, previous_ok):
            results.append({'text': clause['text'], 'template': plan['name'],
                            'skipped': 'condition_false', 'condition': clause.get('condition')})
            previous_ok = False
            continue
        kwargs = {}
        if plan.get('requires_target') or clause.get('target_from'):
            kwargs['target'] = clause_target
        outcome = plan['run'](actions, side, **kwargs)
        previous_ok = bool(outcome.get('ok'))
        added = list(outcome.get('placed') or [])
        if added:
            previous_added = gs.find(added[0])
        results.append({'text': clause['text'], 'template': plan['name'],
                        'ok': previous_ok, 'result': outcome})
    receipt.update(ok=True, clauses=results, target=getattr(target, 'inst', None))
    gs.log.append(('static_batch2_deploy', inst.inst,
                   tuple(row.get('template') for row in results)))
    store.append(receipt)
    return receipt
