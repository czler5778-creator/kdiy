# -*- coding: utf-8 -*-
"""抉择分支族（C1，25 张）**规划器**：把「抉择：…或…」翻成显式分支计划；任一支不可映射 → 整条 None。

## 本模块**不接线**、不注册模板

`tools/sim/choice_program.py` 是**纯分析＋纯规划**模块：不调用 `effect_registry.pattern`，
因此不会往编译器里加第二条执行路径（测试断言：import 本模块不改变 `PATTERNS` 长度）。
接线由 Lead 在共享文件（`effects_choice.py` 的锚定分支表 / `event_program.BODY_SHAPES`）里做。

## 分支怎么算"可映射"（**只用现场实现**，不写第二份形状表）

每支正文按下面的阶梯判定，全部只读复用既有实现：

  1. `event_program.plan_body`（共享正文形状表，**逐子句 fullmatch**）→ `mapped_by='plan_body'`；
  2. 否则 `effects_choice._compile_one_choice_branch`（抉择层自己的**完整锚定**分支表，
     含"并/，/和"拆片段＋按名字构造既有模板）→ `mapped_by='choice_anchor'`；
  3. 都不行 → **不可映射**：整条抉择返回 `None`（**绝不半编译**，也绝不把
     `effect_lang.compile_effect` 的"部分命中"当成映射——它的多数模板是 `re.search`，
     例如「抽 1 张牌并将 1 张“爆破”加入手中」会只编译出 `add_named_to_hand` 而丢掉抽牌）。

`effect_lang.compile_effect` 只用来做**诊断读数**（`partial_template`／近失证据），不作为映射依据。

## 拆分支的口径（复用抉择层的同一份正则）

`effects_choice.CHOICE_SPLIT_RE`（顶层「或」）拆支；`抉择：` 之前的文本（如「部署：」）记进
`prefix`；抉择句之后若还有别的句子（`tail`），单独判定，`plan_body(tail)` 不通就**不是**可规划卡
（例：`shock_tactics` 的「若有攻击力不小于 4 的友方单位，两项都触发」＝抉择 IR 没有的"两支都触发"模式）。

顶层「或」并不总是分支边界：真实牌文里「或」也出现在**限定词／宾语内部**
（「对空军 或 坦克造成双倍伤害」＝共享尾部；「将 1 张“原料” 或 1 张“军备”洗入卡组」＝共享动词）。
本模块用 `propose_expansion` **实测**这类句子能否展开成两支、展开后每支是否可映射，并把读数
写进清单；展开只是**提案**，绝不会因此让 `plan()` 产出计划（那是 Lead 要加的拆分规则）。

## 未映射分支的归因（都要可核对）

`classify_branch_failure` 给每支一个 `gap_kind` 与 `needs`；其中 `needs_anchor_shape` 必须附
**实测近失证据**（现场模板吃得下哪种写法、吃不下本句），不是主观判断：

  · `needs_anchor_shape`：原语已在，只差锚定／形状／词表条目（＝接线即可）
  · `needs_basis`：目标／筛选词／作用域口径没写明（不猜）
  · `needs_primitive`：没有对应执行原语（缺机制）
  · `cross_branch_reference`：该支的"其／+/−数值"要指代**上一支**的对象（跨支绑定未建模）
  · `random_unmodelled`：随机目标／随机取值未建模
  · `ir_mode_gap`：需要抉择 IR 没有的模式（如"两项都触发"）

跑：
    python -X utf8 tools/sim/choice_program.py --write      # 落 artifacts/sim/choice-family-20261008/
    python -X utf8 tools/sim/test_sim_choice_program.py
"""
import argparse
import datetime
import hashlib
import json
import pathlib
import re
import sys
from dataclasses import asdict, dataclass, field
from typing import Optional, Tuple

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / 'tools' / 'sim'
DEFAULT_CLUSTERS = ROOT / 'artifacts' / 'sim' / 'missing-template-clusters-2026-10-08' / 'cards.json'
DEFAULT_OUT = ROOT / 'artifacts' / 'sim' / 'choice-family-20261008'

# C1 的 25 张（task-6 族归属；输入漂移立刻失败）
C1_EXPECTED = (
    '120mm_m1_gun', '5th_rangers', 'air_power', 'allied_research_effort', 'barrage',
    'carrier_cover', 'compromise', 'escort_group', 'form_battle_line', 'hidden_plans',
    'magic', 'men_of_steel', 'naval_battle', 'plan_d', 'planned_attack', 'rationing',
    'red_dawn', 'refit', 'shock_tactics', 'sortie', 'spars', 'strafing',
    'strategic_focus', 'supply_priorities', 'us_weather_bureau',
)

VERDICT_SERVABLE = 'servable'          # 整条可规划（每一支都能映射）
VERDICT_REFUSED = 'refused'            # 至少一支不可映射 → 整条 None

MAPPED_BY = ('plan_body', 'choice_anchor')
GAP_KINDS = ('needs_anchor_shape', 'needs_basis', 'needs_primitive', 'needs_splitter',
             'cross_branch_reference', 'random_unmodelled', 'ir_mode_gap')
# 卡级结论：只差接线 vs 缺机制/缺依据
CARD_GAP_LABELS = {
    'none': '整条可规划（只差接线）',
    'anchor_only': '只差接线（缺的是锚定／形状／词表条目，原语已在）',
    'splitter_only': '只差拆分规则（展开后每支都能映射，实测见 expansion）',
    'primitive': '缺机制（有支没有对应原语）',
    'basis': '缺依据（目标／筛选／作用域口径未写明）',
    'cross_ref': '缺机制（跨支指代未建模）',
    'random': '缺机制（随机未建模）',
    'ir_mode': '缺机制（抉择 IR 模式缺口）',
    'nested': '缺机制（嵌套「或」：3 支以上且「或」多于分支边界，需要拆分口径）',
    'tail': '缺机制（抉择句之外还有未建模句）',
    'mixed': '缺机制/缺依据（多种缺口并存）',
}

