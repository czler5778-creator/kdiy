import re

"""场上静态光环的**唯一**查询入口：把"所有友方步兵具有 +1 攻击力"真正接进面板。

背景（ITEM-0091 第二十批欠账，第二十一批补）：`effects_aura` 的静态群体光环此前只能被
如实拒绝——历史模板 `attack_delta` 会把"所有友方步兵具有 +1 攻击力"编译成"给**一个指定
目标** +1"，语义是错的；effect_lang 第二十一批改成让 `attack_delta` 整体拒绝这类写法，
本模块负责把**正确语义**（按兵种／阵营过滤、来源必须在场、可排除来源自身）交给面板读取方。

与 `passives.py`（被动**伤害**修正的消费者）分工：本模块只回答"这个实例的攻击力／防御力
要不要加、加多少"，**不碰伤害结算**；两者互不 import。

契约（Lead 第二十一批给定，不得改名）：
  · `board_auras(gs, side)`：该方场上来源提供的静态光环规格列表，每条 dict 含
    `source`（Instance）／`attack`／`defense`／`types`／`factions`／`exclude_source`；
  · `attack_delta(gs, inst)`：匹配该实例的 `attack` 之和；
  · `defense_delta(gs, inst)`：匹配该实例的 `defense` 之和。

口径与边界（如实写在 docstring，不当作官方规则）：
  1. **来源必须在场**：只扫 `units_on_board()`；`CardFacts.effective_text()` 对被抑制来源
     返回空串，因此被抑制来源的光环自动失效（与 `passives.py`／`immunity.py` 同口径）。
  2. **匹配只按卡池 `type`／`faction`**（与 `effect_lang._parse_unit_filter` 同一份筛选口径）；
     规格里 `types`／`factions` 为 `None` 表示不限。
  3. `exclude_source=True`（牌文写"其他友方…"）时排除来源实例自身；`所有／全体／全部` 不排除。
  4. `board_auras` **每次按当前场面重算**（单位增减／抑制／离场后立刻正确）；只有
     "牌文 → 光环规格"这一步是纯函数，做了记忆化（`_COMPILED`，键＝`(注册表模板数, 牌文)`）。
     未核实官方是否还有其它失效条件。
  5. 光环规格由**模板自描述**提供（编译结果里的 `aura` 键），本模块不硬编码模板名清单——
     新增光环模板只要按同一形状返回 `aura` 即自动接入。
  6. **不在模块级 import effect_lang**：`facts.Instance.current_stats` 延迟调用本模块，
     若将来有调用方把 `import auras` 提到 facts 模块级，模块级 import 会撞上"facts 半初始化"
     （effect_lang 顶部 `from facts import ...`）。因此 `effect_lang` 只在真正查光环时惰性取。
"""

import re

# 编译结果里的自描述标记：值是光环规格 dict（不含 source，source 由本模块按在场实例补上）
AURA_MARKER = 'aura'
# goal 第 40 批：**已实现的规格槽**（层可据此判断「缺槽」是否已补齐；
# 注意 `keywords` 只承载**存在性**词条——数值型（「+1 重甲」）仍缺通道）。
PROVIDED_SPEC_SLOTS = frozenset({'attack', 'defense', 'cost', 'types', 'factions',
                                 'exclude_source', 'self_only', 'count', 'keywords',
                                 'name_prefix', 'attribute', 'condition', 'qualifier',
                                 # goal 第 41 批：`op_cost` 的消费者 `auras.op_cost_delta` 已接入
                                 # `actions.Actions.act`（与既有行动费光环同一处相加、同一处下限 0）
                                 'op_cost',
                                 # goal 轮 181（`raaf_walrus_vet`）：只作用于"来源左侧同阵线单位"
                                 'left_of_source',
                                 'target_zone',
                                 # 轮 231：**相邻格**作用域（「相邻<筛选>具有 +N 攻击力」）
                                 'adjacent_of_source',
                                 # 轮 232：「相邻非法国单位」这类**排除阵营**筛选
                                 'exclude_factions'})
# 「牌文 → 无 source 的光环规格」记忆化表。键带上注册表模板数：模板集合变了就自动失效。
_COMPILED = {}


def _effect_lang():
    """惰性取 effect_lang（理由见模块 docstring 第 6 条）。"""
    import effect_lang
    return effect_lang


def _compiled_auras(text):
    """一段牌文编译出的静态光环规格（不含 source）；纯函数结果，按牌文记忆化。"""
    lang = _effect_lang()
    key = (len(lang.PATTERNS), text)
    cached = _COMPILED.get(key)
    if cached is None:
        specs = [spec for spec in (_spec_from_item(item)
                                   for item in lang.compile_all(text)) if spec]
        # 轮 259（Lead 接入 workerA）：模板链没产出光环规格时，回退到「静态 spec 解析器」
        # （面板/费用/关键词授予三类；解析器只做牌文→spec，执行仍在本模块）。
        if not specs:
            try:
                import effects_static_spec as _sspec
                parsed = _sspec.parse(text, None)
            except Exception:                            # noqa: BLE001
                parsed = None
            if parsed and parsed.get('class') in ('panel_aura', 'cost', 'keyword_grant'):
                spec = dict(parsed.get('spec') or {})
                spec.setdefault('attack', 0)
                spec.setdefault('defense', 0)
                spec.setdefault('types', None)
                spec.setdefault('factions', None)
                spec.setdefault('exclude_source', False)
                specs = [spec]
        if not specs:
            # 轮 271：R56 唯一友方条件（`171_infantry_regiment`）——条件槽 unique_friendly 已由
            # `_matches` 实现（覆盖 `effects_uniqueness`），这里补"牌文→规格"的一步。
            _uni = re.match(r'^若本单位是唯一友方单位[，,]?\s*具有 *(?P<attack>[+-]?\d+) *攻击力。?$',
                            text.strip())
            if _uni is not None:
                specs = [{'attack': int(_uni.group('attack')), 'defense': 0,
                          'types': None, 'factions': None, 'exclude_source': False,
                          'self_only': True, 'condition': {'unique_friendly': True}}]
        if not specs:
            _cond_spec = (_conditional_self_spec(text)
                          or _conditional_zone_spec(text)
                          or _conditional_nokw_spec(text))
            if _cond_spec is not None:
                specs = [_cond_spec]
        cached = tuple(specs)
        _COMPILED[key] = cached
    return cached


