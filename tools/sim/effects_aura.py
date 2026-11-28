"""光环／静态面板修正层：**不含任何计数**的面板与伤害修正。

为什么单列一层：拆分后新增模板只写在各自的 `effects_*.py` 里，由
`effect_registry.discover()` 按文件名自动发现，**不需要也不得**修改 effect_lang.py。
本模块与并行层 `effects_scaling.py`（T8：按数量缩放的动态值）严格分工：

  · 本层（T7）：牌文里**没有**"每有／每比／等同于／累计／按…数"这类计数依据，
    数值是牌文写死的常量（`+2`／`-1`／`为 25`／`翻倍`）。
  · T8：数值依赖计数量（"每有 1 个相邻单位"、"等同于友方剩余指挥点数"）。

边界不是靠自觉：本层每条句子的**从句剥离后正文**先过 `COUNTING_RE`，出现计数词就整条
拒绝（`_sole_effect_match` 返回 None），所以「每有 1 个相邻单位，受到的伤害 -2。」
（48th_armored_infantry）与「每有 1 个攻击力不小于 4 的友方单位，友方总部受到的伤害 -1。」
（m6）这类句子**不会**落进本层，而是留给 T8。

## 本层的判定口径（三条，都收紧在"宁可拒绝也不近似"）

1. **整张牌只有这一句效果**（`_sole_effect_match`，与 `effects_targeting.py` 同一形状）：
   命中句必须是牌文里**唯一**的非从句句；其余句子只允许是纯触发／条件从句（含 effect_lang
   统一守卫产生的等长 `〇` 掩码）。于是「使友方总部的防御力为 25。从卡组顶移除 10 张牌。」
   （alpenfestung）与「无法被压制或被抑制。对抗陆军时，受到的对战伤害 -1。」
   （252nd_rifles_vet）**整条拒绝**——只编译其中一句会把"部分语义"当完整。
2. **对象必须在闭集里**（`_parse_subject`）：总部／本单位／"所有[友方|敌方]单位"／
   "1 个[友方|敌方]单位"。卡组、手牌、引号卡名、混合对象（"步兵和总部"）、"所有单位"
   （双方还是单方未核实）一律返回 None。
3. **说不清的一律拒绝**：见模块末尾"明确拒绝"清单与测试文件里的真实反例。
4. **静态光环必须无条件**（`_sole_bare_match`，只服务 `static_stat_aura`）：句首出现任何
   触发／条件从句（"本单位在前线时，…"）就整条拒绝——光环规格契约里没有条件槽，接了就是
   错语义。含"直到／本回合／回合开始时"等时序词的写法同样拒绝（那些是 `temporary_buff`
   那类一次性授予，不是常驻光环）。

## 已编译模板（每条都有真实牌文正例；逐卡命中 pin 在测试里）

  · `aoe_defense_other_friendly`：「使其他友方单位获得 +N 防御力。」
        正例 26_engineer_regiment「部署：使其他友方单位获得 +2 防御力。」
        边界：torrential_rain「使所有友方步兵和总部获得 +3 防御力，使其他友方单位获得
        +2 防御力。」不命中（同句还有未建模的混合对象）；「使所有友方单位获得 +N 防御力」
        留给历史模板 aoe_defense_friendly（"所有"≠"其他"）。
  · `defense_set`：「使<对象>的防御力为 N。」（绝对设定，不是增减）
        正例 great_patriotic_war「使双方总部的防御力为 12。」
             monsoon_rot「使所有敌方单位的防御力为 1。」
             no_9_commando「部署：使 1 个敌方单位的防御力为 1。」（需指定目标）
        边界：naval_support「使 1 个单位的攻击力等同于其防御力。」（"等同于"属 T8 且对象不同）
              ；alpenfestung／ancient_empire 有未建模尾句 → 整条拒绝。
  · `panel_double`：「将<对象>的攻击力和防御力翻倍。」
        正例 strategic_planning「将所有友方单位的攻击力和防御力翻倍。」
             patriotic_zeal「将 1 个友方单位的攻击力和防御力翻倍。」（需指定目标）
             1st_texas_infantry「友方额外获得 1 个指挥点槽时，将本单位的攻击力和防御力翻倍。」
        边界：dilemma「将 1 个单位的攻击力和行动花费交换。」（交换≠翻倍）
  · `in_hand_cost_delta`：「若在[手牌中|手中]，<触发>时，获得 ±N 花费。」（本层命中最多，5 张）
        正例 39th_bologna_regiment「若在手牌中，友方单位被消灭时，获得 +1 花费。」
             wellington「若在手牌中，友方使用指令时，获得 -2 花费。」
             sturmbrigade_rhodos／mig_3／34th_guards
        边界：4th_guards_rifles「若在手中，敌方**每抽 1 张牌**，获得 -1 花费。」（计数触发→T8）
              ；mikawa_regiment「部署：使友方手牌获得 +1 花费。」（历史 hand_cost_delta 的
              "整个手牌"主体，不是这张牌自己）
  · `hq_damage_reduction`：「友方总部受到的伤害 -N。」（被动修正）
        正例 593rd_jasco「友方总部受到的伤害 -1。」
        边界：m6「每有 1 个攻击力不小于 4 的友方单位，友方总部受到的伤害 -1。」（计数→T8）
  · `unit_combat_damage_reduction`：「[对抗<兵种>时，]受到的对战伤害 -N。」（被动修正）
        正例 p39_airacobra「对抗陆军时，受到的对战伤害 -2。」
        边界：48th_armored_infantry「每有 1 个相邻单位，受到的伤害 -2。」（计数→T8；
              且是"受到的伤害"而非"受到的对战伤害"）
  · `unit_combat_damage_cap`：「本单位受到的对战伤害至多为 N。」（被动修正）
        正例 2nd_california「本单位受到的对战伤害至多为 1。」
        边界：162nd_regiment「友方步兵受到的对战伤害至多为 2。…」主体是群体而非本单位，
              且第二句未建模 → 整条拒绝。
  · `unit_combat_damage_multiplier`：「本单位受到的对战伤害翻倍。」（被动修正）
        正例 2nd_marines_battalion「本单位受到的对战伤害翻倍。」
        边界：2nd_california 是"至多为"（上限）而不是倍率。
  · `static_stat_aura`：「（所有｜其他｜全体｜全部）友方<筛选词>具有 +N 攻击力[和 +M 防御力]。」
        **静态群体光环**，本模块只登记光环规格，面板由 `tools/sim/auras.py`
        （`facts.Instance.current_stats(facts, gs)` 的读取方）消费。
        正例（6 张）type_92_105mm_field_gun／type_97_chiha「所有友方步兵具有 +1 攻击力。」
             type_93「其他友方单位具有 +1 攻击力。」／p38d_lightning「所有友方轰炸机具有 +2 攻击力。」
             ／storm_division「其他友方日本单位具有 +2 攻击力。」
             ／1st_london_brigade「其他友方英国陆军具有 +2 攻击力。」
        边界：筛选词解析不了（392nd_rifles_vet 的"受伤"／panzer_iiie 的"闪击坦克"／
             royal_west_kents 的"守护"／type_4_chito 的"冲击"）、带条件从句
             （wolves_of_tuscany 的"本单位在前线时"／m8_greyhound）、带时序词
             （admiral_yamamoto／patriotic_firestorm／ura 的"本回合"）、计数（sdf 的"每有"）、
             多句或数值串没被整段解释（matilda_frog／pb2y_coronado／royal_west_kents 的"和闪击"）
             一律拒绝。详见该模板上方的注释块。

四条"受到的伤害"模板与 `damage_multiplier_vs`／`damage_bonus_vs` 同口径：`run` **只登记**
被动修正规格；**第二十一批起**由 `tools/sim/passives.py` 真正消费并接入 `combat.py` 的
对战伤害与总部伤害入口（不是"登记了就算生效"）。`static_stat_aura` 的读取方是 `auras.py`。

## 明确拒绝的句式（真实牌文，测试里逐卡断言不命中）

  · 「友方指令造成的伤害 +1。」（j1n1_gekko／kawanishi_h6k／m6a1_seiran）：
    **已被历史模板 `damage_bonus_vs` 命中**（逐卡实测），历史模板在 `PRIORITY_HEAD` 里恒先于
    本层，本层再写一份是死代码——该语义应由 effect_lang 的模板承担（不在本层写域）。
    「所有友方步兵具有 +1 攻击力。」原本也属这一类；第二十一批 effect_lang 让 `attack_delta`
    拒绝整组写法后，已由本层的新模板 `static_stat_aura` 接手（不再是拒绝项）。
  · 静态群体光环的拒绝项（真实牌文）：`wolves_of_tuscany`／`m8_greyhound`（条件从句里带
    "本单位在前线时"，而光环规格契约没有条件槽）、`admiral_yamamoto`／`patriotic_firestorm`
    ／`ura`（时序词"本回合"）、`sdf`（"每有"计数 → T8）、`392nd_rifles_vet`／`panzer_iiie`
    ／`royal_west_kents`／`type_4_chito`（筛选词是能力词）、`511th_regiment_vet`（"防御力为 1 的"
    面板条件无槽位）、`matilda_frog`／`pb2y_coronado`（多句）。
  · 「每有 1 个相邻单位，受到的伤害 -2。」（48th_armored_infantry）、
    「每有 1 个攻击力不小于 4 的友方单位，友方总部受到的伤害 -1。」（m6）、
    「每回合，友方总部累计失去的防御力至多为 4。」（seagull）：含计数 → T8。
  · 「攻击力不小于 4 的友方陆军造成的伤害 +3。」（110_panzergrenadier）：来源侧筛选
    （攻击力门槛）要在**造成伤害的那一刻**判定攻击者的面板，属于战斗层钩子，本层只登记常量。
  · 「友方单位的重甲也降低指令伤害。」（kv2）：重甲与指令伤害的交互未建模。
  · 「双方总部无法获得防御力。」（kagoshima_regiment）：静态禁令需要一个新状态位，
    本层不私自新增状态。
  · 「友方总部获得防御力时，额外获得 1 点。」（111th_indian_brigade）：触发式增益改写，
    需要"获得防御力"事件钩子。
  · 「本单位在前线时，友方总部的防御力无法降为 1 以下。」（m26_pershing）：条件＋下限。
  · 「若在手中，敌方每抽 1 张牌，获得 -1 花费。」（4th_guards_rifles）：触发本身按**抽牌数**
    计数（T8），与 `in_hand_cost_delta` 的静态形态划清界限；`5th_regiment`「…若在场上，
    获得 +2+1，若在手中，获得 -2 花费。」同句并存两种形态，也整条拒绝。

## 随机

本层九条模板都是常量写法，**不调用 rng**（无随机）。测试对源码做静态检查，确保没有
`random`／`rng` 依赖。
"""
import re