CHOICE_MARKER_RE = re.compile(r'抉择[：:]')
# 悬空／跨支指代：分支以**带符号面板数值**或代词开头 → 它承的是**上一支**的对象
# （注意不能把"1 张“军备”…"这类正常宾语当成跨支指代，所以数字必须带符号）
_CROSS_REF_RE = re.compile(r'^(?:[+-]\d+(?:[+-]\d+)?|其|使其|将其|对其|该|这些|那些|这)')
# 随机与条件（只作提示，不当成映射依据）
_RANDOM_RE = re.compile(r'随机')
_CONDITION_RE = re.compile(r'若|如果|否则')
_IR_MODE_RE = re.compile(r'两项都触发|都触发|各触发一次|均触发')
# 行动动词（用于"共享尾部"展开提案的切口。**只收真正的动作词**：将/使/对是介词，
# 收进来会让"两个完整分支"（如「使 1 个友方单位获得动员 或 将 1 张“攻击”加入手牌」）
# 被误判成"共享尾部"）
_ACTION_VERBS = ('完全修复', '造成', '获得', '消灭', '压制', '抽取', '抽', '加入', '洗入',
                 '移至', '修复', '揭示', '控制', '开发', '发现')
# 效果级连接（分支里出现它却只编译出单个模板 → 可能**丢了前半句**，必须报警）
_EFFECT_CONJ_RE = re.compile(r'[，。]|并|且')
_PREPOSITIONS = ('将', '对', '使')


def _effect_lang():
    import effect_lang
    return effect_lang


def _event_program():
    import event_program
    return event_program


def _effects_choice():
    import effects_choice
    return effects_choice


def _locate(relpath, needle):
    """（文件，片段）→ `文件:行`；先按仓库根找，再按 tools/sim 找。结果缓存。"""
    cache = _locate.__dict__.setdefault('_cache', {})
    key = (relpath, needle)
    if key in cache:
        return cache[key]
    for base in (ROOT, SIM):
        path = base / relpath
        if not path.exists():
            continue
        try:
            for index, line in enumerate(path.read_text(encoding='utf-8').split('\n'), 1):
                if needle in line:
                    cache[key] = '%s:%d' % (str(path.relative_to(ROOT)).replace('\\', '/'), index)
                    return cache[key]
        except OSError:
            continue
    cache[key] = '%s:?' % relpath
    return cache[key]


# ── 只读读数（每条都带现场证据）────────────────────────────────────────────
def _compile(sentence):
    """现场编译读数：返回 {sentence, compiled_as}（只作诊断，不作为映射依据）。"""
    try:
        compiled = _effect_lang().compile_effect(sentence)
    except Exception as exc:                                     # noqa: BLE001
        return {'sentence': sentence, 'compiled_as': 'ERROR:%r' % exc}
    return {'sentence': sentence, 'compiled_as': compiled['name'] if compiled else None}


def _probe(*sentences):
    return [_compile(sentence) for sentence in sentences]


def split_choice(text):
    """返回 (prefix, body)：`抉择：` 之前的文本与之后的第一句。无标记返回 (None, None)。"""
    match = CHOICE_MARKER_RE.search(text or '')
    if not match:
        return None, None
    prefix = text[:match.start()].strip()
    body = text[match.end():].strip()
    return prefix, body


def choice_sentence(body):
    """把抉择句与后续句子分开：返回 (抉择句, tail)。"""
    idx = (body or '').find('。')
    if idx < 0:
        return (body or '').strip(), ''
    return body[:idx + 1].strip(), body[idx + 1:].strip()


def split_branches(sentence):
    """按抉择层的同一份正则拆支（顶层「或」）。返回 parts（不含空段）。"""
    parts = _effects_choice().CHOICE_SPLIT_RE.split((sentence or '').rstrip('。'))
    return [part.strip() for part in parts if part.strip()]


def map_branch(part):
    """一支正文 → (mapped_by, steps) 或 (None, None)。阶梯见模块 docstring。"""
    plan_body = getattr(_event_program(), 'plan_body', None)
    if plan_body is not None:
        steps = plan_body(part)
        if steps:
            return 'plan_body', [{'template': item[0], 'clause': item[1], 'binding': item[2]}
                                 for item in steps]
    try:
        built = _effects_choice()._compile_one_choice_branch(part)
    except Exception:                                            # noqa: BLE001
        built = None
    if built:
        name = built.get('name')
        if name == 'composite_branch':
            name = 'composite:' + ','.join(built.get('parts') or [])
        return 'choice_anchor', [{'template': name, 'clause': part, 'binding': None}]
    return None, None