def _static_batch_delta(gs, inst, key):
    """轮 270：静态批**动态求值桥**（worker J 的 `dynamic_total`，纯函数每帧重算）。

    为什么不用一次性 `apply`：`apply` 是快照，会漏掉后进场单位、条件不可撤回、与动态叠加会**双计数**；
    这里只读、每帧按当前场面重算，与 `apply` **二选一**（本模块选动态）。

    **去重**：若某来源的牌文已被本模块的编译光环覆盖（`_compiled_auras` 非空），其贡献已由 `_sum`
    计入 ⇒ 这里跳过，避免同一效果算两遍（实测 m8_greyhound/royal_west_kents 会变 2 倍）。
    """
    if gs is None or inst is None:
        return 0
    try:
        import effects_static_batch as _sb
        _total, sources = _sb.dynamic_total(gs, getattr(inst, 'owner', None), inst)
    except Exception:                                    # noqa: BLE001
        return 0
    value = 0
    for entry in sources or ():
        card_id = entry.get('card_id')
        mods = entry.get('mods') or {}
        if not mods.get(key):
            continue
        text = ''
        try:
            text = gs.facts.get(card_id).get('effect') or ''
        except Exception:                                # noqa: BLE001
            text = ''
        if text and _compiled_auras(text):
            continue                                     # 编译光环已覆盖 ⇒ 不重复计
        value += int(mods.get(key) or 0)
    return value


def _static_batch2_delta(gs, inst, key):
    """轮 272：静态批2（worker K）的**计数型光环**动态求值（纯函数每帧重算）。

    去重口径与 batch1 相同：来源牌文已有 `_compiled_auras` 规格 ⇒ 已被 `_sum` 计入 ⇒ 跳过。
    """
    if gs is None or inst is None:
        return 0
    try:
        import effects_static_batch2 as _sb2
        _total, sources = _sb2.dynamic_total(gs, getattr(inst, 'owner', None), inst)
    except Exception:                                    # noqa: BLE001
        return 0
    value = 0
    for entry in sources or ():
        mods = entry.get('mods') or {}
        if not mods.get(key):
            continue
        text = ''
        try:
            text = gs.facts.get(entry.get('card_id')).get('effect') or ''
        except Exception:                                # noqa: BLE001
            text = ''
        if text and _compiled_auras(text):
            continue
        value += int(mods.get(key) or 0)
    return value


def _static_batch_keywords(gs, inst):
    """轮 270：静态批**动态词条**（与 `_static_batch_delta` 同一去重口径：已由编译光环覆盖的来源跳过）。"""
    if gs is None or inst is None:
        return ()
    try:
        import effects_static_batch as _sb
        _total, sources = _sb.dynamic_total(gs, getattr(inst, 'owner', None), inst)
    except Exception:                                    # noqa: BLE001
        return ()
    out = set()
    for entry in sources or ():
        keywords = (entry.get('mods') or {}).get('keywords') or ()
        if not keywords:
            continue
        text = ''
        try:
            text = gs.facts.get(entry.get('card_id')).get('effect') or ''
        except Exception:                                # noqa: BLE001
            text = ''
        if text and _compiled_auras(text):
            continue
        out |= set(keywords)
    return tuple(sorted(out))



_CONDITIONAL_ZONE_RE = re.compile(
    r'^在(?P<zone>支援阵线|前线)时[，,]\s*(?:具有|获得)\s*(?P<rest>[^。]+?)。?$')
_CONDITIONAL_NOKW_RE = re.compile(
    r'^本单位不具有(?P<word>[^，。]{1,6})时[，,]\s*(?:具有|获得)\s*(?P<rest>[^。]+?)。?$')
_CONDITIONAL_SELF_RE = re.compile(
    r'^若(?P<cond>[^，。]{2,30})[，,]\s*(?:具有|获得)\s*(?P<rest>[^。]+?)。?$')


def _conditional_zone_spec(text):
    match = _CONDITIONAL_ZONE_RE.match((text or '').strip())
    if match is None:
        return None
    return _keywords_only_spec('在%s时' % match.group('zone'), match.group('rest'))

def _conditional_nokw_spec(text):
    match = _CONDITIONAL_NOKW_RE.match((text or '').strip())
    if match is None:
        return None
    return _keywords_only_spec('本单位不具有%s' % match.group('word'), match.group('rest'))

def _keywords_only_spec(condition_text, rest):
    try:
        import clause_chain as _cc_kw
        if not _cc_kw.condition_known(condition_text):
            return None
        from effect_lang import KEYWORD_GRANT_MAP
    except Exception:                                # noqa: BLE001
        return None
    keywords = []
    text = rest
    for word, keyword in KEYWORD_GRANT_MAP.items():
        if word in text:
            keywords.append(keyword)
            text = text.replace(word, '')
    # 轮 290：条件型「行动花费为 0」（`6th_marine_regiment`）——由 `temporary_op_cost.op_cost_is_zero` 消费。
    zero = False
    if '行动花费为 0' in text or '行动花费减为 0' in text:
        zero = True
        text = text.replace('行动花费为 0', '').replace('行动花费减为 0', '')
    text = text.strip('，, 和及、且')
    if text or (not keywords and not zero):
        return None
    spec = {'attack': 0, 'defense': 0, 'types': None, 'factions': None,
            'exclude_source': False, 'self_only': True,
            'condition_text': condition_text, 'keywords': tuple(sorted(set(keywords)))}
    if zero:
        spec['op_cost_zero'] = True
    return spec