from actions import Mutation
from effect_registry import declare_priority, pattern
from facts import FRONTLINE, HAND, SUPPORT

# 本层模板的择优顺序（＝定义顺序，末尾交给注册表）。
# 为什么可以安全声明：正例在**加入本层前全部是未命中牌**，已逐卡 pin（测试里的 PINNED_HITS），
# 且没有一张既有牌因为本层而改选模板（测试逐卡验证；历史 PRIORITY 头恒在本层之前）。
PRIORITY = ('aoe_defense_other_friendly', 'defense_set', 'panel_double',
            'static_stat_aura', 'in_hand_cost_delta', 'hq_damage_reduction',
            'unit_combat_damage_reduction', 'unit_combat_damage_cap',
            'unit_combat_damage_multiplier')

# 结算时机前缀：不是效果本身，允许出现在效果句首（与 effects_targeting 同口径）
EFFECT_PREFIXES = ('部署：', '亡计：', '指令：')

# 句首触发／条件从句（与 effect_lang.TRIGGER_HEAD_RE／CONDITION_HEAD_RE 同口径）
_TRIGGER_HEAD_RE = re.compile(r'^([^，。]{2,44}?[时后])[，,]')
_CONDITION_HEAD_RE = re.compile(r'^((?:若|如果)[^，。]{0,40})[，,]')
# effect_lang.mask_trigger_clauses 把从句替换成**等长 〇**：掩码文本也要能被本层命中，
# 否则统一守卫会把本层判定成"只在触发从句里命中"而丢弃（见 effect_lang._matches）。
_MASKED_HEAD_RE = re.compile(r'^(〇+)[，,]')
# "整句只是一个从句"（用于放行别的句子）；从句内不允许逗号
CLAUSE_ONLY_RE = re.compile(r'^(?:[^，。]{2,44}?[时后]|(?:若|如果)[^，。]{0,40})[，,]?$')
# 计数依据：出现即拒绝（T8 的写域）
COUNTING_RE = re.compile(r'每|等同于|累计|此前|按[^，。]{0,6}(?:数|量)')