# ── 近失规则：原语在、只差锚定/形状/词表（**必须附实测读数**）───────────────
NEAR_MISS_RULES = (
    ('type_limited_destroy',
     re.compile(r'^消灭 ?1 ?个(?P<what>[^，。]{1,8})$'),
     'needs_anchor_shape',
     '「消灭 1 个<兵种>」缺锚定形状：destroy_by_filter 只吃限定词（花费/攻防/受伤…），'
     '不吃兵种/阵营；消灭的**原语**（限定消灭）已在',
     ('消灭 1 个敌方单位。', '消灭 1 个坦克。')),
    ('self_action_cost_zero',
     re.compile(r'^使本单位的行动花费为 ?0$'),
     'needs_anchor_shape',
     '「使**本单位**的行动花费为 0」缺锚定：set_cost_zero 只吃「使 1 个单位的行动花费为 0」',
     ('使 1 个单位的行动花费为 0。', '使本单位的行动花费为 0。')),
    ('keyword_word_missing',
     re.compile(r'^(?:使 ?1 ?个[^，。]{0,8}获得|使其获得|获得)(?P<kw>动员|冲击|情报|协力|流亡|山地|隐秘)'),
     'needs_anchor_shape',
     '授予词条的原语在（grant_keyword），但它的词表只有 闪击/守护/烟幕/伏击/狂热；'
     'keywords.KEYWORD_NAMES 里有的 动员/冲击/… 没进模板词表',
     ('使 1 个陆军获得闪击。', '使其获得动员。')),
    ('aoe_all_units_wording',
     re.compile(r'^对所有单位造成 ?\d+ ?点伤害$'),
     'needs_anchor_shape',
     '「对所有**单位**造成 N 点伤害」缺作用域同义写法：aoe_damage_all 只吃「对所有敌方单位…」；'
     '按既有口径"无阵营词＝双方"（destroy_all_filtered 同读法）',
     ('对所有敌方单位造成 1 点伤害。', '对所有单位造成 1 点伤害。')),
    ('repair_all_units',
     re.compile(r'^完全修复所有单位$'),
     'needs_anchor_shape',
     'heal_or_repair 已能编译本句，只是不在抉择锚定表/正文形状表里 → 缺一条锚定条目',
     ('完全修复所有单位。',)),
    ('defense_delta_single_value',
     re.compile(r'^获得 ?\+\d+ ?防御力$'),
     'needs_anchor_shape',
     '「获得 +N 防御力」（单数值）缺锚定：defense_delta 吃「使 1 个<过滤>获得 +N 防御力」',
     ('使 1 个单位获得 +2 防御力。', '获得 +2 防御力。')),
    ('named_shuffle_into_deck',
     re.compile(r'^将 ?1 ?张[“"][^”"]+[”"]洗入卡组$'),
     'needs_anchor_shape',
     'shuffle_named_into_deck 已能编译该形状，只是不在两张形状表里 → 缺一条锚定条目',
     ('将 1 张“原料”洗入卡组。',)),
    ('suppress_frontline',
     re.compile(r'^压制前线所有单位$'),
     'needs_basis',
     '群体压制原语在（suppress_all_typed），但它**要求阵营词**且没有阵线作用域；'
     '「前线所有单位」既没阵营也没说清哪一方 → 口径未写明，不猜',
     ('压制所有敌方单位。', '压制前线所有单位。')),
    ('named_family_draw',
     re.compile(r'^抽 ?1 ?张(?P<name>[^，。]{1,6})$'),
     'needs_basis',
     '按**卡名前缀**抽牌（"喷火"命中卡池 喷火 Mk Ia/II/IIa/V/V PL/USAAF 喷火 IX 等 6 个卡号）：'
     '卡名族过滤器未建模，不猜指哪一张',
     ('抽 1 张隐蔽单位。',)),
    ('untargeted_damage',
     re.compile(r'^造成 ?\d+ ?点伤害$'),
     'needs_basis',
     '「造成 N 点伤害」**没写对象**：伤害目标未写明，不能按"对敌方总部/对某单位"猜',
     ('造成 2 点伤害。',)),
    ('untargeted_damage_then_more',
     re.compile(r'^造成 ?\d+ ?点伤害并'),
     'needs_basis',
     '「造成 N 点伤害并将…」：前半段没有可解释形状（伤害未写对象），后半段能编译 → '
     '只编译后半段就是**半编译**，必须整支拒绝',
     ('造成 2 点伤害。', '将 1 张“计划”加入手中。')),
    ('bare_keyword_word',
     re.compile(r'^(闪击|守护|烟幕|伏击|狂热|动员|冲击|情报|协力|流亡|山地)$'),
     'needs_anchor_shape',
     '裸词条支：动词写在**上一支**（共享动词），且该词条不在 grant_keyword 的词表里；'
     '需要拆分规则补上动词 + 词表加条目',
     ('使 1 个陆军获得闪击。', '使其获得动员。')),
    ('damage_typed_single',
     re.compile(r'^对 ?1 ?个(?P<what>[^，。]{1,6})造成 ?\d+ ?点伤害$'),
     'needs_anchor_shape',
     '「对 1 个<兵种>造成 N 点伤害」缺锚定：damage_any_unit 吃「对 1 个敌方目标造成…」，'
     '兵种限定写法没有条目',
     ('对 1 个敌方目标造成 2 点伤害。', '对 1 个陆军造成 2 点伤害。')),
)

# 无原语／语义缺口（按牌文关键词判定；每条都注明缺什么）
MECHANISM_RULES = (
    (re.compile(r'移至前线'), 'needs_primitive', '「移至前线」＝区变更效果，现无对应效果原语（movement 只处理行动合法性）'),
    (re.compile(r'预报'), 'needs_primitive', '「预报」未建模（trigger_families 判 forecast：既无触发点也无效果含义依据）'),
    (re.compile(r'揭示'), 'needs_primitive', '「揭示」未建模（隐蔽状态的揭示动作无原语）'),
    (re.compile(r'双方进行两次'), 'needs_primitive', '「双方进行两次」＝重复结算/相位控制，无原语'),
    (re.compile(r'失去[^，。]{0,12}(守护|烟幕|亡计|冲击|伏击|重甲|闪击|协力)'), 'needs_primitive',
     '「失去 <词条>」无原语（失去词条的写点分散，见 K1 族）'),
    (re.compile(r'手牌失去'), 'needs_primitive', '「手牌失去 <词条>」＝手牌范围词条写点未建模'),
    (re.compile(r'获得 ?\+?\d* ?重甲'), 'needs_primitive', '群体授予「重甲」无原语（grant_keyword 只做单体、且词表无重甲）'),
    (re.compile(r'本回合具有 ?\+?\d+ ?攻击力'), 'needs_primitive', '群体**临时**攻击力光环无原语（T7 光环无时长）'),
    (re.compile(r'本回合，?使所有敌方单位具有 ?[-−]\d+ ?攻击力'), 'needs_primitive',
     '群体**临时**减益无原语（临时修正只覆盖单体 temporary_buff）'),
    (re.compile(r'对 ?1 ?个单位和'), 'needs_basis', '混合对象（单位＋总部）未建模：只结算一半会漏（task-3 MIXED_OBJECT 同结论）'),
    (re.compile(r'奇数花费|偶数花费'), 'needs_basis', '「奇数/偶数花费」筛选依据未建模（花费奇偶口径）'),
    (re.compile(r'随机将'), 'needs_primitive', '「随机将…加入手牌」：随机＋筛选（含嵌套「或」）未建模'),
    (re.compile(r'抽 ?1 ?张隐蔽单位'), 'needs_basis', '「隐蔽」是词条属性（keywords: covert），不是兵种/阵营筛选词 → 属性筛选口径未建模'),
)