def _conditional_self_spec(text):
    # 轮 291：允许「本回合，若…」前缀（`m4_sherman_pl`）——剥掉后再按同一口径解析。
    stripped = (text or '').strip()
    stripped = stripped.replace('本回合，若', '若', 1).replace('本回合,若', '若', 1)
    if stripped != (text or '').strip():
        return _conditional_self_spec(stripped)
    """轮 277/278：「若<可求值条件>，具有 <±N 攻/防>[和<词条>…] / <词条…>」→ 带 `condition_text` 的自指光环。

    多效果：数值（攻击力/防御力/花费）＋**存在性词条**（闪击/守护/奋战…，映射复用 `effect_lang.KEYWORD_GRANT_MAP`）。
    任何一段判不出（如「行动花费为 0」这种非词条语义）⇒ 返回 None（不半执行）。
    """
    match = _CONDITIONAL_SELF_RE.match((text or '').strip())
    if match is None:
        return None
    try:
        import clause_chain as _cc_cond
    except Exception:                                    # noqa: BLE001
        return None
    condition = match.group('cond')
    if not _cc_cond.condition_known(condition):
        return None
    try:
        from effect_lang import KEYWORD_GRANT_MAP
    except Exception:                                    # noqa: BLE001
        return None
    rest = match.group('rest').strip()
    spec = {'attack': 0, 'defense': 0, 'types': None, 'factions': None,
            'exclude_source': False, 'self_only': True, 'condition_text': condition}
    keywords = []
    worked = False
    # 数值部分（最多一个）
    stat = re.search(r'([+-]?\d+)\s*(攻击力|防御力|花费)', rest)
    if stat:
        value = int(stat.group(1))
        if stat.group(2) == '攻击力':
            spec['attack'] = value
        elif stat.group(2) == '防御力':
            spec['defense'] = value
        else:
            spec['cost'] = value
        rest = (rest[:stat.start()] + rest[stat.end():]).strip('，, 和及、')
        worked = True
    # 词条部分
    for word, keyword in KEYWORD_GRANT_MAP.items():
        if word in rest:
            keywords.append(keyword)
            rest = rest.replace(word, '')
    # 「直到回合结束」是时长限定（效果本身按条件每帧求值）⇒ 解析时剥掉
    rest = re.sub(r'[，,]?直到[^，。]*$', '', rest)
    # 轮 290：条件型「行动花费为 0」（`6th_marine_regiment`）——由零费消费点生效。
    zero = False
    if '行动花费为 0' in rest or '行动花费减为 0' in rest:
        zero = True
        rest = rest.replace('行动花费为 0', '').replace('行动花费减为 0', '')
    rest = rest.strip('，, 和及、且')
    if rest:
        return None                                       # 还有未识别文字 ⇒ 不半执行
    if keywords:
        spec['keywords'] = tuple(sorted(set(keywords)))
        worked = True
    if zero:
        spec['op_cost_zero'] = True
        worked = True
    if not worked:
        return None
    return spec


def _spec_from_item(item):
    """把编译结果里的 `aura` 规格转成本模块的公开契约形状；不是光环就返回 None。"""
    aura = item.get(AURA_MARKER) if isinstance(item, dict) else None
    if not isinstance(aura, dict):
        return None
    types = aura.get('types')
    factions = aura.get('factions')
    spec = {'attack': int(aura.get('attack') or 0),
            'defense': int(aura.get('defense') or 0),
            'types': tuple(types) if types else None,
            'factions': tuple(factions) if factions else None,
            'exclude_source': bool(aura.get('exclude_source'))}
    # 第二十六批的可选槽：**只在有值时出现**，因此无条件的旧规格形状完全不变
    # （test_sim_effects_aura 用"精确键集合"钉住了契约形状，这条兼容是刻意的）。
    if aura.get('condition'):
        spec['condition'] = dict(aura['condition'])
    if aura.get('qualifier'):
        spec['qualifier'] = dict(aura['qualifier'])
    if aura.get('target_zone'):
        spec['target_zone'] = aura['target_zone']
    # goal 第 30 批：**计数型光环**的可选槽（只在有值时出现 ⇒ 旧契约形状不变）
    #   `count`  ：计数规格 {'kind': ..., 'factions': ..., 'types': ..., 'name': ...}
    #   `self_only`：该光环只作用于**来源自身**（"每有 1 个相邻单位，具有 +2 攻击力"）
    if aura.get('count'):
        spec['count'] = dict(aura['count'])
    if aura.get('self_only'):
        spec['self_only'] = True
    # goal 第 31 批：**费用**槽（只在有值时出现 ⇒ 旧规格键集合不变）。读取方＝cost_delta。
    if aura.get('cost'):
        spec['cost'] = int(aura['cost'])
    # goal 第 40 批：**筛选与词条**槽（同样只在有值时出现，旧规格键集合不变）
    #   · `name_prefix`：按牌名**前缀**匹配目标（如「T-34」）；
    #   · `attribute`  ：按 `facts.effective_attributes` 匹配（山地／守护／冲击／隐蔽…）；
    #   · `keywords`   ：来源**授予**的关键词（读取方＝`combat.Combat.keywords`）。
    if aura.get('name_prefix'):
        spec['name_prefix'] = str(aura['name_prefix'])
    if aura.get('attribute'):
        spec['attribute'] = str(aura['attribute'])
    # goal 通道级：**可判筛选词**（老兵／流亡／特种／海军／精英…）——判定委托 `card_word_filters`
    if aura.get('word'):
        spec['word'] = str(aura['word'])
    if aura.get('keywords'):
        spec['keywords'] = tuple(aura['keywords'])
    # goal 第 41 批：**行动费**槽（消费者＝`auras.op_cost_delta`，已接入 `actions.Actions.act`）
    if aura.get('op_cost'):
        spec['op_cost'] = int(aura['op_cost'])
    # goal 轮 181（`raaf_walrus_vet`）：**位置**槽——只作用于来源左侧同阵线单位（只在有值时出现）
    if aura.get('left_of_source'):
        spec['left_of_source'] = True
    # 轮 231：相邻格作用域（只在有值时出现 ⇒ 旧规格键集合不变）
    if aura.get('adjacent_of_source'):
        spec['adjacent_of_source'] = True
    # 轮 232：排除阵营（只在有值时出现 ⇒ 旧规格键集合不变）
    if aura.get('exclude_factions'):
        spec['exclude_factions'] = tuple(aura['exclude_factions'])
    return spec


