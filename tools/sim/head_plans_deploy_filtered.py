"""**head 族 E：带筛选条件的部署触发头计划器**（轮 262 workerE；共享任务 task-5）。

把「<筛选条件> 的友方/敌方单位部署时，<正文>」这一类触发头翻成
`(head, kind, params)`，**执行完全复用** `tools/sim/promote_deploy_face.py` 的
`run_face_body`（拆句编译／目标绑定「本单位→自身、使其→被部署者」／种子化随机／每实例每回合一次限频）。
本模块**不自带运行时语义**：只做「认头 → 事件守卫 → 交正文执行 → 记回执」。

## 覆盖的四类形状（每类都有真实卡与实测；见 `COVERED`）

  ① **攻击力门槛**：「攻击力不小于 N 的友方<兵种>部署时，…」
     `12th_guards_mechanised`／`269th_rifles`（升为老兵）
  ② **行动花费门槛**：「（其他）行动花费不小于 N 的友方单位部署时，…」
     `13th_engineers_battalion`（额外获得 1 个指挥点槽）／`les_terribles`（抽 1 张牌）
  ③ **友方<兵种或阵营>**：「友方<兵种/国家/词条>单位部署（或加入）时，…」＋**动词在前**的
     「友方部署坦克时，…」
     `14_panzergrenadier`（友方部署坦克时→升为老兵）／`199th_rifle_regiment`（英国**或**美国＋加入→+1+1）／
     `186th_folgore`（山地→获得闪击）／`hotchkiss_h35`（非法国→+1 攻击力）
  ④ **其他友方（排自身）**：「其他友方单位部署时，…」
     `96_infantry_regiment`（消灭本单位）／`dornier_do_18g`（使其移至前线）／
     `battle_mk_i_pl`（其他友方**流亡**单位→+1+1）

## 接口（供 Lead 合入 `effects_trigger_dispatch`）

  · `plan_head(text)` → `(head, kind, params) | None`
      `head` 恒为 `'deploy_filtered'`，`kind` 恒为 `'unit_deployed'`；`params` 至少含
      `body`（喂 `run_face_body`），另有 `once`／`duration`／`other`／`attack_min`／
      `action_cost_min`／`filter`（spec）／`filter_text`／`include_join`／`family`／
      `follow_sentences`／`refuse`／`assumption`。
      逐句扫描（多句牌文里头可以是第 1 句）；`一回合一次，`／`每回合，` 前缀记 `once`。
  · `guard_event(actions, source, params, event)` → `(ok, reason)`：事件守卫（见下）。
  · `fire(actions, side, event)` → 回执列表：该方**场上**观察者逐个 plan→guard→run_face_body，
      便于 producer 接线与测试（与 `effects_trigger_dispatch.fire_trigger` 同形，不含其白名单门）。

## 事件契约（由 producer 提供，缺字段 ⇒ 拒绝并写原因）

  `unit_deployed`：`event.inst`＝被部署/加入的实例（R54 口径同源：`actions.Actions.deploy` 成功占位之后）。
  「部署或加入」两种措辞**共用同一事件**——本层不区分（producer 若分开发事件，可改为带
  `data['joined']`，本层的守卫会忽略该字段并照常放行，见 `ASSUMPTION`）。

## 明确拒绝（fail-closed，回执写原因）

  · 正文或后续句含 `若／如果／否则／改为`（`run_face_body` 没有条件槽）⇒ `refuse`；
  · 筛选词判不出（相对比较「攻击力更高的」、未登记词）⇒ 整条不承接（`None`）；
  · 正文空 / 头后没有「，」⇒ 不承接。

## 与既有 `deploy_trigger` 头（effects_trigger_dispatch 头 1）的关系

头 1 的 regex 只吃「`<限定><友方><筛选><名词>部署时`」一种词序、且筛选走
`_parse_filter_token`（认不出**阵营并列**「英国或美国」、**词条/裁定词**「流亡/被收缴/动员」、
**牌名前缀**「T-34」，也不吃「部署**或加入**时」与**动词在前**的「友方部署坦克时」）。
本层是它的**超集**：`filter` 规格沿用同名字段（`types/faction/not_faction/attribute/not_attribute`），
另加 3 个键（`factions_any`／`word`／`name_prefix`），Lead 合并时只需在 `_filter_ok` 里补这 3 条判断。
"""
import re

HEAD_NAME = 'deploy_filtered'
EVENT_KIND = 'unit_deployed'
CONDITIONAL_TOKENS = ('若', '如果', '否则', '改为')