def _half_compile_warning(part):
    """该支是否"能编译出某个模板、但支里还有别的东西"→ 半编译风险（必须报警，不得当映射）。"""
    compiled_as = _compile(part)['compiled_as']
    if not compiled_as:
        return None
    if _EFFECT_CONJ_RE.search(part or ''):
        return {'compiled_as': compiled_as,
                'warning': '该支整段能编译出 `%s`，但支内含"，/并/且"：单模板可能只解释了一部分'
                           '（例如丢掉前半句），**不得当作映射依据**（本规划器已按不可映射处理）'
                           % compiled_as}
    return None


def classify_branch_failure(part):
    """一支正文不可映射时：给 gap_kind／needs／实测证据。"""
    warning = _half_compile_warning(part)
    # ① 跨支指代/悬空片段
    if _CROSS_REF_RE.match(part or ''):
        return {'gap_kind': 'cross_branch_reference',
                'needs': '该支以代词/带符号面板数值开头，指代**上一支**的对象（跨支绑定未建模）',
                'evidence': {'branch_text': part, 'half_compile': warning,
                             'note': '分支之间共享对象（如"使其获得冲击"中的"其"）需要 IR 支持跨支引用'}}
    # ② 随机
    if _RANDOM_RE.search(part or ''):
        return {'gap_kind': 'random_unmodelled',
                'needs': '随机取目标/取值未建模（randomness 只有 shuffle/pick/choose）',
                'evidence': {'branch_text': part, 'half_compile': warning}}
    # ③ 近失规则（原语在，只差锚定；每条附现场编译读数）
    for _name, pattern, gap_kind, needs, probes in NEAR_MISS_RULES:
        if pattern.match(part or ''):
            readings = _probe(*probes)
            evidence = {'branch_text': part, 'near_miss_readings': readings,
                        'half_compile': warning}
            probe_sentence = probes[0] if probes else None
            if probe_sentence:
                for extra in _extra_evidence(part, probe_sentence):
                    evidence.update(extra)
            return {'gap_kind': gap_kind, 'needs': needs, 'evidence': evidence}
    # ④ 无原语/语义缺口
    for pattern, gap_kind, needs in MECHANISM_RULES:
        if pattern.search(part or ''):
            return {'gap_kind': gap_kind, 'needs': needs,
                    'evidence': {'branch_text': part, 'partial_template': _compile(part)['compiled_as'],
                                 'half_compile': warning}}
    # ⑤ 兜底：说不清就不猜
    return {'gap_kind': 'needs_primitive',
            'needs': '没有匹配的既有形状/原语，且不属已登记的缺口类别 → 按"未建模"处理（不猜）',
            'evidence': {'branch_text': part, 'partial_template': _compile(part)['compiled_as'],
                         'half_compile': warning}}


def _extra_evidence(part, probe_sentence):
    """某些近失规则要额外**实测**证据（目前只有"按卡名抽牌"要查卡池名字族）。"""
    out = []
    if probe_sentence.startswith('抽 1 张隐蔽单位'):
        name = part.replace('抽 1 张', '').strip()
        names = _name_family(name)
        if names is not None:
            out.append({'pool_names_matching': names[:8], 'pool_name_hits': len(names)})
    return out


def _name_family(prefix):
    """卡池里名字**以该前缀开头**的有几张（按卡名前缀抽牌的依据缺口，可实测）。

    取不到卡池（`facts.CardFacts` 不可用）时返回 None，不编造。
    """
    cache = _name_family.__dict__.setdefault('_cache', {})
    if prefix in cache:
        return cache[prefix]
    try:
        from facts import CardFacts
        facts = _name_family.__dict__.setdefault('_facts', CardFacts())
        names = [row.get('name') or '' for row in facts.catalog.cards.values()]
        hits = sorted({name for name in names if name.startswith(prefix)})
    except Exception:                                            # noqa: BLE001
        hits = None
    cache[prefix] = hits
    return hits


# ── 共享尾部展开提案（只做实测，不让 plan() 产出计划）──────────────────────
def _expansion_explainer(candidate):
    """展开提案专用解释器：**单一简单子句**（无，。并且）时接受 `compile_effect` 的命中。

    为什么只在展开提案里放宽：`compile_effect` 多数模板是 `re.search`，遇到"，/并"会把
    多件事只编译一半。这里先要求候选**没有**效果级连接词，再要求恰好一个模板命中，
    于是"半编译"不可能混进来；返回值仍带 `compiled_as` 供 Lead 复核。
    """
    if _EFFECT_CONJ_RE.search(candidate or ''):
        return None
    compiled_as = _compile(candidate)['compiled_as']
    return compiled_as