def _source_text(facts, inst):
    """来源当前有效的牌文（被抑制时为空串 → 光环失效）。

    goal 第 34 批：改用 **grant-aware** 版本 ⇒ **被授予的光环**（`long_range_desert_group` 这类
    「使友方单位获得：“…”」）也能被本模块看见；未授予时与 `effective_text` 完全一致。
    """
    # goal 第 34 批**回退**：曾被切到 `grant_aware_text` 以图"看见被授予的光环"，但那条路径
    # 从未被实测证实，且会让"注入式对照"失效并在并行跑套件时引发回归 ⇒ 回到 `effective_text`。
    reader = getattr(facts, 'effective_text', None)
    if reader is not None:
        return reader(inst) or ''
    return facts.get(inst.card_id).get('effect') or ''


def board_auras(gs, side):
    """某方场上单位提供的静态光环规格列表（来源必须在场；被抑制来源无光环）。"""
    if gs is None:
        return []
    player = getattr(gs, 'players', {}).get(side)
    if player is None:
        return []
    out = []
    for inst in player.units_on_board():
        text = _source_text(gs.facts, inst)
        if not text.strip():
            continue
        for spec in _compiled_auras(text):
            out.append(dict(spec, source=inst))
    return out


def _matches(gs, inst, aura):
    # goal 第 30 批：自指计数光环只作用于**来源自身**（"每有 1 个相邻单位，具有 +2 攻击力"）
    if aura.get('self_only') and aura.get('source') is not inst:
        return False
    if aura.get('exclude_source') and aura.get('source') is inst:
        return False
    # 轮 277：**条件静态**（`若<条件>，具有 ±N …`）——条件每帧用 clause_chain.predicate 求值。
    condition_text = aura.get('condition_text')
    if condition_text:
        try:
            import clause_chain as _cc_aura
            source = aura.get('source')
            _value = _cc_aura.predicate(gs, gs.facts, getattr(inst, 'owner', None),
                                        source if source is not None else inst,
                                        condition_text)
        except Exception:                            # noqa: BLE001
            _value = None
        if _value is not True:
            return False
    # 第二十六批：条件槽（来源位置）与 qualifier 槽（目标面板条件）
    condition = aura.get('condition') or {}
    if condition.get('source_frontline'):
        source = aura.get('source')
        if getattr(source, 'zone', None) != 'frontline':
            return False
    # 轮 260：R56「唯一友方单位」条件（并列/多者都不满足）。
    if condition.get('unique_friendly'):
        source_inst = aura.get('source')
        try:
            import effects_uniqueness as _uni_r56
            if not _uni_r56.is_unique_friendly(gs, getattr(source_inst, 'owner', None),
                                               source_inst):
                return False
        except Exception:                            # noqa: BLE001
            return False
    # 轮 234：**相位条件**——「友方/敌方回合中」：按当前行动方判定
    phase = condition.get('phase')
    if phase:
        active = getattr(gs, 'active', None)
        owner = getattr(inst, 'owner', None)
        if active is None or owner is None:
            return False
        if phase == 'friendly' and active != owner:
            return False
        if phase == 'enemy' and active == owner:
            return False
    qualifier = aura.get('qualifier') or {}
    if 'defense_eq' in qualifier:
        # **按卡池印刷防御力**判定（未核实官方是否按当前防御力；见 docstring 口径 7）
        printed = gs.facts.get(inst.card_id).get('defense')
        if printed != qualifier['defense_eq']:
            return False
    if qualifier.get('wounded'):
        # goal 轮 158（A 组批）：`392nd_rifles_vet`「Your damaged units have +2 attack.」
        # ⇒ 目标必须**已受伤**（当前伤害 > 0）
        if int(getattr(inst, 'damage', 0) or 0) <= 0:
            return False
    target_zone = aura.get('target_zone')
    if target_zone and getattr(inst, 'zone', None) != target_zone:
        return False
    card = gs.facts.get(inst.card_id)
    # goal 第 40 批：**牌名前缀**与**词条**筛选（`pending_aura` 解封用）
    name_prefix = aura.get('name_prefix')
    if name_prefix and not (card.get('name') or '').startswith(name_prefix):
        return False
    attribute = aura.get('attribute')
    if attribute and attribute not in (gs.facts.effective_attributes(inst) or ()):
        return False
    # 可判筛选词：`None`（依据不足）**不得**当匹配，否则会把"不确定"当"命中"结算
    word = aura.get('word')
    if word:
        import card_word_filters
        if card_word_filters.matches_word(gs.facts, inst, word) is not True:
            return False
    types = aura.get('types')
    if types:
        # 轮 147（W-05）：**静态类型改写**（savoia_cavalleria「也算作是坦克」）参与光环兵种过滤
        import static_type_rewrite as _strw_aura
        if not _strw_aura.matches_type(gs.facts, inst, types):
            return False
    factions = aura.get('factions')
    if factions and card.get('faction') not in factions:
        return False
    # 轮 232：排除阵营——目标阵营命中任一被排除阵营 ⇒ 不匹配
    excluded = aura.get('exclude_factions')
    if excluded and card.get('faction') in excluded:
        return False
    # 轮 231：**相邻格作用域**——目标须与来源同阵线且相邻（索引差恰为 1）；
    # 来源不同阵线/不在场 ⇒ 不匹配（fail-closed）。
    if aura.get('adjacent_of_source'):
        source = aura.get('source')
        if source is None or getattr(source, 'zone', None) != getattr(inst, 'zone', None):
            return False
        player = gs.players.get(getattr(source, 'owner', None))
        if player is None:
            return False
        lane = player.lane(source.zone)
        try:
            inst_index = lane.index(inst)
            source_index = lane.index(source)
        except ValueError:
            return False
        if abs(inst_index - source_index) != 1:
            return False
    # goal 轮 181（`raaf_walrus_vet`）：「本单位左侧所有单位」——同一阵线中**索引更小**的格子。
    # 只在来源与目标都在同一阵线时成立；跨阵线/来源不在场 ⇒ 不匹配（fail-closed）。
    if aura.get('left_of_source'):
        source = aura.get('source')
        if source is None or getattr(source, 'zone', None) != getattr(inst, 'zone', None):
            return False
        player = gs.players.get(getattr(source, 'owner', None))
        if player is None:
            return False
        lane = player.lane(source.zone)
        try:
            inst_index = lane.index(inst)
            source_index = lane.index(source)
        except ValueError:
            return False
        if inst_index >= source_index:
            return False
    return True