ASSUMPTION = (
    '「部署或加入」共用 unit_deployed 事件（producer 若分开发事件需另行标注，本层不区分）；'
    '限频继承 run_face_body（同一实例每回合一次，官方是否限频未核实）；'
    '正文以观察者拥有者为施放方；正文/后续句含 若/如果/否则/改为 时整条不执行；'
    '筛选只认卡池字段可判的维度（兵种/国家/兵种+国家/非国家/阵营并列/词条/裁定词/牌名前缀）；'
    '「其他」按字面排除观察者自身；攻击力/行动花费门槛用**部署后**的当前值（含光环）')

# ── 词表（全部惰性取，避免 import 期耦合）────────────────────────────────
NOUN_WORDS = ('单位', '坦克', '步兵', '炮兵', '空军', '战斗机', '轰炸机', '陆军')
_TYPE_NOUNS = ('坦克', '步兵', '炮兵', '空军', '战斗机', '轰炸机', '陆军')

# 形 A（名词在后）：其他／限定／友方／筛选／名词／部署|加入 时，正文
PATTERN_NOUN_FIRST = re.compile(
    r'^(?:(?P<once>一回合一次|每回合)[，,]\s*)?(?P<duration>本回合[，,]\s*)?(?P<other>其他)?'
    r'(?:(?P<qkind>攻击力|行动花费)不小于 *(?P<qnum>\d+) *的)?'
    r'(?P<side>友方|敌方)?(?P<filter>[^，。]{0,12}?)'
    r'(?P<noun>单位|坦克|步兵|炮兵|空军|战斗机|轰炸机|陆军)?'
    r'(?P<join>部署或加入|加入或部署|部署|加入)时[，,]\s*(?P<body>.+?)。?$')

# 形 B（**动词在前**）：「友方部署坦克时，…」「友方部署单位时，…」
PATTERN_VERB_FIRST = re.compile(
    r'^(?:(?P<once>一回合一次|每回合)[，,]\s*)?(?P<duration>本回合[，,]\s*)?'
    r'(?P<side>友方|敌方)?部署(?P<other2>其他)?'
    r'(?:(?P<qkind2>攻击力|行动花费)不小于 *(?P<qnum2>\d+) *的)?'
    r'(?P<filter2>[^，。]{0,10}?)(?P<noun2>单位|坦克|步兵|炮兵|空军|战斗机|轰炸机|陆军)?'
    r'时[，,]\s*(?P<body2>.+?)。?$')


def _sentences(text):
    text = (text or '').replace('\r', ' ').replace('\n', ' ').strip()
    if not text:
        return []
    parts = [part.strip() for part in re.split(r'(?<=。)', text) if part.strip()]
    if parts and not parts[-1].endswith('。'):
        parts[-1] = parts[-1] + '。'
    return parts


def _conditional_tokens(text):
    return tuple(token for token in CONDITIONAL_TOKENS if token in (text or ''))


def empty_filter():
    """筛选项的初值（与 `effects_trigger_dispatch._filter_spec` 同名字段＋3 个扩展键）。"""
    return {'types': (), 'faction': None, 'not_faction': None,
            'attribute': None, 'not_attribute': None,
            'factions_any': (), 'word': None, 'name_prefix': None}


def _type_words():
    from effect_lang import TYPE_WORDS
    return TYPE_WORDS


def _faction_words():
    from effect_lang import FACTION_WORDS
    return FACTION_WORDS


def _parse_token(text):
    """`<兵种>`／`<国家>`／`<国家><兵种>` → 与 dispatch 同形的 spec；判不出 `None`。"""
    try:
        from effect_lang import _parse_filter_token
    except Exception:                                   # noqa: BLE001  pragma: no cover
        return None
    parsed = _parse_filter_token(text)
    if parsed is None:
        return None
    spec = empty_filter()
    if parsed[0] == 'types':
        spec['types'] = tuple(parsed[1])
    elif parsed[0] == 'faction':
        spec['faction'] = parsed[1]
    elif parsed[0] == 'combo':
        spec['faction'] = parsed[1][0]
        spec['types'] = tuple(parsed[1][1])
    else:
        return None
    return spec