# ── 对象闭集 ────────────────────────────────────────────────
# 键是**去空白**后的写法（牌文里是"1 个敌方单位"，查表前先 `_norm_subject`）。
# 总部（只有 defense_set 接受；面板翻倍没有总部写法）
HQ_SUBJECTS = {'友方总部': ('self',), '敌方总部': ('opp',), '双方总部': ('self', 'opp')}
# 单位：'self'＝来源自身；sides 是**相对**阵营（运行时再按 side_ 换成实际阵营）
UNIT_SUBJECTS = {
    '本单位': {'scope': 'self'},
    '所有友方单位': {'scope': 'units', 'sides': ('self',), 'all': True},
    '全部友方单位': {'scope': 'units', 'sides': ('self',), 'all': True},
    '所有友方目标': {'scope': 'units', 'sides': ('self',), 'all': True},
    '所有敌方单位': {'scope': 'units', 'sides': ('opp',), 'all': True},
    '所有敌方目标': {'scope': 'units', 'sides': ('opp',), 'all': True},
    '1个友方单位': {'scope': 'units', 'sides': ('self',), 'all': False},
    '1个友方目标': {'scope': 'units', 'sides': ('self',), 'all': False},
    '1个敌方单位': {'scope': 'units', 'sides': ('opp',), 'all': False},
    '1个敌方目标': {'scope': 'units', 'sides': ('opp',), 'all': False},
    '1个单位': {'scope': 'units', 'sides': ('self', 'opp'), 'all': False},
    '1个目标': {'scope': 'units', 'sides': ('self', 'opp'), 'all': False},
}

ASSUMPTION_SOURCE = ('"其他友方单位"的排除对象＝调用方传入的 target 实例；未传 target 时'
                     '无法判定来源，按"所有友方单位"处理并在返回值如实标注 source_known=False')

# 「使<对象>的防御力为 N」／「将<对象>的攻击力和防御力翻倍」
DEFENSE_SET_RE = re.compile(r'使 *(?P<who>[^，。；]{1,14}?)的防御力为 *(?P<value>\d+)')
PANEL_DOUBLE_RE = re.compile(r'将 *(?P<who>[^，。；]{1,14}?)的攻击力和防御力翻倍')
# 「使其他友方单位获得 +N 防御力」
OTHER_DEFENSE_RE = re.compile(r'使其他友方单位获得 *(?:\+)?(?P<value>\d+) *(?:点)?防御力')
# 「[对抗<兵种>时，]受到的对战伤害 -N」
COMBAT_REDUCTION_RE = re.compile(r'受到的对战伤害 *-(?P<value>\d+)')
COMBAT_CAP_RE = re.compile(r'本单位受到的对战伤害至多为 *(?P<value>\d+)')
COMBAT_MULTIPLIER_RE = re.compile(r'本单位受到的对战伤害翻倍')
HQ_REDUCTION_RE = re.compile(r'友方总部受到的伤害 *-(?P<value>\d+)')
# "对抗<兵种>时"的条件前缀（用于 passive spec；解析不了就整条拒绝）
VERSUS_RE = re.compile(r'^对抗(?P<versus>[^，。]{1,6})时$')
# 静态群体光环：「（所有|其他|全体|全部）友方<筛选词>具有 +N 攻击力[和 +M 防御力]」
# 头段只吃"范围＋友方＋筛选词＋具有"，数值串交给 BONUS 正则**整段解释**（多一个"和闪击"就拒绝）。
STATIC_AURA_HEAD_RE = re.compile(
    r'(?P<scope>所有|其他|全体|全部)友方(?P<filter>[^，。；]{0,14}?)具有 *(?P<bonus>.+)')
# 无范围词的头段（只有配合面板条件时才接受，见构造器里 `head.group('scope') is None` 那条）：
# 真实牌 511th_regiment_vet「防御力为 1 的友方步兵具有 +2 攻击力。」没有"所有/其他…"。
STATIC_AURA_HEAD_NO_SCOPE_RE = re.compile(
    r'友方(?P<filter>[^，。；]{0,14}?)具有 *(?P<bonus>.+)')
# 统一守卫掩码后的句首（`mask_trigger_clauses` 用等长 `〇` 覆盖从句）
STATIC_AURA_MASKED_PREFIX_RE = re.compile(r'^(?P<mask>〇+)[，,]? *(?P<rest>.+)$')
# 第二十七批：**目标阵线槽**——「使友方支援阵线所有单位具有 +N 攻击力。」
# 真实牌 m8_greyhound（"本单位在前线时，给**支援阵线**的友方单位 +1 攻击力"）。
# 与常规头段的区别：`友方` 后面直接跟阵线名，没有"所有友方X具有"的形状。
STATIC_AURA_ZONE_TARGET_RE = re.compile(
    r'使 *友方(?P<zone>支援阵线|前线) *(?P<scope>所有|其他|全体|全部)? *(?P<filter>[^，。；]{0,10}?)'
    r'具有 *(?P<bonus>.+)')
STATIC_AURA_ZONES = {'支援阵线': 'support', '前线': 'frontline'}
# 第二十六批：两个**可选**槽——条件槽（来源位置）与 qualifier 槽（目标面板条件）。
# 真实牌：wolves_of_tuscany「本单位在前线时，所有友方空军具有 +2 攻击力。」／
#        511th_regiment_vet「防御力为 1 的友方步兵具有 +2 攻击力。」
# 只认这两种写法；阵线限定、能力词、计数等条件继续拒绝（不近似）。
# 第二十六批实测：这两个槽**目前不可达**，原因已定位（不是正则写错）：
#   ① 条件槽：`wolves_of_tuscany`「本单位在前线时，所有友方空军具有 +2 攻击力。」直调本构造器
#      能返回 static_stat_aura，但 `effect_lang._matches` 的**统一触发从句守卫**会把句首从句
#      掩成 `〇`，掩码后本模板不再命中，于是整条被丢弃（守卫只放行"掩码后仍命中"的效果）。
#      要让它生效，必须改 effect_lang 的守卫契约（让模板能声明"这个前缀是我建模的条件"）。
#   ② qualifier 槽：`511th_regiment_vet`「防御力为 1 的友方步兵具有 +2 攻击力。」**没有**
#      「所有/其他/全体/全部」范围词，连 STATIC_AURA_HEAD_RE 都进不去，需求侧还要放宽头段。
# 保留这两个槽是因为它们在**单独可达**时语义正确（构造器直调已验），等上述两处改完即可生效；
# 在此之前它们不会命中任何牌——覆盖率为证（1049/18/486 与本批改动前一致）。
STATIC_AURA_CONDITION_RE = re.compile(
    r'^(?P<cond>本单位在前线时|本单位位于前线时|在前线时)[，,] *(?P<rest>.+)$')
STATIC_AURA_QUALIFIER_RE = re.compile(r'^防御力为 *(?P<value>\d+) *的 *(?P<rest>.+)$')
STATIC_AURA_BONUS_RE = re.compile(
    r'^\+(?P<attack>\d+) *(?:点)?攻击力'
    r'(?: *(?:和|、|与) *\+?(?P<defense>\d+) *(?:点)?防御力)?$'
    r'|^\+?(?P<defense_only>\d+) *(?:点)?防御力$')
