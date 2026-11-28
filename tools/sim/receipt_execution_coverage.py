import pathlib
"""第二把尺：`execution_coverage` —— 编译命中的卡里，**真正接上线的**有多少。

为什么需要（ITEM-0091 第四十七批，所有者要求提速但不降质）：
  编译指标（effect-coverage）只回答"牌文能不能编译"。本会话已抓到四起"编译命中但完全不可执行"
  的欠账：攻击方被动只登记不消费、Hq 事件缺失、`unit_specs` 只读 spec 导致两个被动拿了规格也无效、
  `develop_counted` 编译命中但两条真实牌的执行**都是显式拒绝**。
  没有这把尺，投入会花在虚增上。

判定口径（自动派生，**不靠人工白名单**）：
  · **触发接线**：模板若被 `card_rules.rules_for_variant()` 里某条规则转发，则在对应事件到达时可执行；
  · **被动接线**：模板名在 `passives.PASSIVE_TEMPLATES` 里 → 战斗/伤害结算时会消费；
  · **光环接线**：模板名在 `auras.AURA_TEMPLATES` 里 → 面板计算时会消费；
  · **打出即结算（口径注记）**：卡的触发依据是「指令/主动」且不属于以上 → 语义上打出时结算。
    **第三十二批已补上引擎路径**（Actions.play_order ＋ order_played 规则）：但**逐卡仍需调用方提供目标/抉择**，故本桶仍不等于「全部可执行」：
    因此本桶的意思是**触发依据已知**，**不等于引擎能执行**——不得当作可执行计数。
    （第三十二批由 Lead 查实并注记；这是本项目第四次同类口径修正。）
  · 其余 complete 卡 → **只编译（缺接线）**，计入 `needs_wiring`（这是要盯住的那个数）。

跑：python -X utf8 tools/sim/receipt_execution_coverage.py [--json 路径]
只读：不写任何文件（除非显式 --json）。
"""
import argparse
import effect_lang as _el
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import card_rules  # noqa: E402
import effect_lang  # noqa: E402
from facts import CardFacts  # noqa: E402


def _wired_maps():
    """从既有机制派生三张接线表（不写第二份真相）。"""
    trigger_wired = set()
    for kind, rules in (card_rules.rules_for_variant() or {}).items():
        for rule in rules:
            trigger_wired.add(type(rule).__name__)
    import passives
    passive_wired = set(getattr(passives, 'PASSIVE_TEMPLATES', ()) or ())
    aura_wired = set()
    try:
        import auras
        aura_wired = set(getattr(auras, 'AURA_TEMPLATES', ()) or ())
    except Exception:                                    # 光环层缺失不致命
        pass
    surcharge_wired = set()
    try:
        import targeting_surcharge
        surcharge_wired = set(
            getattr(targeting_surcharge, 'TARGETING_SURCHARGE_TEMPLATES', ()) or ())
    except Exception:                                    # 指向加费层缺失不致命
        pass
    pincer_wired = set()
    try:
        import pincer_rules
        pincer_wired = set(getattr(pincer_rules, 'PINCER_TEMPLATES', ()) or ())
    except Exception:                                    # 钳击层缺失不致命
        pass
    # 规则类名 → 其转发的模板名：由各规则实现里出现的模板名字符串派生
    return trigger_wired, passive_wired, aura_wired, surcharge_wired, pincer_wired


# ── 卡片规则层（逐卡规则）的接线派生 ─────────────────────────────────────
# 第四十四批引入、第四十五批**移到 `card_rule_layer.py`**：第二把尺与会话守卫（match_session）
# 必须消费**同一个派生源**，否则会出现「第二把尺说已接线、机器会话仍拒绝」的两套口径。
# 这里只做转发，保留原有名字供既有测试与调用方使用。
import card_rule_layer as _crl

CARD_RULE_DISPATCH_SITES = _crl.CARD_RULE_DISPATCH_SITES


def _source(name):
    return _crl._source(name)


# 亡计子句层的**生产派发点**证据（第六批）：牌文只有一条亡计触发、且该子句可执行 ⇒ 整卡可跑。
# 消费者在 death_rules.py：`executable_plan(card_id, text)` 拿到逐片段 `run` 并在死亡时执行。
DEATH_CLAUSE_SITES = (
    ('death_rules.py', 'from death_clause import executable_plan'),
    ('death_rules.py', 'executable_plan(card_id, text)'),
)
# 允许出现在 `亡计：` 之前的"触发头"（空＝牌文直接以亡计开头）
DEATH_ONLY_PREFIX_RE = re.compile(r'^(?:(?:本单位|我方单位)?(?:被消灭时|死亡时|消灭时)[，,]?)?$')


def _death_only_clause_state(card_id, text):
    """整卡只有一条亡计触发、且该亡计子句可执行 → 返回 {'steps': [...]}，否则 None。

    判"只有一条"用**结构**判据：把 `亡计：` 之前的前缀限制成空或纯触发头，
    `亡计：` 之后自然就是全部正文。这样"部署：… 亡计：…"这类多触发卡不会被误判。
    """
    from death_clause import executable_plan
    cleaned = effect_lang.strip_granted_abilities(text or '')
    index = cleaned.find('亡计：')
    if index < 0:
        return None
    if not DEATH_ONLY_PREFIX_RE.match(cleaned[:index].strip()):
        return None
    steps, _ = executable_plan(card_id, text)
    if not steps:
        return None
    return {'steps': [step['template'] for step in steps]}


# ── 多触发卡的**逐句触发裁决**复核（第六批建立，第七批按对抗性验证重写）──
# 依据（task-11 对抗性验证报出误伤 4 张＋标注指错 16 张后的修法）：
#   不再自造"段是否单独可执行"的判据（`部署：…` 段单独编译必然 None，与该卡是否接线无关），
#   而是**复用引擎自己的触发裁决** `effect_lang.trigger_known`：它按句给出依据，
#   并已实现"续写句继承前句触发"的契约（`INHERITABLE_BASIS_PREFIXES` / `INHERIT_BLOCKING_*`）。
#   ⇒ 状态为「已接线」但 `trigger_known` 判 **unknown** 的卡，才真有未接线的触发句；
#     未接线段＝那些 unknown 句子**原文**（不再指错段）。
MULTI_TRIGGER_UNWIRED_STATE = '缺接线（多触发：另有未接线触发段）'


# 轮 342（T01）：**常驻陈述型通道**没有触发面，多触发扫描不得把它们降级回缺口。
# 目前唯一登记项：`lovat_scouts`「友方卡组顶的牌算作是海军。」——消费者＝
# `passives._condition_ok(deck_top_naval)`（`naval_rules.deck_top_is_naval`）。
STATIC_NO_TRIGGER_CHANNELS = frozenset({
    'deck_top_naval_grant',          # lovat_scouts：卡组顶算海军（常驻）
    'damage_modifier',               # 110_panzergrenadier / the_rangers / kv2（伤害结算修正）
    'attack_after_observer',         # t19_howitzer：攻击后剥守护（t19_guard_strip）
    'seized_copy_damage_kill',       # infantry_regiment_2：被收缴复制单位伤害可消灭
    'countermeasure_damage_cap',     # national_fire_service：总部单次伤害上限
    'static_restriction_and_counter_block',  # c6n_saiun：支援阵线限制＋双方反制封印（R67）
})


def _named_use_channel(text):
    """具名“使用X时”观察者通道（1081st）：有真实派发点与行为测试。"""
    try:
        import named_use_observer as _nuo_probe
        return bool(_nuo_probe.recognized(text))
    except Exception:                                    # noqa: BLE001
        return False


def _unknown_trigger_sentences(facts, card_id):
    """该卡牌文里**引擎自己判不出触发**的句子（空列表＝每个触发句都有依据）。"""
    text = (facts.get(card_id)['effect'] or '')
    if not text.strip():
        return []
    card_type = facts.get(card_id).get('type')
    try:
        import card_rule_channels as _crc_static
        _hit_static = _crc_static.recognized(text, card_type)
        if _hit_static and _hit_static.get('channel') in STATIC_NO_TRIGGER_CHANNELS:
            return []
    except Exception:                                    # noqa: BLE001
        pass
    try:
        known, info = effect_lang.trigger_known(text, card_type)
    except Exception:                                       # noqa: BLE001  判不出来就不动这行
        return []
    if known:
        return []
    return [str(sentence) for sentence in (info.get('unknown') or [])]


# ── 效果级诊断（第八批，**只读数不改状态**）──────────────────────────
# 触发已判知、但某句"自带显式触发头"却没有任何引擎落点（如 `17_pounder` 的
# 「若是坦克，抽 1 张牌。」——整卡编译名只有 `draw`，条件被忽略）。
#
# 为什么只做诊断、不改正尺子：第七批刚被独立验证推翻过一次（自造判据把续写句当缺口）。
# 本判据必须先经**独立对抗验证**才允许改变状态计数，所以这里只产出候选清单。
#
# 判据（刻意保守）：
#   · 切句：`。`／`；`／真实换行；先剥掉字面量 `\r\n`；丢掉纯标点片段（`”` 之类伪影）；
#   · 只检查**第 2 句起**（首句由"使该卡成为已接线"的那个机制消化）；
#   · 只检查**自带显式触发头**的句子：`TRIGGER_HEAD_RE` 命中，或 `extract_trigger_clause` 命中，
#     或**被继承阻断**（`INHERIT_BLOCKING_HEADS`／`INHERIT_BLOCKING_MARKERS`／`INHERIT_BLOCKING_WORDS`）；
#     **不用 `classify_trigger`**——实测它会把续写句（如「将 1 个复制加入支援阵线。」）误判成
#     `指令/主动`，那正是第七批误伤的成因；
#   · 落点：编译且 `semantics_complete` ／ 亡计子句 ／ 部署·回合结束 IR。
EFFECT_LEVEL_FRAGMENT_RE = re.compile(r'[。；\n]')
# 「条件被丢」判据（第九批）：条件标记 + 非条件感知模板 ⇒ 该句**不算有落点**。
# `CONDITION_AWARE_TEMPLATES` 必须与条件层真正注册的模板一致（有测试从 `effects_conditional`
# 的源码里复算，防止本常量与条件层漂移）。
CONDITION_MARKER_RE = re.compile(r'若|如果|否则|改为')
CONDITION_AWARE_TEMPLATES = (
    'double_damage_conditional',
    'damage_target_if_friendly_air',
    'damage_target_if_friendly_strong_bomber',
    'damage_target_if_isolated',
    'damage_then_retreat_if_veteran',
    'damage_or_destroy_if_free_cost',
)