def filter_spec(text):
    """筛选段 → spec（超集：阵营并列／词条／裁定词／牌名前缀）；判不出返回 `None`（整条不承接）。

    返回的 spec 与 `effects_trigger_dispatch._filter_spec` **同名字段同口径**（`types`／`faction`／
    `not_faction`／`attribute`／`not_attribute`），另外可能带 `factions_any`／`word`／`name_prefix`。
    """
    raw = (text or '').strip()
    if not raw:
        return empty_filter()
    # ① 牌名前缀（T-34 这类 ASCII 名）
    if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 .\-]*', raw):
        spec = empty_filter()
        spec['name_prefix'] = raw
        return spec
    # ② 非<国家>
    if raw.startswith('非'):
        spec = _parse_token(raw[1:])
        if spec is None or not spec['faction']:
            return None
        out = empty_filter()
        out['not_faction'] = spec['faction']
        return out
    # ③ 阵营并列「英国或美国」（或「英国和美国」）——头 1 认不出的形状
    combo = re.fullmatch(r'(?P<a>[^，。和或]{1,4}?)(?:或|和)(?P<b>[^，。和或]{1,4})', raw)
    if combo is not None:
        faction_words = _faction_words()
        names = [combo.group('a').strip(), combo.group('b').strip()]
        if all(name in faction_words for name in names):
            out = empty_filter()
            out['factions_any'] = tuple(faction_words[name] for name in names)
            return out
        return None
    # ④ 兵种／国家／国家+兵种
    spec = _parse_token(raw)
    if spec is not None:
        return spec
    # ⑤ 词条（keywords）与裁定词（card_word_filters：流亡／老兵／精英／海军／特种／突击队…）
    import card_word_filters
    import keywords
    attribute = keywords.attribute_for_word(raw)
    if attribute is not None:
        out = empty_filter()
        out['attribute'] = attribute
        return out
    if raw in card_word_filters.RESOLVED:
        out = empty_filter()
        out['word'] = raw
        return out
    for word in sorted(card_word_filters.RESOLVED, key=len, reverse=True):
        if raw.endswith(word) and raw[:-len(word)]:
            head = _parse_token(raw[:-len(word)])
            if head is None:
                return None
            head['word'] = word
            return head
    return None


def filter_ok(actions, inst, spec):
    """实例是否满足筛选规格（spec 为 None ⇒ 不承接）。"""
    if spec is None or inst is None:
        return False
    facts = actions.gs.facts
    card = facts.get(inst.card_id)
    if spec.get('types') and card['type'] not in spec['types']:
        return False
    if spec.get('faction') and card['faction'] != spec['faction']:
        return False
    if spec.get('not_faction') and card['faction'] == spec['not_faction']:
        return False
    if spec.get('factions_any') and card['faction'] not in spec['factions_any']:
        return False
    attributes = facts.effective_attributes(inst)
    if spec.get('attribute') and spec['attribute'] not in attributes:
        return False
    if spec.get('not_attribute') and spec['not_attribute'] in attributes:
        return False
    if spec.get('name_prefix') and not (card.get('name') or '').startswith(
            spec['name_prefix']):
        return False
    if spec.get('word'):
        import card_word_filters
        if card_word_filters.matches_word(facts, inst, spec['word']) is not True:
            return False
    return True


def _op_cost(actions, inst):
    cost = actions.gs.facts.get(inst.card_id).get('operation_cost')
    if type(cost) is not int:
        return None
    import auras
    delta, _sources = auras.op_cost_delta(actions.gs, inst)
    import action_cost_auras
    extra, _rows = action_cost_auras.delta_for(actions.gs, inst)
    return max(0, cost + int(delta or 0) + int(extra or 0))


def _attack(actions, inst):
    stats = inst.current_stats(actions.gs.facts, actions.gs)
    return stats['attack'] if isinstance(stats, dict) else stats[0]


def _family(params):
    if params.get('attack_min'):
        return '①攻击力门槛'
    if params.get('action_cost_min'):
        return '②行动花费门槛'
    if params.get('other'):
        return '④其他友方（排自身）'
    return '③友方兵种/阵营'


def _build_params(match, shape):
    """把匹配结果转成 params（形 A／形 B 共用）。"""
    groups = match.groupdict()
    params = {'once': bool(groups.get('once')),
              'duration': 'this_turn' if groups.get('duration') else None,
              'other': bool(groups.get('other') or groups.get('other2')),
              'include_join': (groups.get('join') or '') != '部署',
              'join_word': groups.get('join'),
              'shape': shape,
              'follow_sentences': [], 'refuse': None}
    kind_word = groups.get('qkind') or groups.get('qkind2') or ''
    number = groups.get('qnum') or groups.get('qnum2')
    qualifier = None
    if kind_word and number:
        key = 'attack_min' if kind_word == '攻击力' else 'action_cost_min'
        params[key] = int(number)
        qualifier = '%s不小于 %s 的' % (kind_word, int(number))
    raw_filter = (groups.get('filter') if shape == 'noun_first'
                  else groups.get('filter2')) or ''
    noun = (groups.get('noun') if shape == 'noun_first' else groups.get('noun2')) or ''
    noun = noun.strip()
    # 名词本身就是兵种筛选词（「友方坦克部署时」）；「单位」＝无筛选
    filter_text = raw_filter.strip()
    if noun and noun != '单位':
        if filter_text:
            return None                       # 「<筛选><兵种>」两段筛选：判不出就拒绝（不猜）
        filter_text = noun
    spec = filter_spec(filter_text)
    if spec is None:
        return None
    params['filter'] = spec
    params['filter_text'] = filter_text
    params['noun'] = noun
    params['qualifier'] = qualifier
    params['family'] = _family(params)
    params['head'] = HEAD_NAME
    params['assumption'] = ASSUMPTION
    return params