TYPE_WORDS = {'单位': ('infantry', 'tank', 'artillery', 'fighter', 'bomber'),
              '陆军': ('infantry', 'tank', 'artillery'), '步兵': ('infantry',),
              '坦克': ('tank',), '炮兵': ('artillery',), '空军': ('fighter', 'bomber'),
              '战斗机': ('fighter',), '轰炸机': ('bomber',)}


def _sentences(text):
    return [part.strip() for part in re.split(r'[。；]', text or '') if part.strip()]


def _strip_prefix(sentence):
    out = sentence.strip()
    changed = True
    while changed:
        changed = False
        for prefix in EFFECT_PREFIXES:
            if out.startswith(prefix):
                out = out[len(prefix):].strip()
                changed = True
    return out


def _strip_leading_clauses(body):
    """反复剥掉句首从句，返回 `(正文, [被剥掉的原从句…])`。

    被剥掉的从句可能是真从句，也可能是 effect_lang 统一守卫留下的等长 `〇` 掩码——
    调用方若需要从句信息（如"若在手牌中"这一条件），就取这里的列表，而不是回头搜全文。
    """
    clauses = []
    while True:
        found = (_TRIGGER_HEAD_RE.match(body) or _CONDITION_HEAD_RE.match(body)
                 or _MASKED_HEAD_RE.match(body))
        if not found:
            return body, clauses
        clauses.append(found.group(0))
        body = body[found.end():].strip()


def _strip_leading_clause(body):
    """剥掉句首的触发／条件从句，或 effect_lang 统一守卫留下的等长 `〇` 掩码。"""
    return _strip_leading_clauses(body)[0]


def _is_clause_only(sentence):
    """整句只是一个从句——或是 effect_lang 统一守卫把它替换成的等长 `〇` 掩码。"""
    stripped = sentence.strip()
    if stripped and set(stripped) <= {'〇'}:
        return True
    return bool(CLAUSE_ONLY_RE.match(stripped))


def _sole_effect_match(text, regex):
    """整张牌只有这一句效果时返回该句的 fullmatch，否则 None（拒绝优先）。

    与 `effects_targeting._sole_effect_match` 同一形状，另加两件事：
      · 允许句首从句（真从句或它的 `〇` 掩码）——本层的被动修正牌常写成
        "对抗陆军时，受到的对战伤害 -2。"；剥掉从句后仍是**整句**才认；
      · 从句剥离后的正文若含计数词（每有／等同于…），整条拒绝——T7 不做 T8 的值。
    """
    matched = None
    for sentence in _sentences(text):
        body = _strip_leading_clause(_strip_prefix(sentence))
        if COUNTING_RE.search(body):
            return None
        found = regex.fullmatch(body)
        if found is None:
            if not _is_clause_only(sentence):
                return None          # 还有本层没建模的结算 → 整条作废
            continue
        if matched is not None:
            return None              # 两句都像本层模板 → 说不清，拒绝
        matched = found
    return matched


def _norm_subject(raw):
    """对象串归一化：牌文里是"1 个敌方单位"，闭集表的键是去空白形式，两边都去空白。"""
    return re.sub(r'\s+', '', raw or '')


def _parse_subject(raw, allow_hq):
    """把对象串解析为范围规格；不在闭集里一律 None（卡组／手牌／引号卡名／混合对象……）。"""
    who = _norm_subject(raw)
    if allow_hq and who in HQ_SUBJECTS:
        return {'scope': 'hq', 'sides': HQ_SUBJECTS[who], 'all': True, 'label': raw.strip()}
    spec = UNIT_SUBJECTS.get(who)
    if spec is None:
        return None
    out = dict(spec)
    out['label'] = raw.strip()
    out['all'] = bool(spec.get('all'))
    return out


def _other(side):
    return 'opp' if side == 'self' else 'self'


def _actual_sides(side_, relative_sides):
    out = []
    for relative in relative_sides:
        actual = side_ if relative == 'self' else _other(side_)
        if actual not in out:
            out.append(actual)
    return out


def _set_defense_delta(inst, value, facts):
    """把实例的当前防御力设为 value（镜像 `Instance.set_attack_delta` 的账目清理）。

    临时加成账里的**防御**分量会被清掉，否则到期回退时会把设定值又拽回去；
    攻击分量的临时账原样保留（本函数只管防御）。
    """
    base = facts.get(inst.card_id)['defense']
    if type(base) is not int:
        return None
    inst.temporary_buffs = [(turn, attack, 0)
                            for turn, attack, _ in inst.temporary_buffs]
    inst.defense_delta = value - base
    return value


def _context_ok(actions_):
    return actions_ is not None and getattr(actions_, 'gs', None) is not None


def _on_board(actions_, inst):
    return (getattr(inst, 'zone', None) in (SUPPORT, FRONTLINE)
            and inst in actions_.gs.players[inst.owner].lane(inst.zone))


def _effect_lang():
    """惰性取 effect_lang（本模块在 effect_lang 的 discover() 里被 import，
    模块级 import 会造成半初始化依赖；惰性取还能在内部函数被改名时安全降级）。"""
    import effect_lang
    return effect_lang


def _parse_unit_filter(raw):
    """筛选词解析**复用** `effect_lang._parse_unit_filter`（同一份口径，不重写第二份）。

    取不到该内部函数时返回 None —— 调用方必须据此**拒绝编译**（宁可不命中，也不自己猜
    一套筛选规则）。返回值键是 `types`／`faction`／`factions`（`factions` 是元组）。
    """
    parser = getattr(_effect_lang(), '_parse_unit_filter', None)
    if parser is None:
        return None
    return parser(raw)


# ── 模板 1：使其他友方单位获得 +N 防御力 ─────────────────────
# 正例：26_engineer_regiment「部署：使其他友方单位获得 +2 防御力。」
# 反例：torrential_rain「使所有友方步兵和总部获得 +3 防御力，使其他友方单位获得 +2 防御力。」
#       （同句还有未建模的混合对象 → 整条拒绝）
@pattern('aoe_defense_other_friendly')
def _aoe_defense_other_friendly(actions, side, text, card_id):
    """使**其他**友方单位获得 +N 防御力（不含来源自身）。"""
    match = _sole_effect_match(text, OTHER_DEFENSE_RE)
    if not match:
        return None
    value = int(match.group('value'))

    def run(actions_, side_, target=None):
        if not _context_ok(actions_):
            return {'ok': False, 'reason': '缺少对局上下文，无法改写面板'}
        source = getattr(target, 'inst', None)
        hits, excluded = [], None
        for inst in actions_.gs.players[side_].units_on_board():
            if source is not None and inst.inst == source:
                excluded = inst.inst
                continue
            inst.defense_delta += value
            actions_.mutations.append(Mutation('defense_delta', inst, value=value,
                                               aoe=True, excludes_source=True))
            hits.append(inst.inst)
        return {'ok': True, 'defense': value, 'hits': hits,
                'excluded_source': excluded, 'source_known': target is not None,
                'assumption': ASSUMPTION_SOURCE}
    return {'name': 'aoe_defense_other_friendly', 'value': value, 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION_SOURCE}