def _sum(gs, inst, key):
    if gs is None or inst is None:
        return 0
    owner = getattr(inst, 'owner', None)
    card_id = getattr(inst, 'card_id', None)
    if owner is None or card_id is None:
        return 0
    total = 0
    for aura in board_auras(gs, owner):
        if not _matches(gs, inst, aura):
            continue
        value = int(aura.get(key) or 0)
        count = aura.get('count')
        if count and value:
            # 计数型：按**当前场面**重算（每次读取面板都算一次，单位增减/离场立刻正确）
            value = value * _count(gs, aura.get('source'), count)
        total += value
    return total


def _family_name_matches(card_name, quoted):
    """**所有者裁定 R39-b**：牌文引号里的名字与卡池名的匹配判据。

    (a) 完全相同；
    (b) 去掉空白后，卡池名以引号名为前缀；
    (c) **首段**（首个空白之前）互为前缀，且**其余段**完全相等 —— 家族变体
        （引号名「D3A 九九舰爆」↔ 卡池「D3A1 九九舰爆」/「D3A2 九九舰爆」）。
    反面：不会把「T-34」与「T-35」判成同一家族（首段不互为前缀）。
    """
    if not card_name or not quoted:
        return False
    if card_name == quoted:
        return True
    card_flat = re.sub(r'\s+', '', card_name)
    quoted_flat = re.sub(r'\s+', '', quoted)
    if card_flat.startswith(quoted_flat):
        return True
    card_head, _, card_rest = card_name.partition(' ')
    quoted_head, _, quoted_rest = quoted.partition(' ')
    if not card_rest and not quoted_rest:
        return card_head.startswith(quoted_head) or quoted_head.startswith(card_head)
    if card_rest.strip() != quoted_rest.strip():
        return False
    return card_head.startswith(quoted_head) or quoted_head.startswith(card_head)