def plan_head(text):
    """牌文 → `(head, kind, params) | None`（逐句扫描；多句时后续句如实记 `follow_sentences`）。"""
    sentences = _sentences(text)
    for index, sentence in enumerate(sentences):
        candidate = sentence
        for shape, pattern in (('noun_first', PATTERN_NOUN_FIRST),
                               ('verb_first', PATTERN_VERB_FIRST)):
            match = pattern.fullmatch(candidate)
            if match is None:
                continue
            params = _build_params(match, shape)
            if params is None:
                continue
            body = (match.group('body') if shape == 'noun_first'
                    else match.group('body2')) or ''
            body = body.strip()
            if not body:
                continue
            params['body'] = body if body.endswith('。') else body + '。'
            follow = sentences[index + 1:]
            params['follow_sentences'] = list(follow)
            if _conditional_tokens(params['body']):
                params['refuse'] = 'conditional_body'
            elif any(_conditional_tokens(item) for item in follow):
                params['refuse'] = 'conditional_follow_up'
            params['body_binding'] = _body_binding(params['body'])
            params['assumption'] = ASSUMPTION
            return HEAD_NAME, EVENT_KIND, params
    return None


def _body_binding(body):
    """正文的**目标绑定提示**（给 Lead 合并时用；执行仍由 `run_face_body` 完成）。

    * `self`：正文以「本单位…」「本卡…」「消灭本单位」「升为老兵」开头 ⇒ 目标＝观察者自身。
      `run_face_body` 对「本单位…」已能绑定；实测**「消灭本单位。」「升为老兵。」尚未绑定**
      （拿回「该效果需要自身实例」）⇒ 合并时补这两个前缀即可。
    * `promoted`：正文以「使其／将其／对其」开头 ⇒ 目标＝被部署/加入的那个单位（`run_face_body` 已绑）。
    * `None`：其它（按 `run_face_body` 既有口径）。
    """
    clause = (body or '').strip().rstrip('。')
    if clause.startswith(('本单位', '本卡', '消灭本单位', '升为老兵')):
        return 'self'  # 所有者澄清：观察者自己升为老兵（12th_guards）
    if clause.startswith(('使其', '将其', '对其')):
        return 'promoted'
    return None


def _event_view(event):
    """`actions.Event`／dict → {'kind','side','inst','data'}；None ⇒ None。"""
    if event is None:
        return None
    if isinstance(event, dict):
        view = dict(event)
        kind = view.pop('kind', None)
        side = view.pop('side', None)
        inst = view.pop('inst', None)
        data = dict(view.pop('data', None) or {})
        data.update({key: value for key, value in view.items()})
        return {'kind': kind, 'side': side, 'inst': inst, 'data': data}
    data = dict(getattr(event, 'data', None) or {})
    return {'kind': getattr(event, 'kind', None), 'side': getattr(event, 'side', None),
            'inst': getattr(event, 'inst', None), 'data': data}


def guard_event(actions, source, params, event):
    """事件守卫：`(ok, reason)`。`event=None` ⇒ 只做 source/正文守卫（不判事件）。"""
    if source is None or params is None:
        return False, 'missing_source'
    if event is None:
        return True, None
    ev = _event_view(event)
    if ev['kind'] not in (None, EVENT_KIND):
        return False, 'event_kind'
    deployed = ev['inst']
    if deployed is None:
        return False, 'missing_event_inst'
    if params.get('other') and getattr(deployed, 'inst', None) == getattr(source, 'inst', None):
        return False, 'other_is_source'          # 「其他友方」排除观察者自身（字面）
    if params.get('attack_min') is not None:
        if _attack(actions, deployed) < params['attack_min']:
            return False, 'attack_below_min'
    if params.get('action_cost_min') is not None:
        cost = _op_cost(actions, deployed)
        if cost is None or cost < params['action_cost_min']:
            return False, 'action_cost_below_min'
    spec = params.get('filter')
    if spec is not None and any(spec.values()):
        if not filter_ok(actions, deployed, spec):
            return False, 'filter_mismatch'
    side = getattr(source, 'owner', None)
    if ev['side'] is not None and side is not None and ev['side'] != side:
        return False, 'event_side'
    return True, None