# ── 模板 2：使<对象>的防御力为 N（绝对设定）──────────────────
# 正例：great_patriotic_war「使双方总部的防御力为 12。」
#       monsoon_rot「使所有敌方单位的防御力为 1。」
#       no_9_commando「部署：使 1 个敌方单位的防御力为 1。」
# 反例：alpenfestung「使友方总部的防御力为 25。从卡组顶移除 10 张牌。」（尾句未建模）
#       naval_support「使 1 个单位的攻击力等同于其防御力。」（"等同于"属 T8）
@pattern('defense_set')
def _defense_set(actions, side, text, card_id):
    """把<对象>的防御力**设定**为 N（不是加减）；对象必须在闭集里。"""
    match = _sole_effect_match(text, DEFENSE_SET_RE)
    if not match:
        return None
    spec = _parse_subject(match.group('who'), allow_hq=True)
    if spec is None:
        return None
    value = int(match.group('value'))
    needs_target = spec['scope'] == 'self' or not spec['all']

    def run(actions_, side_, target=None):
        if not _context_ok(actions_):
            return {'ok': False, 'reason': '缺少对局上下文，无法改写面板'}
        facts = actions_.gs.facts
        player = actions_.gs.players[side_]
        base = {'scope': spec['scope'], 'who': spec['label'], 'value': value}
        if spec['scope'] == 'self':
            if target is None:
                return dict(base, ok=False, reason='该效果需要自身实例')
            base['defense_before'] = target.current_stats(facts)['defense']
            if _set_defense_delta(target, value, facts) is None:
                return dict(base, ok=False, reason='目标没有数值防御力，无法设定')
            actions_.mutations.append(Mutation('defense_set', target, value=value))
            return dict(base, ok=True, changed=[target.inst],
                        defense_after=target.current_stats(facts)['defense'])
        if spec['scope'] == 'hq':
            changed = []
            for actual in _actual_sides(side_, spec['sides']):
                before = actions_.gs.players[actual].hq
                actions_.gs.players[actual].hq = value
                changed.append({'side': actual, 'before': before, 'after': value})
            return dict(base, ok=True, hq=changed)
        # scope == 'units'
        if not spec['all']:
            if target is None:
                return dict(base, ok=False, reason='该效果需要指定目标')
            if not _on_board(actions_, target):
                return dict(base, ok=False, reason='目标不在场上')
            if target.owner not in _actual_sides(side_, spec['sides']):
                return dict(base, ok=False, reason='目标阵营不符')
            if _set_defense_delta(target, value, facts) is None:
                return dict(base, ok=False, reason='目标没有数值防御力，无法设定')
            actions_.mutations.append(Mutation('defense_set', target, value=value))
            return dict(base, ok=True, changed=[target.inst])
        changed, skipped = [], []
        for actual in _actual_sides(side_, spec['sides']):
            for inst in list(actions_.gs.players[actual].units_on_board()):
                if _set_defense_delta(inst, value, facts) is None:
                    skipped.append(inst.inst)
                    continue
                actions_.mutations.append(Mutation('defense_set', inst, value=value))
                changed.append(inst.inst)
        return dict(base, ok=True, changed=changed, skipped=skipped)
    return {'name': 'defense_set', 'value': value, 'subject': spec['label'],
            'scope': spec['scope'], 'run': run, 'requires_target': needs_target}


# ── 模板 3：将<对象>的攻击力和防御力翻倍 ─────────────────────
# 正例：strategic_planning「将所有友方单位的攻击力和防御力翻倍。」
#       patriotic_zeal「将 1 个友方单位的攻击力和防御力翻倍。」
#       1st_texas_infantry「友方额外获得 1 个指挥点槽时，将本单位的攻击力和防御力翻倍。」
# 反例：dilemma「将 1 个单位的攻击力和行动花费交换。」（交换≠翻倍）
@pattern('panel_double')
def _panel_double(actions, side, text, card_id):
    """把<对象>的当前攻防翻倍（作用于面板，不是临时加成）。"""
    match = _sole_effect_match(text, PANEL_DOUBLE_RE)
    if not match:
        return None
    spec = _parse_subject(match.group('who'), allow_hq=False)
    if spec is None:
        return None
    needs_target = spec['scope'] == 'self' or not spec['all']

    def _double(actions_, inst):
        facts = actions_.gs.facts
        stats = inst.current_stats(facts)
        if type(stats['base_attack']) is not int or type(stats['base_defense']) is not int:
            return None
        before = (stats['attack'], stats['defense'])
        # 攻击：`set_attack_delta` 收的是**修正值**（新修正＝基础值＋2×旧修正）
        inst.set_attack_delta(stats['base_attack'] + 2 * stats['attack_delta'])
        # 防御：`_set_defense_delta` 收的是**目标当前值**（翻倍后的当前防御）
        if _set_defense_delta(inst, 2 * stats['defense'], facts) is None:
            return None
        after = inst.current_stats(facts)
        actions_.mutations.append(Mutation('panel_double', inst,
                                           before=before, after=(after['attack'],
                                                                 after['defense'])))
        return {'inst': inst.inst, 'before': before,
                'after': (after['attack'], after['defense'])}

    def run(actions_, side_, target=None):
        if not _context_ok(actions_):
            return {'ok': False, 'reason': '缺少对局上下文，无法改写面板'}
        base = {'who': spec['label'], 'scope': spec['scope']}
        if spec['scope'] == 'self':
            if target is None:
                return dict(base, ok=False, reason='该效果需要自身实例')
            result = _double(actions_, target)
            if result is None:
                return dict(base, ok=False, reason='目标没有数值攻防，无法翻倍')
            return dict(base, ok=True, changed=[result])
        if not spec['all']:
            if target is None:
                return dict(base, ok=False, reason='该效果需要指定目标')
            if not _on_board(actions_, target):
                return dict(base, ok=False, reason='目标不在场上')
            if target.owner not in _actual_sides(side_, spec['sides']):
                return dict(base, ok=False, reason='目标阵营不符')
            result = _double(actions_, target)
            if result is None:
                return dict(base, ok=False, reason='目标没有数值攻防，无法翻倍')
            return dict(base, ok=True, changed=[result])
        changed, skipped = [], []
        for actual in _actual_sides(side_, spec['sides']):
            for inst in list(actions_.gs.players[actual].units_on_board()):
                result = _double(actions_, inst)
                if result is None:
                    skipped.append(inst.inst)
                else:
                    changed.append(result)
        return dict(base, ok=True, changed=changed, skipped=skipped)
    return {'name': 'panel_double', 'subject': spec['label'], 'scope': spec['scope'],
            'run': run, 'requires_target': needs_target}