def propose_expansion(parts):
    """顶层「或」落在限定词/宾语内部时，实测"共享尾部"展开能否让每支都可映射。

    适用条件（全部机械可测，避免把两个**完整**分支误判成共享尾部）：
      · 除最后一段外，每段都**不含行动动词**且长度 ≤ 14（纯限定词/宾语片段）；
      · **最后一段本身不可映射**（它若已能被抉择层/正文形状表解释，那"或"就是真分支边界）；
      · 最后一段里最早出现的行动动词位置 > 0（后面确实带共享尾部）。
    展开规则：其余各段 + 尾部；若首段带介词而尾部片段不带，补上该介词。
    返回 {'applicable','tail','branches','verified','readings'}；`verified=True` 表示
    **每一支**展开后都能被现场实现解释（此时只差 Lead 加一条拆分规则，不需要新原语）。
    """
    if len(parts) < 2:
        return {'applicable': False, 'reason': '少于两支'}
    if map_branch(parts[-1])[0] is not None:
        return {'applicable': False,
                'reason': '最后一段本身已可映射 → 顶层「或」是真实分支边界，不需要展开'}
    for part in parts[:-1]:
        if any(verb in part for verb in _ACTION_VERBS) or len(part) > 14:
            return {'applicable': False,
                    'reason': '前面的段自带行动动词或过长（＝两个完整分支，不是共享尾部）'}
    last = parts[-1]
    cut = None
    for verb in _ACTION_VERBS:
        idx = last.find(verb)
        if idx > 0:
            cut = idx if cut is None else min(cut, idx)
    if cut is None:
        return {'applicable': False, 'reason': '最后一段里找不到动作动词切口'}
    tail = last[cut:]
    head = last[:cut]
    prefix = ''
    for prep in _PREPOSITIONS:
        if parts[0].startswith(prep):
            prefix = prep
            break
    candidates = [part + tail for part in parts[:-1]]
    candidates.append((prefix + head + tail) if (prefix and not head.startswith(prefix))
                      else (head + tail))
    readings = []
    for candidate in candidates:
        mapped_by, steps = map_branch(candidate)
        explained_by = mapped_by or _expansion_explainer(candidate)
        readings.append({'branch': candidate,
                         'mapped_by': mapped_by,
                         'explained_by': explained_by,
                         'compiled_as': _compile(candidate)['compiled_as'],
                         'steps': [step['template'] for step in steps] if steps else None})
    verified = all(reading['explained_by'] for reading in readings)
    return {'applicable': True, 'tail': tail, 'branches': candidates,
            'verified': verified, 'readings': readings}


# ── 计划与拒绝 ─────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class BranchPlan:
    index: int
    raw: str
    mapped_by: Optional[str]
    steps: Tuple[dict, ...]
    condition: Optional[str]
    cross_ref: bool
    failure: Optional[dict]

    def as_dict(self):
        data = asdict(self)
        data['steps'] = [dict(step) for step in self.steps]
        return data


@dataclass(frozen=True)
class ChoicePlan:
    card_id: Optional[str]
    text: str
    prefix: str
    choice_sentence: str
    tail: str
    branches: Tuple[BranchPlan, ...]
    consumers: Tuple[str, ...]
    notes: Tuple[str, ...]

    def as_dict(self):
        data = asdict(self)
        data['branches'] = [branch.as_dict() for branch in self.branches]
        data['consumers'] = list(self.consumers)
        data['notes'] = list(self.notes)
        return data


@dataclass(frozen=True)
class Refusal:
    card_id: Optional[str]
    text: str
    kind: str
    reason: str
    needs: str
    branch_failures: Tuple[dict, ...] = ()

    def as_dict(self):
        data = asdict(self)
        data['branch_failures'] = [dict(item) for item in self.branch_failures]
        return data


@dataclass(frozen=True)
class Verdict:
    text: str
    card_id: Optional[str] = None
    plan: Optional[ChoicePlan] = None
    refusal: Optional[Refusal] = None

    @property
    def verdict(self):
        return VERDICT_SERVABLE if self.plan is not None else VERDICT_REFUSED


CHOICE_CONSUMERS = (
    'effects_choice.py:_compile_choice_branches（顶层「或」拆分；本模块用同一份 CHOICE_SPLIT_RE）',
    'effects_choice.py:_choice_branch_table（分支锚定表；新增一支＝加一条 fullmatch 条目）',
    'effect_registry.build(name, …)（分支按名字调用既有模板；本模块不新增模板）',
    'event_program.py:plan_body / BODY_SHAPES（正文形状表，逐子句 fullmatch）',
)


# goal 第 16 批：筛选词抉择的形状（与 `effects_choice` 的精确形状同一份写法）
FILTER_CHOICE_RE = re.compile(
    r'对所有(陆军|空军|步兵|坦克|炮兵|战斗机|轰炸机) *(?:或|或者) *'
    r'(陆军|空军|步兵|坦克|炮兵|战斗机|轰炸机)造成 *(\d+) *点伤害。?')


def runtime_choice_branches(text):
    """运行时能否把整张牌服务成"两支都非空的 `choice`"（goal 第 17 批）。

    为什么要问运行时：`effects_choice` 除锚定表外还实现了**共享尾部展开**（`120mm_m1_gun`／
    `escort_group`）。本尺若只按自己的通用拆分判定，就会出现「运行时能执行、尺子说缺机制」的口径差。
    返回分支模板名列表（不可服务时 None）。
    """
    try:
        import effect_lang
        compiled = effect_lang.compile_effect(text)
    except Exception:                                     # noqa: BLE001
        return None
    if not compiled or compiled.get('name') != 'choice' or compiled.get('partial'):
        return None
    branches = compiled.get('branches') or []
    if len(branches) < 2 or any(not item for item in branches):
        return None
    return [item.get('name') for item in branches]