def _count(gs, source, count):
    """计数规格的**唯一求值点**（计数型光环用；不在模板里算，保证"每帧重算"）。

    支持的 kind（每个都对应一条已核对的牌文口径）：
      · `adjacent`         ：来源在同一阵线的紧邻格单位数（可选 factions/types 过滤）；
      · `frontline_friendly`：本方**前线**单位数（可选过滤）；
      · `board_friendly`   ：本方场上单位数（可选过滤；**包含来源自身**）；
      · `other_friendly_named`：本方场上**同名**单位数（`name` 必填；牌文写了「其他」⇒ 不含来源自身）。

    **所有者裁定 R39-a（2026-10-17）**：牌文没写「其他」的「友方」**一律包含来源自身**；
    只有明写「其他友方」的口径（本函数的 `other_friendly_named`、光环规格的 `exclude_source`）才排除。
    **所有者裁定 R39-b（2026-10-17）**：牌文引号里的名字若能作为卡池名的**前缀**即视为匹配
    （`aichi_d3a2` 的家族名「D3A 九九舰爆」↔ 卡池「D3A1/D3A2 九九舰爆」）——见 `_ok`。
    """
    if gs is None or source is None or not isinstance(count, dict):
        return 0
    kind = count.get('kind')
    owner = getattr(source, 'owner', None)
    player = getattr(gs, 'players', {}).get(owner)
    if player is None:
        return 0
    factions = tuple(count.get('factions') or ())
    types = tuple(count.get('types') or ())
    name = count.get('name')

    def _ok(inst):
        card = gs.facts.get(inst.card_id)
        if factions and card.get('faction') not in factions:
            return False
        if types and card.get('type') not in types:
            return False
        if name and not _family_name_matches(card.get('name') or '', name):
            return False
        return True

    if kind == 'adjacent':
        import position_rules
        return sum(1 for inst in position_rules.neighbor_instances(gs, source)
                   if inst is not None and _ok(inst))
    if kind == 'distinct_friendly_types':
        # 轮 189（`panzer_iiil`「每有 1 种非坦克单位类型」）：数**不同兵种**的去重个数；
        # `exclude_types` 排除的兵种不计（如坦克）。
        exclude = tuple(count.get('exclude_types') or ())
        distinct = {gs.facts.get(inst.card_id).get('type')
                    for inst in player.units_on_board()
                    if gs.facts.get(inst.card_id).get('type') not in exclude}
        distinct.discard(None)
        return len(distinct)
    if kind == 'frontline_friendly':
        return sum(1 for inst in player.lane('frontline') if inst is not None and _ok(inst))
    if kind == 'board_friendly':
        # goal 第 32 批裁定（对抗验证报出不对称后统一）：「每有 1 个友方单位」**包含来源自身**
        # （来源就是友方单位；牌文没写「其他」），与 `frontline_friendly` 同口径。
        # 实测影响：单位费用在**手牌**里读取（来源不在场）⇒ 实战数值不变；变的只是"在场读取"的一致性。
        return sum(1 for inst in player.units_on_board() if _ok(inst))
    if kind == 'other_friendly_named':
        return sum(1 for inst in player.units_on_board()
                   if inst is not source and _ok(inst))
    if kind == 'enemy_hand_size':
        # 「敌方每有 1 张手牌，具有 -1 花费。」（`cross_of_lorraine`）
        other = 'opp' if owner == 'self' else 'self'
        return len(getattr(gs.players[other], 'hand', []) or [])
    if kind == 'cp_slot_lead':
        # 「敌方每比友方多 1 个指挥点槽，具有 +1 攻击力。」（`78th_yongsan`）
        other = 'opp' if owner == 'self' else 'self'
        theirs = int(getattr(gs.players[other], 'slots', 0) or 0)
        ours = int(getattr(player, 'slots', 0) or 0)
        return max(0, theirs - ours)
    if kind == 'wounded_battlefield':
        # goal 轮 158：`220th_rifles`「Has +2 attack for each damaged unit **on the battlefield**.」
        # ⇒ **双方**场上已受伤（当前伤害 > 0）的单位数（按当前场面每帧重算）
        total = 0
        for side in ('self', 'opp'):
            other_player = gs.players.get(side)
            if other_player is None:
                continue
            for inst in other_player.units_on_board():
                if int(getattr(inst, 'damage', 0) or 0) > 0:
                    total += 1
        return total
    return 0


def _adjacent_granted(gs, inst, key):
    """被授予的**相邻**光环（`support_column`，轮 142）；失败安全返回 0。"""
    try:
        import effects_adjacent_grant as _eag
        return sum(plan[key] for _source, plan in _eag.grants(gs, inst))
    except Exception:                                        # noqa: BLE001
        return 0


def attack_delta(gs, inst):
    """该实例从**本方场上来源**获得的静态攻击力加成之和（含被授予的相邻光环）。"""
    # 轮 190（`kv1s`）：「其他友方单位每有 1 个对战词条，其具有 +1 攻击力」——按**目标自身**词条数追加。
    try:
        import keyword_scaling_aura as _kw
        keyword_bonus = _kw.attack_bonus(gs, inst)
    except Exception:                                    # noqa: BLE001
        keyword_bonus = 0
    # 轮 328：`type_98_keni`（此前有友方攻击）/`panzer_iiil`（非坦克兵种种类数）攻击加成。
    _sa3_bonus = 0
    # 轮 328：`panzer_iiil` 已有既有 spec（`test_sim_batch_189` 钉住）⇒ 本层只接 `type_98_keni`，避免双算。
    if getattr(inst, 'card_id', None) == 'type_98_keni':
        try:
            import static_aura_round3 as _sa3_atk
            _sa3_bonus = _sa3_atk.attack_bonus(gs, inst)
        except Exception:                            # noqa: BLE001
            _sa3_bonus = 0
    # 轮 326：`su100`「受伤时具有 +4 攻击力。」（纯函数，每帧求值）
    _su100_bonus = 0
    if getattr(inst, 'card_id', None) == 'su100':      # 便宜门控：其它单位不进模块
        try:
            import damage_state_family_round3 as _dsf_atk
            _su100_bonus = _dsf_atk.attack_bonus(gs, inst)
        except Exception:                            # noqa: BLE001
            _su100_bonus = 0
    # 轮 323：`58th_infantry_regiment`「具有冲击时，具有 +2 攻击力。」（纯函数，每帧求值）
    try:
        import state_trigger_family_round3 as _st3_shock
        _shock_bonus = _st3_shock.shock_attack_bonus(gs, inst)
    except Exception:                                # noqa: BLE001
        _shock_bonus = 0
    # 轮 312：`ki43iib_otsu`「友方回合中，若没有敌方空军，具有 +2 攻击力。」
    try:
        import faction_cost_and_turn_aura as _fcta_atk
        _ki43_attack = _fcta_atk.ki43_attack_delta(gs, inst)
    except Exception:                                # noqa: BLE001
        _ki43_attack = 0
    return (_sum(gs, inst, 'attack') + _adjacent_granted(gs, inst, 'attack')
            + keyword_bonus + _static_batch_delta(gs, inst, 'attack')
            + _static_batch2_delta(gs, inst, 'attack') + _ki43_attack
            + _shock_bonus + _su100_bonus + _sa3_bonus)