# ── 模板 4：静态群体光环（接进面板读取路径）──────────────────
# 正例（6 张）：type_92_105mm_field_gun／type_97_chiha「所有友方步兵具有 +1 攻击力。」
#       ／type_93「其他友方单位具有 +1 攻击力。」
#       ／p38d_lightning「所有友方轰炸机具有 +2 攻击力。」
#       ／storm_division「其他友方日本单位具有 +2 攻击力。」
#       ／1st_london_brigade「其他友方英国陆军具有 +2 攻击力。」
# 反例（都不命中，真实牌文）：
#   · wolves_of_tuscany「本单位在前线时，所有友方空军具有 +2 攻击力。」——条件是"本单位在
#     前线时"，而光环规格契约（auras.board_auras）**没有条件槽**，接了就是错语义；
#   · admiral_yamamoto「本回合，所有友方空军具有 +1 攻击力和闪击。」／patriotic_firestorm
#     「本回合，友方支援阵线所有单位具有 +2 攻击力。」／ura「本回合，使所有友方苏联单位
#     具有 +3 攻击力，…」——时序词"本回合"；
#   · sdf「每有 1 个友方守护单位，其他友方单位具有 +1 攻击力。」——计数 → T8；
#   · 392nd_rifles_vet「所有友方受伤单位具有 +2 攻击力。」／panzer_iiie「其他友方闪击坦克
#     具有 +2 攻击力。」／royal_west_kents「其他友方守护单位具有 +2 攻击力和闪击。」／
#     type_4_chito「友方冲击单位具有 +2 攻击力。」——筛选词是能力词，`_parse_unit_filter` 拒绝；
#   · 511th_regiment_vet「防御力为 1 的友方步兵具有 +2 攻击力。」——"防御力为 N"的面板条件在
#     契约里同样没有槽位（筛选词解析不了）；
#   · matilda_frog（位置＋多句）／pb2y_coronado（多句）／m8_greyhound（阵线＋条件）
#     ——`_sole_bare_match` 要求整张牌只有这一句且该句无从句。
#
# 与 `attack_delta`（历史模板）的关系：第二十一批起 `attack_delta` 用 GROUP_ATTACK_AURA_RE
# 拒绝整组/光环写法，本模板承接这些牌；本模板只**登记**光环规格，面板由
# `tools/sim/auras.py`（`facts.current_stats(facts, gs)` 的读取方）消费。
STATIC_AURA_NOTE = ('这是场上静态光环，由 auras.board_auras／attack_delta／defense_delta 读取'
                    '（面板读取路径）；本调用只登记，不改任何实例的 attack_delta／defense_delta')


def _sole_bare_match(text, regex):
    """整张牌只有这一句效果，且该句**没有任何从句前缀**时返回 fullmatch，否则 None。

    与 `_sole_effect_match` 的区别：静态光环必须是**无条件**的，所以句首只要出现从句
    （真从句或 effect_lang 统一守卫的 `〇` 掩码）就整条拒绝——契约里没有条件槽。
    """
    matched = None
    for sentence in _sentences(text):
        body = _strip_prefix(sentence)
        if _leading_clause(body) is not None:
            return None
        if COUNTING_RE.search(body):
            return None
        found = regex.fullmatch(body)
        if found is None:
            if not _is_clause_only(sentence):
                return None
            continue
        if matched is not None:
            return None
        matched = found
    return matched


@pattern('static_stat_aura')
def _static_stat_aura(actions, side, text, card_id):
    """（所有｜其他｜全体｜全部）友方<筛选词>具有 +N 攻击力[和 +M 防御力]（**静态光环**）。

    筛选词解析**复用** `effect_lang._parse_unit_filter`；解析不了（能力词／否定式／引号卡名／
    面板条件）就返回 None。数值串必须被 `STATIC_AURA_BONUS_RE` **整段**解释——多一个"和闪击"
    这类未建模子句就拒绝，不做半编译。
    """
    # 句首面板条件（qualifier 槽）："防御力为 N 的 <筛选词>…"。
    # 必须先剥掉再交给 `_sole_bare_match`——否则它把这个前缀当成"从句"，整条被拒。
    working = (text or '').strip()
    prefix_qualifier = None
    qual0 = STATIC_AURA_QUALIFIER_RE.match(working)
    if qual0 is not None:
        prefix_qualifier = {'defense_eq': int(qual0.group('value'))}
        working = qual0.group('rest').strip()
    # 条件槽：句首"本单位在前线时，"（第二十六批）。剥掉后才可能通过"无从句"检查。
    condition = None
    cond = STATIC_AURA_CONDITION_RE.match(working)
    if cond is not None:
        condition = {'source_frontline': True}
        working = cond.group('rest').strip()
    # 统一守卫的**掩码形式**：句首从句已被掩成 `〇`（这一支只为让守卫放行；
    # `_matches` 保留的是原文那次编译结果，条件不会丢）。
    masked = STATIC_AURA_MASKED_PREFIX_RE.match(working)
    if masked is not None:
        working = masked.group('rest').strip()
    # 头段三种形状：常规范围词 → 目标阵线（"使友方支援阵线…"）→ 无范围词（配 qualifier）
    target_zone = None
    head = _sole_bare_match(working, STATIC_AURA_HEAD_RE)
    if head is None:
        zone_head = _sole_bare_match(working, STATIC_AURA_ZONE_TARGET_RE)
        if zone_head is not None:
            head = zone_head
            target_zone = STATIC_AURA_ZONES[zone_head.group('zone')]
    if head is None:
        head = _sole_bare_match(working, STATIC_AURA_HEAD_NO_SCOPE_RE)
    if head is None:
        return None
    bonus = STATIC_AURA_BONUS_RE.fullmatch(head.group('bonus').strip())
    if bonus is None:
        return None
    attack = int(bonus.group('attack')) if bonus.group('attack') else 0
    defense = int(bonus.group('defense') or bonus.group('defense_only') or 0)
    if not attack and not defense:
        return None
    filter_text = head.group('filter')
    qualifier = prefix_qualifier
    if qualifier is None:
        qual = STATIC_AURA_QUALIFIER_RE.match(filter_text.strip())
        if qual is not None:
            # 兼容写在 filter 段里的写法
            qualifier = {'defense_eq': int(qual.group('value'))}
            filter_text = qual.group('rest').strip()
    if (head.groupdict().get('scope') is None and qualifier is None
            and target_zone is None):
        # 无范围词的头段**只有**在带面板/阵线条件时才接受（否则"友方X具有 +N"过宽）
        return None
    spec = _parse_unit_filter(filter_text)
    if spec is None:
        return None
    types = spec.get('types') or None
    factions = spec.get('factions') or ((spec['faction'],) if spec.get('faction') else None)
    aura = {'attack': attack, 'defense': defense,
            'types': tuple(types) if types else None,
            'factions': tuple(factions) if factions else None,
            'exclude_source': head.groupdict().get('scope') == '其他'}
    # 可选槽只在有值时出现 → 无条件光环的规格形状与第二十五批逐字节一致（契约测试钉住了它）
    if condition:
        aura['condition'] = condition
    if qualifier:
        aura['qualifier'] = qualifier
    if target_zone:
        aura['target_zone'] = target_zone

    def run(actions_, side_, target=None):
        return {'ok': True, 'passive': 'static_stat_aura', 'aura': dict(aura),
                'note': STATIC_AURA_NOTE}
    result = {'name': 'static_stat_aura', 'attack': attack, 'defense': defense,
              'types': aura['types'], 'factions': aura['factions'],
              'exclude_source': aura['exclude_source'], 'filter': filter_text,
              'aura': aura, 'run': run, 'requires_target': False, 'note': STATIC_AURA_NOTE}
    if condition:
        result['condition'] = condition
    if qualifier:
        result['qualifier'] = qualifier
    if target_zone:
        result['target_zone'] = target_zone
    return result