def evaluate(text, card_id=None):
    """牌文 → Verdict。任一支不可映射／带未建模 tail → 整条 None（拒绝）。"""
    text = (text or '').strip()
    prefix, body = split_choice(text)
    if body is None:
        return Verdict(text, card_id, None, Refusal(
            card_id, text, 'no_choice_marker', '牌文里没有「抉择：」标记',
            '不是抉择卡，或标记写法未覆盖（no_choice_marker）'))
    sentence, tail = choice_sentence(body)
    # goal 第 16 批（2026-10-16）：**筛选词抉择**——「对所有 A 或 B 造成 N 点伤害。」里的「或」
    # 落在兵种筛选里，不是两支残缺分支；运行时（`effects_choice._choice`）已按"同模板＋两种筛选"
    # 精确翻译，这里用**同一条形状**把两支还原成完整句，再交给常规映射（消除尺子/运行时的口径差）。
    filter_choice = FILTER_CHOICE_RE.fullmatch(sentence.strip())
    if filter_choice:
        parts = ['对所有%s造成 %s 点伤害' % (filter_choice.group(1), filter_choice.group(3)),
                 '对所有%s造成 %s 点伤害' % (filter_choice.group(2), filter_choice.group(3))]
    else:
        parts = split_branches(sentence)
    if len(parts) < 2:
        return Verdict(text, card_id, None, Refusal(
            card_id, text, 'not_two_branches',
            '按顶层「或」只拆出 %d 支（<2）' % len(parts),
            '要么不是二选一，要么「或」落在限定词/宾语内部（需要拆分规则）'))
    branches = []
    failures = []
    expansion = propose_expansion(parts)
    for index, part in enumerate(parts):
        mapped_by, steps = map_branch(part)
        condition = part if _CONDITION_RE.search(part) else None
        failure = None
        if mapped_by is None:
            runtime_branches = runtime_choice_branches(text)
            if runtime_branches:
                # goal 第 17 批：运行时已服务（共享尾部展开等）⇒ 本尺不得再报缺口
                mapped_by = 'shared_tail_expansion'
                steps = [{'template': name} for name in runtime_branches]
                branches.append(BranchPlan(index, part, mapped_by, tuple(steps),
                                           None, False, None))
                continue
            failure = classify_branch_failure(part)
            if expansion.get('verified'):
                # 顶层「或」落在限定词/宾语内部，且展开后每支都能被现场实现解释：
                # 这一支缺的是**拆分规则**，不是原语；原始归因留在 fallback_gap_kind 里
                failure = {
                    'gap_kind': 'needs_splitter',
                    'needs': '顶层「或」落在限定词/宾语内部：共享尾部=%r，展开提案已验证'
                             '（每支都能被现场实现解释）→ 只差 Lead 在 effects_choice 加拆分规则'
                             % expansion['tail'],
                    'evidence': {'branch_text': part, 'expansion': expansion,
                                 'fallback_gap_kind': failure['gap_kind'],
                                 'fallback_evidence': failure.get('evidence')},
                }
            failures.append({'index': index, 'raw': part, **failure})
        cross_ref = bool(index > 0 and _CROSS_REF_RE.match(part or ''))
        if cross_ref and mapped_by is not None:
            # 形状能映射，但这一支的对象要指代**上一支**：抉择 IR 只传 choice/target，
            # 跨支绑定未建模 → 仍有硬缺口（不因为"能编译"就当可用）
            failures.append({'index': index, 'raw': part,
                             'gap_kind': 'cross_branch_reference',
                             'needs': '该支可以映射，但以代词/带符号面板数值开头，'
                                      '对象要指代**上一支**（跨支绑定未建模）',
                             'evidence': {'branch_text': part,
                                          'mapped_by': mapped_by,
                                          'note': '形状可用、语义依赖未建模 → 不产出计划'}})
        branches.append(BranchPlan(index, part, mapped_by, tuple(steps or ()), condition,
                                   cross_ref, failure))
    notes = []
    tail_mapped = True
    if tail:
        tail_mapped, _tail_steps = map_branch(tail)
        if _IR_MODE_RE.search(tail):
            failures.append({'index': -1, 'raw': tail, 'gap_kind': 'ir_mode_gap',
                             'needs': '抉择句之外还有「%s」：抉择 IR 只支持显式选一支，'
                                      '"两项都触发"模式未建模' % tail,
                             'evidence': {'tail': tail}})
        elif not tail_mapped:
            failures.append({'index': -1, 'raw': tail, 'gap_kind': 'needs_primitive',
                             'needs': '抉择句之外的句子无法映射（tail）',
                             'evidence': {'tail': tail, 'partial_template': _compile(tail)['compiled_as']}})
    if expansion.get('applicable'):
        notes.append('顶层「或」疑似落在限定词/宾语内部：共享尾部=%r，展开实测 verified=%s'
                     % (expansion['tail'], expansion['verified']))
    if failures:
        kinds = [item['gap_kind'] for item in failures]
        primary = kinds[0] if len(set(kinds)) == 1 else 'mixed'
        return Verdict(text, card_id, None, Refusal(
            card_id, text, primary,
            '不可映射的分支 %d 支／tail 问题 %d 个：%s'
            % (len([f for f in failures if f['index'] >= 0]),
               len([f for f in failures if f['index'] < 0]),
               '；'.join('b%d(%s)' % (f['index'], f['gap_kind']) for f in failures)),
            '；'.join(dict.fromkeys(f['needs'] for f in failures)),
            tuple(failures)))
    return Verdict(text, card_id, ChoicePlan(
        card_id, text, prefix, sentence, tail, tuple(branches), CHOICE_CONSUMERS,
        tuple(notes)))


def plan(text, card_id=None):
    """整条可规划 → `ChoicePlan`；任一支不可映射 → **None**。"""
    return evaluate(text, card_id).plan


def explain(text, card_id=None):
    verdict = evaluate(text, card_id)
    return {'verdict': verdict.verdict,
            'plan': verdict.plan.as_dict() if verdict.plan else None,
            'refusal': verdict.refusal.as_dict() if verdict.refusal else None}


# ── 逐卡清单 ───────────────────────────────────────────────────────────────
def load_c1_cards(clusters_path=DEFAULT_CLUSTERS):
    raw = pathlib.Path(clusters_path).read_bytes()
    payload = json.loads(raw.decode('utf-8'))
    rows = [row for row in payload['cards'] if row.get('family') == 'C1']
    ids = tuple(sorted(row['card_id'] for row in rows))
    if ids != tuple(sorted(C1_EXPECTED)):
        raise SystemExit('C1 归属与期望不一致：%s' % (sorted(set(ids) ^ set(C1_EXPECTED)),))
    return rows, hashlib.sha256(raw).hexdigest()


def or_disjunction_stats(text, parts):
    """实测「或」的分布：总数、分支边界数、以及是否**嵌套**。

    `nested` 的判据（可测）：拆出 3 段以上，且**中间段**里有不含行动动词的段
    （＝那两个「或」落在同一个名词短语内部，例：`...的美国或英国指令 或 单位加入手牌`）。
    """
    or_count = len(re.findall(r'或', text or ''))
    middle = parts[1:-1]
    nested = len(parts) > 2 and any(not any(verb in part for verb in _ACTION_VERBS)
                                    for part in middle)
    return {'or_count': or_count, 'branch_boundaries': max(len(parts) - 1, 0),
            'nested': nested}