def self_cost_delta(gs, inst):
    """**实例自身**牌文提供的 `self_only` 费用光环（在手牌里也要算）。

    为什么单独一条：`每有 1 个友方单位，具有 -1 花费。`（`122nd_korsun`）的作用对象是**该牌自己**，
    而费用是在**手里**读取的 ⇒ `board_auras`（只扫在场来源）永远拿不到。这里只取
    `self_only` 规格，且**只按 `_matches` 的 self_only 判定**（不外溢给别人）。
    """
    if gs is None or inst is None:
        return 0
    # 已**在场**时由 _sum→oard_auras 覆盖（同一份牌文、同一条规格）⇒ 这里必须返回 0，
    # 否则会**重复计一次**（实测：场上减费被算两遍，6 费算成 2 费）。
    owner = getattr(inst, 'owner', None)
    player = getattr(gs, 'players', {}).get(owner)
    if player is not None and inst in player.units_on_board():
        return 0
    text = _source_text(gs.facts, inst)
    if not text.strip():
        return 0
    total = 0
    for spec in _compiled_auras(text):
        if not spec.get('self_only'):
            continue
        spec = dict(spec, source=inst)
        if not _matches(gs, inst, spec):
            continue
        value = int(spec.get('cost') or 0)
        count = spec.get('count')
        if count and value:
            value = value * _count(gs, inst, count)
        total += value
    return total


def op_cost_delta(gs, inst):
    """**行动费**光环修正（`op_cost` 槽）：返回 `(delta, sources)`。

    与 `actions.Actions.act` 里既有的实例级 delta／`action_cost_auras` 棋盘光环**同一处相加**、
    **同一处下限 0**（`act` 里夹紧）。筛选走 `_matches` ⇒ `name_prefix`／`attribute`／types／factions
    都天然可用（`214th_amur` 的「友方 T-34」＝卡名前缀）。
    """
    total = _static_batch_delta(gs, inst, 'op_cost') + _static_batch2_delta(gs, inst, 'op_cost')
    sources = []
    for aura in board_auras(gs, getattr(inst, 'owner', None)):
        value = aura.get('op_cost')
        if not value:
            continue
        if not _matches(gs, inst, aura):
            continue
        total += int(value)
        sources.append(aura.get('source'))
    adjacent = _adjacent_granted(gs, inst, 'op_cost')
    if adjacent:
        total += adjacent
        try:                       # 来源清单也要如实给出（供调用方核对/证据）
            import effects_adjacent_grant as _eag_src
            sources.extend(source for source, plan in _eag_src.grants(gs, inst)
                           if plan.get('op_cost'))
        except Exception:                            # noqa: BLE001
            pass
    return total, sources


def cost_delta(gs, inst):
    """该实例的静态**费用**修正之和＝本方场上来源的 + **实例自身**的（goal 第 31 批）。

    用途：`每有 1 个友方<筛选>，具有 -N 花费。` 这类**计数型减费**（`122nd_korsun`／`a20b`）。
    读取方＝`Instance.current_cost(gs=…)` 与 `Actions.deploy_cost`；计数语义与 attack/defense 同一套
    （`_count`／`self_only`／过滤），单位增减立刻正确。
    """
    # goal 轮 76：**手牌位次光环**（「友方最左侧手牌具有 -N 花费」）——只对"在手牌里且是最左侧"的实例生效
    position, _floor, _sources = leftmost_cost_aura(gs, inst)
    # goal 轮 106：**静态手牌词费用光环**——「使手牌中所有<词>牌获得 -N 花费。」（`pzl_p_11`，
    # 官方 EN「Your Exile cards cost 1 less.」＝静态）。只作用于**手牌**里匹配该词的牌。
    word_cost = word_hand_cost_aura(gs, inst)
    # 轮 280：**手牌被动**累积费用修正（事件计数 × 每次数值；只对手牌中的实例）。
    try:
        import effects_hand_passive as _hp_cost
        hand_passive = _hp_cost.cost_delta(gs, inst)
    except Exception:                                # noqa: BLE001
        hand_passive = 0
    # 轮 281：`35th_rifle_regiment` 类「本回合有友方单位被消灭 ⇒ 部署花费为 0」。
    try:
        if _hp_cost.zero_cost_active(gs, inst):
            hand_passive = -(gs.facts.get(inst.card_id).get('cost') or 0)
    except Exception:                                # noqa: BLE001
        pass
    # 轮 322：`exposed`「若有友方美国单位，具有 -1 花费」。
    try:
        import lead_orders_round322 as _lo2_cost
        _exposed_cost = _lo2_cost.exposed_cost(gs, inst)
    except Exception:                                # noqa: BLE001
        _exposed_cost = 0
    # 轮 324：`front_and_homeland`「使卡组中的所有奇数花费的德国卡牌获得 -1 花费」。
    try:
        import fourth_turn_and_deck_cost as _ftd_cost
        _fourth_cost = _ftd_cost.cost_delta(gs, inst)
    except Exception:                                # noqa: BLE001
        _fourth_cost = 0
    # 轮 319：`home_defense`「友方总部防御力不大于 10 时，花费为 4」。
    try:
        import named_add_and_veteran as _nav_cost
        _home_def_cost = _nav_cost.home_defense_cost(gs, inst)
    except Exception:                                # noqa: BLE001
        _home_def_cost = 0
    # 轮 315：**敌方反制 +2 花费**（`a6m3_zeke`）。
    try:
        import static_caps_and_damage as _scd_cost
        _counter_cost = _scd_cost.counter_cost_delta(gs, inst)
    except Exception:                                # noqa: BLE001
        _counter_cost = 0
    # 轮 313：**最右手牌自身 -1 花费**（`guerilla_warfare_school`）。
    try:
        import faction_cost_and_turn_aura as _fcta_right
        _rightmost_self = _fcta_right.rightmost_self_cost(gs, inst)
    except Exception:                                # noqa: BLE001
        _rightmost_self = 0
    # 轮 312：**非英国卡牌加费**（`layforce` +1 / `raf_mustang` +2）。
    try:
        import faction_cost_and_turn_aura as _fcta_cost
        _non_uk_cost = _fcta_cost.non_uk_cost_delta(gs, inst)
    except Exception:                                # noqa: BLE001
        _non_uk_cost = 0
    # 轮 310：**本回合第一张指令 -1 花费**（`85_pioneer_company`）。
    try:
        import turn_order_counters as _toc_first
        _first_order_cost = _toc_first.first_order_cost_delta(gs, inst)
    except Exception:                                # noqa: BLE001
        _first_order_cost = 0
    # 轮 309：**条件手牌花费**（`naval_bombardment`「若前线有敌方单位，具有 -2 花费」）。
    try:
        import order_target_dispatch as _otd_cost
        _cond_hand_cost = _otd_cost.conditional_cost_delta(gs, inst)
    except Exception:                                # noqa: BLE001
        _cond_hand_cost = 0
    # 轮 297（R55）：**构筑之外的友方单位具有 -N 花费**（`93rd_messina`）。
    try:
        import build_external_family as _bef_cost
        external_cost = _bef_cost.cost_delta(gs, inst)
    except Exception:                                # noqa: BLE001
        external_cost = 0
    # 轮 301（R53）：`coastwatchers`「友方天气牌具有 -1 花费」。
    weather_cost = 0
    try:
        import weather_forecast as _wf_cost
        weather_cost = _wf_cost.weather_cost_delta(gs, inst)
    except Exception:                                # noqa: BLE001
        weather_cost = 0
    return (_sum(gs, inst, 'cost') + self_cost_delta(gs, inst) + position + word_cost
            + _static_batch_delta(gs, inst, 'cost')
            + _static_batch2_delta(gs, inst, 'cost') + hand_passive + external_cost
            + weather_cost + _cond_hand_cost + _first_order_cost + _non_uk_cost
            + _rightmost_self + _counter_cost + _home_def_cost + _exposed_cost
            + _fourth_cost)