def _effect_level_sentences(text):
    """切句（归一化＋丢纯标点片段），返回句子列表。"""
    normalized = (text or '').replace('\\r\\n', '').replace('\r\n', '\n')
    out = []
    for fragment in EFFECT_LEVEL_FRAGMENT_RE.split(normalized):
        fragment = fragment.strip()
        if fragment and re.search(r'[\u4e00-\u9fffA-Za-z0-9]', fragment):
            out.append(fragment)
    return out


def _head_kind(sentence):
    """句子与"触发头"的关系（三档，不再自相矛盾）。

    第八批按 task-13 对抗性验证修正：`INHERIT_BLOCKING_MARKERS`（下个/直到/回合结束时/每回合）
    **只表示"阻断继承"，不是触发头**——把它们叫"自带显式触发头"是自相矛盾的（`betasom` 等 4 张因此误报）。
    契约里真正的"阻断继承"是 `INHERIT_BLOCKING_HEADS`（若/如果/否则/改为/且/或/每）
    与 `INHERIT_BLOCKING_WORDS`（无法/可影响/忽略）。
    """
    if effect_lang.TRIGGER_HEAD_RE.match(sentence) or effect_lang.extract_trigger_clause(sentence):
        return 'headed'                 # 自带显式触发头（最强信号）
    stripped = sentence.strip()
    if stripped.startswith(effect_lang.INHERIT_BLOCKING_HEADS) \
            or any(word in stripped for word in effect_lang.INHERIT_BLOCKING_WORDS):
        return 'blocked'                # 阻断继承（自成条件域），但**没有**触发头
    if any(marker in sentence for marker in effect_lang.INHERIT_BLOCKING_MARKERS):
        return 'marker'                 # 仅阻断继承：多为"续写体＋持续/延迟"修饰，需裁定
    return 'continuation'               # 续写句：继承前句触发，由同一 site 消化


def _effect_landing(card_id, card_type, sentence):
    """句子是否有落点。**第九批**追加"条件被丢"判据（根因见 ITEM-0091-PARTIAL-COMPILE-CLAUSE-DROP）。

    实测：条件句「若是坦克，抽 1 张牌。」会被编译成 `draw` 且 `semantics_complete=True`——
    条件被**静默丢弃**，所以"能编译"不等于"这句话有落点"。只有条件层真正注册的模板
    （`effects_conditional` 的 `double_damage_conditional`）才算条件感知。
    """
    from death_clause import executable_plan
    compiled = effect_lang.compile_effect(sentence, card_type)
    if compiled is not None and effect_lang.semantics_complete(sentence, card_type):
        if CONDITION_MARKER_RE.search(sentence) \
                and compiled['name'] not in CONDITION_AWARE_TEMPLATES:
            return None                 # 条件被丢 → 不算落点
        return 'compile:%s' % compiled['name']
    steps, _ = executable_plan(card_id, sentence)
    if steps:
        return 'death_clause'
    from event_program import plan_event
    for kind in ('deploy', 'turn_end'):
        if plan_event(kind, sentence) is not None:
            return kind
    return None


def effect_level_unwired(facts, card_id, claims=None, include_first=False):
    """诊断：返回该卡"需要自己的落点、但没有任何落点"的句子（**不改变任何状态计数**）。

    每条 gap 带 `head_kind`，按 task-13 对抗性验证的结论分三档，**不再用一个布尔掩盖差异**：
      · `headed`  ：自带显式触发头（`TRIGGER_HEAD_RE`／`extract_trigger_clause`）→ 最强信号；
      · `blocked` ：阻断继承（`若/如果/否则/改为/且/或/每` 开头，或含 `无法/可影响/忽略`）但**无触发头**；
      · `marker`  ：仅含 `下个/直到/回合结束时/每回合` —— **只阻断继承，不是触发头**
                    （task-13 实测 `betasom` 等 4 张因此曾被误报为"有头"）。
    `include_first` 默认 False（首句由"使该卡成为已接线"的机制消化）；task-13 实测 **20 张卡的首句
    其实也没有落点**，所以审计里单独统计并如实报告，不用它冒充结论。

    `claims`＝卡片规则层声称的卡（`_card_rule_layer` 第一项）：逐卡规则在**整段牌文**上工作（site 级），
    其句子视为已有落点，否则 `beriev_be4`（别-4 规则）会被误判。纯澄清句直接跳过。
    """
    text = facts.get(card_id)['effect'] or ''
    if not text.strip():
        return []
    if claims is not None and card_id in claims:
        return []
    card_type = facts.get(card_id).get('type')
    sentences = _effect_level_sentences(text)
    gaps = []
    for index, sentence in enumerate(sentences):
        if index == 0 and not include_first:
            continue
        if effect_lang.RULE_CLARIFICATION_RE.match(sentence):
            continue
        kind = _head_kind(sentence)
        if kind == 'continuation':
            continue
        if _effect_landing(card_id, card_type, sentence) is None:
            gaps.append({'sentence': sentence, 'head_kind': kind, 'index': index})
    return gaps


def _scan_multi_trigger(facts, claims, rows):
    """把"已接线但还有触发句没依据"的卡移回缺口（后置扫描，最小侵入）。返回逐卡明细。"""
    scanned = []
    for row in rows:
        state = row.get('state') or ''
        if '已接线' not in state:
            continue
        if state == '静态类型改写已接线':
            # 轮 147：静态改写句（「也算作是坦克。」）本来就没有触发面，不得被多触发扫描降级
            continue
        card_id = row['card_id']
        # 轮 279：`dispatch_credit` 里的卡是**逐卡真实流程验证过**的（如动态数值正文
        # 「等同于其攻击力」不是模板能编译的句子），多触发扫描不得把它们降级回缺口。
        try:
            import dispatch_credit as _dc_scan
            if _dc_scan.credited(facts.get(card_id).get('effect') or ''):
                continue
        except Exception:                                    # noqa: BLE001
            pass
        unwired = _unknown_trigger_sentences(facts, card_id)
        if not unwired:
            continue
        scanned.append({'card_id': card_id, 'was': state, 'unwired': unwired})
        row['was_state'] = state
        row['state'] = MULTI_TRIGGER_UNWIRED_STATE
        row['unwired_segments'] = unwired
        # 注意：`basis` 在多触发卡上可能是 dict（trigger_known 的明细），不要往它上面拼字符串。
        row['multi_trigger_note'] = '逐句触发裁决：以下句子引擎判不出触发依据 → %s' % '；'.join(unwired)
    return scanned


def _is_hq_grant_tail_card(text):
    try:
        import grant_ability
        return (grant_ability.plan_hq_deploy_grant(text) is not None
                or grant_ability.plan_hq_develop_grant(text) is not None
                or grant_ability.plan_hq_turn_start_grant(text) is not None)
    except Exception:                                        # noqa: BLE001
        return False


def _hq_grant_tail_state(text):
    try:
        import grant_ability
        if grant_ability.plan_hq_deploy_grant(text) is not None:
            return '总部部署能力已接线'
        if grant_ability.plan_hq_develop_grant(text) is not None:
            return '总部开发能力已接线'
        if grant_ability.plan_hq_turn_start_grant(text) is not None:
            return '总部回合开始能力已接线'
    except Exception:                                        # noqa: BLE001
        pass
    return '授予已解析但无消费者（空头）'


def _is_deploy_keyword_count_buff(text):
    """轮 139（W-05）：`132nd_omsk` 的「部署：每有 1 个对战词条数不小于 N 的友方单位，获得 +K/+K」
    —— 由 `deploy_effects.DeployEffectRule` 内并列的 `effects_combat_keywords` 部署计划执行。
    """
    try:
        import effects_combat_keywords
        return effects_combat_keywords.plan_deploy_buff_by_keyword_count_units(text) is not None
    except Exception:                                        # noqa: BLE001
        return False


_FACTS_CACHE = {}


# 轮 191：已知的"使用某类牌"谓词（海军/中立/情报）；先做便宜的文本预筛，避免回执全池逐卡编译。
# 轮 192：谓词已扩到 天气(晴天/降雨/风暴)／协力／某国牌 ⇒ 预筛放宽为「使用…牌」通用形态。
_USED_FACE_HINT_RE = re.compile(r'使用 *[^，。]{0,8}牌')




# 轮 198：**部署句不在句首**的窄规则认账（`7th_brigade`「…。部署：弃掉最左侧手牌。」）。
# 证据：`card_rules.rules_for_variant()['deploy']` 里确有 `DeployTailDiscardLeftmostRule`，
# 且 `effects_batch_198.DeployTailDiscardLeftmostRule.apply` 实现弃牌（派发点＝`Actions.drain_events`）。


# 轮 199：**中段「部署：」尾部句**可整句编译（`panzer_iiif`／`p1y_ginga`）——
# 窄规则 `effects_batch_199.DeployTailCompiledRule` 已在 `card_rules` 部署链上接管。
def _deploy_tail_compiled_covered(text, card_type):
    try:
        import card_rules
        import effects_batch_199 as _b199
        names = {type(rule).__name__ for rule in card_rules.rules_for_variant()['deploy']}
        if 'DeployTailCompiledRule' not in names:
            return False
        return _b199.plan_tail_deploy(text, card_type) is not None
    except Exception:                                        # noqa: BLE001
        return False


# 轮 199：**按部署位置授予关键字**（`27th_mg_battalion`）——窄观察者规则已在链上。
def _positional_keyword_covered(text):
    try:
        import card_rules
        import effects_batch_199 as _b199
        names = {type(rule).__name__ for rule in card_rules.rules_for_variant()['deploy']}
        if 'DeployPositionalKeywordRule' not in names:
            return False
        return _b199.POSITIONAL_GRANT_RE.match((text or '').replace('\r', ' ').strip()) is not None
    except Exception:                                        # noqa: BLE001
        return False




# 轮 201：**静态规则面**认账（`14_panzergrenadier_vet`／`stug_iiig` 等常驻陈述型）——
# 证据：`static_rule_faces.recognized` 命中的面各有真实消费者（`movement.can`／`Combat.attack`／
# `damage.damage_hq`／费用与弃牌闸门等），见各 face 的既有测试。


# 轮 206：部署条件分支（整卡模板自行求值分支）→ 部署已接线。
def _conditional_branch_wired(text, card_type):
    try:
        import card_rule_channels as _ch
        hit = _ch._conditional_branch_covered(text, card_type)
        return hit is not None and hit.get('channel') == 'conditional_branch_template'
    except Exception:                                        # noqa: BLE001
        return False




# 轮 207：敌方回合结束反制分支（a_bridge_too_far）→ 回合结束已接线。
def _turn_end_counter_covered(text, card_type=None):
    raw = text or ''
    if not all(marker in raw for marker in ('敌方回合结束时', '否则', '消灭前线所有单位')):
        return False
    try:
        import turn_flow as _tf
        source = pathlib.Path(_tf.__file__).read_text(encoding='utf-8')
        return 'counter_destroy_frontline' in source and 'counter_add_unit' in source
    except Exception:                                        # noqa: BLE001
        return False