# ── 模板 4：若在手牌中，获得 ±N 花费 ─────────────────────────
# 正例（5 张，本层命中最多的一条）：34th_guards「若在手中，每次友方总部受到友方伤害时，
#       获得 -2 花费。」／39th_bologna_regiment「若在手牌中，友方单位被消灭时，获得 +1 花费。」
#       ／mig_3「触发敌方反制时，若在手牌中，获得 -2 花费。」
#       ／sturmbrigade_rhodos「若在手牌中，每次友方反制触发时，获得 -2 花费。」
#       ／wellington「若在手牌中，友方使用指令时，获得 -2 花费。」
# 反例（都不命中）：4th_guards_rifles「若在手中，敌方**每抽 1 张牌**，获得 -1 花费。」
#       （计数触发 → T8）；5th_regiment「…若在场上，获得 +2+1，若在手中，获得 -2 花费。」
#       （同句并存两种形态）；mikawa_regiment「部署：使友方手牌获得 +1 花费。」（历史
#       hand_cost_delta：主体是"整个手牌"，不是这张牌自己）
IN_HAND_COST_RE = re.compile(r'获得 *(?P<sign>[+-])(?P<value>\d+) *花费')
IN_HAND_CONDITION_RE = re.compile(r'若在(?:手牌中|手中)')


@pattern('in_hand_cost_delta')
def _in_hand_cost_delta(actions, side, text, card_id):
    """"若在[手牌中|手中]，<触发>时，获得 ±N 花费"：这张牌自己的**部署费**持续修正。

    触发侧口径（如实说明）：卡池里这 5 张的触发都被 `effects_catalog.classify_trigger`
    归入 `条件型（持续）` 或可抽取从句，`trigger_known` 为 True——即**触发已被归类**，
    与其它已编译效果同口径；真正把事件接到这张手牌上仍由触发层负责（本层只交付
    `cost_delta` 的写入与"不在手牌中就拒绝"的运行时校验）。
    """
    match = _sole_effect_match(text, IN_HAND_COST_RE)
    if not match:
        return None
    # 条件必须在**效果所在的那一句**的从句里（"若在[手牌中|手中]"）；`〇` 掩码不携带
    # 条件信息，只用于通过统一守卫的第二次调用，因此掩码同样放行。
    sentence = next((s for s in _sentences(text) if IN_HAND_COST_RE.search(
        _strip_leading_clause(_strip_prefix(s)))), None)
    clauses = _strip_leading_clauses(_strip_prefix(sentence or ''))[1]
    if not any(IN_HAND_CONDITION_RE.search(clause) or '〇' in clause for clause in clauses):
        return None
    value = (-1 if match.group('sign') == '-' else 1) * int(match.group('value'))

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要自身实例'}
        if getattr(target, 'zone', None) != HAND:
            return {'ok': False, 'reason': '该牌不在手牌中（"若在手牌中"不成立）'}
        before = target.cost_delta
        target.cost_delta += value
        if actions_ is not None and hasattr(actions_, 'mutations'):
            actions_.mutations.append(Mutation('cost_delta', target, value=value))
        return {'ok': True, 'delta': value, 'cost_delta_before': before,
                'cost_delta_after': target.cost_delta, 'target': target.inst}
    return {'name': 'in_hand_cost_delta', 'value': value, 'run': run,
            'requires_target': True}


# ── 模板 5~8：静态"受到的伤害"修正（被动规格，战斗层读取）────
# 第二十一批起由 tools/sim/passives.py 真正消费（combat.py 的对战伤害与总部伤害入口）。
PASSIVE_NOTE = ('这是被动修正，由 tools/sim/passives.py 消费（已接入 combat.py 的'
                '对战伤害与总部伤害入口）；结算顺序 先倍率→再减伤→最后上限，'
                '无官方条文，逐步明细见战斗结果的 passive_steps')


def _versus_types(prefix):
    """从"对抗<兵种>时"解析出被动作用的目标兵种；解析不了返回 None（拒绝）。

    `prefix` 是 effect_lang 统一守卫的 `〇` 掩码时返回 `[]`（掩码不携带条件信息）：
    掩码那次调用只是为了通过"掩码后仍须命中"的不变式，真正的结果以未掩码文本为准。
    """
    if prefix is None:
        return []
    if prefix and set(prefix) <= {'〇'}:
        return []
    match = VERSUS_RE.match(prefix.strip())
    if not match:
        return None
    return list(TYPE_WORDS.get(match.group('versus')) or []) or None


def _leading_clause(sentence):
    """取句首从句原文（真从句或 〇 掩码）；没有则 None。"""
    body = _strip_prefix(sentence)
    found = (_TRIGGER_HEAD_RE.match(body) or _CONDITION_HEAD_RE.match(body)
             or _MASKED_HEAD_RE.match(body))
    return None if not found else body[:found.end()].rstrip('，,')