def defense_delta(gs, inst):
    """该实例从**本方场上来源**获得的静态防御力加成之和。"""
    return (_sum(gs, inst, 'defense') + _static_batch_delta(gs, inst, 'defense')
            + _static_batch2_delta(gs, inst, 'defense'))

def word_hand_cost_aura(gs, inst):
    """**静态手牌词费用光环**：「使手牌中所有<词>牌获得 -N 花费。」（`pzl_p_11`）。

    只对"在**手牌**里、且匹配该筛选词"的牌生效；词判定复用 `card_word_filters`（流亡＝exile 字段）。
    """
    if getattr(inst, 'zone', None) != 'hand':
        return 0
    owner = getattr(inst, 'owner', None)
    if owner is None:
        return 0
    total = 0
    import card_word_filters as _word_filters
    for unit in gs.players[owner].units_on_board():
        text = gs.facts.effective_text(unit) or ''
        for sentence in [s.strip() for s in text.split('。') if s.strip()]:
            match = WORD_HAND_COST_AURA_RE.search(sentence + '。')
            if match is None:
                continue
            word = match.group('word').strip()
            if _word_filters.matches_word(gs.facts, inst, word,
                                          context={'gs': gs}) is True:
                total += int(match.group('delta'))
    return total


WORD_HAND_COST_AURA_RE = re.compile(
    r'^使手牌中所有(?P<word>[^，。]{1,6})牌获得 *(?P<delta>-?\d+) *花费\s*。?$')


# ── 手牌位次光环（goal 轮 76）─────────────────────────────────────────────
# `the_silent_seventh_vet`「友方最左侧手牌具有 -2 花费，至少为 1。」
# ：来源＝己方场上持该光环的单位；目标＝**该方手牌最左侧**那张；下限由光环声明（`至少为 N`）。
POSITION_AURA_RE = re.compile(r'友方最左侧手牌具有 *(?P<delta>-?\d+) *花费(?:[，,]\s*至少为 *(?P<floor>\d+))?。?$')


def position_auras(gs, side):
    """该方场上持有的"手牌位次光环"清单（值、下限、来源实例）。"""
    found = []
    for unit in gs.players[side].units_on_board():
        text = gs.facts.effective_text(unit) or ''
        for sentence in [s.strip() for s in text.split('。') if s.strip()]:
            match = POSITION_AURA_RE.search(sentence + '。')
            if match is None:
                continue
            found.append({'delta': int(match.group('delta')),
                          'floor': int(match.group('floor') or 0),
                          'source': getattr(unit, 'inst', None)})
            break
    return found


def leftmost_cost_aura(gs, inst):
    """`inst` 若在**其拥有者手牌的最左侧**，返回位次光环的 `(delta, floor, sources)`；否则零。"""
    if gs is None or getattr(inst, 'zone', None) != 'hand':
        return 0, 0, []
    owner = getattr(inst, 'owner', None)
    if owner not in gs.players:
        return 0, 0, []
    hand = gs.players[owner].hand
    if not hand or hand[0] is not inst:
        return 0, 0, []
    auras = position_auras(gs, owner)
    total = sum(a['delta'] for a in auras)
    floor = max([a['floor'] for a in auras], default=0)
    return total, floor, [a['source'] for a in auras]


def cost_floor(gs, inst):
    """该实例当前应遵守的费用下限（位次光环声明；无边则 0）。"""
    _delta, floor, _src = leftmost_cost_aura(gs, inst)
    return floor