def card_gap_label(verdict, nested=False):
    """卡级结论：只差接线（anchor_only／splitter_only） vs 缺机制·缺依据。"""
    if verdict.plan is not None:
        return 'none'
    failures = list(verdict.refusal.branch_failures)
    if not failures:
        return 'mixed'
    branch_failures = [item for item in failures if item['index'] >= 0]
    tail_failures = [item for item in failures if item['index'] < 0]
    if nested:
        return 'nested'
    if tail_failures:
        return ('ir_mode' if any(item['gap_kind'] == 'ir_mode_gap' for item in tail_failures)
                else 'tail')
    kinds = {item['gap_kind'] for item in branch_failures}
    if kinds == {'needs_anchor_shape'}:
        return 'anchor_only'
    if kinds == {'cross_branch_reference'}:
        return 'cross_ref'
    if kinds == {'random_unmodelled'}:
        return 'random'
    if kinds == {'needs_basis'}:
        return 'basis'
    if kinds == {'needs_primitive'}:
        return 'primitive'
    if kinds == {'ir_mode_gap'}:
        return 'ir_mode'
    return 'mixed'


def audit(clusters_path=DEFAULT_CLUSTERS):
    rows, input_sha = load_c1_cards(clusters_path)
    records = []
    for row in sorted(rows, key=lambda item: item['card_id']):
        text = row['text']
        verdict = evaluate(text, row['card_id'])
        prefix, body = split_choice(text)
        sentence, tail = choice_sentence(body or '')
        parts = split_branches(sentence)
        disjunction = or_disjunction_stats(text, parts)
        label = card_gap_label(verdict, nested=disjunction['nested'])
        record = {
            'card_id': row['card_id'],
            'name': row.get('name'),
            'type': row.get('type'),
            'faction': row.get('faction'),
            'text': text,
            'prefix': prefix,
            'choice_sentence': sentence,
            'tail': tail,
            'branch_count': len(parts),
            'disjunction': disjunction,
            'verdict': verdict.verdict,
            'gap_label': label,
            'gap_label_text': CARD_GAP_LABELS[label],
        }
        if verdict.plan:
            record['plan'] = verdict.plan.as_dict()
            record['branches'] = [branch.as_dict() for branch in verdict.plan.branches]
            record['refusal'] = None
        else:
            record['plan'] = None
            record['refusal'] = verdict.refusal.as_dict()
            failures = verdict.refusal.branch_failures
            record['branches'] = [
                {'index': index, 'raw': part,
                 'mapped_by': map_branch(part)[0],
                 'cross_ref': bool(index > 0 and _CROSS_REF_RE.match(part or '')),
                 'failure': next((f for f in failures if f['index'] == index), None)}
                for index, part in enumerate(parts)]
        expansion = propose_expansion(parts)
        record['expansion'] = expansion if expansion.get('applicable') else None
        # goal 第 17 批：运行时**已实现**共享尾部展开 ⇒ 已服务（plan 非空）的卡不得再贴"只差拆分规则"；
        # 仍拒绝且展开已验证的，才保留该标签（＝本尺侧待补）。
        if (expansion.get('applicable') and expansion.get('verified')
                and not verdict.plan):
            record['gap_label'] = 'splitter_only'
            record['gap_label_text'] = CARD_GAP_LABELS['splitter_only']
        records.append(record)
    summary = _summary(records, input_sha, clusters_path)
    return records, summary


def _summary(records, input_sha, clusters_path):
    labels = {}
    gap_kinds = {}
    for record in records:
        labels[record['gap_label']] = labels.get(record['gap_label'], 0) + 1
        for failure in (record.get('refusal') or {}).get('branch_failures', []):
            kind = failure['gap_kind']
            gap_kinds[kind] = gap_kinds.get(kind, 0) + 1
    return {
        'cards': len(records),
        'servable': sum(1 for record in records if record['verdict'] == VERDICT_SERVABLE),
        'refused': sum(1 for record in records if record['verdict'] == VERDICT_REFUSED),
        'branch_total': sum(record['branch_count'] for record in records),
        'unmapped_branches': sum(1 for record in records for branch in record['branches']
                                 if branch.get('mapped_by') is None),
        'gap_label_counts': dict(sorted(labels.items())),
        'gap_kind_counts': dict(sorted(gap_kinds.items())),
        'wiring_only_cards': [record['card_id'] for record in records
                              if record['gap_label'] in ('none', 'anchor_only', 'splitter_only')],
        'must_refuse_cards': [record['card_id'] for record in records
                              if record['gap_label'] not in ('none', 'anchor_only',
                                                             'splitter_only')],
        'input': {'path': str(pathlib.Path(clusters_path).relative_to(ROOT)).replace('\\', '/'),
                  'sha256': input_sha},
    }


def canonical_json(data):
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=False) + '\n'