def fire(actions, side, event, kind=None):
    """producer 便捷入口：该方场上观察者逐个 plan→guard→`run_face_body`，返回回执列表。"""
    from promote_deploy_face import run_face_body
    ev = _event_view(event)
    event_kind = kind or (ev['kind'] if ev else None)
    if event_kind is not None and event_kind != EVENT_KIND:
        return []
    player = actions.gs.players.get(side)
    if player is None:
        return []
    receipts = []
    for inst in player.units_on_board():
        plan = plan_head(actions.gs.facts.effective_text(inst) or '')
        if plan is None:
            continue
        head, head_kind, params = plan
        receipt = {'head': head, 'kind': head_kind, 'card_id': inst.card_id,
                   'source': inst.inst, 'fired': False, 'body_ran': False,
                   'skipped': None,
                   'params': {key: value for key, value in params.items()
                              if key != 'filter'},
                   'filter': params.get('filter'), 'result': None,
                   'assumption': params.get('assumption', ASSUMPTION)}
        if params.get('refuse'):
            receipt['skipped'] = params['refuse']
            receipts.append(receipt)
            continue
        ok, reason = guard_event(actions, inst, params, event)
        if not ok:
            receipt['skipped'] = 'event_guard:%s' % reason
            receipts.append(receipt)
            continue
        promoted = ev['inst'] if ev is not None else None
        result = run_face_body(actions, inst, params['body'],
                               'deploy_filtered:%s' % head, promoted=promoted)
        # `fired` ＝ 正文**真的跑出了 ok 结果**（"交给了执行器"不算——实测「升为老兵。」这类
        # 会拿回「该效果需要自身实例」）；`body_ran` 单独记"确实交给了 run_face_body"。
        runs = (result or {}).get('runs') or []
        receipt['fired'] = any(isinstance(run.get('result'), dict)
                               and run['result'].get('ok') is True for run in runs)
        receipt['body_ran'] = result is not None
        receipt['result'] = result
        if result is not None and result.get('skipped'):
            receipt['skipped'] = 'body:%s' % result['skipped']
        actions.gs.log.append(('deploy_filtered', inst.inst, head, receipt['fired']))
        receipts.append(receipt)
    return receipts


# ── 覆盖清单（真实卡 → 实测结果，测试与证据文件同源）─────────────────────
COVERED = (
    # ① 攻击力门槛
    ('12th_guards_mechanised', '①攻击力门槛'),
    ('269th_rifles', '①攻击力门槛'),
    # ② 行动花费门槛
    ('13th_engineers_battalion', '②行动花费门槛'),
    ('les_terribles', '②行动花费门槛'),
    # ③ 友方兵种/阵营（含动词在前、阵营并列、词条、非国家）
    ('14_panzergrenadier', '③友方兵种/阵营'),
    ('199th_rifle_regiment', '③友方兵种/阵营'),
    ('186th_folgore', '③友方兵种/阵营'),
    ('hotchkiss_h35', '③友方兵种/阵营'),
    # ④ 其他友方（排自身）
    ('96_infantry_regiment', '④其他友方（排自身）'),
    ('dornier_do_18g', '④其他友方（排自身）'),
    ('battle_mk_i_pl', '④其他友方（排自身）'),
)

# 明确不承接的真实牌（逐卡理由；宁缺勿错）
REFUSED = (
    ('77th_guards', '正文「获得 1 个随机对战词条」：该词条集合未登记（三层同口径拒绝）'),
    ('57th_rifles', '正文「随机与 1 个敌方单位战斗」：缺战斗原语'),
    ('1st_cavalry_troop', '正文「获得等同于其行动花费的攻击力」：动态数值无槽（run_face_body 只认常量）'),
    ('8e_marocains', '同上（「等同于其行动花费的防御力」动态数值）'),
    ('27th_mg_battalion', '头是「从手中最左侧部署时…从最右侧时…」两分支，无位置分支槽'),
    ('provence_landing', '「本回合，友方单位部署时，移至前线」：正文「移至前线」缺被移动者绑定口径'),
    ('hasty_reinforcements', '正文「随机使其获得 +1+1、闪击或伏击」：三选一随机无槽'),
    ('123s', '正文「将本单位转换为此单位并使其获得此效果」：变形原语未建模'),
    ('coastal_battalion_7', '正文「其每具有 1 个对战词条，使其获得一次 +1+1」：计数+重复增益无槽'),
)