# 轮 212：整卡单句亡计且正文计划可执行 ⇒ 死亡已接线。


# 轮 221：部署句＋亡计句双段（各有执行器）⇒ 部署已接线。


# 轮 223：内置限制族（整卡单句＋消费者证据）⇒ 静态规则已接线。


# 轮 224：抉择运行时（两支均可执行＋play_order 支持 choice）⇒ 打出即结算。


# 轮 227：持续静态光环（单句＋board_auras 消费点）⇒ 光环已接线。


# 轮 228：伤害事件→总部防御（单句＋on_unit_dealt_damage 消费链）⇒ 伤害事件已接线。


# 轮 231：相邻光环（单句＋auras 相邻槽）⇒ 光环已接线。


# 轮 234：相位自光环（单句＋auras 相位求值）⇒ 光环已接线。


# 轮 237（R51）：对抗条件攻击加成（combat 攻/守双向消费）⇒ 静态规则已接线。
# 轮 244（R46）：构筑之外——判据 `outside_deck` ＋ 取牌原语 `effects_outside_deck.draw_extreme_cost_from_deck`。
# 轮 246：移动观察者「本体从句」通道（`pzl_p_7`）。

# 轮 248：晋升触发面通道。

# 轮 249：总部事件观察者通道。

# 轮 251：回合结束观察者通道。
def _turn_end_face_covered(text):
    try:
        import card_rule_channels as _ch
        hit = _ch.recognized(text, None)
        return hit is not None and hit.get('channel') == 'turn_end_face_channel'
    except Exception:                                        # noqa: BLE001
        return False



# 轮 253：Lead 逐卡运行验证过的「模板早已存在并生效、仅回执没认账」的静态卡。

# 轮 254：触发头派发（部署/移前线 producer 已接，逐卡真实流程验证后认账）。

# 轮 260：既有实现层已生效但回执没认账（逐卡真实流程验证后认账）。

# 轮 264：指令**真实 play_order 实测**通过（order_lab 严格判据，效果可观察才算过）。
def _order_realplay_covered(text):
    try:
        import order_realplay_credit as _orc
        return _orc.covered(text)
    except Exception:                                        # noqa: BLE001
        return False


def _existing_layer_covered(text):
    try:
        import existing_layer_credit as _elc
        return _elc.credited(text)
    except Exception:                                        # noqa: BLE001
        return False


def _dispatch_credit_covered(text):
    try:
        import dispatch_credit as _dc
        return _dc.credited(text)
    except Exception:                                        # noqa: BLE001
        return False


def _static_verified_aura_covered(text):
    try:
        import static_verified as _sv
        return _sv.aura_verified(text)
    except Exception:                                        # noqa: BLE001
        return False


def _static_verified_restriction_covered(text):
    try:
        import static_verified as _sv
        return _sv.restriction_verified(text)
    except Exception:                                        # noqa: BLE001
        return False


def _hq_event_face_covered(text):
    try:
        import card_rule_channels as _ch
        hit = _ch.recognized(text, None)
        return hit is not None and hit.get('channel') == 'hq_event_face_channel'
    except Exception:                                        # noqa: BLE001
        return False


def _promote_face_covered(text):
    try:
        import card_rule_channels as _ch
        hit = _ch.recognized(text, None)
        return hit is not None and hit.get('channel') == 'promote_face_channel'
    except Exception:                                        # noqa: BLE001
        return False


def _move_observer_self_body_covered(text):
    try:
        import card_rule_channels as _ch
        hit = _ch.recognized(text, None)
        return hit is not None and hit.get('channel') == 'move_observer_self_body'
    except Exception:                                        # noqa: BLE001
        return False


def _outside_deck_covered(text):
    raw = (text or '')
    if '构筑之外' not in raw:
        return False
    try:
        import outside_deck as _od            # noqa: F401
        import effects_outside_deck as _eod  # noqa: F401
        import actions as _actions
    except Exception:                                        # noqa: BLE001
        return False
    # 只认**真正编译到该原语**的卡（不能只看牌文含「构筑之外」——93rd_messina／seac／the_tigers 尚未接线）
    import effect_lang as _el
    compiled = _el.compile_effect(raw, None)
    return bool(compiled) and compiled.get('name') == 'draw_extreme_cost_from_deck' and \
        ('draw_extreme_cost_from_deck' in (_actions._CONDITION_AWARE_TEMPLATES or ()))


def _conditional_attack_covered(text, card_type=None):
    try:
        import card_rule_channels as _ch
        hit = _ch.recognized(text, card_type)
        return hit is not None and hit.get('channel') == 'conditional_attack_channel'
    except Exception:                                        # noqa: BLE001
        return False


def _phase_aura_covered(text, card_type=None):
    try:
        import card_rule_channels as _ch
        hit = _ch.recognized(text, card_type)
        return hit is not None and hit.get('channel') == 'phase_aura_channel'
    except Exception:                                        # noqa: BLE001
        return False


def _adjacent_aura_covered(text, card_type=None):
    try:
        import card_rule_channels as _ch
        hit = _ch.recognized(text, card_type)
        return hit is not None and hit.get('channel') == 'adjacent_aura_channel'
    except Exception:                                        # noqa: BLE001
        return False


def _hq_defense_event_covered(text, card_type=None):
    try:
        import card_rule_channels as _ch
        hit = _ch.recognized(text, card_type)
        return hit is not None and hit.get('channel') == 'hq_defense_event_channel'
    except Exception:                                        # noqa: BLE001
        return False


def _static_stat_aura_covered(text, card_type=None):
    try:
        import card_rule_channels as _ch
        hit = _ch.recognized(text, card_type)
        return hit is not None and hit.get('channel') == 'static_stat_aura_channel'
    except Exception:                                        # noqa: BLE001
        return False


def _choice_runtime_covered(text, card_type=None):
    try:
        import card_rule_channels as _ch
        hit = _ch.recognized(text, card_type)
        return hit is not None and hit.get('channel') == 'choice_runtime'
    except Exception:                                        # noqa: BLE001
        return False


def _builtin_restriction_covered(text, card_type=None):
    try:
        import card_rule_channels as _ch
        hit = _ch.recognized(text, card_type)
        return hit is not None and hit.get('channel') == 'builtin_restriction'
    except Exception:                                        # noqa: BLE001
        return False


def _deploy_and_death_covered(text, card_type=None):
    try:
        import card_rule_channels as _ch
        hit = _ch.recognized(text, card_type)
        return hit is not None and hit.get('channel') == 'deploy_and_death_plan'
    except Exception:                                        # noqa: BLE001
        return False


def _deathrattle_plan_covered(text):
    try:
        import card_rule_channels as _ch
        hit = _ch.recognized(text)
        return hit is not None and hit.get('channel') == 'deathrattle_plan'
    except Exception:                                        # noqa: BLE001
        return False


def _static_rule_face_covered(text):
    try:
        import static_rule_faces as _srf
        return bool(_srf.recognized(text))
    except Exception:                                        # noqa: BLE001
        return False


def _deploy_tail_rule_covered(text):
    if '部署：弃掉最左侧手牌。' not in (text or ''):
        return False
    try:
        import card_rules
        names = {type(rule).__name__ for rule in card_rules.rules_for_variant()['deploy']}
        return 'DeployTailDiscardLeftmostRule' in names
    except Exception:                                        # noqa: BLE001
        return False


def _used_card_face_covered(text):
    """轮 191：整卡由 `used_card_face` 承担（回执认账用；本模块不重算判定口径）。"""
    if not _USED_FACE_HINT_RE.search(text or ''):
        return False
    try:
        import effect_lang
        import used_card_face
        from facts import CardFacts
        facts = _FACTS_CACHE.setdefault('facts', CardFacts())
        return used_card_face.fully_covered(facts, text) is not None
    except Exception:                                    # noqa: BLE001
        return False


def _is_play_and_resolve(card_type, basis, text=None):
    """「打出即结算」的判据（第五批口径统一；第十一批追加**条件感知**要求）。

    背景（实测）：
      · 同一语义两个桶（`指令/主动…` 与 `分类器:指令/主动`）→ 288 张曾误入缺接线（第五次口径修正）；
      · 第十一批：`Actions.play_order` 补上「未建模条件」fail-closed 守卫后，**含条件标记且模板非条件
        感知**的指令在打出路径上会被**拒绝**——所以它们不能算「打出即结算」（否则尺子说接线、
        实际打不出去）。实测 77 张指令属此类，其中 57 张此前被计作「打出即结算」。
    """
    if card_type != 'order':
        return False
    if text is not None and CONDITION_MARKER_RE.search(text):
        compiled = effect_lang.compile_effect(text, card_type)
        if compiled is None or compiled['name'] not in CONDITION_AWARE_TEMPLATES:
            return False
    basis_text = str(basis or '')
    if basis_text.startswith('指令/主动'):
        return True
    return basis_text == '分类器:指令/主动'


def _card_rule_layer(facts):
    """转发给 `card_rule_layer.card_rule_layer`（唯一派生源）。"""
    return _crl.card_rule_layer(facts)


TURN_FLOW_SOURCE = (pathlib.Path(__file__).resolve().parent / 'turn_flow.py').read_text(
    encoding='utf-8')
CARDS_RULES = None
CARD_RULES_SOURCE = (pathlib.Path(__file__).resolve().parent / 'card_rules.py').read_text(
    encoding='utf-8')
EVENT_HOOKS_SOURCE = (pathlib.Path(__file__).resolve().parent / 'event_hooks.py').read_text(
    encoding='utf-8')
DEATH_RULES_SOURCE = (pathlib.Path(__file__).resolve().parent / 'death_rules.py').read_text(
    encoding='utf-8')
DECK_SOURCE = (pathlib.Path(__file__).resolve().parent / 'deck.py').read_text(encoding='utf-8')
TRIGGERS_SOURCE = (pathlib.Path(__file__).resolve().parent / 'triggers.py').read_text(
    encoding='utf-8')
PROMOTION_SOURCE = (pathlib.Path(__file__).resolve().parent / 'promotion.py').read_text(encoding='utf-8')
COMBAT_SOURCE = (pathlib.Path(__file__).resolve().parent / 'combat.py').read_text(encoding='utf-8')
MOVEMENT_SOURCE = (pathlib.Path(__file__).resolve().parent / 'movement.py').read_text(encoding='utf-8')
SESSION_SOURCE = (pathlib.Path(__file__).resolve().parent / 'match_session.py').read_text(encoding='utf-8')
ACTIONS_SOURCE = (pathlib.Path(__file__).resolve().parent / 'actions.py').read_text(encoding='utf-8')
DAMAGE_SOURCE = (pathlib.Path(__file__).resolve().parent / 'damage.py').read_text(encoding='utf-8')