def render_readme(summary, records):
    lines = []
    add = lines.append
    add('# 抉择分支族（C1，25 张）规划器与逐卡清单')
    add('')
    add('本目录由 `tools/sim/choice_program.py` 生成（**只规划、不接线**）。'
        '分支正文优先复用 `event_program.plan_body`；`plan_body` 不通时用抉择层自己的 '
        '`effects_choice._compile_one_choice_branch`；**任一支都不可映射 → 整条 None**。'
        '`effect_lang.compile_effect` 只作诊断读数（它是 `re.search`，会把"抽 1 张牌并将…"'
        '编译成只加牌、丢掉抽牌，不能当映射依据）。')
    add('')
    add('## 复跑')
    add('')
    add('```')
    add('python -X utf8 tools/sim/choice_program.py --write       # 重建 inventory.json 与 README.md')
    add('python -X utf8 tools/sim/test_sim_choice_program.py     # 形状/拒绝/分支数断言')
    add('```')
    add('')
    add('## 读数')
    add('')
    add('- 输入：`%s`（sha256 `%s…`）' % (summary['input']['path'], summary['input']['sha256'][:16]))
    add('- 逐卡 %d｜支总数 %d｜**不可映射支 %d**' % (summary['cards'], summary['branch_total'],
                                                    summary['unmapped_branches']))
    add('- **整条可规划 %d 张**（严格口径：每一支都能映射）；拒绝 %d 张'
        % (summary['servable'], summary['refused']))
    add('- 只差接线（原语已在／只差拆分规则）**%d 张**：%s'
        % (len(summary['wiring_only_cards']), '、'.join(summary['wiring_only_cards']) or '无'))
    add('- 缺机制/缺依据（必须保持拒绝）**%d 张**：%s'
        % (len(summary['must_refuse_cards']), '、'.join(summary['must_refuse_cards']) or '无'))
    add('- 卡级结论分布：`%s`' % json.dumps(summary['gap_label_counts'], ensure_ascii=False))
    add('- 分支级缺口分布：`%s`' % json.dumps(summary['gap_kind_counts'], ensure_ascii=False))
    add('')
    add('## 逐卡清单')
    add('')
    add('| 卡 | 支数 | 结论 | 每支判定 |')
    add('|---|---:|---|---|')
    for record in records:
        cells = []
        for branch in record['branches']:
            mark = branch.get('mapped_by') or ('MISS:%s' % (branch.get('failure') or {}).get('gap_kind'))
            cells.append('b%d=%s' % (branch['index'], mark))
        add('| `%s` | %d | %s | %s |' % (record['card_id'], record['branch_count'],
                                         record['gap_label'], '；'.join(cells)))
    add('')
    add('## 逐张依据与提案')
    for record in records:
        add('### `%s` %s（%s）' % (record['card_id'], record['name'], record['gap_label']))
        add('- 牌文：%s' % record['text'])
        add('- 前缀 `%s`｜抉择句 `%s`｜tail `%s`' % (record['prefix'] or '—',
                                                      record['choice_sentence'], record['tail'] or '—'))
        if record['plan']:
            for branch in record['plan']['branches']:
                add('- b%d「%s」→ `%s` steps=%s'
                    % (branch['index'], branch['raw'], branch['mapped_by'],
                       [step['template'] for step in branch['steps']]))
            continue
        for branch in record['branches']:
            failure = branch.get('failure')
            if branch.get('mapped_by'):
                add('- b%d「%s」→ 已映射（`%s`）' % (branch['index'], branch['raw'],
                                                     branch['mapped_by']))
                continue
            add('- b%d「%s」→ **不可映射** `%s`：%s'
                % (branch['index'], branch['raw'], failure['gap_kind'], failure['needs']))
            readings = (failure.get('evidence') or {}).get('near_miss_readings')
            for reading in readings or []:
                add('    - 实测：`%s` → %s' % (reading['sentence'], reading['compiled_as']))
        if record.get('expansion'):
            add('- **共享尾部展开提案**（只做实测；要 Lead 加拆分规则才会生效）：tail=`%s`，'
                'verified=%s' % (record['expansion']['tail'], record['expansion']['verified']))
            for reading in record['expansion']['readings']:
                add('    - `%s` → %s' % (reading['branch'], reading['mapped_by'] or reading['compiled_as']))
        add('')
    add('## 接线点建议（`plan.example` 用现场定位，行号会随源码漂移）')
    add('')
    for consumer in CHOICE_CONSUMERS:
        add('- %s' % consumer)
    add('- 定位读数：%s；%s' % (_locate('effects_choice.py', 'def _compile_choice_branches'),
                                _locate('effects_choice.py', 'def _choice_branch_table')))
    add('')
    add('## 限制（未宣称）')
    add('')
    add('- 规划器**不接线**：`plan` 只说明"每支落到哪些既有步骤、缺什么"，不代表效果可执行；'
        '执行验证由接线后的 `tools/sim/` 套件承担。')
    add('- 严格口径下**整条可规划 = 0 张**：25 张每张都至少有一支现有实现映射不了；'
        '本清单的价值在于把"缺的是哪一支、缺锚定还是缺原语"逐支写清。')
    add('- 共享尾部展开只是**实测提案**（`expansion.verified` 表示展开后每支都能映射）；'
        '`plan()` 不会据此产出计划，拆分规则由 Lead 在 `effects_choice` 里加。')
    add('- `officially_verified=false`：本产物不含客户端行为依据。')
    add('')
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description='抉择分支族（C1）规划器与逐卡清单（只规划，不接线）')
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--clusters', default=str(DEFAULT_CLUSTERS))
    parser.add_argument('--out-dir', default=None)
    args = parser.parse_args()

    records, summary = audit(args.clusters)
    print('C1 逐卡 %d｜支总数 %d｜不可映射支 %d' % (summary['cards'], summary['branch_total'],
                                                    summary['unmapped_branches']))
    print('整条可规划 %d｜拒绝 %d' % (summary['servable'], summary['refused']))
    print('卡级结论：%s' % json.dumps(summary['gap_label_counts'], ensure_ascii=False))
    print('分支缺口：%s' % json.dumps(summary['gap_kind_counts'], ensure_ascii=False))
    print('只差接线：%s' % ('、'.join(summary['wiring_only_cards']) or '无'))
    if args.write:
        out_dir = pathlib.Path(args.out_dir) if args.out_dir else DEFAULT_OUT
        out_dir.mkdir(parents=True, exist_ok=True)
        payload = canonical_json({
            'item': 'ITEM-0091',
            'scope': 'C1 抉择分支族（25 张）规划器逐卡清单（只规划，不接线）',
            'generated_by': 'tools/sim/choice_program.py',
            'gap_kinds': list(GAP_KINDS),
            'card_gap_labels': CARD_GAP_LABELS,
            'summary': summary,
            'cards': records,
        })
        (out_dir / 'inventory.json').write_text(payload, encoding='utf-8', newline='\n')
        (out_dir / 'README.md').write_text(render_readme(summary, records),
                                           encoding='utf-8', newline='\n')
        print('已写 %s（inventory.json %d 字节）' % (out_dir, len(payload.encode('utf-8'))))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