# 正例：593rd_jasco「友方总部受到的伤害 -1。」
# 反例：m6「每有 1 个攻击力不小于 4 的友方单位，友方总部受到的伤害 -1。」（计数→T8）
@pattern('hq_damage_reduction')
def _hq_damage_reduction(actions, side, text, card_id):
    """友方总部受到的伤害 -N（被动修正，供战斗层读取）。"""
    match = _sole_effect_match(text, HQ_REDUCTION_RE)
    if not match:
        return None
    value = int(match.group('value'))

    def run(actions_, side_, target=None):
        return {'ok': True, 'passive': 'hq_damage_reduction',
                'spec': {'scope': 'hq', 'side': 'self', 'value': -value},
                'note': PASSIVE_NOTE}
    return {'name': 'hq_damage_reduction', 'value': value, 'run': run,
            'requires_target': False, 'not_wired': False}


# 正例：p39_airacobra「对抗陆军时，受到的对战伤害 -2。」
# 反例：48th_armored_infantry「每有 1 个相邻单位，受到的伤害 -2。」（计数→T8）
#       252nd_rifles_vet「无法被压制或被抑制。对抗陆军时，受到的对战伤害 -1。」
#       （第一句未建模 → 整条拒绝）
@pattern('unit_combat_damage_reduction')
def _unit_combat_damage_reduction(actions, side, text, card_id):
    """本单位[对抗<兵种>时]受到的对战伤害 -N（被动修正）。"""
    match = _sole_effect_match(text, COMBAT_REDUCTION_RE)
    if not match:
        return None
    sentence = next((s for s in _sentences(text) if COMBAT_REDUCTION_RE.search(
        _strip_leading_clause(_strip_prefix(s)))), None)
    versus = _versus_types(_leading_clause(sentence) if sentence else None)
    if versus is None:
        return None
    value = int(match.group('value'))
    spec = {'scope': 'self_combat', 'value': -value}
    if versus:
        spec['versus_types'] = versus

    def run(actions_, side_, target=None):
        return {'ok': True, 'passive': 'unit_combat_damage_reduction', 'spec': spec,
                'note': PASSIVE_NOTE}
    return {'name': 'unit_combat_damage_reduction', 'value': value,
            'versus_types': versus, 'run': run, 'requires_target': False, 'not_wired': False}


# 正例：2nd_california「本单位受到的对战伤害至多为 1。」
# 反例：162nd_regiment「友方步兵受到的对战伤害至多为 2。…」（主体是群体＋尾句未建模）
@pattern('unit_combat_damage_cap')
def _unit_combat_damage_cap(actions, side, text, card_id):
    """本单位受到的对战伤害至多为 N（被动上限，供战斗层读取）。"""
    match = _sole_effect_match(text, COMBAT_CAP_RE)
    if not match:
        return None
    value = int(match.group('value'))

    def run(actions_, side_, target=None):
        return {'ok': True, 'passive': 'unit_combat_damage_cap',
                'spec': {'scope': 'self_combat', 'cap': value}, 'note': PASSIVE_NOTE}
    return {'name': 'unit_combat_damage_cap', 'value': value, 'run': run,
            'requires_target': False, 'not_wired': False}


# 正例：2nd_marines_battalion「本单位受到的对战伤害翻倍。」
# 反例：2nd_california「本单位受到的对战伤害至多为 1。」（上限≠倍率）
@pattern('unit_combat_damage_multiplier')
def _unit_combat_damage_multiplier(actions, side, text, card_id):
    """本单位受到的对战伤害翻倍（被动倍率，供战斗层读取）。"""
    match = _sole_effect_match(text, COMBAT_MULTIPLIER_RE)
    if not match:
        return None

    def run(actions_, side_, target=None):
        return {'ok': True, 'passive': 'unit_combat_damage_multiplier',
                'spec': {'scope': 'self_combat', 'multiplier': 2}, 'note': PASSIVE_NOTE}
    return {'name': 'unit_combat_damage_multiplier', 'multiplier': 2, 'run': run,
            'requires_target': False, 'not_wired': False}


# 本层在全局择优顺序里的位置：顺序＝定义顺序（层内注册顺序）
declare_priority(PRIORITY)



# ── 轮 231：**相邻光环**（「相邻<筛选>具有 ±N 攻击力。」整句锚定）──────────────
ADJACENT_AURA_RE = re.compile(
    r'^相邻(?P<filter>[^，。]{1,8}?)具有 *(?P<sign>[+-])?(?P<value>\d+) *点?攻击力。?$')


@pattern('adjacent_filter_attack_aura')
def _adjacent_filter_attack_aura(actions, side, text, card_id):
    match = ADJACENT_AURA_RE.fullmatch((text or '').strip())
    if match is None:
        return None
    import effect_lang
    raw_filter = match.group('filter')
    exclude = False
    if raw_filter.startswith('非'):
        raw_filter = raw_filter[1:]
        exclude = True
    unit_filter = effect_lang._parse_unit_filter(raw_filter)
    if unit_filter is None:
        return None
    value = int(match.group('value'))
    if match.group('sign') == '-':
        value = -value
    types = unit_filter.get('types')
    aura = {'attack': value, 'adjacent_of_source': True}
    if types:
        aura['types'] = tuple(types)
    factions = unit_filter.get('factions')
    if factions:
        aura['exclude_factions' if exclude else 'factions'] = tuple(factions)
    return {'name': 'adjacent_filter_attack_aura', 'aura': aura, 'requires_target': False,
            'assumption': '相邻光环：仅同阵线相邻格（索引差 1）的目标获得加成'}



# ── 轮 234：**相位条件自光环**（「友方/敌方回合中，具有 ±N 攻击力。」整句锚定）────────
PHASE_SELF_AURA_RE = re.compile(
    r'^(?P<phase>友方|敌方)回合中[，,]具有 *(?P<sign>[+-])?(?P<value>\d+) *点?攻击力。?$')


@pattern('phase_self_attack_aura')
def _phase_self_attack_aura(actions, side, text, card_id):
    match = PHASE_SELF_AURA_RE.fullmatch((text or '').strip())
    if match is None:
        return None
    value = int(match.group('value'))
    if match.group('sign') == '-':
        value = -value
    return {'name': 'phase_self_attack_aura',
            'aura': {'attack': value, 'self_only': True,
                     'condition': {'phase': 'friendly' if match.group('phase') == '友方' else 'enemy'}},
            'requires_target': False,
            'assumption': '相位条件：只在牌文指定的那一方回合生效（gs.active 判定）'}