_AUDIT_CACHE = {}


def _audit_cached(facts):
    """轮 218（性能）：`audit` 的**按 facts 实例**缓存。

    逐卡扫描会为每张卡重建 verdict，而它在内部整份重跑 `audit`（实测约 3s）——
    facts 只读，同一实例的结果可安全复用。
    """
    key = id(facts)
    hit = _AUDIT_CACHE.get(key)
    if hit is not None:
        return hit
    result = audit(facts)
    _AUDIT_CACHE[key] = result
    return result


def audit(facts, consumer_sources=None):
    trigger_wired, passive_wired, aura_wired, surcharge_wired, pincer_wired = _wired_maps()
    import drawn_card_effects
    executable_drawn_cards = set(drawn_card_effects.executable_card_ids(facts))
    import resource_slot_orders
    executable_resource_slot_orders = set(resource_slot_orders.executable_card_ids(facts))
    card_rule_claims, card_rule_undrained, card_rule_unserved, card_rule_evidence = \
        _card_rule_layer(facts)
    from grant_consumer_audit import consumer_checks, check_plan
    checks = consumer_checks(consumer_sources)
    grant_checks = []
    rows = []
    for card_id, card in facts.catalog.cards.items():
        text = (card.get('effect') or '').strip()
        if not text:
            continue
        row = facts.get(card_id)
        found = effect_lang.compile_all(text)
        # 第三十四批：**卡片规则层**的卡（compile 不出来、但由卡片规则在 raw 文本上执行）也必须可见——
        # 否则两把尺子全集不同：no_retreat／firewall 已可端到端执行却完全不出现（见台账 ITEM-0091-RECEIPT-SCOPE-GAP）。
        card_rule_state = None
        try:
            import grant_ability
            planned = grant_ability.plan_grant(text) or grant_ability.plan_hq_grant(text)
            if planned:
                result = check_plan(planned, checks)
                grant_checks.append(dict(result, card_id=card_id))
                card_rule_state = ('卡片规则已接线（授予）' if result['ok']
                                   else '授予已解析但无消费者（空头）')
        except ImportError:                                 # 授予层缺失会由全局自检报红
            card_rule_state = None
        if card_rule_state:
            rows.append({'card_id': card_id, 'name': row.get('name'), 'templates': [],
                         'basis': '卡片规则层（raw 文本）', 'state': card_rule_state})
            continue
        # 轮 139（W-05）：**部署计数自增益**（`132nd_omsk`「部署：每有 1 个对战词条数不小于 2 的
        # 友方单位，获得一次 +1+1。」）——整卡 compile 不出，但 `deploy_effects.DeployEffectRule`
        # 内并列的 `effects_combat_keywords` 部署计划会在部署事件上执行
        # （按当前友方场上词条数 ≥N 的单位数给自身叠加 +K/+K）。
        # 轮 140（W-02 余量）：**总部部署触发能力**（feigned_retreat 等）——整卡 compile 不出，
        # 但 `play_order` 的 `hq_deploy_ability` 分支会先跑主句、再把能力写进 gs.hq_abilities，
        # 运行时消费者＝`deploy_observers` 的部署规则。
        try:
            import grant_ability as _ga_hq
            _hq_deploy_plan = _ga_hq.plan_hq_deploy_grant(text)
        except Exception:                                # noqa: BLE001
            _hq_deploy_plan = None
        if _hq_deploy_plan is not None:
            rows.append({'card_id': card_id, 'name': row.get('name'), 'templates': [],
                         'basis': '卡片规则层（raw 文本·总部部署能力）',
                         'state': '总部部署能力已接线'})
            continue
        # 轮 143（W-02 余量）：**总部开发触发能力**（yank）——play_order 存能力、
        # effects_develop_event 在开发成功后派发。
        try:
            import grant_ability as _ga_dev
            _hq_dev_plan = _ga_dev.plan_hq_develop_grant(text)
        except Exception:                            # noqa: BLE001
            _hq_dev_plan = None
        if _hq_dev_plan is not None:
            _hq_dev_check = check_plan(_hq_dev_plan, checks)
            rows.append({'card_id': card_id, 'name': row.get('name'), 'templates': [],
                         'basis': '卡片规则层（raw 文本·总部开发能力）',
                         'state': ('总部开发能力已接线' if _hq_dev_check['ok']
                                   else '授予已解析但无消费者（空头）')})
            continue
        # 轮 147（W-05 静态余量）：**静态类型改写**（savoia_cavalleria「也算作是坦克」）——
        # 消费者＝effect_lang._filter_ok／_damage_typed／auras._matches（实例级兵种过滤）。
        if '也算作是坦克' in (text or ''):
            rows.append({'card_id': card_id, 'name': row.get('name'), 'templates': [],
                         'basis': '静态类型改写（实例级兵种过滤）',
                         'state': '静态类型改写已接线'})
            continue
        # 轮 144（W-02 余量）：**总部回合开始能力**（front_formation）——
        # play_order 存能力，turn_flow.begin/end 派发（受伤＋加入＋延迟消灭）。
        try:
            import grant_ability as _ga_ts
            _hq_ts_plan = _ga_ts.plan_hq_turn_start_grant(text)
        except Exception:                            # noqa: BLE001
            _hq_ts_plan = None
        if _hq_ts_plan is not None:
            _hq_ts_check = check_plan(_hq_ts_plan, checks)
            rows.append({'card_id': card_id, 'name': row.get('name'), 'templates': [],
                         'basis': '卡片规则层（raw 文本·总部回合开始能力）',
                         'state': ('总部回合开始能力已接线' if _hq_ts_check['ok']
                                   else '授予已解析但无消费者（空头）')})
            continue
        if _is_deploy_keyword_count_buff(text):
            rows.append({'card_id': card_id, 'name': row.get('name'), 'templates': [],
                         'basis': '非模板通道（部署计数自增益）',
                         'state': '部署计数自增益已接线'})
            continue
        # 轮 125（W-05）：**「（被）移至前线时」从句通道**——整卡编译不出（触发头掩码后模板匹配不到），
        # 但运行时由 `event_hooks.on_unit_moved` 的从句 fallback → `move_observer._self_trigger` 执行
        # （时限限制层或从句模板）。与授予通道同一处理：不把运行时已接线的卡整张漏掉。
        try:
            import card_rule_channels as _channels
            _move_channel = _channels.recognized(text, row.get('type'))
        except Exception:                                     # noqa: BLE001
            _move_channel = None
        if (_move_channel is not None
                and _move_channel.get('channel') == 'move_observer'
                and 'on_unit_moved' in MOVEMENT_SOURCE):
            rows.append({'card_id': card_id, 'name': row.get('name'), 'templates': [],
                         'basis': '非模板通道（move_observer 从句）',
                         'state': '移至前线已接线'})
            continue
        # 轮 128（W-05）：**总部受伤反制通道**——5 张反制在 `damage.damage_hq` 的 HQ_DAMAGE_COUNTER_TEXT
        # 分支硬编码消费（sisu/retaliation/hms_talbot/heartland_defense 直接消费；national_fire_service 由
        # 本回合伤害上限消费）。此前整张漏计 ⇒ 与授予通道同一处理。
        try:
            import card_rule_channels as _channels_hq
            _hq_channel = _channels_hq.recognized(text, row.get('type'))
        except Exception:                                     # noqa: BLE001
            _hq_channel = None
        if (_hq_channel is not None
                and _hq_channel.get('channel') == 'hq_damage_counter'
                and 'HQ_DAMAGE_COUNTER_TEXT' in DAMAGE_SOURCE):
            rows.append({'card_id': card_id, 'name': row.get('name'), 'templates': [],
                         'basis': '非模板通道（总部分伤反制）',
                         'state': '总部受伤反制已接线'})
            continue
        # 轮 129（W-05）：**攻击时反制通道**——14 张在 `Combat.attack` 激活反制循环里逐张硬编码消费
        # （消费者证据串见 combat.ATTACK_COUNTER_EVIDENCE）。编译不出的 5 张（scatter_tactics／cold_trap／
        # sniped／decisive_defense／friendly_fire）此前整张漏计。
        try:
            import card_rule_channels as _channels_atk
            _atk_channel = _channels_atk.recognized(text, row.get('type'))
        except Exception:                                     # noqa: BLE001
            _atk_channel = None
        if (_atk_channel is not None
                and _atk_channel.get('channel') == 'attack_counter'
                and 'ATTACK_COUNTER_TEXT' in COMBAT_SOURCE):
            rows.append({'card_id': card_id, 'name': row.get('name'), 'templates': [],
                         'basis': '非模板通道（攻击时反制）',
                         'state': '攻击时反制已接线'})
            continue
        # 轮 130（W-05）：**部署反制通道**——11 张在 `_resolve_post_deploy_counter` 逐张硬编码消费
        # （证据串见 actions.POST_DEPLOY_COUNTER_EVIDENCE）。编译不出的 3 张（stranglehold／radar_alert／
        # km_prinz_eugen）此前整张漏计。
        try:
            import card_rule_channels as _channels_dep
            _dep_channel = _channels_dep.recognized(text, row.get('type'))
        except Exception:                                     # noqa: BLE001
            _dep_channel = None
        if (_dep_channel is not None
                and _dep_channel.get('channel') == 'deploy_counter'
                and 'POST_DEPLOY_COUNTER_TEXT' in ACTIONS_SOURCE):
            rows.append({'card_id': card_id, 'name': row.get('name'), 'templates': [],
                         'basis': '非模板通道（部署反制）',
                         'state': '部署反制已接线'})
            continue
        # 轮 131（W-05）：**剩余反制族统一通道**（ORDER/FRIENDLY_DEATH/DRAW/TURN_END）——编译不出的
        # rescue_mission／lightning_strike 此前整张漏计；编译得出来的几张另有状态判定（见下方编译分支）。
        try:
            import card_rule_channels as _channels_cf
            _cf_channel = _channels_cf.recognized(text, row.get('type'))
        except Exception:                                     # noqa: BLE001
            _cf_channel = None
        if (_cf_channel is not None
                and _cf_channel.get('channel') == 'counter_family'
                and ('COUNTER_TEXT' in ACTIONS_SOURCE or 'COUNTER_TEXT' in TURN_FLOW_SOURCE)):
            rows.append({'card_id': card_id, 'name': row.get('name'), 'templates': [],
                         'basis': '非模板通道（%s）' % _cf_channel.get('family'),
                         'state': _cf_channel.get('state')})
            continue
        # 第六批：**亡计子句层（整卡）**——牌文只有一条亡计触发、且该子句可执行 ⇒ 整卡可跑。
        # 此前没有这个分支，导致刚接线的 6 张反而从"有意拒绝"掉进"缺接线"（口径假象）。
        # 轮 350（W-01）：18 张逐卡死亡计划的**被动/观察者/指令型**分类覆盖。
        _edb_state = None
        try:
            import effects_deathrattle_batch as _edb_state_probe
            _edb_state = _edb_state_probe.classification(card_id)
        except Exception:                                # noqa: BLE001
            _edb_state = None
        if _edb_state:
            rows.append({'card_id': card_id, 'name': row.get('name'), 'templates': [],
                         'basis': 'W-01 逐卡死亡计划（effects_deathrattle_batch）',
                         'state': _edb_state})
            continue
        death_only = _death_only_clause_state(card_id, text)
        if death_only:
            rows.append({'card_id': card_id, 'name': row.get('name'), 'templates': [],
                         'basis': '亡计子句层（%s）' % ','.join(death_only['steps']),
                         'state': '亡计子句已接线（整卡）'})
            continue
        compiles = bool(found) and not all(item['name'] == 'choice' and not item['branches']
                                          for item in found)
        if not compiles:
            # 逐卡规则层：**编译不出但由逐卡规则执行**的卡（如蓝色军团／豹式坦克 A 型）
            # 也必须出现，否则第二把尺会整张漏掉它们（与上面授予层同一处理）。
            # 注意：能编译的卡**不走这里**，继续走下面的具体判定链（更具体的判定优先）。
            claims = card_rule_claims.get(card_id)
            if claims:
                rows.append({'card_id': card_id, 'name': row.get('name'), 'templates': [],
                             'basis': '卡片规则层（%s：%s）' % (claims['kind'],
                                                               ','.join(claims['rules'])),
                             'state': '卡片规则已接线（逐卡）'})
                continue
            # 轮 246：**显式通道白名单**——不可编译但运行时已接线的形状（移动观察者本体从句等）。
            try:
                import card_rule_channels as _ch_nt
                _nt_hit = _ch_nt.recognized(text, row.get('type'))
            except Exception:                                # noqa: BLE001
                _nt_hit = None
            _CHANNEL_STATE = {'move_observer_self_body': '移动观察者已接线',
                              'promote_face_channel': '晋升触发已接线',
                              'hq_event_face_channel': '总部事件已接线',
                              'turn_end_face_channel': '回合结束已接线',
                              # 轮 252：早期实现但一直没在「不可编译卡」里认账的通道（8 张）
                              'damage_modifier': '静态规则已接线',
                              'static_combat_rule': '静态规则已接线',
                              'static_rule_face': '静态规则已接线',
                              'keyword_scaling_aura': '光环已接线',
                              'deploy_gate': '部署门已接线',
                              # 轮 342（T01/W-04）：`lovat_scouts`「友方卡组顶的牌算作是海军。」——
                              # 语义在 `naval_rules.is_naval_instance`／`deck_top_is_naval`，
                              # 消费点＝`passives._condition_ok(deck_top_naval)`；通道此前未登记 ⇒ 触发未知。
                              'deck_top_naval_grant': '静态规则已接线',
                              # 轮 342（T02）：第二段已实现的 5 张（实现早于认账；证据见各模块与该卡测试）
                              'attack_after_observer': '攻击后已接线',
                              'seized_copy_damage_kill': '伤害事件已接线',
                              'countermeasure_damage_cap': '静态规则已接线',
                              # 轮 343（W-02）：1081st 的具名“使用X时”观察者
                              'named_order_use_observer': '使用牌触发已接线',
                              # 轮 343（R67）：c6n_saiun 静态限制＋反制封印（五处触发点已接守卫）
                              'static_restriction_and_counter_block': '静态规则已接线'}
            # 轮 252：**逐卡验证排除**——通道命中不等于运行时成立（本轮实测 2 张不成立）。
            # 轮 267：`1st_grenadier_regiment` 经真实战斗实测成立（敌方攻击本单位以外目标后攻击者被消灭）
            # ⇒ 移出未验证集合；`black_prince` 实测部署未生效（前线单位未撤退）⇒ 仍在集合内。
            _CHANNEL_UNVERIFIED = {'black_prince'}
            if _static_verified_aura_covered(text) or _static_verified_restriction_covered(text):
                rows.append({'card_id': card_id, 'name': row.get('name'), 'templates': [],
                             'basis': '通道:static_spec_verified',
                             'state': ('光环已接线' if _static_verified_aura_covered(text)
                                       else '静态规则已接线')})
                continue
            if (_nt_hit is not None and _nt_hit.get('channel') in _CHANNEL_STATE
                    and card_id not in _CHANNEL_UNVERIFIED):
                rows.append({'card_id': card_id, 'name': row.get('name'), 'templates': [],
                             'basis': '通道:%s' % _nt_hit['channel'],
                             'state': _CHANNEL_STATE[_nt_hit['channel']]})
                continue
            # 轮 281：既有实现层已生效（如手牌被动/零费规则）⇒ 同口径认账。
            if _existing_layer_covered(text):
                rows.append({'card_id': card_id, 'name': row.get('name'), 'templates': [],
                             'basis': '通道:existing_layer',
                             'state': '触发派发已接线'})
                continue
            # 轮 279：**无模板但已逐卡真实流程验证**（`dispatch_credit`）——认账（含动态数值正文等
            # 模板编译不出的句子；真实部署流程证据见 test_sim_batch_279）。
            if _dispatch_credit_covered(text):
                rows.append({'card_id': card_id, 'name': row.get('name'), 'templates': [],
                             'basis': '通道:dispatch_credit',
                             'state': '触发派发已接线'})
                continue
            # 轮 222（尺子范围修正）：**没有任何已接线通道**的卡此前被静默跳过（continue 前不 append），
            # 导致第二把尺整张看不见它们（实测 115 张含文卡）。现在按触发是否归类如实落一行，
            # 保证两把尺全集一致（1553 张含文卡）。
            _nt_known, _nt_basis = effect_lang.trigger_known(text, row.get('type'))
            _nt_intentional = False
            if '亡计' in text:
                from death_rules import supported_death_kind as _nt_sdk
                from death_clause import executable_plan as _nt_plan
                if _nt_sdk(card_id, text) is None:
                    _nt_steps, _nt_ref = _nt_plan(card_id, text)
                    _nt_intentional = _nt_steps is None
            if _nt_intentional:
                _nt_state = '有意拒绝（待规则依据或实现）'
            elif _nt_known:
                _nt_state = '触发已归类但未接线'
            else:
                _nt_state = '触发未知'
            rows.append({'card_id': card_id, 'name': row.get('name'), 'templates': [],
                         'basis': _nt_basis, 'state': _nt_state,
                         'ruler_scope_note': '轮 222：无已接线通道（此前被静默跳过）'})
            continue
        # goal 第 21 批：钳击门控的牌文按**剥前缀后的 body**判定（触发面与消费者都在 body 上）
        if text.lstrip().startswith('钳击：'):
            text = text.lstrip()[len('钳击：'):].strip()
        names = []
        for item in found:
            names.append(item['name'])
            # goal 第 21 批：钳击门控包装**转发**到内层模板（`inner`），内层的接线即该卡的接线
            if item.get('inner'):
                names.append(item['inner'])
        known, basis = effect_lang.trigger_known(text, row.get('type'))
        hooks = {item.get('trigger_side') for item in found
                 if item.get('needs_turn_end_hook')}
        is_deploy = bool(re.match(r'^\s*(?:部署|战吼)\s*[：:]', text))
        # goal 第 12 批（2026-10-16）：**部署观察者**（「<谁><筛选>单位…部署(或加入)(时|后)，…」）——
        # 判定直接问运行时 IR（`event_program.plan_deploy` 返回非空＝该牌文真能被观察者规则执行），
        # 不另写一份正则；规则本体在 `card_rules` 注册（`DeployObserverProgramRule`）。
        try:
            from event_program import plan_deploy as _plan_deploy
            is_deploy_observer = (_plan_deploy(text) is not None
                                  and 'DeployObserverProgramRule' in CARD_RULES_SOURCE)
        except Exception:                                     # noqa: BLE001
            is_deploy_observer = False
        # goal 第 22 批：**回合结束观察者**——同样直接问运行时 IR（`event_program.plan_turn_end`）
        try:
            from event_program import plan_turn_end as _plan_turn_end
            is_turn_end_observer = (_plan_turn_end(text) is not None
                                    and 'TurnEndObserverProgramRule' in CARD_RULES_SOURCE)
        except Exception:                                     # noqa: BLE001
            is_turn_end_observer = False
        # 第五十四批：把**有意拒绝**从"缺接线"里分出来——亡计未被冻结表/亡计子句覆盖的，
        # 是原实现**故意**保守（等客户端行为依据），不是漏接线。当成 bug 去"修"会擅自改语义。
        intentional = False
        if '亡计' in text:
            from death_rules import supported_death_kind
            from death_clause import executable_plan
            if supported_death_kind(card_id, text) is None:
                steps, _ = executable_plan(card_id, text)
                intentional = steps is None
        is_turn_start = bool(re.match(r'^\s*(?:(?:友方|敌方))?回合开始时\s*[，,]', text))
        # 独立验证 IND-0091-016：**静态可编译 ≠ 执行成功**。
        # 1st_marines「移至前线时，使友方总部具有烟幕…」编译通过，但执行期因缺「总部关键词」机制如实拒绝。
        # 该卡不得继续计入「已接线」，否则就是空头计数。
        # 轮 343（W-02，R65）：口径已裁定且实现可执行 ⇒ 旧拒绝门取消，交由真实通道判定。
        is_random_split_refused = False
        is_order_counter = (bool(re.match(r'^\s*(?:友方(?:单位)?|敌方)使用(?:一张)?(?:指令|命令)(?:时|后)', text))
                            and '反制' in text)
        # 轮 131（W-05）：剩余反制族统一通道（ORDER／TURN_END／FRIENDLY_DEATH／DRAW）——编译可命中的卡
        # （指令反制 6＋foiled_plans、回合结束反制 2）此前被误标"有意拒绝（反制未建模）"或"触发已归类但未接线"；
        # 通道的证据串存活检查通过后按族给状态（此分支必须放在 `is_order_counter` 之前，否则会被旧的
        # "反制未建模"标签截走）。
        try:
            import card_rule_channels as _channels_cf_compiled
            _cf_channel_compiled = _channels_cf_compiled.recognized(text, row.get('type'))
        except Exception:                                     # noqa: BLE001
            _cf_channel_compiled = None
        is_counter_family = bool(_cf_channel_compiled
                                 and _cf_channel_compiled.get('channel') == 'counter_family'
                                 and ('COUNTER_TEXT' in ACTIONS_SOURCE
                                      or 'COUNTER_TEXT' in TURN_FLOW_SOURCE))
        counter_family_state = (_cf_channel_compiled or {}).get('state')
        is_order_observer = (bool(re.match(r'^\s*(?:友方(?:单位)?|敌方)使用(?:一张)?(?:指令|命令)(?:时|后)', text))
                             and 'on_order_played' in SESSION_SOURCE
                             and '反制' not in text
                             and bool(_el.compile_all(text)))
        is_needs_hq_keyword = bool(re.search(r'移至前线时\s*[，,]\s*使友方总部具有', text))
        is_move_observer = bool(re.match(r'^\s*(?:其他友方单位|敌方单位)移至前线时', text)) \
            and 'on_unit_moved_observers' in MOVEMENT_SOURCE
        is_move_front = bool(re.match(r'^\s*(?:被)?移至前线时', text)) \
            and 'on_unit_moved' in MOVEMENT_SOURCE
        is_friendly_attacked = bool(re.match(r'^\s*友方单位被攻击时', text)) \
            and 'on_friendly_unit_attacked' in COMBAT_SOURCE
        # goal 第 6 批（2026-10-16）：杀伤触发的**判定面**与派发点同步放宽——
        # `event_hooks.KILL_CLAUSE_RE` 现在覆盖「本单位（攻击并）消灭 (N 个)单位时/后，…」，
        # 派发点仍是 combat 的攻击确认离场处（`on_unit_killed`）。
        # 轮 233：与 `event_hooks.KILL_CLAUSE_RE` 同形——补「对战并消灭」（12 张授予关键词卡）。
        is_kill_clause = bool(re.match(
            r'^\s*本单位(?:(?:攻击|对战|战斗)并)?消灭(?: *\d+ *个)?(?:敌方)?单位(?:时|后)?\s*[，,]', text)) \
            and 'on_unit_killed' in COMBAT_SOURCE \
            and 'KILL_CLAUSE_RE' in EVENT_HOOKS_SOURCE
        # goal 第 22 批：「本单位攻击并存活后」与「本单位攻击后」同一执行器（`event_hooks`）
        # 轮 235：与 `event_hooks.ATTACK_AFTER_RE` 同形——补「对战并存活后／交战并存活后」。
        is_attack_after = (
            bool(re.match(r'^\s*本单位(?:(?:攻击)|(?:对战|交战))并?存活后', text))
            or bool(re.match(r'^\s*本单位攻击(?:敌方总部)?后', text))
        ) and 'on_unit_attacked' in COMBAT_SOURCE
        is_attack_clause = bool(re.match(r'^\s*本单位攻击时', text)) \
            and 'on_unit_attacks' in COMBAT_SOURCE
        # 轮 129（W-05）：攻击时反制 14 张——消费者证据串在 combat.ATTACK_COUNTER_EVIDENCE，
        # 由 `card_rule_channels` 的 attack_counter 通道统一判定（含"证据串仍存在"检查）。
        try:
            import card_rule_channels as _channels_atk_compiled
            _atk_channel_compiled = _channels_atk_compiled.recognized(text, row.get('type'))
        except Exception:                                     # noqa: BLE001
            _atk_channel_compiled = None
        is_attack_counter = bool(_atk_channel_compiled
                                 and _atk_channel_compiled.get('channel') == 'attack_counter'
                                 and 'ATTACK_COUNTER_TEXT' in COMBAT_SOURCE)
        # 轮 130（W-05）：部署反制 11 张——消费者证据串在 actions.POST_DEPLOY_COUNTER_EVIDENCE。
        is_deploy_counter = bool(_atk_channel_compiled
                                 and _atk_channel_compiled.get('channel') == 'deploy_counter'
                                 and 'POST_DEPLOY_COUNTER_TEXT' in ACTIONS_SOURCE)
        is_death_observer = bool(re.match(r'^\s*(?:其他)?友方单位被消灭时', text)) \
            and 'dispatch_death_observers' in DEATH_RULES_SOURCE
        from promoted_effects import plan_promoted
        is_promoted = (plan_promoted(text, facts) is not None and "Event('promoted'" in PROMOTION_SOURCE
                       and 'promoted_effects.PromotedEffectRule()' in CARD_RULES_SOURCE)
        is_hq_damage = bool(re.match(r'^\s*本单位对(?:敌方)?总部造成伤害(?:时|后)', text))
        # 轮 128（W-05）：「友方总部受到伤害时，改为由本单位承受。」——消费点＝damage.damage_hq 入口
        # 的 hq_damage_redirect.transfer_to_unit（与总部受伤反制同一入口）。
        is_hq_redirect = bool(re.match(r'^\s*友方总部受到伤害时\s*[，,]\s*改为由本单位承受', text)) \
            and 'hq_damage_redirect' in DAMAGE_SOURCE
        from event_program import plan_event
        shared_damaged = (plan_event('damaged', text, facts) is not None
                          and "plan_event('damaged'" in EVENT_HOOKS_SOURCE
                          and 'triggers.DamagedTriggerRule()' in CARD_RULES_SOURCE)
        shared_action = (plan_event('action_completed', text, facts) is not None
                         and 'act_effects.FriendlyActProgramRule()' in CARD_RULES_SOURCE
                         and "Event('action_completed'" in COMBAT_SOURCE
                         and "Event('action_completed'" in MOVEMENT_SOURCE)
        # 事件观察者必须同时具备：模板命中、生产派发点、事件消费者和规则注册。
        # 判据按机制族派生，不维护逐卡白名单；否则已上线的族会被误计为“只归类未接线”。
        is_enemy_draw_watch = (
            'damage_enemy_hq_on_draw' in names
            and 'def on_cards_drawn' in EVENT_HOOKS_SOURCE
            and "Event('drawn'" in EVENT_HOOKS_SOURCE
            and 'notify_draw(actions' in DECK_SOURCE
            and 'triggers.DrawnTriggerRule()' in CARD_RULES_SOURCE)
        is_hq_defense_gain_watch = (
            'hq_defense_gain_watch' in names
            and 'def on_hq_defense_gained' in EVENT_HOOKS_SOURCE
            and 'class HqDefenseGainedRule' in TRIGGERS_SOURCE
            and 'triggers.HqDefenseGainedRule()' in CARD_RULES_SOURCE)
        is_drawn_card_effect = (
            card_id in executable_drawn_cards
            and "cards=result['drawn']" in DECK_SOURCE
            and 'drawn_card_effects.resolve' in TRIGGERS_SOURCE
            and 'triggers.DrawnTriggerRule()' in CARD_RULES_SOURCE)
        is_resource_slot_order = (
            card_id in executable_resource_slot_orders
            and 'def play_order' in ACTIONS_SOURCE
            and "compiled['run'](self, side" in ACTIONS_SOURCE
            and 'depth_charges_slot_and_hq_smoke' in ACTIONS_SOURCE)
        if is_promoted:
            state = '晋升已接线（完整计划）'
        elif shared_action:
            state = '行动完成已接线（共享观察者）'
        elif shared_damaged:
            state = '受伤已接线（共享完整计划）'
        elif is_enemy_draw_watch:
            state = '抽牌观察者已接线'
        elif is_hq_defense_gain_watch:
            state = '总部防御观察者已接线'
        elif is_drawn_card_effect:
            state = '抽取卡自身触发已接线'
        elif (bool(re.match(r'^(?:所有敌方|敌方|其他友方|友方)[^，。]{0,10}?'
                            r'具有 *[-+]\d+ *行动花费', text))
              and 'action_cost_auras' in ACTIONS_SOURCE
              and 'action_cost_aura_marker' in _crl._source('effects_action_cost_aura.py')):
            # goal 第 10 批（2026-10-16）：「<scope><filter>具有 ±N 行动花费」光环已有消费点——
            # 判定在 `action_cost_auras.delta_for`，消费点＝`actions.Actions.act()` 的行动费计算。
            state = '行动花费光环已接线'
        elif is_resource_slot_order:
            state = '指挥点槽指令已接线'
        elif (basis == '分类器:获得额外槽时'
              and 'CpSlotObserverRule' in CARD_RULES_SOURCE
              and 'cp_slot_gained' in _crl._source('effect_lang.py')):
            # goal 第 4 批（2026-10-16）：「友方额外获得 1 个指挥点槽时，…」已有观察者——
            # 派发点＝`effect_lang._grant_cp_slot` 排出的 `cp_slot_gained`，消费端＝`cp_slot_observers`。
            state = '获得额外槽时已接线'
        elif is_counter_family:
            # 轮 131（W-05）：剩余反制族（指令/回合结束/友方死亡/抽牌）——通道证据串存活检查通过。
            state = counter_family_state
        elif is_order_counter:
            state = '有意拒绝（反制未建模）'
        elif is_random_split_refused:
            state = '有意拒绝（随机分配细则未核实）'
        elif is_order_observer:
            state = '使用指令观察者已接线'
        elif is_needs_hq_keyword:
            state = ('总部关键词已接线' if 'hq_keywords' in COMBAT_SOURCE
                     else '需总部关键词（执行期拒绝）')
        elif is_move_observer:
            state = '移至前线观察者已接线'
        elif is_move_front:
            state = '移至前线已接线'
        elif is_friendly_attacked:
            state = '受击前反应已接线'
        elif is_attack_counter:
            state = '攻击时反制已接线'
        elif is_kill_clause:
            state = '击杀触发已接线'
        elif is_attack_after:
            state = '攻击后已接线'
        elif is_attack_clause:
            state = '攻击时已接线'
        elif is_death_observer:
            state = '死亡观察者已接线'
        elif is_hq_damage and 'HQ_DAMAGE_CLAUSE_RE' in EVENT_HOOKS_SOURCE:
            state = '对总部伤害已接线'
        elif is_hq_redirect:
            state = '总部受伤转移已接线'
        elif hooks and 'turn_end_board_triggers' in TURN_FLOW_SOURCE:
            state = '回合结束已接线'
        elif is_turn_start and 'turn_start_board_triggers' in TURN_FLOW_SOURCE:
            state = '回合开始已接线'
        elif is_deploy and 'DeployEffectRule' in CARD_RULES_SOURCE:
            state = '部署已接线'
        elif is_deploy and _conditional_branch_wired(text, row.get('type')):
            state = '部署已接线'
        # 轮 201：**静态规则面**（常驻陈述＋已实现消费者）⇒ 独立桶「静态规则已接线」
        elif _static_rule_face_covered(text):
            state = '静态规则已接线'
        # 轮 207：敌方回合结束反制分支（a_bridge_too_far）
        elif _turn_end_counter_covered(text, row.get('type')):
            state = '回合结束已接线'
        # 轮 212：整卡单句亡计且正文计划可执行
        elif _deathrattle_plan_covered(text):
            state = '死亡观察者已接线'
        # 轮 221：部署句＋亡计句双段
        elif _deploy_and_death_covered(text, row.get('type')):
            state = '部署已接线'
        # 轮 223：内置限制族（无法被敌方指令指定／无法攻击敌方总部）
        elif _builtin_restriction_covered(text):
            state = '静态规则已接线'
        # 轮 224：抉择族（两支可执行＋play_order 传 choice）
        elif _choice_runtime_covered(text):
            state = '打出即结算'
        # 轮 227：持续静态光环（auras.board_auras 消费）
        elif _static_stat_aura_covered(text):
            state = '光环已接线'
        # 轮 228：伤害事件→总部防御（on_unit_dealt_damage 消费链）
        elif _hq_defense_event_covered(text):
            state = '伤害事件已接线'
        # 轮 231：相邻光环（auras 相邻格作用域）
        elif _adjacent_aura_covered(text):
            state = '光环已接线'
        # 轮 234：相位条件自光环（auras 相位求值）
        elif _phase_aura_covered(text):
            state = '光环已接线'
        # 轮 237（R51）：对抗条件攻击加成（combat 攻/守双向）
        elif _conditional_attack_covered(text):
            state = '静态规则已接线'
        # 轮 244（R46）：构筑之外（取牌原语已接线）
        elif _outside_deck_covered(text):
            state = '构筑之外已接线'
        # 轮 246：移动观察者「本体从句」（撤退等）
        elif _move_observer_self_body_covered(text):
            state = '移动观察者已接线'
        # 轮 248：晋升触发面（promotion.promote 唯一出口）
        elif _promote_face_covered(text):
            state = '晋升触发已接线'
        # 轮 249：总部事件观察者
        elif _hq_event_face_covered(text):
            state = '总部事件已接线'
        # 轮 253：模板已生效、仅回执未认账的静态卡（逐卡运行验证过）
        elif _static_verified_aura_covered(text):
            state = '光环已接线'
        elif _static_verified_restriction_covered(text):
            state = '静态规则已接线'
        # 轮 254：触发头派发（部署 producer）
        elif _dispatch_credit_covered(text):
            state = '触发派发已接线'
        # 轮 260：既有实现层已生效（如 smoke_loss_rules）
        elif _existing_layer_covered(text):
            state = '触发派发已接线'
        # 轮 251：回合结束观察者（专用计划）
        elif _turn_end_face_covered(text):
            state = '回合结束已接线'
        # 轮 198：部署句不在句首的窄规则（`7th_brigade`）——通用执行器接不到，窄规则已接管
        elif _deploy_tail_rule_covered(text):
            state = '部署已接线'
        # 轮 199：中段部署句尾部可编译（`panzer_iiif`／`p1y_ginga`）
        elif _deploy_tail_compiled_covered(text, row.get('type')):
            state = '部署已接线'
        # 轮 199：按部署位置授予关键字（`27th_mg_battalion`）
        elif _positional_keyword_covered(text):
            state = '部署已接线'
        elif re.match(r'^\s*(?:本单位\s*)?行动后\s*[，,]\s*(?:升为|获得|具有|得到)', text) \
                and 'ActEffectRule' in CARD_RULES_SOURCE:
            state = '行动后已接线'
        elif any(name in passive_wired for name in names):
            state = '被动已接线'
        elif any(name in surcharge_wired for name in names):
            # goal 第 14 批：「敌方指向或攻击本单位时，+N 花费」的加费已接
            # （消费点＝`actions.act(extra_cost=…)` 与 `play_order` 的指向加费）
            state = '指向加费已接线'
        elif any(name in pincer_wired for name in names):
            # goal 第 20 批：钳击配对加成已接（消费点＝current_stats／act／combat.keywords）
            state = '钳击加成已接线'
        elif (any(name in ('damaged_transfer_to_pincer_partner',
                           'damaged_transfer_to_self_from_named') for name in names)
              and '_dmg.on_unit_damaged_bodies' in EVENT_HOOKS_SOURCE):
            # goal 第 24 批：**受伤转移** body 由 `event_hooks.on_unit_damaged` 调用族层执行体
            state = '受伤转移已接线'
        elif (names and names[-1] == 'restriction_standing_marker'
              and "'无法被压制' in text" in _crl._source('facts.py')):
            # goal 第 24 批：常驻禁制按牌文在查询时判定（`facts.Instance.pin`）
            state = '常驻禁制已接线'
        elif (names and names[-1] == 'pin_immunity'
              and 'immune_to_pin' in _crl._source('pincer_rules.py')
              and 'pincer_rules' in _crl._source('facts.py')):
            # goal 第 21 批：「钳击：无法被压制。」的消费点在 `facts.Instance.pin`
            state = '钳击免疫已接线'
        elif any(name in aura_wired for name in names):
            state = '光环已接线'
        elif card_id in card_rule_claims:
            # 第四十四批：逐卡规则层（`text_pattern` 命中 ＋ 该 kind 有生产派发点）。
            # 放在"具体触发判定"之后、`打出即结算`之前：更具体的判定优先，
            # 但"打出即结算"只是**触发依据已知**、不等于引擎能执行，故让位于逐卡规则。
            state = '卡片规则已接线（逐卡）'
        elif is_deploy_counter:
            # 轮 130（W-05）：部署反制通道（证据串存活检查通过）——放在逐卡层之后，
            # 已有逐卡标签的 6 张保持原标签（计数不变），只把无标签的（aerial_reconnaissance）接上。
            state = '部署反制已接线'
        elif is_turn_end_observer:
            # goal 第 22 批：**回合结束观察者**的专属标签——只在逐卡层没有别的标签时使用
            # （更具体的既有判定优先，避免重贴已接线卡的标签）
            state = '回合结束观察者已接线'
        elif is_deploy_observer:
            # goal 第 12 批：**部署观察者**的专属标签——只在逐卡层没有别的标签时使用
            # （更具体的既有判定优先；本分支专门给"新接入观察者、此前记为未接线"的卡，
            #  如 `1st_infantry_regiment`）。
            state = '部署观察者已接线'
        elif (any(name == 'end_turn_hand_join' for name in names)
              and 'effects_end_turn_hand_join' in _source('turn_flow.py')
              and 'end_turn_hand_join' in _source('effects_end_turn_hand_join.py')):
            # 轮 174（轮 173 承接）：**敌方回合结束按指挥点从手牌加入战场**（`ki61ii_tony`，R43）——
            # 消费点＝`TurnFlow.end` 反制循环之后的 `effects_end_turn_hand_join.resolve`；
            # 这里用**证据串存活检查**（两处源码都必须真实存在），否则不贴"已接线"标签。
            state = '回合结束手牌加入已接线'
        elif any(name in ('order_damage_overflow_hq', 'order_damage_overflow_resistance',
                          'order_damage_overflow_random') for name in names):
            # 轮 132（W-03 余量）：**指令路径的溢出伤害**三张（battery／arming_the_resistance／firebomb）。
            # 消费点＝模板自身 run（`effects_order_overflow`），溢出量口径见其 assumption。
            state = '溢出伤害已接线'
        elif any(name == 'damage_ground_or_hq' for name in names):
            # 轮 148（W-01 余量）：`p40_kittyhawk`「部署：对 1 个敌方陆军或总部造成 2 点伤害」——
            # 选靶约定：HQ 沿用 'HQ' 哨兵、单位限敌方陆军、无目标拒绝；消费点＝模板自身 run。
            state = '部署选靶已接线'
        elif _is_hq_grant_tail_card(text):
            # 轮 145（W-02 收官）：主句编译成功但整卡还带**总部能力授予句**（contest_doctrine）——
            # play_order 在结算后由 `_apply_hq_grant_tail` 挂能力，receipt 按总部能力记状态。
            state = _hq_grant_tail_state(text)
        elif any(name == 'turn_friendly_air_attack_and_blitz' for name in names):
            # 轮 145（W-05）：`admiral_yamamoto`「本回合，所有友方空军具有 +1 攻击力和闪击」
            # 消费点＝模板自身 run（临时增益账本＋回合结束移除的闪击登记）。
            state = '回合友方空军已接线'
        elif any(name in ('turn_cost_zero_and_overflow_grant',
                          'turn_soviet_attack_and_overflow_grant') for name in names):
            # 轮 133（W-03 第二批）：**本回合授予**（行动费归零／+N 攻击＋攻击溢出转总部）两名指令
            # （turning_point／ura）。消费点＝模板 run（`effects_turn_overflow_grant`）＋
            # `overkill_rule.grant_overflow` → `combat.attack` 的既有溢出派发点。
            state = '溢出授予已接线'
        elif _is_deploy_keyword_count_buff(text):
            # 轮 139（W-05）：`132nd_omsk`「部署：每有 1 个对战词条数不小于 2 的友方单位，获得一次 +1+1。」
            # 消费点＝`deploy_effects.DeployEffectRule` 内的 `effects_combat_keywords` 部署计划
            # （按当前友方场上词条数 ≥N 的单位数给自身叠加 +K/+K）。
            state = '部署计数自增益已接线'
        elif (any(name in ('retreat_enemy_frontline_then_add_named',
                            'momentum_add_named_to_frontline',
                            'add_two_named_one_frontline',
                            'destroy_infantry_then_lose_slot',
                            'retreat_all_enemies_then_maybe_end_turn') for name in names)
              and any(name in _source('actions.py') for name in names)
              and any(name in _source('effects_batch_176.py')
                      or name in _source('effects_batch_181.py')
                      or name in _source('effects_batch_182.py')
                      for name in names)):
            # 轮 176：`airdrop`「…然后若前线没有单位，将 2 个「第 2 伞兵旅」加入前线」——整句模板在同一 run 里
            # 判条件并执行；已登记进 `actions._CONDITION_AWARE_TEMPLATES` ⇒ 不再 fail-closed。
            # 证据串存活检查：白名单条目与模板实现都必须真实存在，否则不贴标签。
            state = '条件指令已接线'
        elif (any(name == 'temp_support_attack' for name in names)
              and row.get('type') == 'order'
              and 'temp_support_attack' in _source('effects_batch_177.py')):
            # 轮 177：`patriotic_firestorm`「本回合，友方支援阵线所有单位具有 +2 攻击力。」——
            # 分类器把「本回合」当条件、未落进「打出即结算」；但整句由本模板在 play_order 里执行
            # （写 temporary_buffs 临时账，回合结束回收）⇒ 证据串存活即贴已接线。
            state = '回合临时增益已接线'
        elif (any(name in ('aura_light_infantry_alpine', 'aura_left_op_cost_minus_one')
                  for name in names)
              and ('keywords' in _source('auras.py') or 'left_of_source' in _source('auras.py'))
              and ('aura_light_infantry_alpine' in _source('effects_batch_178.py')
                   or 'aura_left_op_cost_minus_one' in _source('effects_batch_181.py'))):
            # 轮 178：`67th_baranovichi`「友方「轻步兵」具有山地。」——静态词条光环；
            # 消费点＝`combat.Combat.keywords` 的 aura `keywords` 槽（证据串存活检查）。
            state = '光环已接线'
        elif (any(name in ('timed_no_orders', 'timed_no_ground_attack', 'timed_no_deploy')
                  for name in names)
              and 'timed_restriction' in _source('timed_restriction.py')
              and ('timed_restriction' in _source('actions.py') or 'timed_restriction' in _source('combat.py'))
              and ('timed_no_orders' in _source('effects_batch_178.py')
                   or 'timed_no_deploy' in _source('effects_batch_179.py'))):
            # 轮 178：`elusive_force`／`mud`——限时限制；消费点＝`play_order`(no_orders) 与 `Combat.attack`
            # (no_ground_attack) 的守卫（证据串存活检查：账本＋至少一个消费点＋模板实现）。
            state = '限时限制已接线'
        elif ('若卡组顶是海军牌' in (text or '')
              and 'naval_condition_clause' in _source('actions.py')
              and 'deck_top_has_naval' in _source('naval_rules.py')):
            # 轮 190：卡组顶海军条件族（blockade／u16／uss_archerfish／uss_fitch）——
            # 主句模板已接线＋条件尾由 naval_condition_clause.apply 消费（判据＝naval_rules.deck_top_has_naval，
            # 本轮由「仅授予面」修正为「牌面实际判定」）。证据串存活检查：动作侧调用＋判据存在。
            state = '条件指令已接线'
        elif _used_card_face_covered(text):
            # 轮 191：「使用某类牌时/后」触发族——触发面由 `used_card_face.main_hook` 派发
            # （`actions.py` 的 deploy 与 play_order 两处调用），正文每子句可编译，且**整卡无未覆盖句**。
            state = '使用牌触发已接线'
        elif _is_play_and_resolve(row.get('type'), basis, text):
            # 「指令/主动」＝打出即结算。**必须是 `order`**：分类器也会把少量非指令牌
            # （如 `2_pounder`「对抗坦克时，具有 +1 攻击力。」）标成分类器:指令/主动，
            # 那些是**条件型被动**，不能靠卡类型蒙混过关。
            state = '打出即结算'
        elif intentional:
            # 有意拒绝＝**没有其它已接线路径**、且亡计未被冻结表/子句覆盖（原实现故意保守）
            state = '有意拒绝（待规则依据或实现）'
        elif _order_realplay_covered(text):
            # 轮 264：指令的真实 play_order 已实测出可观察效果（order_lab 严格判据）。
            state = '打出即结算'
        elif _named_use_channel(text):
            # 轮 343（W-02）：具名“使用X时”观察者（1081st：友方使用“爆破”时…）
            # 派发点＝Actions.play_order 的钩子（named_use_observer.on_order_played），行为已实测。
            state = '使用牌触发已接线'
        elif known:
            state = '触发已归类但未接线'
        else:
            state = '触发未知'
        rows.append({'card_id': card_id, 'name': row['name'], 'templates': names,
                     'basis': basis, 'state': state})
    # 第六批后置扫描：**多触发卡**的逐段复核。
    # 背景（task-4 实测报出）：per-card state 是按"命中的那条触发"给的，一张牌追加一条未接线从句
    # 仍会读作「已接线」。逐段复核把一个"首段已接线、另有未接线段"的卡从已接线状态**移回缺口**，
    # 并带上那一段的原文，便于逐张裁定。方向是**收紧**（宁缺勿错），不会把缺口说小。
    multi_trigger_unwired = _scan_multi_trigger(facts, card_rule_claims, rows)
    # 第八批**效果级诊断**：只产出候选清单，**不改任何状态计数**。
    # 理由：第七批的自造判据被独立对抗验证推翻过一次（4 张误伤），第八批又被 task-13 推翻一处
    # （把"阻断继承的标记"误当触发头）。现在按三档如实分类，并把**报告范围**与**首句无落点**显式报出
    # （task-13 实测：全卡范围内 66 张带 gap，而已接线行内只有 3 张；20 张卡的首句其实也没有落点）。
    effect_level, effect_level_adjudication = {}, {}
    first_sentence_unlanded = []
    all_rows_gap_cards = []
    for row in rows:
        card_id = row['card_id']
        all_gaps = effect_level_unwired(facts, card_id, card_rule_claims)
        if all_gaps:
            all_rows_gap_cards.append(card_id)
        if '已接线' not in (row.get('state') or ''):
            continue
        headed = [gap for gap in all_gaps if gap['head_kind'] == 'headed']
        soft = [gap for gap in all_gaps if gap['head_kind'] in ('blocked', 'marker')]
        if headed:
            effect_level[card_id] = {'was_state': row['state'], 'gaps': headed}
        if soft:
            effect_level_adjudication[card_id] = {'was_state': row['state'], 'gaps': soft}
        first_only = effect_level_unwired(facts, card_id, card_rule_claims, include_first=True)
        if any(gap['index'] == 0 for gap in first_only):
            first_sentence_unlanded.append(card_id)
    totals = {}
    for row in rows:
        totals[row['state']] = totals.get(row['state'], 0) + 1
    by_template = {}
    for row in rows:
        if row['state'] in ('触发已归类但未接线', '触发未知'):
            for name in row['templates']:
                by_template.setdefault(name, []).append(row['card_id'])
    return {'grant_consumer_selfcheck': {'passed': all(c['ok'] for c in checks.values()) and all(c['ok'] for c in grant_checks),
                                              'checks': checks, 'cards': grant_checks,
                                              'evidence_level': '源码结构；非行为或官方校准'},
            'effect_level_diagnostic': {
                'count': len(effect_level), 'cards': effect_level,
                'needs_adjudication': {'count': len(effect_level_adjudication),
                                       'cards': effect_level_adjudication},
                'first_sentence_unlanded': {'count': len(first_sentence_unlanded),
                                            'cards': first_sentence_unlanded},
                'all_rows_gap_cards': {'count': len(all_rows_gap_cards),
                                       'note': '全卡范围内的判据读数（不止「已接线」行）；'
                                               '报告主计数只覆盖已接线行，两者不可混读'},
                'changes_states': False,
                'note': '只读数不改状态：判据已经两轮独立对抗验证（task-11／task-13）各推翻一处，'
                        '接入状态前必须先按 `headed` 档做逐卡行为证明',
                'criterion': '第 2 句起、`headed`（TRIGGER_HEAD_RE／extract_trigger_clause）'
                             '或 `blocked`／`marker`（阻断继承但无头）且无落点（编译且语义完整／'
                             '亡计子句／部署·回合结束 IR）；跳过卡片规则层整卡声称与纯澄清句'},
            'card_rule_layer': {'wired': card_rule_claims,
                                'undrained_rule_events': card_rule_undrained,
                                'not_served_by_rule': card_rule_unserved,
                                'dispatch_evidence': card_rule_evidence,
                                'selfcheck': {
                                    'no_missing_dispatch_site': all(
                                        not ev['missing'] for ev in card_rule_evidence.values()
                                        if ev['registered']),
                                    'unregistered_kinds': sorted(
                                        kind for kind, ev in card_rule_evidence.items()
                                        if not ev['registered']),
                                    'wired_count': len(card_rule_claims),
                                    'undrained_count': len(card_rule_undrained),
                                    'not_served_count': len(card_rule_unserved)}},
            'complete_cards': len(rows), 'rows': rows, 'by_state': totals,
            'needs_wiring_by_template': {k: v[:8] for k, v in
                                         sorted(by_template.items(), key=lambda x: -len(x[1]))},
            'wired_counts': {'trigger_rules': len(trigger_wired),
                             'passive_templates': len(passive_wired),
                             'aura_templates': len(aura_wired)}}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--json', default='')
    args = parser.parse_args()
    report = audit(CardFacts())
    print('纳入统计的卡（编译命中 ＋ 卡片规则层）：%d 张' % report['complete_cards'])
    for state, count in sorted(report['by_state'].items(), key=lambda x: -x[1]):
        print('  %-22s %4d 张' % (state, count))
    wiring_needed = sum(count for state, count in report['by_state'].items()
                        if state in ('触发已归类但未接线', '触发未知')
                        or state.startswith('缺接线（多触发'))
    print('→ **缺接线（编译了但跑不到）**：%d 张' % wiring_needed)
    if report['needs_wiring_by_template']:
        print('按模板（前 8 张卡号）：')
        for name, cards in list(report['needs_wiring_by_template'].items())[:12]:
            print('    %-28s %s' % (name, ', '.join(cards)))
    print('接线表规模：%s' % report['wired_counts'])
    layer = report['card_rule_layer']
    print('卡片规则层（逐卡规则）：已接线 %d 张／规则在但引擎无派发点 %d 张／规则未实现该卡子句 %d 张'
          % (layer['selfcheck']['wired_count'], layer['selfcheck']['undrained_count'],
             layer['selfcheck']['not_served_count']))
    for card_id, info in sorted(layer['wired'].items()):
        print('    已接线 %-32s %s ← %s' % (card_id, info['kind'], ','.join(info['rules'])))
    for card_id, info in sorted(layer['undrained_rule_events'].items()):
        print('    缺口   %-32s %s（%s）' % (card_id, info['kind'], info['reason']))
    for card_id, info in sorted(layer['not_served_by_rule'].items()):
        print('    缺口   %-32s %s（%s）' % (card_id, info['kind'], info['reason']))
    print('授予消费者源码自检：%s' % ('PASS' if report['grant_consumer_selfcheck']['passed'] else 'FAIL'))
    print('卡片规则层派发点自检：%s（未登记派发点的 kind：%s）'
          % ('PASS' if layer['selfcheck']['no_missing_dispatch_site'] else 'FAIL',
             '、'.join(layer['selfcheck']['unregistered_kinds']) or '无'))
    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                           encoding='utf-8')
        print('已写', args.json)
    return 0 if (report['grant_consumer_selfcheck']['passed']
                 and layer['selfcheck']['no_missing_dispatch_site']) else 1


if __name__ == '__main__':
    raise SystemExit(main())
