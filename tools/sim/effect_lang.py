"""L2 通用效果编译器：把高频效果句式编译成可执行动作。

为什么需要它：1646 张里逐张硬编码不可行，但牌文句式高度重复。本模块识别**少量高频模板**，
命中即编译为可执行闭包；**不命中的返回 None**（由调用方报"未实现"，绝不猜）。
覆盖率由 `coverage()` 如实给出。

已支持模板（按出现频率与确定性挑选）：
  · 造成 N 点伤害（对 1 个敌方单位 / 对敌方总部 / 随机分配）
  · 抽 N 张牌
  · 获得 +A+B（自身）
  · 使 1 个友方单位获得 +A+B
  · 消灭 1 个花费不大于 N 的敌方单位
  · 使 1 个单位撤退

第六批（2026-10-06）新增 15 个模板，见文件尾部「第六批」段落；其中**明确不实现**的两类：
  · `移除`：`data/mechanics/机制索引.md` 把 remove 定为 card_text_only（"不推导通用结算算法"），
    且真实牌文都带延迟返回条件（"直到本单位离开战场"），必须先有延迟效果层 —— 一律不编译；
  · `精英单位`：卡池 attributes 里没有对应字段（只有 blitz/guard/heavyArmor…），无法判定 —— 不编译。
两类都记在 platform/followups.json 的承接项里，不在这里假装实现。

第十八批（2026-10-07）新增 2 个模板（文件尾部「第十八批」段落）：`draw_named`
（抽 N 张“X”，从本方牌库检索，带未说明项标注）与 `grant_cp_slot`（额外获得 N 个
指挥点槽，可指定敌方）。两者都由真实亡计牌文驱动，并被 `death_clause` 的亡计
白名单使用。
"""
import re
from functools import lru_cache
from damage import damage_unit, damage_hq, destroy_unit, settle_death
from immunity import grant_unit, grant_hq, passive_spec

from facts import FRONTLINE, HAND, HAND_LIMIT, SUPPORT
# 模板注册表（拆分后新增模板写在各自的 effects_*.py，不必再改本文件）
from effect_registry import (BY_NAME, PATTERNS, build, declare_priority, discover,
                             effect_order, pattern, set_priority_head)

# 具名加入／洗入遇**同名不同卡**（如"T-34 1942"＝t34_1942 与 t34_1942_b、一号坦克 B 型＝
# panzer_ib 与 panzer_ib_vet）：解析统一走 `named_target`（规范 NAMED-1，规范文本见
# docs/rules/ITEM-0091-牌文取牌口径.md）。此前是"取卡池迭代顺序第一张"——结果相同，但
# 依赖 dict 插入顺序这一实现细节且未写进规范（独立审查 P3-2）。
import named_target  # noqa: E402  （同目录模块，路径由 facts 已注入）
NAME_AMBIGUITY_NOTE = named_target.NOTE


@pattern('damage_enemy_unit')
def _damage_unit(actions, side, text, card_id):
    """对 1 个敌方单位造成 N 点伤害。"""
    match = re.search(r'(?:部署：)?对 *1 *个敌方单位造成 *(\d+) *点伤害', text)
    if not match:
        return None
    value = int(match.group(1))

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        _dmg = value
        if card_id == 'blast':
            try:
                import token_upgrade_round3 as _tur3_blast2
                _dmg += _tur3_blast2.blast_damage_bonus(actions_.gs, side_)
            except Exception:                    # noqa: BLE001
                pass
        actual = damage_unit(actions_, target, _dmg)
        actions_.mutations.append(_mutation('effect_damage', target, value=value))
        return {'ok': True, 'damage': actual, 'damage_requested': value, 'target': target.inst}
    return {'name': 'damage_enemy_unit', 'value': value, 'run': run,
            'requires_target': True}


@pattern('damage_hq')
def _damage_hq(actions, side, text, card_id):
    """对敌方总部造成 N 点伤害（部署或指令）。"""
    match = re.search(r'对 *敌方总部造成 *(\d+) *点伤害', text)
    if not match:
        return None
    value = int(match.group(1))

    def run(actions_, side_, target=None):
        opponent = 'opp' if side_ == 'self' else 'self'
        actual = damage_hq(actions_, opponent, value)
        return {'ok': True, 'damage': actual, 'damage_requested': value, 'target': 'HQ'}
    return {'name': 'damage_hq', 'value': value, 'run': run, 'requires_target': False}


# 抽牌主体不是施放者的写法：本方抽牌模板遇到这些一律拒绝（宁可拒绝，不抽错人）
OTHER_DRAW_SUBJECTS = ('敌方', '对方', '双方', '其所有者', '所有者', '玩家')


def _draw_subject_is_other(text, index, window=6):
    """这个"抽 N 张牌"的主体是不是**别人**（不是施放者）。

    第十八批从亡计守卫里发现的既有缺陷：`敌方抽 1 张牌` 会被 draw 命中并按**本方**
    抽牌执行。同类主体还有"双方玩家""其所有者""手牌数最多的玩家"等。
    判定分两级：
      · 最近标点之后的同一小句里出现他人主体词 → 是别人；
      · **同一句**里出现"双方"作主语（"双方将所有手牌洗入卡组，抽 4 张牌。"）→ 也是别人。
    只看同一小句／同一句，避免把"消灭 1 个敌方单位，抽 1 张牌。"误判成敌方抽牌。
    """
    head = re.split(r'[，。；、：]', text[max(0, index - window):index])[-1]
    if any(word in head for word in OTHER_DRAW_SUBJECTS):
        return True
    sentence_start = max(text.rfind('。', 0, index), text.rfind('；', 0, index)) + 1
    return '双方' in text[sentence_start:index]


@pattern('draw')
def _draw(actions, side, text, card_id):
    """抽 N 张牌（**施放者自己**）。主体是别人的抽牌一律拒绝编译，不猜。"""
    match = re.search(r'抽 *(\d+) *张牌', text)
    if not match:
        return None
    if _draw_subject_is_other(text, match.start()):
        return None
    value = int(match.group(1))

    def run(actions_, side_, target=None):
        deck = getattr(actions_, 'deck', None)
        if deck is None:
            return {'ok': False, 'reason': '未接入牌库，无法抽牌'}
        # goal 轮 68：**带时限的限制**（「下个敌方回合开始时，敌方无法…抽牌」）
        import timed_restriction as _tres
        if _tres.active(actions_.gs, side_, 'no_draw'):
            actions_.gs.log.append(('timed_restriction_blocked_draw', side_, value))
            return {'ok': False, 'reason': '时效限制：该方在其下个回合无法抽牌', 'blocked': 'no_draw'}
        # 轮 332：`royal_sussex_regiment`「友方“计划”抽取的卡牌数 +1」。
        _draw_value = value
        try:
            if card_id == 'plan':
                import token_upgrade_round3 as _tur3_draw
                _draw_value += _tur3_draw.plan_draw_bonus(actions_.gs, side_)
        except Exception:                        # noqa: BLE001
            pass
        result = deck.draw(side_, _draw_value, actions_)
        return {'ok': True, 'drawn': result['drawn'], 'fatigue_damage': result['fatigue_damage']}
    return {'name': 'draw', 'value': value, 'run': run, 'requires_target': False}


# 整组/光环范围的 +A+B 必须由 `aoe_buff_friendly`（支持阵营/兵种筛选词）承担；
# 它解析不了的（引号卡名、非<阵营>、隐蔽/钳击/老兵/山地等能力词）宁可**拒绝**，
# 也不能落到 self_buff 上被编译成"给一个目标 +A+B"。
# 第二十二批试过更宽的守卫（`[^，。]{0,12}` 中间段）：命中 100 处、46 张丢掉唯一命中，
# 代价大于收益，已换成下面这条**窄**守卫（要求量词与"友方"紧邻）。
GROUP_BUFF_SCOPE_RE = re.compile(r'(?:所有|其他|全体) *友方[^，。]{0,10}(?:获得|得到|具有) *\+')


# 轮 239（R44/R42）：文本内出现的**词条** → 关键词标记；「奋战」按 R42 ＝ fury，「收缴」按 R44 ＝ seize。
KEYWORD_GRANT_MAP = {
    '闪击': 'blitz',
    '守护': 'guard',
    '烟幕': 'smokescreen',
    '伏击': 'ambush',
    '狂热': 'fury',
    '奋战': 'fury',
    '冲击': 'shock',
    '动员': 'mobilize',
    '收缴': 'seize',
}


def _grant_keywords_from_text(inst, text):
    """把文本里出现的词条授予该实例（供 self_buff／attack_delta 这类"顺带授予"复用）。"""
    if inst is None:
        return []
    flags = getattr(inst, 'granted_keywords', None)
    if flags is None:
        flags = set()
        inst.granted_keywords = flags
    granted = []
    # 只看「获得／具有」之后的正文：筛选词里也会出现「守护」「坦克」等字，不能当授予词条。
    body = text or ''
    for verb in ('获得', '具有'):
        if verb in body:
            body = body.split(verb, 1)[1]
    for word, flag in KEYWORD_GRANT_MAP.items():
        if word in body:
            flags.add(flag)
            inst.removed_keywords.discard(flag)
            granted.append(flag)
    return granted


@pattern('self_buff')
def _self_buff(actions, side, text, card_id):
    """获得 +A+B（**自身**）。整组/光环范围一律拒绝（见上方 GROUP_BUFF_SCOPE_RE）。"""
    match = re.search(r'获得 *\+(\d+)\+(\d+)', text)
    if not match:
        return None
    if GROUP_BUFF_SCOPE_RE.search(text):
        return None
    attack, defense = int(match.group(1)), int(match.group(2))

    def run(actions_, side_, target=None):
        inst = target
        if inst is None:
            return {'ok': False, 'reason': '该效果需要自身实例'}
        inst.attack_delta += attack
        inst.defense_delta += defense
        # 轮 334：`sd_kfz_10_pak_38`「因其他卡牌增加攻击力时，具有 +1 攻击力，直到回合结束」。
        if attack and getattr(inst, 'card_id', None) == 'sd_kfz_10_pak_38':
            try:
                import types as _types
                import residual_family_e as _rfe_gain
                _seq = getattr(actions_.gs, '_rfe_gain_seq', 0) + 1
                actions_.gs._rfe_gain_seq = _seq
                _src = _types.SimpleNamespace(inst=('card_effect', _seq),
                                              card_id=getattr(inst, 'card_id', None))
                _rfe_gain.on_attack_gained(actions_, side_, inst, source=_src)
            except Exception:                    # noqa: BLE001
                pass
        # 轮 239（R44）：同一句里出现的词条（如「奋战和收缴」）一并授予。
        granted = _grant_keywords_from_text(inst, text)
        return {'ok': True, 'attack': attack, 'defense': defense,
                'keywords': granted, 'target': inst.inst}
    return {'name': 'self_buff', 'attack': attack, 'defense': defense, 'run': run,
            # 第五批（TARGET-DECLARATION）：`run` **必须**拿到实例，声明就必须是 True——
            # 否则调用方（尤其 `Actions.play_order` 的 AI 路径）会以为"无需输入"，
            # 拿到的是含糊的「该效果需要自身实例」而不是「该指令需要指定目标」（实测 22 张指令）。
            'requires_target': True}


@pattern('kill_cheap_enemy')
def _kill_cheap(actions, side, text, card_id):
    """消灭 1 个花费不大于 N 的敌方单位。"""
    match = re.search(r'消灭 *1 *个花费不大于 *(\d+) *的敌方单位', text)
    if not match:
        return None
    if _is_trigger_clause(text, match.start(), match.end()):
        return None
    limit = int(match.group(1))

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        cost = actions_.gs.facts.get(target.card_id)['cost'] or 0
        if cost > limit:
            return {'ok': False, 'reason': '目标花费 %d 超过上限 %d' % (cost, limit)}
        if not destroy_unit(actions_, target, 'effect_kill'):
            return {'ok': False, 'reason': '目标不在场上'}
        actions_.mutations.append(_mutation('effect_kill', target, cost=cost))
        return {'ok': True, 'target': target.inst, 'cost': cost}
    return {'name': 'kill_cheap_enemy', 'limit': limit, 'run': run, 'requires_target': True}


@pattern('retreat_one')
def _retreat(actions, side, text, card_id):
    """使 1 个单位撤退。"""
    match = re.search(r'使 *1 *个单位撤退', text)
    if not match:
        return None

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        result = actions_.retreat(target.owner, target)
        return result
    return {'name': 'retreat_one', 'run': run, 'requires_target': True}


def _mutation(kind, inst, **detail):
    from actions import Mutation
    return Mutation(kind, inst, **detail)


def _is_trigger_clause(text, start, end):
    """匹配串是否落在**触发从句**里（而非这张牌的效果）。

    「本单位消灭 1 个单位时，获得冲击」里的"消灭"是触发条件；把它编译成"消灭一个单位"，
    等于把触发条件反过来执行。判据：匹配后紧跟"时/后"，或前面是"每/并/随机"。
    """
    if text[end:end + 1] in ('时', '后'):
        return True
    before = text[max(0, start - 2):start]
    return before.endswith('每') or before.endswith('并') or '随机' in before


# 模板优先级：**更具体的先匹配**（否则"直到回合结束，获得 +2+2"会被通用 self_buff 抢走）
# 这份历史顺序交给注册表当"头"，各层模块用 declare_priority() 补充自己的顺序，
# 拆分前后选中的模板必须逐卡一致（tools/sim/effect_snapshot.py 守卫）。
PRIORITY = ('set_cost_zero', 'suppress_with_adjacent', 'inhibit_unit',
            'suppress_target', 'retreat_target',
            'random_destroy', 'kill_cheap_enemy', 'destroy_target',
            'destroy_by_filter', 'destroy_self',
            'bounce_to_hand', 'put_on_deck_top',
            'suppress_all_typed', 'hand_cost_delta', 'immunity',
            'damage_own_hq', 'damage_any_hq',
            'reset_attack_power', 'set_attack_equal_defense',
            'defense_delta', 'aoe_defense_friendly',
            'damage_scaled_unit', 'aoe_damage_zone', 'aoe_both_hq',
            'temporary_buff', 'damage_enemy_unit', 'damage_any_unit', 'adjacent_damage',
            'add_named_to_support', 'add_named_to_hand', 'shuffle_named_into_deck',
            'action_cost_delta', 'cost_delta', 'heal_or_repair',
            'aoe_damage_all', 'destroy_all_filtered', 'random_damage_split',
            'aoe_buff_friendly',
            'attack_delta', 'grant_cp_slot', 'grant_cp', 'lose_cp',
            'damage_typed', 'damage_scaled', 'hq_defense_scaled',
            'counter', 'enemy_discard', 'double_damage_vs_type', 'damage_multiplier_vs',
            'damage_bonus_vs',
            'cannot_be_targeted_by_order', 'cannot_attack_hq',
            'grant_keyword', 'suppress', 'retreat_one', 'promote',
            'hq_defense', 'damage_hq', 'draw_named', 'draw', 'self_buff')

set_priority_head(PRIORITY)


# 触发是否已被"触发分类器"归类：已归类 → 触发＋效果＝完整语义；
# 第二十一批：白名单与 `effects_catalog.CONTENT_TRIGGERS` 的**标签目录对齐**——
# 目录里有 10 个标签存在却没被接受（纯疏漏），逐标签实测合计只影响 5 张，
# 因此按目录统一补齐；并由 receipt 的自检守住"目录新增标签必须显式裁定"。
# 未归类 → 只有效果、触发未知，语义**不完整**（必须标 partial）
CLASSIFIED_TRIGGERS = frozenset({
    '伤害修正型',
    '加入手牌时',
    '反击型',
    '唯一部署时',
    '在场第 N 回合',
    '对抗陆军时',
    '对抗高攻单位时',
    '攻击力条件型',
    '被完全修复时',
    '费用条件型',
    '抽到时',
    '部署时', '亡计（被消灭时）', '老兵晋升时', '被指定/被攻击时', '移至前线时', '行动后',
    '攻击时', '回合开始', '回合结束', '总部受损时', '获得额外槽时', '友方部署时', '敌方部署时',
    '敌方被消灭时', '指令/主动', '指令/抉择', '钳击（攻击时）', '一回合一次型', '每回合型',
    '友方动作时', '持续光环', '内置限制', '条件型（持续）', '持续型', '本单位攻击时',
    '本单位受损时', '本单位消灭时', '本单位造成伤害时', '位于前线时', '友方被消灭时',
    '亡计相关', '友方使用指令时', '敌方使用指令时', '敌方抽牌时', '敌方攻击时', '敌方移动时',
    '获得额外资源时', '本回合型', '指令/选择', '揭示型', '无牌文',
})


def extract_trigger_clause(text):
    """抽取"…时，…"／"若…，…"形式的**触发从句**。

    从句本身就是触发条件——抽出来即"触发已知"。这比逐条人工归类 217 个各不相同的长句可行，
    也避免把"我们能读出条件"和"我们读不出条件"混为一谈。
    """
    if not text:
        return None
    head = text.split('。')[0]
    match = re.match(r'^(.{2,36}?)(?:时|后|若|每)[，,]', head)
    return match.group(0).rstrip('，,') if match else None


def _sentences(text):
    return [s.strip() for s in (text or '').split('。') if s.strip()]


# 「使 X 获得：“<能力原文>”」里的引号内容是**授予他方**的能力，不是这张牌自己的效果。
# 不剥掉它就会把"授予的能力"当成"这张牌立刻执行"——本轮审计抓到的第二类误判
# （如"使所有友方单位获得：“亡计：抽 1 张牌。”"被编译成"抽 1 张牌"）。
GRANTED_ABILITY_RE = re.compile(r'[：:]\s*[“"][^”"]*[”"]')


def strip_granted_abilities(text):
    """把"授予他方"的引号能力整段去掉，只留这张牌自己要做的事。"""
    return GRANTED_ABILITY_RE.sub('：', text or '')


# 句子**开头**的触发从句／条件从句：效果不在里面。
#   · 触发从句以「时/后」收尾（"本单位消灭 1 个单位时，"／"行动后，"）
#   · 条件从句以「若/如果」开头（"若其具有闪击，"）
# 从句内**不允许出现逗号**——否则"其他友方单位具有 +1 攻击力，友方回合结束时，"会把真效果一起吞掉。
TRIGGER_HEAD_RE = re.compile(r'^([^，。]{2,44}?[时后])[，,]')
CONDITION_HEAD_RE = re.compile(r'^((?:若|如果)[^，。]{0,40})[，,]')


def mask_trigger_clauses(text):
    """把每个句子**开头的触发／条件从句**替换成等长占位符（其余文字逐字保留）。

    用法是**拿掩码文本再跑一次同一个模板**：还能命中 → 效果在正句里，保留；
    只有原文能命中 → 命中的其实是触发条件，必须丢弃（否则会把"当 X 时"当成"做 X"）。
    这样不必改 52 个模板的返回结构，也不会跨句、跨逗号误伤真效果。
    """
    out = []
    for sentence in re.split(r'(?<=[。；])', text or ''):
        pos = 0
        while True:
            rest = sentence[pos:]
            head = TRIGGER_HEAD_RE.match(rest) or CONDITION_HEAD_RE.match(rest)
            if not head:
                break
            pos += head.end() - 1     # 保留分隔用的逗号，避免掩码后把两句粘成一句
        out.append('〇' * pos + sentence[pos:])
    return ''.join(out)


# 指令（order）的触发就是"被打出"：句内没有时序标记时，触发**本来就是已知的**。
# 此前 trigger_known 拿不到卡类型，把"抽 2 张单位。"这类第二句一律判成"触发未知"，
# 于是 208 张 partial 里有 146 张其实是指令（第十九批实测）。这不是放宽口径，
# 而是把一直存在的事实（卡类型）接进判定。
#
# 第三十三批**收紧到句首**：原来只要句内出现标记就判未知，会误伤两类句子——
#   · "将数个轻步兵加入支援阵线，**直到已满**，使其获得闪击。"（"直到已满"是**填充条件**，不是时机）
#   · "将其压制，**直到回合结束**。"（"直到回合结束"是**效果持续时间**，打出即结算）
# 真延迟看**句首**："**下个回合**，敌方失去 2 个指挥点。"（embargo）——这类仍判未知。
ORDER_TRIGGER_BASIS = '指令/主动（打出即结算，句首无时序标记）'
ORDER_TIMING_MARKERS = ('回合开始时', '回合结束时', '下个', '直到', '每回合')


def _starts_with_timing_marker(sentence):
    """句首是否有时序/延迟标记（只看开头，避免把效果里的"直到已满/直到回合结束"误判成触发）。"""
    head = (sentence or '').strip()
    return any(head.startswith(marker) for marker in ORDER_TIMING_MARKERS)


# 纯**规则澄清句**：它是给玩家看的规则说明，既不是效果也不携带自己的触发。
# 真实牌：hit_the_drop_point「敌方单位部署时，将其抑制。**可影响隐蔽单位**。」——
# 澄清句曾被当成"触发未知的第二句"，把整张牌压成 partial。
# 只认最窄的两种开头，避免把"忽略…限制"这类**效果**（如 new_doctrine）误当澄清。
RULE_CLARIFICATION_RE = re.compile(r'^(可影响|该效果对)')
# 后句继承前句触发时的依据前缀（第二十二批）
INHERITED_TRIGGER_PREFIX = '继承前句触发'
# 允许继承的**前句触发种类**：只有"命名归类"（部署：/亡计：这类关键字前缀）才算把
# 后续句子纳入同一触发域。"从句型"（敌方单位部署时，…）只管自己那一句，不向下继承。
INHERITABLE_BASIS_PREFIXES = ('分类器:',)
# 本句不得带这些标记，否则不继承（它们是显式时机、条件分支、或规则说明，不是延续效果）：
INHERIT_BLOCKING_MARKERS = ('回合开始时', '回合结束时', '下个', '直到', '每回合')
INHERIT_BLOCKING_HEADS = ('若', '如果', '否则', '改为', '且', '或', '每')
INHERIT_BLOCKING_WORDS = ('无法', '可影响', '忽略')


def trigger_known(text, card_type=None):
    """触发是否**已知**：命名归类 **或** 从句可抽取 **或** 指令被打出 **或** 继承前句。

    **逐句判定**：一段牌文可能多句（各句触发不同），只要有任一句触发未知，
    整张牌就不能算"语义完整"——否则会把"前半句没触发条件"的牌误判为完整。
    `card_type` 为 `'order'` 时，句内无时序标记的句子按"指令/主动"记已知。

    第二十二批新增**同卡内继承**，且刻意收得很窄：只有前句是**关键字前缀型**
    （分类器命名，如「部署：」「亡计：」）时，紧接的、自己既无触发词也无时序标记、
    又不是条件分支／规则说明的句子，才继承前句触发。第一版规则太宽，把
    「在支援阵线时，无法被陆军攻击。**双方反制无法触发。**」与
    「部署：若有友方坦克或步兵，获得 +1+1。**如果两者都有，改为获得 +3+3。**」
    也算成了继承——两处都是误判，已用上面的守卫挡住。
    返回 (已知?, 依据)
    """
    if not (text or '').strip():
        return True, '无牌文'
    from effects_catalog import classify_trigger
    # 轮 200：**限时窗口**指令（`elusive_force`／`mud`／`u48`「下个敌方回合中，敌方无法…」）——
    # 这些句子的触发就是"打出该指令"，运行时由 `timed_restriction` 账本＋消费者接线；
    # 仅当整卡确有 `timed_*` 模板命中时才认（避免把"第二句未建模"的多句牌误判完整）。
    _timed_templates = {item.get('name') for item in compile_all(text or '')}
    _timed_hit = any(str(name).startswith('timed_') for name in _timed_templates)
    unknown_sentences = []
    bases = []
    previous_basis = None
    skipped_clarifications = []
    for sentence in _sentences(text):
        # 纯规则澄清句（"可影响隐蔽单位"）跳过：它不携带触发，也不是效果。
        # 但**整张牌只有澄清句**时必须仍判未知（下面用 skipped_clarifications 兜底）。
        if RULE_CLARIFICATION_RE.match(sentence.strip()):
            skipped_clarifications.append(sentence)
            continue
        label = classify_trigger(sentence)
        if label in CLASSIFIED_TRIGGERS and label not in ('其它（长句条件）', '其它'):
            previous_basis = '分类器:%s' % label
            bases.append(previous_basis)
            continue
        clause = extract_trigger_clause(sentence)
        if clause:
            previous_basis = '从句:%s' % clause
            bases.append(previous_basis)
            continue
        # 轮 340：`mobilization`「抽 2 张单位。回合结束时弃掉。」——第二句是回合结束触发；
        # 既有从句抽取只认「回合结束时，…」（带逗号）形态，这里补窄口径（仅句首五个字）。
        if sentence.strip().startswith('回合结束时'):
            previous_basis = '从句:回合结束'
            bases.append(previous_basis)
            continue
        if card_type == 'order' and not _starts_with_timing_marker(sentence):
            previous_basis = ORDER_TRIGGER_BASIS
            bases.append(previous_basis)
            continue
        # 轮 201：**静态规则陈述**（单位「…具有…／无法…／…至多为…」常驻面）——
        # 触发＝常驻/被动，且 `static_rule_faces` 里确有实现消费者才认（防把未实现静态句误判）。
        if card_type in ('infantry', 'tank', 'artillery', 'fighter', 'bomber'):
            try:
                import static_rule_faces as _srf
                _faces = _srf.recognized(text)
            except Exception:                            # noqa: BLE001
                _faces = []
            if _faces:
                previous_basis = '静态规则:%s' % _faces[0]
                bases.append(previous_basis)
                continue
        # 轮 207：**敌方回合结束反制分支**（`a_bridge_too_far`）——两分支在 `TurnFlow.end` 已实现
        if card_type in ('countermeasure', 'order', 'infantry', 'tank', 'artillery', 'fighter', 'bomber'):
            try:
                import card_rule_channels as _crc_te
                _te_hit = _crc_te.recognized(text, card_type)
            except Exception:                        # noqa: BLE001
                _te_hit = None
            _te_markers = ('敌方回合结束时', '否则', '消灭前线所有单位')
            if all(marker in (text or '') for marker in _te_markers):
                previous_basis = '回合结束反制分支'
                bases.append(previous_basis)
                continue
        # 轮 206：**部署条件分支**（「部署：若…。如果/否则…」）——整卡两分支由窄部署规则求值
        # （`card_rule_channels` 的 `conditional_branch_template` 通道），触发＝部署。
        if card_type in ('infantry', 'tank', 'artillery', 'fighter', 'bomber'):
            try:
                import card_rule_channels as _crc_branch
                _branch_hit = _crc_branch.recognized(text, card_type)
            except Exception:                            # noqa: BLE001
                _branch_hit = None
            if _branch_hit is not None and _branch_hit.get('channel') == 'conditional_branch_template':
                previous_basis = '部署条件分支:%s' % _branch_hit.get('template')
                bases.append(previous_basis)
                continue
        if (card_type in ('order', 'countermeasure') and _timed_hit
                and sentence.strip().startswith('下个')):
            previous_basis = ORDER_TRIGGER_BASIS + ':限时窗口'
            bases.append(previous_basis)
            continue
        stripped = sentence.strip()
        if (previous_basis is not None
                and previous_basis.startswith(INHERITABLE_BASIS_PREFIXES)
                and not any(marker in sentence for marker in INHERIT_BLOCKING_MARKERS)
                and not stripped.startswith(INHERIT_BLOCKING_HEADS)
                and not any(word in stripped for word in INHERIT_BLOCKING_WORDS)):
            bases.append('%s:%s' % (INHERITED_TRIGGER_PREFIX, previous_basis))
            continue
        unknown_sentences.append(sentence)
    if unknown_sentences:
        return False, {'unknown': unknown_sentences, 'known': bases}
    if not bases and skipped_clarifications:
        # 整张牌只有澄清句：没有触发依据，不得算"触发已知"
        return False, {'unknown': skipped_clarifications, 'known': []}
    # 汇总依据：优先分类器
    for basis in bases:
        if basis.startswith('分类器'):
            return True, basis
    return True, (bases[0] if bases else None)


def semantics_complete(text, card_type=None):
    """该牌文的**触发**是否已知（触发＋效果＝完整语义）。

    只归类效果、触发未知的牌文必须标 partial——否则会让人以为它真的可执行。
    """
    if '抉择' in (text or ''):
        choice = build('choice', None, None, text, None)
        if choice is None or choice.get('partial'):
            return False
    known, _ = trigger_known(text, card_type)
    return known


def _first_sentence(text):
    """第一个「。」之前的句子（**引号内不断句**）；若整段只有一句则返回 `None`。"""
    buf, in_quote = [], False
    for ch in text or '':
        if ch in '“”"':
            in_quote = not in_quote
        if ch == '。' and not in_quote:
            sentence = ''.join(buf).strip()
            rest = (text or '')[len(''.join(buf)) + 1:].strip()
            if sentence and rest:
                return sentence + '。'
            return None
        buf.append(ch)
    return None


def choose_template(text, card_type=None, exclude=(), prefer_first=True):
    """**生产口径的模板选择**（`compile_effect` 与各层"漂移守卫"共用，避免两份选择逻辑漂移）。

    剥授予句 → `_matches` 取候选 → 按 `effect_order()` 扫（**跳过 `exclude`**）→
    应用**首句优先**（仅当"胜者要求指定目标、而首句的模板不要求目标"时改用首句模板；这正是
    "宽模板从句子里抢来伪目标要求 ⇒ 整卡打不出"的缺陷形状）。返回 `(name, row)`；无候选返回 `(None, None)`。
    """
    cleaned = strip_granted_abilities(text or '')
    if not cleaned.strip():
        return None, None
    by_name = {item['name']: item for item in _matches(cleaned)}
    if not by_name:
        return None, None
    chosen = None
    for name in effect_order():
        if name in exclude:
            continue
        if name in by_name:
            chosen = by_name[name]
            break
    if chosen is None:
        chosen = next((row for name, row in by_name.items() if name not in exclude), None)
    if chosen is None:
        return None, None
    if prefer_first and len(by_name) > 1 and chosen.get('requires_target'):
        first = _first_sentence(cleaned)
        if first is not None:
            first_name, first_row = choose_template(first, card_type, exclude=exclude,
                                                    prefer_first=False)
            if (first_row is not None and not first_row.get('requires_target')
                    and first_name in by_name):
                chosen = by_name[first_name]
    return chosen.get('name'), chosen


def prefer_first_name(text, name, card_type=None):
    """把**守卫算出的"无本层"胜者名**按生产口径后处理一次：应用"首句优先"规则。

    漂移守卫各自重算"本层缺席时的胜者"，与生产多了/少了一条选择规则就会误报漂移。
    这个函数让它们**不用重写**自己的扫描逻辑，只需在得到 `name` 后调用一次即可与生产一致。
    """
    if name is None:
        return None
    by_name = {item['name']: item for item in _matches(strip_granted_abilities(text or ''))}
    row = by_name.get(name)
    if row is None or not row.get('requires_target') or len(by_name) < 2:
        return name
    first = _first_sentence(text)
    if first is None:
        return name
    first_name, first_row = choose_template(first, card_type, prefer_first=False)
    if (first_row is not None and not first_row.get('requires_target')
            and first_name in by_name):
        return first_name
    return name


def compile_effect(text, card_type=None, _prefer_first=True):
    """把牌文编译为可执行效果；不命中返回 None（调用方须报"未实现"）。

    按 `effect_order()` 顺序尝试（具体模板优先），避免"更宽的模板"抢走"更具体的模板"。
    该顺序＝历史 PRIORITY ＋ 各层模块声明的补充 ＋ 注册顺序（见 effect_registry）。
    `card_type` 由调用方从卡池传入（指令的触发＝被打出）；省略时行为与拆分前一致。
    """
    if not text:
        return None
    text = strip_granted_abilities(text)
    if not text.strip():
        return None
    # goal 轮 63：**与各层漂移守卫共用同一选择口径**（`choose_template` 内含"首句优先"）。
    _name, chosen = choose_template(text, card_type, prefer_first=_prefer_first)
    if chosen is None:
        return None
    # 触发未归类 → 只有效果没有触发时机，语义**不完整**
    if not semantics_complete(text, card_type):
        chosen = dict(chosen)
        chosen['partial'] = True
        chosen.setdefault('partial_reason', '触发时机未知（既未归类、也无"…时/若"从句），仅效果可执行')
    return chosen


def coverage(facts):
    """如实统计覆盖率（委托 `coverage_multi`，避免两份实现漂移）。"""
    return coverage_multi(facts)


# 第五十六批：单体模板（只能给"一个"目标）与群体作用域判据
SINGLE_TARGET_TEMPLATES = frozenset({'attack_delta', 'self_buff', 'temporary_buff',
                                     'defense_delta', 'grant_keyword',
                                     'action_cost_delta'})
# 精度修正（第五十七批）："使友方总部/手牌…"是**单体**对象，不得被误判为群体；
# 只有"使（所有|其他|全体|每个）…"或"使[友敌]方…（无 1 个/单位N 限定、且不是总部/手牌）"才算群体。
GROUP_SCOPE_TEXT_RE = re.compile(
    r'使(?:所有|其他|全体|每个)|使[友敌]方(?!总部|手牌|单位?\s*\d)')
# goal 第 30 批：「每有 1 个X，具有 ±N 攻击力/防御力/花费」＝**按数量缩放**（分类器叫"持续型"）。
# 收紧口径（第一版曾把触发从句里的「每有…时，」也算进来 ⇒ 误丢 43 张平量卡）：
#   ① 必须紧跟「具有」（面板/费用缩放的确切形状）；② 在**掩码后**的牌文上判定
#   （触发从句已被掩掉，因此「每有…时，抽 1 张牌」不会被误判）。
SCALING_HEAD_RE = re.compile(r'每(?:有|比)[^，。]{0,18}[，,][^，。]{0,12}具有')


def _matches(text):
    """跑一遍全部模板，返回**剔除"只在触发从句里命中"**之后的结果。

    统一守卫（ITEM-0091 第七批）：把句首的触发／条件从句掩掉再跑同一个模板——
    掩码后仍能命中才算"效果命中"；只有原文能命中，说明命中的是触发条件
    （"本单位消灭 1 个单位**时**，…"／"**若**其具有闪击，…"），必须丢弃。
    """
    if '抉择' in text:
        return [build('choice', None, None, text, None)]
    masked = mask_trigger_clauses(text)
    needs_check = masked != text
    out = []
    for name, builder in PATTERNS:
        compiled = builder(None, None, text, None)
        if not compiled:
            continue
        # 第五十六批：**群体作用域守卫**（单点，不动各模板）。
        # "使所有/其他/全体/每个…"或"使友方X…"（无"1 个"限定）是**群体**句；
        # 不得被单体模板承接——否则一旦接线就会把"给全体"执行成"给单个目标"（结算对象错）。
        # 宁可拒绝也不近似：挡回后若无人接手，该卡由"编译命中但语义错"变为"如实拒绝"，
        # 缺口变化记在 effect-coverage 的 strictness_records。
        if compiled['name'] in SINGLE_TARGET_TEMPLATES and GROUP_SCOPE_TEXT_RE.search(text):
            continue
        # goal 第 20 批：**钳击门控守卫**——牌文以「钳击：」开头时，只有声明 `pincer_gated` 的模板
        # 才能承接（钳击加成只在**配对生效**时适用）。否则 `attack_delta`／`self_buff` 这类常驻模板
        # 会把「钳击：+2 攻击力」当成无条件加成（实测 `cruiser_mk_iii`／`irish_guards` 就是这么被吃的）。
        if (text or '').lstrip().startswith('钳击：') and not compiled.get('pincer_gated'):
            continue
        if needs_check and not compiled.get('exempt_trigger_mask') \
                and builder(None, None, masked, None) is None:
            continue
        out.append(compiled)
    # goal 第 27 批：**组合子句是上位形态**——若某条"整句形态"模板命中，其它命中都是它的子句，
    # 必须丢弃（历史头模板排在层模板之前；不丢就会"只结算半句"，全丢又会让整句无人执行）。
    # goal 第 30 批：**计数头守卫**——「每有／每比 …，具有 …」是"按数量缩放"的牌文，
    # 平量模板（`attack_delta`／`cost_delta`，都是 `re.search`）会把它当成恒定修正（语义错得安静）。
    # 规则：带计数头的牌文只允许声明 `scaling=True` 的模板接手；其余命中一律丢弃。
    if SCALING_HEAD_RE.search(masked):
        out = [item for item in out if item.get('scaling')]
    import effect_registry as _registry
    claimed = _registry.combined_claimed()
    if claimed:
        combined = [item for item in out if item['name'] in claimed]
        if combined:
            return combined
    return out


def compile_all(text):
    """把一段牌文里**所有能识别的模板**编译出来（一张牌常含多个效果）。

    编译前先剥离"授予他方"的引号能力（那是给目标单位挂的），并剔除只在触发从句里的命中。
    """
    if not text:
        return []
    text = strip_granted_abilities(text)
    if not text.strip():
        return []
    return _matches(text)


def coverage_multi(facts):
    """覆盖率，**拆成"语义完整"与"仅效果（partial）"两档**。

    - `complete`：触发已归类 ＋ 效果命中模板 → 可执行
    - `partial` ：效果命中模板但**触发未归类** → 只算一半，不得当成已实现
    """
    total = 0
    complete = 0
    partial = 0
    unmatched = 0
    by_classifier = 0
    by_clause = 0
    by_order_play = 0
    by_channel = 0
    # 轮 201：**静态规则面**（常驻陈述，触发＝被动/常驻）单列来源，保证四桶＋静态桶＝complete。
    by_static = 0
    channel_matched = {}
    matched_templates = {}
    for card_id in facts.catalog.cards:
        row = facts.get(card_id)
        text = row.get('effect') or ''
        if not text.strip():
            continue
        total += 1
        found = compile_all(text)
        if not found or all(item['name'] == 'choice' and not item['branches'] for item in found):
            # goal 轮 104：**非模板通道**认账（授句族等经 `grant_ability` 兜底执行 ⇒ 运行时已接线）
            try:
                import card_rule_channels as _channels
                _channel = _channels.recognized(text, row.get('type'))
            except Exception:                            # noqa: BLE001
                _channel = None
            if _channel is not None:
                complete += 1
                by_channel += 1
                channel_matched[_channel['channel']] = channel_matched.get(
                    _channel['channel'], 0) + 1
                continue
            unmatched += 1
            continue
        if semantics_complete(text, row.get('type')):
            complete += 1
            _, basis = trigger_known(text, row.get('type'))
            if isinstance(basis, str) and basis.startswith('从句'):
                by_clause += 1
            elif isinstance(basis, str) and basis.startswith('分类器'):
                by_classifier += 1
            elif isinstance(basis, str) and basis.startswith('指令/主动'):
                by_order_play += 1
            elif isinstance(basis, str) and basis.startswith('静态规则'):
                by_static += 1
        else:
            partial += 1
        for item in found:
            matched_templates[item['name']] = matched_templates.get(item['name'], 0) + 1
    return {'cards_with_text': total, 'complete': complete, 'partial': partial, 'trigger_by_static': by_static,
            'unmatched': unmatched, 'trigger_by_channel': by_channel,
            'channel_matched': channel_matched,
            'covered': complete + partial,
            'coverage_rate': round((complete + partial) / total, 4) if total else 0.0,
            'complete_rate': round(complete / total, 4) if total else 0.0,
            'trigger_by_classifier': by_classifier,
            'trigger_by_clause': by_clause,
            'trigger_by_order_play': by_order_play,
            'by_template': matched_templates,
            'note': 'complete＝触发已知（分类器归类、"…时/若"从句可抽取，或**指令打出即结算**）'
                    '且效果命中模板；partial＝效果命中但触发未知；未实现抉择分支计入 unmatched。'
                    '**两者都只表示"牌文可编译"**，真正执行仍需按牌补触发规则；不得与"已实现"混为一谈'}

# ── 第二批模板（按未覆盖牌文的实际频次挑选）──────────────────
@pattern('damage_any_unit')
def _damage_any(actions, side, text, card_id):
    """对 1 个单位／敌方目标／「其」造成 N 点伤害（目标由使用者指定）。

    第十一批（口径 A 第 13 轮，最低风险措辞族）：追加「对其造成 N 点伤害」这一**同义宾语位**。
    依据：观察者族牌文（如 `careless_talk`「敌方单位部署时，**对其**造成 3 点伤害。」、
    `pak_36`「敌方坦克部署时，**对其**造成 1 点伤害。」）此前整卡编译为 None，于是
    `event_program.plan_deploy` 因正文形状落不到而整条拒绝；语义与「对 1 个单位造成 N 点伤害」
    完全相同（单体伤害、目标由调用方给），属**措辞放宽**而非新机制。
    """
    # 轮 226／轮 231：**条件升级形态让位**——只对条件层已实现的四张卡形态让位；
    # 不得用「改为造成 N 点」这类宽匹配：实测会误伤 `armaments`／`mediterranean_raid`／
    # `tactical_strike`／`task_force_44`／`air_defense`／`6th_airlanding_brigade`（编译尺 −5）。
    if re.search(r'(?:若是老兵，使其撤退|若其行动花费为 *0|若有友方空军|若有攻击力不小于 *5 *的友方轰炸机|若其没有相邻单位)', text or ''):
        return None

    match = re.search(r'(?:对 *1 *个(?:敌方)?(?:单位|目标)|对其)造成 *(\d+) *点伤害', text)
    if not match:
        # 第 23 轮（裁定 R19）：追加「对 1 个<兵种/阵营词>造成 N 点伤害」的同义宾语位。
        # 所有者 2026-10-08 裁定：**没写阵营词 ⇒ 任意（玩家选目标，不限阵营）**，
        # 因此这里只认筛选词、不设 side 限制。筛选词走 `_parse_unit_filter` 的同一份口径，
        # 判不出来（如「对 1 个精英…」卡池无该字段）仍然拒绝。
        typed = re.search(r'对 *1 *个(?P<word>[^，。]{1,6}?)造成 *(\d+) *点伤害', text)
        if typed:
            unit_filter = _parse_unit_filter(typed.group('word'))
            if unit_filter is not None:
                value = int(typed.group(2))

                def run_typed(actions_, side_, target=None):
                    if target is None:
                        return {'ok': False, 'reason': '该效果需要指定目标'}
                    _dmg = value
                    if card_id == 'blast':
                        try:
                            import token_upgrade_round3 as _tur3_blast
                            _dmg += _tur3_blast.blast_damage_bonus(actions_.gs, side_)
                        except Exception:                # noqa: BLE001
                            pass
                    actual = damage_unit(actions_, target, _dmg)
                    actions_.mutations.append(_mutation('effect_damage', target, value=value))
                    return {'ok': True, 'damage': actual, 'damage_requested': value,
                            'target': target.inst, 'filter': unit_filter,
                            'basis': 'owner_ruling_official R19：无阵营词 ⇒ 任意（玩家选）'}
                return {'name': 'damage_any_unit', 'value': value, 'run': run_typed,
                        'requires_target': True, 'filter': unit_filter,
                        'basis': 'owner_ruling_official R19'}
        return None
    value = int(match.group(1))

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        actual = damage_unit(actions_, target, value)
        actions_.mutations.append(_mutation('effect_damage', target, value=value))
        return {'ok': True, 'damage': actual, 'damage_requested': value, 'target': target.inst}
    return {'name': 'damage_any_unit', 'value': value, 'run': run, 'requires_target': True}


@pattern('hq_defense')
def _hq_defense(actions, side, text, card_id):
    """使友方总部获得 +N 防御力。"""
    match = re.search(r'(?:使)?(?:友方)?总部获得 *(?:\+)?(\d+) *(?:点)?防御力', text)
    if not match:
        return None
    value = int(match.group(1))

    def run(actions_, side_, target=None):
        # goal 轮 91：**「双方总部无法获得防御力」**（`kagoshima_regiment`）⇒ 零改动拒绝并如实记录
        import static_rule_faces as _srf
        _blocked, _sources = _srf.hq_defense_blocked(actions_.gs)
        if _blocked:
            actions_.gs.log.append(('hq_defense_blocked', side_, _sources, value))
            return {'ok': False, 'reason': '双方总部无法获得防御力（静态规则在场）',
                    'blocked_by': _sources, 'defense': 0,
                    'hq_after': actions_.gs.players[side_].hq}
        # 轮 332：`type_89_chiro`「总部获得防御力时，改为受到等量伤害。」（增益前拦截）
        try:
            import counter_observer_round4 as _cor4_hq
            _replaced = _cor4_hq.on_hq_defense_gained(actions_, side_, value)
        except Exception:                        # noqa: BLE001
            _replaced = None
        if _replaced and _replaced.get('replaced'):
            return {'ok': True, 'defense': 0, 'hq_after': actions_.gs.players[side_].hq,
                    'replaced_by_damage': _replaced}
        actions_.gs.players[side_].hq += value
        # 第四十四批：总部获得防御力是一个**事件**（111th_indian_brigade／51st_recon 观察它）
        from actions import Event
        actions_.queue_event(Event('hq_defense_gained', side=side_, amount=value))
        actions_.drain_events()
        return {'ok': True, 'defense': value, 'hq_after': actions_.gs.players[side_].hq}
    return {'name': 'hq_defense', 'value': value, 'run': run, 'requires_target': False}


@pattern('temporary_buff')
def _temp_buff(actions, side, text, card_id):
    """直到回合结束，获得/使其获得 +A+B。"""
    if '直到回合结束' not in text:
        return None
    match = re.search(r'\+(\d+)\+?(\d*)', text)
    if not match:
        return None
    attack = int(match.group(1))
    defense = int(match.group(2)) if match.group(2) else attack

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        target.attack_delta += attack
        target.defense_delta += defense
        target.temporary_buffs.append((actions_.gs.turn, attack, defense))
        return {'ok': True, 'attack': attack, 'defense': defense, 'temporary': True}
    return {'name': 'temporary_buff', 'attack': attack, 'defense': defense,
            'run': run, 'requires_target': True}


@pattern('grant_keyword')
def _grant_keyword(actions, side, text, card_id):
    """使其获得<词条>（闪击/守护/烟幕/伏击/狂热/冲击/动员）。

    goal 第 18 批（2026-10-16）：词表补「动员」（`keywords.KEYWORD_NAMES` 早有 `动员: mobilize`，
    但模板词表没收 ⇒ `sortie`「使 1 个友方单位获得动员」整支落空）。
    """
    # 轮 239：**定位式多词条**——只认「获得/具有（使其具有）」**紧跟**的词条串（可含和/、）。
    # 不能全文扫描：`on_the_ascent`「消灭并收缴所有…」的「收缴」是**动词**、`type_4_chito` 这类
    # 群体文本里的「守护」是**筛选词**，全文扫描会抢走它们的专用模板。
    # 「奋战」不进本模板词表（`breakout` 由专用 `grant_veteran_fury_shock` 承接）。
    # 909th_roslavl is a standing *group* grant. The generic single-target
    # builder used to claim the same sentence, ask for a target on deployment,
    # and add a second keyword price in the L1 dossier. Its group aura is the
    # sole owner of that sentence.
    if re.fullmatch(r'友方步兵具有闪击。?', (text or '').strip()):
        return None
    _kw_run = re.search(
        r'(?:使其具有|获得|具有) *((?:(?:闪击|守护|烟幕|伏击|狂热|冲击|动员|收缴)[和、，]?)+)',
        text or '')
    # 轮 239：**同句「先 buff 后词条」**（「使 1 个…获得 +2+2 和闪击」）由 self_buff 承接，
    # 它在 run 里顺带授予词条；本模板只吃纯词条句，避免丢掉 +A+B（半执行）。
    # 不能只判「全文含 +A+B」：`rally_caledonia` 的 +1+1 在缩放子句、闪击在召唤子句，属不同句。
    if re.search(r'获得 *[^。]{0,12}?\+\d+\+\d+[^。]{0,10}?(?:闪击|守护|烟幕|伏击|狂热|奋战|冲击|动员|收缴)',
                 text or ''):
        return None
    if not _kw_run:
        return None
    fields = re.findall(r'(闪击|守护|烟幕|伏击|狂热|冲击|动员|收缴)', _kw_run.group(1))
    keyword = fields[0]
    mapping = KEYWORD_GRANT_MAP

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        if keyword == '烟幕':
            from facts import FRONTLINE
            attributes = actions_.gs.facts.effective_attributes(target)
            if (target.zone == FRONTLINE or 'guard' in attributes
                    or actions_.gs.facts.get(target.card_id)['type'] == 'fighter'):
                return {'ok': True, 'keyword': 'smokescreen',
                        'target': target.inst, 'granted': False}
        flags = getattr(target, 'granted_keywords', None)
        if flags is None:
            flags = set()
            target.granted_keywords = flags
        for field in fields:
            flags.add(mapping[field])
            target.removed_keywords.discard(mapping[field])
        if keyword == '冲击':
            target.shock_spent = False  # PLAYER-044：重新获得一次豁免机会
        if keyword == '烟幕':
            target.lost_smokescreen = False
        return {'ok': True, 'keyword': mapping[keyword], 'target': target.inst,
                'granted': True}
    return {'name': 'grant_keyword',
            'keyword': mapping[keyword],
            'keywords': [mapping[field] for field in fields],
            'run': run, 'requires_target': True}


@pattern('suppress')
def _suppress(actions, side, text, card_id):
    """压制 N 个单位 / 压制 1 个单位。"""
    match = re.search(r'压制 *(\d+) *个单位', text)
    if not match:
        return None
    count = int(match.group(1))

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        target.pin(actions_.gs)
        return {'ok': True, 'suppressed': target.inst, 'count': count}
    return {'name': 'suppress', 'count': count, 'run': run, 'requires_target': True}


@pattern('destroy_target')
def _destroy(actions, side, text, card_id):
    """将其消灭 / 消灭 1 个单位（目标由使用者指定）。"""
    # 轮 226／轮 231：**条件升级形态让位**——只对条件层**已实现**的 5 张卡形态让位。
    # 不得用「改为造成 N 点」这类宽匹配：实测会误伤 `armaments`／`mediterranean_raid`／
    # `tactical_strike`／`task_force_44`／`air_defense`／`6th_airlanding_brigade`（编译尺 −5）。
    if re.search(r'(?:若是老兵，使其撤退|若其行动花费为 *0|若有友方空军|若有攻击力不小于 *5 *的友方轰炸机|若其没有相邻单位)', text or ''):
        return None
    match = re.search(r'(将其消灭|消灭 *1 *个单位)', text)
    if not match:
        return None
    if _is_trigger_clause(text, match.start(), match.end()):
        return None

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        if not destroy_unit(actions_, target, 'effect_destroy'):
            return {'ok': False, 'reason': '目标不在场上'}
        actions_.mutations.append(_mutation('effect_destroy', target))
        return {'ok': True, 'target': target.inst}
    return {'name': 'destroy_target', 'run': run, 'requires_target': True}


@pattern('promote')
def _promote(actions, side, text, card_id):
    """升为老兵（自身）。"""
    if '升为老兵' not in text:
        return None

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要自身实例'}
        from promotion import Promotion
        return Promotion(actions_.gs).promote(target)
    return {'name': 'promote', 'run': run,
            # 第五批（TARGET-DECLARATION）：run 要自身实例 ⇒ 声明 True（同上）
            'requires_target': True}

# ── 第三批模板：生成/检索 与 费用修正 ──────────────────────
# 第 31 轮：同一句里的**多张具名**加入（和／、／以及／和或 连接；缺数量者不算具名项）。
ADD_NAMED_ITEMS_RE = re.compile(
    r'将 *(?P<items>(?:\d+ *[张个][“"][^”"]+[”"](?: *(?:和/或|以及|和|、) *)?)+) *加入(?:手牌|手中)')
ADD_NAMED_ITEM_RE = re.compile(r'(\d+) *[张个][“"]([^”"]+)[”"]')
# 「本回合…时/后，…」＝延迟观察者（时长＋触发从句），不是"打出即结算"；本模板如实拒绝。
DELAYED_OBSERVER_HEAD_RE = re.compile(r'^本回合[，,][^。]{0,40}?[时后][，,]')


@pattern('add_named_to_hand')
def _add_named(actions, side, text, card_id):
    """将 N 张“X”（可多张不同具名）加入手牌／手中。

    第 31 轮扩展：同一句里可以有多张具名（`将 1 张“35(t) 坦克”和 1 张“协同作战”加入手牌。`）。
    依据 **R8**（加入＝凭空造牌，不依赖牌库）与词条规则第 10 项（手牌满后无法增加）。
    **全有或全无**：任一项在卡池里找不到 ⇒ 整句拒绝、零状态改动（不允许"加了一半"）。
    反例仍拒：缺数量的项（`和“计划”`）不算具名项；跨句的两段加入不会被并成一张。
    **延迟观察者拒绝**：`本回合…时/后，…加入手中` 不是"打出即结算"，本模板返回 None
    （事件钩子与持续账本接入前整卡拒绝，理由与承接见 L2 记录；否则 play_order 会"打出立即加两张"）。
    """
    if DELAYED_OBSERVER_HEAD_RE.match(text.strip()):
        return None
    match = ADD_NAMED_ITEMS_RE.search(text)
    if not match:
        return None
    # goal 轮 58：紧随其后的「，使其花费为 0」属于**更具体**的形状
    # （`effects_add_named_cost_zero.add_named_cards_cost_zero`：加入 + 置 0 + 授予尾句）。
    # 本模板若在此抢答，会丢"花费为 0"与「获得：“亡计：…”」尾句（`7075_aluminium` 实测）⇒ 让位。
    if re.match(r'\s*[，,]\s*使其花费为\s*0', text[match.end():]):
        return None
    items = [(int(count), name) for count, name in ADD_NAMED_ITEM_RE.findall(match.group('items'))]
    if not items:
        return None
    first_count, first_name = items[0]

    def run(actions_, side_, target=None):
        facts = actions_.gs.facts
        resolved = []
        for count, name in items:
            target_ = named_target.resolve(facts, name)
            if not target_.ok:
                return {'ok': False, 'reason': '卡池里没有“%s”' % name, 'name': name,
                        'named_rule': named_target.RULING_ID}
            resolved.append((count, name, target_.card_id))
        made, not_added = [], 0
        player = actions_.gs.players[side_]
        room = max(0, HAND_LIMIT.value - len(player.hand))
        for count, name, cid in resolved:
            take = min(count, room)
            room -= take
            not_added += count - take
            for _ in range(take):
                inst = actions_.gs.new_instance(cid, side_, HAND)
                player.hand.append(inst)
                made.append(inst.inst)
        return {'ok': True, 'added': made, 'name': first_name, 'not_added': not_added,
                'items': [name for _, name in items], 'assumption': NAME_AMBIGUITY_NOTE,
                'named_rule': named_target.RULING_ID}
    return {'name': 'add_named_to_hand', 'count': first_count, 'card_name': first_name,
            'items': [name for _, name in items], 'named_rule': named_target.RULING_ID,
            'run': run, 'requires_target': False, 'assumption': NAME_AMBIGUITY_NOTE}


@pattern('add_named_to_support')
def _add_named_support(actions, side, text, card_id):
    """将 N 个“X”加入支援阵线。"""
    match = re.search(r'将 *(\d+) *个[“"]([^”"]+)[”"]加入支援阵线', text)
    if not match:
        return None
    count, name = int(match.group(1)), match.group(2)

    def run(actions_, side_, target=None):
        facts = actions_.gs.facts
        target_ = named_target.resolve(facts, name)
        if not target_.ok:
            return {'ok': False, 'reason': '卡池里没有“%s”' % name,
                    'named_rule': named_target.RULING_ID}
        placed = []
        for _ in range(count):
            if actions_.gs.players[side_].free_slots(SUPPORT) <= 0:
                break  # PLAYER-043：已满则不加入，效果本身仍结算
            inst = actions_.gs.new_instance(target_.card_id, side_, SUPPORT)
            slot = actions_.gs.players[side_].place(inst, SUPPORT)
            if slot is None:
                raise AssertionError('预检后支援阵线空位消失')
            placed.append(inst.inst)
        return {'ok': True, 'placed': placed, 'not_added': count - len(placed), 'name': name,
                'assumption': NAME_AMBIGUITY_NOTE, 'named_rule': named_target.RULING_ID}
    return {'name': 'add_named_to_support', 'count': count, 'card_name': name,
            'named_rule': named_target.RULING_ID,
            'run': run, 'requires_target': False, 'assumption': NAME_AMBIGUITY_NOTE}


@pattern('shuffle_named_into_deck')
def _shuffle_named(actions, side, text, card_id):
    """将 N 张“X”洗入卡组＝加入该方牌库后**用本局种子洗切整副牌库**。

    第十八批修正：此前只是 `append` 到列表末尾，而 `Deck.draw` 从表头（牌库顶）取牌，
    于是"洗入"实际变成"放到牌库底且不洗切"，紧随其后的抽牌永远碰不到它
    （独立审查 P2-1；414th_rifles 这类"洗入＋抽 N 张"的牌直接失真）。
    洗切用 `Deck` 自带的 `Rng(seed)`，同一 seed 仍可复现。
    未说明项（写进 assumption，不当作已核实）：官方未写洗入后是否**只**把新牌随机插入
    还是整副重洗——本项目规范 `SHUFFLE-1`（docs/rules/ITEM-0091-牌文取牌口径.md）定为
    **加入牌库后整副洗切**；同名多卡取哪一张按 `NAMED-1` 解析（基础版优先）。
    """
    match = re.search(r'将 *(\d+) *张[“"]([^”"]+)[”"]洗入卡组', text)
    if not match:
        return None
    count, name = int(match.group(1)), match.group(2)
    assumption = ('洗入＝加入牌库后用本局种子洗切整副牌库（本项目规范 SHUFFLE-1；'
                  '官方未写明，未核实）；'
                  '同名多卡按 NAMED-1 取基础版（本项目规范，与官方条文的一致性未核实）')

    def run(actions_, side_, target=None):
        facts = actions_.gs.facts
        named_ = named_target.resolve(facts, name)
        if not named_.ok:
            return {'ok': False, 'reason': '卡池里没有“%s”' % name,
                    'named_rule': named_target.RULING_ID}
        player = actions_.gs.players[side_]
        added = []
        for _ in range(count):
            inst = actions_.gs.new_instance(named_.card_id, side_, 'deck')
            player.deck.append(inst)
            added.append(inst.inst)
        deck = getattr(actions_, 'deck', None)
        if deck is None or getattr(deck, 'gs', None) is not actions_.gs:
            return {'ok': False, 'reason': '未接入整局牌库上下文，无法按牌文洗切',
                    'added_without_shuffle': added, 'assumption': assumption}
        player.deck = deck.rng.shuffle(player.deck)
        # 轮 260（Lead）：**洗切卡组时** 派发（双方向观察；first=该方本回合首次）。
        try:
            import effects_trigger_dispatch as _td_shuf
            _shuf_gs = actions_.gs if hasattr(actions_, 'gs') else None
            _shuf_order = _td_shuf.next_shuffle_order(_shuf_gs, side_)
            for _shuf_side in ('self', 'opp'):
                _td_shuf.fire_trigger(actions_, _shuf_side,
                                      {'kind': 'deck_shuffled', 'side': side_,
                                       'data': {'side': side_, 'ordinal': _shuf_order,
                                                'first': _shuf_order == 1}},
                                      kind='deck_shuffled')
        except Exception:                            # noqa: BLE001
            pass
        # goal 轮 79：**「友方洗切卡组时」触发面**（游戏内洗切的生产点；起手发牌的初始洗牌不触发）
        shuffled_fired = []
        try:
            import shuffle_trigger as _st
            shuffled_fired = _st.fire(actions_, side_, ordinal=_shuf_order)
        except Exception:                                    # noqa: BLE001
            shuffled_fired = []
        out = {'ok': True, 'shuffled': count, 'added': added, 'name': name,
               'deck_size': len(player.deck), 'assumption': assumption,
               'named_rule': named_target.RULING_ID, 'shuffle_rule': 'SHUFFLE-1'}
        if shuffled_fired:
            out['shuffle_trigger'] = shuffled_fired
        return out
    return {'name': 'shuffle_named_into_deck', 'count': count, 'card_name': name,
            'named_rule': named_target.RULING_ID, 'shuffle_rule': 'SHUFFLE-1',
            'run': run, 'requires_target': False, 'assumption': assumption}


@pattern('cost_delta')
def _cost_delta(actions, side, text, card_id):
    """使其获得 ±N 花费 / 友方单位具有 ±N 花费（部署费修正）。"""
    match = re.search(r'(友方[^，。]*?|[^，。]*?)具有 *([+-])(\d+) *花费', text)
    if not match:
        return None
    sign = -1 if match.group(2) == '-' else 1
    value = sign * int(match.group(3))
    scope = match.group(1).strip()

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        target.cost_delta += value
        actions_.mutations.append(_mutation('cost_delta', target, value=value, scope=scope))
        return {'ok': True, 'delta': value, 'target': target.inst}
    return {'name': 'cost_delta', 'value': value, 'scope': scope, 'run': run,
            'requires_target': True}


@pattern('action_cost_delta')
def _action_cost_delta(actions, side, text, card_id):
    """获得 ±N 行动花费（自身）。

    goal 第 11 批（2026-10-16）：正则原来只吃 `-?N`，卡面写「获得 **+1** 行动花费」时
    （`bf_110_c_zerstrer`／`panzer_ivj`）匹配不上 ⇒ 整句不编译。补 `[+-]?` 后与
    「获得 -1 行动花费」（第 30 步兵团一线）同一口径。
    """
    match = re.search(r'获得 *([-+]?\d+) *行动花费', text)
    if not match:
        return None
    value = int(match.group(1))

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要自身实例'}
        target.action_cost_delta += value
        return {'ok': True, 'delta': value, 'total': target.action_cost_delta}
    return {'name': 'action_cost_delta', 'value': value, 'run': run,
            # 第五批（TARGET-DECLARATION）：run 要自身实例 ⇒ 声明 True（同上）
            'requires_target': True}


@pattern('heal_or_repair')
def _repair(actions, side, text, card_id):
    """完全修复 / 修复 N 点。"""
    if '修复' not in text:
        return None
    # goal 第 24 批（族批上报）：**群体作用域守卫**——本模板是**单体**（`requires_target=True`），
    # 「修复（所有|全体|支援阵线所有|前线所有）…」若被它吃掉，就是"把给全体执行成给一个目标"的静默错结算
    # （实测 8 张：162nd_regiment／43e_rgiment_motoris／cadet_nurse_corps／field_hospital／
    # naval_engagement／reinforcements／supply_front／tamanskaya）。⇒ 整条拒绝，交群体模板另立。
    if re.search(r'修复 *(?:所有|全体|全部)|(?:支援阵线|前线|同一阵线) *(?:所有|全体)', text):
        return None
    full = '完全修复' in text
    match = re.search(r'修复 *(\d+) *点', text)
    value = int(match.group(1)) if match else None
    if not full and value is None:
        return None

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        # goal 轮 92：**「所有单位无法被修复」**（`tottori_regiment`）⇒ 零改动拒绝并如实记录
        if actions_ is not None and getattr(actions_, 'gs', None) is not None:
            import static_rule_faces as _srf_repair
            _blocked, _sources = _srf_repair.repair_blocked(actions_.gs)
            if _blocked:
                actions_.gs.log.append(('repair_blocked', side_, getattr(target, 'inst', None),
                                        _sources))
                return {'ok': False, 'reason': '所有单位无法被修复（静态规则在场）',
                        'blocked_by': _sources, 'healed': 0}
        before = target.damage
        target.damage = 0 if full else max(0, target.damage - value)
        healed = before - target.damage
        repaired = target.damage == 0 and before > 0
        if actions_ is not None and getattr(actions_, 'gs', None) is not None and repaired:
            # goal 第 23 批：**完全修复事件**（「被完全修复时，…」的唯一派发点）
            from actions import Event
            actions_.gs.log.append(('repaired', target.owner, target.inst, healed))
            actions_.drain_events(Event('repaired', side=target.owner, inst=target))
        return {'ok': True, 'healed': healed, 'full': full, 'repaired': repaired}
    return {'name': 'heal_or_repair', 'value': value, 'full': full, 'run': run,
            'requires_target': True}

# ── 第四批模板：群体伤害／攻击修正／指挥点／随机目标 ────────
@pattern('aoe_damage_all')
def _aoe_all(actions, side, text, card_id):
    """对所有敌方单位／所有敌方目标造成 N 点伤害。"""
    # 第 24 轮（所有者裁定 R3「所有包括友方敌方」）：**无阵营词**的「对所有单位」＝**双方单位**；
    # 写了「敌方／友方」才只作用于那一方。
    # 注意：**「对所有目标」不归本模板**——它由 `damage_all_targets` 独占（含双方总部、带 R3 依据串），
    # 两个模板都吃同一形状会违反"同一形状单一来源"，也会让依据串丢失。
    match = re.search(r'对所有(?:(?P<faction>敌方|友方)(?P<scope>单位|目标)'
                      r'|(?P<faction2>敌方|友方)?(?P<scope2>单位))造成 *(?P<amount>\d+) *点伤害',
                      text)
    if not match:
        return None
    value = int(match.group('amount'))
    scope = match.group('scope') or match.group('scope2')
    includes_hq = scope == '目标'
    faction = match.group('faction') or match.group('faction2')

    def run(actions_, side_, target=None):
        victim = 'opp' if side_ == 'self' else 'self'
        # 第 24 轮修正：阵营词必须**按施法方重基**（"敌方"＝相对施法方的对手）。
        # 早先写成绝对 'opp' 会让 opp 施放时打到自己（实测 test_sim_aoe_target_scope 两侧视角抓出）。
        if faction is None:
            sides_here = (side_, victim)
        elif faction == '敌方':
            sides_here = (victim,)
        else:
            sides_here = (side_,)
        import death_rules as _dr
        hits = []
        actual_damage = {}
        hq_actual = {}
        _dr.begin_death_batch(actions_.gs)
        try:
            for victim_side in sides_here:
                for inst in list(actions_.gs.players[victim_side].units_on_board()):
                    actual_damage[inst.inst] = damage_unit(actions_, inst, value)
                    hits.append(inst.inst)
                    actions_.mutations.append(_mutation('aoe_damage', inst, value=value))
        finally:
            _dr.end_death_batch(actions_.gs)
        # “目标”包括总部；“单位”仅含单位。沿用统一总部伤害/免疫入口。
        if includes_hq:
            for victim_side in sides_here:
                hq_actual[victim_side] = damage_hq(actions_, victim_side, value,
                                                   source='群体伤害')
        # 兼容既有读数：单一受害方时 `hq_actual_damage` 保持**标量**；两侧都打时给出分侧字典。
        total_hq = sum(hq_actual.values())
        return {'ok': True, 'hq_actual_damage': (total_hq if len(hq_actual) != 1
                                                else next(iter(hq_actual.values()))),
                'hq_actual_damage_by_side': hq_actual,
                'damage': value, 'damage_requested': value,
                'actual_damage': actual_damage, 'hits': hits,
                'sides': list(sides_here),
                'basis': ('owner_ruling_official R3：所有＝友方＋敌方' if faction is None
                          else '写了阵营词 ⇒ 只作用于%s' % faction)}
    return {'name': 'aoe_damage_all', 'value': value, 'run': run, 'requires_target': False}


@pattern('random_damage_split')
def _random_split(actions, side, text, card_id):
    """造成 N 点伤害，随机分配至所有敌方目标。

    依据（均为**所有者裁定**，`basis_kind=owner_ruling_official`，视为官方）：
      · R2 随机源＝「用引擎种子化 RNG，同种子可复现即可」；
      · R17 分配算法＝「逐点随机落点：每 1 点单独随机选一个仍存活的敌方目标」；
      · R18 重甲交互＝「重甲只减伤**对战**伤害」⇒ 本效果属效果伤害，**不过重甲**（`damage_unit` 即此口径）。
    见 `artifacts/sim/owner-rulings-20261008/rulings.json`。
    """
    match = re.search(r'造成 *(\d+) *点伤害，随机分配至所有敌方目标', text)
    if not match:
        return None
    value = int(match.group(1))

    def run(actions_, side_, target=None):
        import random_ops
        return random_ops.split_damage_random(actions_, side_, value)

    return {'name': 'random_damage_split', 'value': value, 'run': run,
            'requires_target': False,
            'assumption': '逐点随机落点（R17）；效果伤害不过重甲（R18）',
            'basis': 'owner_ruling_official（2026-10-08）：R2 种子化 RNG／R17 逐点随机／R18 重甲只减对战伤害'}


# 群/光环范围：`attack_delta` 只能改**一个实例**的面板（需要指定目标），
# 因此"所有友方步兵具有 +1 攻击力"这类整组加成不能由它承担——
# 命中它会把群光环编译成"给某一个目标 +1"，语义是错的（第二十一批按队友审计结论修）。
GROUP_ATTACK_AURA_RE = re.compile(
    r'(?:所有|其他|全体|前线所有)[^，。]{0,12}(?:获得|具有|得到)? *\+?\d+ *攻击力'
    r'|友方[^，。]{1,10}具有 *\+?\d+ *攻击力')


@pattern('attack_delta')
def _attack_delta(actions, side, text, card_id):
    """具有 +N 攻击力 / 获得 +N 攻击力 / 使其获得 +N 攻击力（**单体**）。

    整组/光环范围（"所有友方X具有 +N 攻击力"）一律拒绝：本模板会把它们编译成
    "给一个指定目标 +N"，那是另一套语义。等真正的光环层接进 `current_stats` 再实现。
    """
    # 轮 231：**相邻光环让位**——「相邻<筛选>具有 ±N 攻击力。」是静态光环（auras 相邻格作用域），
    # 不是"给一个目标 +N"；本模板若吃下会把光环执行成单体 buff（语义错）。
    # 但**仅在筛选词可解析时**让位：否则相邻模板也会拒绝 ⇒ 编译尺 unmatched 反而 +1（实测 `31e_algriens`
    # 「相邻非法国单位具有 +2 攻击力。」），所以不可解析时仍由本模板承接（维持原编译口径）。
    # 轮 234：**相位自光环让位**（「友方/敌方回合中，具有 +N 攻击力。」由 effects_aura 整句承接）。
    if re.match(r'^(?:友方|敌方)回合中[，,]具有 *[+-]?\d+ *点?攻击力', text or ''):
        return None
    _adj = re.match(r'^相邻([^，。]{1,8}?)具有 *[+-]?\d+ *点?攻击力', text or '')
    if _adj:
        _adj_filter = _adj.group(1)
        _adj_parsed = _parse_unit_filter(_adj_filter)
        if _adj_parsed is None and _adj_filter.startswith('非'):
            # 轮 232：`非X` 由相邻模板解析成 exclude_factions（`31e_algriens`）
            _adj_parsed = _parse_unit_filter(_adj_filter[1:])
        if _adj_parsed is not None:
            return None

    match = re.search(r'([+-]?)(\d+) *攻击力', text)
    if not match:
        return None
    if GROUP_ATTACK_AURA_RE.search(text):
        return None
    # 第四十七批（aura-layer 报缺陷）：原正则 `\+?(\d+)` **不吃负号**，
    # 于是「获得 -2 攻击力」被读成 **+2**——lost_convoy／33rd_livorno_regiment／
    # b4_203mm_howitzer 三张真实牌在"减攻"时实际执行了加攻。现在解析符号并带进 value。
    value = int(match.group(2))
    if match.group(1) == '-':
        value = -value

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        target.attack_delta += value
        # 轮 274：「获得 +N 攻击力和 -M 行动花费」——同一句里的行动花费一并写
        # （实测 `36_kradschtzen`/`seabees` 此前只加攻击 ⇒ 半执行，不可认账）。
        _op = re.search(r'和 *([+-]?\d+) *行动花费', text)
        if _op:
            target.action_cost_delta += int(_op.group(1))
        # 轮 239（R44）：同一句里出现的词条（如「+3 攻击力、奋战和收缴」）一并授予。
        granted = _grant_keywords_from_text(target, text)
        return {'ok': True, 'attack': value, 'keywords': granted, 'target': target.inst}
    return {'name': 'attack_delta', 'value': value, 'run': run, 'requires_target': True}


@pattern('action_cp_refund')
def _action_cp_refund(actions, side, text, card_id):
    """Exact friendly-action refund, paid cost is supplied by the event consumer."""
    if (text.strip() != '友方单位行动后，获得行动花费的指挥点。'
            and re.fullmatch(r'〇+，获得行动花费的指挥点。', text.strip()) is None):
        return None
    def run(actions_, side_, cost=None):
        if type(cost) is not int or cost < 0:
            return {'ok': False, 'reason': '缺少有效的实际行动支付费用'}
        actions_.gs.players[side_].command_points += cost
        actions_.mutations.append(_mutation('cp_gain', None, amount=cost, basis='paid_action_cost'))
        return {'ok': True, 'cp': cost, 'basis': 'paid_action_cost'}
    return {'name': 'action_cp_refund', 'run': run, 'requires_target': False}


@pattern('grant_cp')
def _grant_cp(actions, side, text, card_id):
    """获得 N 个指挥点（排除"指挥点槽"）。"""
    match = re.search(r'获得 *(\d+) *个指挥点(?!槽)', text)
    if not match:
        return None
    value = int(match.group(1))

    def run(actions_, side_, target=None):
        # 轮 332：`royal_sussex_regiment`「友方“生产”增加的指挥点数 +1」。
        _cp_value = value
        try:
            if card_id == 'production':
                import token_upgrade_round3 as _tur3_cp
                _cp_value += _tur3_cp.production_cp_bonus(actions_.gs, side_)
        except Exception:                        # noqa: BLE001
            pass
        actions_.gs.players[side_].command_points += _cp_value
        return {'ok': True, 'command_points': _cp_value,
                'total': actions_.gs.players[side_].command_points}
    return {'name': 'grant_cp', 'value': value, 'run': run, 'requires_target': False}


@pattern('lose_cp')
def _lose_cp(actions, side, text, card_id):
    """失去 N 个指挥点。"""
    # goal 轮 55：本模板管的是**指挥点**（`command_points`）；「失去 N 个指挥点**槽**」是另一种资源，
    # 由 `effects_cp_slot_loss.lose_cp_slot` 处理。此前 `re.search` 会把后者也吃掉（实测把槽减成了点）。
    if re.search(r'失去 *\d+ *个指挥点槽', text):
        return None
    match = re.search(r'失去 *(\d+) *个指挥点', text)
    if not match:
        return None
    value = int(match.group(1))

    def run(actions_, side_, target=None):
        player = actions_.gs.players[side_]
        player.command_points = max(0, player.command_points - value)
        return {'ok': True, 'lost': value, 'total': player.command_points}
    return {'name': 'lose_cp', 'value': value, 'run': run, 'requires_target': False}


@pattern('aoe_buff_friendly')
def _aoe_buff(actions, side, text, card_id):
    """使（所有|其他|全体）友方<筛选词>获得 +A+B。

    第二十二批扩展：`aoe_buff_friendly` 原只认"使所有友方单位获得 +A+B"，带筛选词的
    写法（"所有友方轻步兵"／"其他友方日本单位"…）会落到单体 `self_buff` 上被编译成
    "给一个目标 +A+B"——实测 21 张。现在筛选词交给**拒绝优先**的 `_parse_unit_filter`：
    只接受阵营／兵种，引号卡名、"非<阵营>"、能力词（隐蔽/钳击/老兵/山地…）解析不了就整条拒绝。
    `其他` 需要调用方传 `target=`（施放者自身）来排除来源。
    """
    match = re.search(r'使 *(所有|其他|全体) *友方([^，。]{0,12}?) *(?:获得|得到) *\+(\d+)\+(\d+)',
                      text)
    if match:
        attack, defense = int(match.group(3)), int(match.group(4))
    else:
        # 只写了攻击力的整组增益：`+N 攻击力` → 攻击 +N、防御 +0。
        # **单个数 + 防御力**（"获得 +2 防御力"）绝不能在这里命中——那属于防护层模板
        # （第二十三批实测：宽正则会把它抢过来并当成 +2/+2 攻击增益，抢走 5 张）。
        match = re.search(r'使 *(所有|其他|全体) *友方([^，。]{0,12}?) *(?:获得|得到) *\+(\d+) *攻击力',
                          text)
        if not match:
            return None
        attack, defense = int(match.group(3)), 0
    scope, raw_filter = match.group(1), match.group(2).strip()
    spec = _parse_unit_filter(raw_filter) if raw_filter else {'types': None, 'faction': None}
    if spec is None:
        return None

    def run(actions_, side_, target=None):
        exclude = None
        if scope == '其他':
            if target is None:
                return {'ok': False, 'reason': '「其他友方」需要传施放者自身实例以排除来源'}
            exclude = target.inst
        hits = []
        for inst in actions_.gs.players[side_].units_on_board():
            if inst.inst == exclude or not _filter_ok(actions_, inst, spec):
                continue
            inst.attack_delta += attack
            inst.defense_delta += defense
            hits.append(inst.inst)
        return {'ok': True, 'attack': attack, 'defense': defense, 'hits': hits,
                'scope': scope, 'filter': raw_filter or None}
    return {'name': 'aoe_buff_friendly', 'attack': attack, 'defense': defense,
            'scope': scope, 'filter': raw_filter or None,
            'run': run, 'requires_target': False}

# ── 第五批模板：定向伤害／随机消灭／反制／弃牌／缩放数值 ────
TYPE_NAMES = {'单位': None, '空军': ('fighter', 'bomber'), '陆军': ('infantry', 'tank', 'artillery'),
              '坦克': ('tank',), '步兵': ('infantry',), '炮兵': ('artillery',),
              '战斗机': ('fighter',), '轰炸机': ('bomber',)}


@pattern('damage_typed')
def _damage_typed(actions, side, text, card_id):
    """对 1 个敌方<类型>造成 N 点伤害（含"空军"等限定）。"""
    import re as _re
    match = _re.search(r'对 *1 *个敌方(空军|陆军|坦克|步兵|炮兵|战斗机|轰炸机|单位)造成 *(\d+) *点伤害', text)
    if not match:
        return None
    type_key, value = match.group(1), int(match.group(2))
    allowed = TYPE_NAMES.get(type_key)

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        if allowed:
            import static_type_rewrite as _strw_dmg
            if not _strw_dmg.matches_type(actions_.gs.facts, target, allowed):
                return {'ok': False, 'reason': '目标不是%s' % type_key}
        actual = damage_unit(actions_, target, value)
        actions_.mutations.append(_mutation('effect_damage', target, value=value))
        return {'ok': True, 'damage': actual, 'damage_requested': value, 'target': target.inst, 'type_key': type_key}
    return {'name': 'damage_typed', 'value': value, 'type_key': type_key, 'run': run,
            'requires_target': True}


@pattern('random_destroy')
def _random_destroy(actions, side, text, card_id):
    """随机消灭 1 个敌方单位。"""
    import re as _re
    if not _re.search(r'随机消灭 *1 *个敌方单位', text):
        return None

    def run(actions_, side_, target=None):
        opponent = 'opp' if side_ == 'self' else 'self'
        candidates = list(actions_.gs.players[opponent].units_on_board())
        if not candidates:
            return {'ok': False, 'reason': '对方场上没有单位'}
        rng = getattr(actions_, 'rng', None)
        chosen = rng.choose(candidates) if rng else candidates[0]
        destroy_unit(actions_, chosen, 'random_destroy')
        actions_.mutations.append(_mutation('random_destroy', chosen))
        return {'ok': True, 'target': chosen.inst,
                'rng': 'injected' if rng else 'first（未注入 rng，回执须标注）'}
    return {'name': 'random_destroy', 'run': run, 'requires_target': False}


@pattern('counter')
def _counter(actions, side, text, card_id):
    """将其反制（反制 1 张指令／单位）。"""
    import re as _re
    if not _re.search(r'将其反制', text):
        return None

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        target.countered = True
        actions_.mutations.append(_mutation('counter', target))
        return {'ok': True, 'countered': getattr(target, 'inst', None)}
    return {'name': 'counter', 'run': run, 'requires_target': True}


@pattern('enemy_discard')
def _enemy_discard(actions, side, text, card_id):
    """敌方随机弃 N 张牌。"""
    import re as _re
    match = _re.search(r'敌方随机弃 *(\d+) *张牌', text)
    if not match:
        return None
    count = int(match.group(1))

    def run(actions_, side_, target=None):
        opponent = 'opp' if side_ == 'self' else 'self'
        player = actions_.gs.players[opponent]
        # goal 第 29 批（族批实测报缺陷）：`Actions` **没有** `.rng` ⇒ 原来恒取 `hand[0]`，
        # "随机弃"是假的（约 20 张牌失真）。改用既有规范入口 `random_ops.effect_rng`（可复现）。
        import random_ops
        rng = random_ops.effect_rng(actions_)
        discarded = []
        for _ in range(count):
            if not player.hand:
                break
            chosen = rng.choose(player.hand)
            # 第六批修正（第 4 轮队友实测报缺陷）：原来只 `hand.remove` ＋ `discard.append`，
            # **没有** `move_to` 也没有 Mutation → 被弃牌的 `inst.zone` 仍是 `hand`，
            # 且重放/校验看不到这次弃牌。改为与 `Actions.play_order`／`deck` 同一套写法。
            player.hand.remove(chosen)
            chosen.move_to('discard')
            player.discard.append(chosen)
            actions_.mutations.append(_mutation('discard', chosen, reason='enemy_discard'))
            # 轮 299：**统一弃牌回执钩子**（`g4m1_betty` 落点改写／`m4a1` 因敌方弃牌抽自身）。
            try:
                import group_buff_and_discard_draw as _gbd_disc
                _gbd_disc.on_enemy_discard(actions_, opponent, chosen, side_)
            except Exception:                        # noqa: BLE001
                pass
            discarded.append(chosen.inst)
            # 轮 258（Lead）：**被弃掉时**触发头（观察者＝被弃牌持有者，by_side=弃牌方）。
            try:
                import effects_trigger_dispatch as _td_disc
                _td_disc.fire_trigger(actions_, opponent,
                                      {'kind': 'card_discarded', 'inst': chosen,
                                       'data': {'by_side': side_}},
                                      kind='card_discarded')
            except Exception:                            # noqa: BLE001
                pass
        actions_.gs.log.append(('enemy_discard', side_, opponent, list(discarded)))
        return {'ok': True, 'discarded': discarded, 'remaining_hand': len(player.hand)}
    return {'name': 'enemy_discard', 'count': count, 'run': run, 'requires_target': False}


@pattern('double_damage_vs_type')
def _double_vs(actions, side, text, card_id):
    """对<类型>造成双倍伤害（被动标记，供战斗层读取）。"""
    import re as _re
    match = _re.search(r'对(坦克|步兵|炮兵|空军|陆军)造成双倍伤害', text)
    if not match:
        return None
    type_key = match.group(1)

    def run(actions_, side_, target=None):
        return {'ok': True, 'passive': 'double_damage_vs', 'type_key': type_key,
                'note': '这是被动修正，应由战斗层读取；本调用只登记'}
    return {'name': 'double_damage_vs_type', 'type_key': type_key, 'run': run,
            'requires_target': False}

@pattern('cannot_be_targeted_by_order')
def _cannot_be_targeted(actions, side, text, card_id):
    """无法被敌方指令指向（被动标记）。"""
    if '无法被敌方指令指向' not in text:
        return None

    def run(actions_, side_, target=None):
        return {'ok': True, 'passive': 'cannot_be_targeted_by_order'}
    return {'name': 'cannot_be_targeted_by_order', 'run': run, 'requires_target': False}


# "忽略/取消限制"是在**取消**限制，不是这张牌自己受限。
# 反例（第二十一批触发分类扩展时发现）：nara_regiment「所有友方单位忽略“无法攻击敌方总部”。」
# 与 new_doctrine「使 1 个单位忽略“无法攻击敌方总部”。」都被 cannot_attack_hq 反向命中，
# 把"解除限制"的牌编译成"自己不能打总部"。
IGNORE_RESTRICTION_RE = re.compile(r'忽略 *[“"]? *无法攻击敌方总部')


@pattern('cannot_attack_hq')
def _cannot_attack_hq(actions, side, text, card_id):
    """无法攻击敌方总部（被动限制）。**取消/忽略该限制的牌文一律拒绝**。"""
    if '无法攻击敌方总部' not in text:
        return None
    if IGNORE_RESTRICTION_RE.search(text):
        return None

    def run(actions_, side_, target=None):
        return {'ok': True, 'passive': 'cannot_attack_hq'}
    return {'name': 'cannot_attack_hq', 'run': run, 'requires_target': False}


@pattern('hq_defense_scaled')
def _hq_defense_scaled(actions, side, text, card_id):
    """使友方总部获得等同于<某量>的防御力。"""
    import re as _re
    match = _re.search(r'使友方总部获得等同于(.{1,20}?)的防御力', text)
    if not match:
        return None
    ref = match.group(1)

    def run(actions_, side_, target=None):
        gs = actions_.gs
        if '行动花费' in ref and target is not None:
            value = gs.facts.get(target.card_id)['operation_cost'] or 0
        elif '场上所有卡牌数' in ref:
            value = sum(len(p.units_on_board()) for p in gs.players.values())
        elif '剩余指挥点' in ref:
            value = gs.players[side_].command_points
        else:
            return {'ok': False, 'reason': '未建模的缩放依据：%s' % ref}
        gs.players[side_].hq += value
        return {'ok': True, 'defense': value, 'based_on': ref}
    return {'name': 'hq_defense_scaled', 'based_on': ref, 'run': run, 'requires_target': False}


@pattern('damage_scaled')
def _damage_scaled(actions, side, text, card_id):
    """造成等同于<某量>的伤害。"""
    import re as _re
    match = _re.search(r'对敌方总部造成等同于(.{1,20}?)的伤害', text)
    if not match:
        return None
    ref = match.group(1)

    def run(actions_, side_, target=None):
        gs = actions_.gs
        if '友方单位类型数' in ref:
            types = {gs.facts.get(i.card_id)['type'] for i in gs.players[side_].units_on_board()}
            value = len(types)
        elif '剩余指挥点' in ref:
            value = gs.players[side_].command_points
        else:
            return {'ok': False, 'reason': '未建模的缩放依据：%s' % ref}
        opponent = 'opp' if side_ == 'self' else 'self'
        actual = damage_hq(actions_, opponent, value)
        return {'ok': True, 'damage': actual, 'damage_requested': value, 'based_on': ref}
    return {'name': 'damage_scaled', 'based_on': ref, 'run': run, 'requires_target': False}


# ══════════════════════════════════════════════════════════════════════════
# 第六批模板（2026-10-06）：限定消灭／返回手牌／卡组顶／压制群组／抑制／
#                        手牌费用／免疫／攻击力重置／相邻伤害／被动伤害修正
#
# 选择依据：从**当前 596 张未命中牌文**里统计句式频次（见 docs/tasks 记录），
# 只挑"牌文本身已说清结果、且引擎能如实执行"的句式；说不清的一律返回 None。
# ══════════════════════════════════════════════════════════════════════════

TYPE_WORDS = {'单位': None, '目标': None, '空军': ('fighter', 'bomber'),
              '陆军': ('infantry', 'tank', 'artillery'), '坦克': ('tank',),
              '步兵': ('infantry',), '炮兵': ('artillery',),
              '战斗机': ('fighter',), '轰炸机': ('bomber',)}
SIDE_WORDS = {'敌方': 'opp', '友方': 'self'}
# 牌文里的战线名 → 状态层的区常量（**不能直接拿中文去比 inst.zone**，否则永远不命中）
ZONE_WORDS = {'前线': FRONTLINE, '支援阵线': SUPPORT}

# 「限定消灭」的可解析限定词表：**必须整串消费**，剩余文字无法解释就拒绝编译
QUALIFIERS = (
    (re.compile(r'^花费不大于 *(\d+) *的$'), 'cost_max'),
    (re.compile(r'^攻击力不大于 *(\d+) *的$'), 'attack_max'),
    (re.compile(r'^攻击力不小于 *(\d+) *的$'), 'attack_min'),
    (re.compile(r'^防御力不大于 *(\d+) *的$'), 'defense_max'),
    (re.compile(r'^防御力不小于 *(\d+) *的$'), 'defense_min'),
    (re.compile(r'^攻击力和防御力之和不大于 *(\d+) *的$'), 'stat_sum_max'),
    (re.compile(r'^攻击力小于防御力的$'), 'attack_lt_defense'),
    (re.compile(r'^受伤的?$'), 'damaged'),
    (re.compile(r'^未受伤的?$'), 'undamaged'),
    (re.compile(r'^被抑制或被压制的$'), 'disabled'),
    (re.compile(r'^守护$'), 'guard'),
    (re.compile(r'^老兵$'), 'veteran'),
)


def _other(side):
    return 'opp' if side == 'self' else 'self'


def _parse_qualifier(text):
    """把限定词整串解析为 {qualifier, qualifier_value}；解析不了返回 None（拒绝编译）。"""
    text = (text or '').strip()
    if not text:
        return {}
    for rx, kind in QUALIFIERS:
        match = rx.match(text)
        if match:
            return {'qualifier': kind,
                    'qualifier_value': int(match.group(1)) if match.groups() else None}
    return None


def _qualifier_ok(actions_, inst, spec):
    """运行时校验限定条件；**不认识的条件一律不通过**（不静默放过）。"""
    kind = spec.get('qualifier')
    if not kind:
        return True
    facts = actions_.gs.facts
    card = facts.get(inst.card_id)
    stats = inst.current_stats(facts)
    value = spec.get('qualifier_value')
    if kind == 'cost_max':
        return (card['cost'] or 0) <= value
    if kind == 'attack_max':
        return stats['attack'] <= value
    if kind == 'attack_min':
        return stats['attack'] >= value
    if kind == 'defense_max':
        return stats['defense'] <= value
    if kind == 'defense_min':
        return stats['defense'] >= value
    if kind == 'stat_sum_max':
        return stats['attack'] + stats['defense'] <= value
    if kind == 'attack_lt_defense':
        return stats['attack'] < stats['defense']
    if kind == 'damaged':
        return inst.damage > 0
    if kind == 'undamaged':
        return inst.damage == 0
    if kind == 'disabled':
        return bool(inst.suppressed) or bool(getattr(inst, 'inhibited', False))
    if kind == 'guard':
        return 'guard' in facts.effective_attributes(inst)
    if kind == 'veteran':
        return any(str(a).startswith('VeteranOf:')
                   for a in (facts.raw_attributes.get(inst.card_id) or []))
    return False


def _destroy_inst(actions_, inst, kind='effect_destroy', dispatch=True, **detail):
    destroyed = destroy_unit(actions_, inst, kind, dispatch=dispatch)
    if destroyed:
        actions_.mutations.append(_mutation(kind, inst, **detail))
    return destroyed


@pattern('destroy_by_filter')
def _destroy_filtered(actions, side, text, card_id):
    """消灭 1 个<限定><阵营>单位／目标（限定词必须能整串解释）。

    拒绝（返回 None）的情况：数量不为 1、"和其他同名单位/和其相邻单位"这类**未建模的额外范围**、
    无法解释的限定词（如"精英"——卡池没有该字段、"与 2 单位相邻的"——需要位置条件）。
    """
    count_first = re.search(r'消灭 *1 *个(.{0,22}?)(单位|目标)', text)
    zone_first = re.search(r'消灭 *(敌方|友方)?(前线|支援阵线) *1 *个(.{0,22}?)(单位|目标)', text)
    # 第 23 轮（裁定 R19）：**裸兵种宾语位**——「消灭 1 个坦克」没有「单位/目标」后缀，
    # 上面两条正则都抓不到（实测整卡编译为 None）。这里要求"整句只有这一个宾语位"，
    # 且该词必须能被 `_parse_unit_filter` 解释（「精英」等卡池无字段者仍拒绝）。
    bare = re.fullmatch(r'消灭 *1 *个(?P<word>[^，。]{1,8}?)[。.]?', (text or '').strip())
    if bare and not count_first and not zone_first:
        bare_filter = _parse_unit_filter(bare.group('word'))
        if bare_filter is None:
            return None

        def run_bare(actions_, side_, target=None):
            if target is None:
                return {'ok': False, 'reason': '该效果需要指定目标'}
            if not _filter_ok(actions_, target, bare_filter):
                return {'ok': False,
                        'reason': '目标不满足筛选词：%s' % bare.group('word')}
            if not _destroy_inst(actions_, target, qualifier=None, side=None):
                return {'ok': False, 'reason': '目标不在场上'}
            return {'ok': True, 'target': target.inst, 'filter': bare_filter,
                    'basis': 'owner_ruling_official R19：无阵营词 ⇒ 任意（玩家选）'}
        return {'name': 'destroy_by_filter', 'filter': bare_filter, 'target_side': None,
                'zone': None, 'run': run_bare, 'requires_target': True,
                'basis': 'owner_ruling_official R19'}
    if zone_first:
        inner = zone_first.group(3)
        spec_side = SIDE_WORDS.get(zone_first.group(1))
        spec_zone = ZONE_WORDS.get(zone_first.group(2))
        for word in SIDE_WORDS:          # 「消灭前线 1 个敌方单位」：阵营在数量之后
            if inner.endswith(word):
                spec_side = spec_side or SIDE_WORDS[word]
                inner = inner[:-len(word)]
                break
        match_end, start = zone_first.end(), zone_first.start()
    elif count_first:
        inner = count_first.group(1)
        spec_side, spec_zone = None, None
        for word in SIDE_WORDS:
            if inner.endswith(word):
                spec_side, inner = SIDE_WORDS[word], inner[:-len(word)]
                break
        match_end, start = count_first.end(), count_first.start()
    else:
        return None
    # 未建模的额外范围：不编译，避免"只做一半却当成做完"
    if text[match_end:].startswith('和其他') or text[match_end:].startswith('和其'):
        return None
    # **触发从句不是效果**：「本单位消灭 1 个单位时/后，…」里的"消灭"是触发条件，
    # 编译成"消灭一个单位"会把触发条件反过来执行——这是本轮审计抓出的最严重的误判。
    if _is_trigger_clause(text, start, match_end):
        return None
    spec = _parse_qualifier(inner)
    if spec is None:
        # 第 23 轮（裁定 R19）：限定词之外，追加**兵种／阵营筛选词**宾语位
        # （「消灭 1 个坦克」）。所有者裁定：没写阵营词 ⇒ **任意（玩家选目标，不限阵营）**，
        # 因此不设 `side` 限制；筛选词走 `_parse_unit_filter` 的同一份口径，判不出仍拒绝。
        unit_filter = _parse_unit_filter(inner) if inner else None
        if unit_filter is None:
            return None
        spec = {'filter': unit_filter,
                'basis': 'owner_ruling_official R19：无阵营词 ⇒ 任意（玩家选）'}
    spec['side'] = spec_side
    spec['zone'] = spec_zone

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        if spec['side'] and target.owner != (side_ if spec['side'] == 'self' else ('opp' if side_ == 'self' else 'self')):
            return {'ok': False, 'reason': '目标阵营不符（需要%s）'
                    % ('敌方' if spec['side'] == 'opp' else '友方')}
        if spec['zone'] and target.zone != spec['zone']:
            return {'ok': False, 'reason': '目标不在%s' % spec['zone']}
        if not _qualifier_ok(actions_, target, spec):
            return {'ok': False, 'reason': '目标不满足限定条件：%s'
                    % (spec.get('qualifier') or '无')}
        if not _destroy_inst(actions_, target, qualifier=spec.get('qualifier'), side=spec['side']):
            return {'ok': False, 'reason': '目标不在场上'}
        return {'ok': True, 'target': target.inst, 'qualifier': spec.get('qualifier'),
                'note': '消灭已移入弃牌区，不增加伤害；完整死亡观察者尚未接入'}
    return {'name': 'destroy_by_filter', 'qualifier': spec.get('qualifier'),
            'qualifier_value': spec.get('qualifier_value'), 'target_side': spec['side'],
            'zone': spec['zone'], 'run': run, 'requires_target': True}


@pattern('destroy_self')
def _destroy_self(actions, side, text, card_id):
    """消灭本单位（自身代价／回合结束时自毁）。"""
    match = re.search(r'消灭本单位', text)
    if not match:
        return None

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要自身实例'}
        if not _destroy_inst(actions_, target, kind='destroy_self'):
            return {'ok': False, 'reason': '目标不在场上'}
        return {'ok': True, 'target': target.inst,
                'note': '消灭已移入弃牌区，不增加伤害；完整死亡观察者尚未接入'}
    return {'name': 'destroy_self', 'run': run,
            # 第五批（TARGET-DECLARATION 同族）：run 要自身实例 ⇒ 声明 True
            'requires_target': True}


@pattern('destroy_all_filtered')
def _destroy_all(actions, side, text, card_id):
    """消灭所有[其他][限定]<阵营>单位／消灭所有<阵营><兵种>（群体消灭）。"""
    match = re.search(r'消灭 *(?:(敌方|友方))?(前线)? *(其他)? *所有(?:(敌方|友方))?(.{0,18}?)(单位|目标)', text)
    typed = None
    if not match:
        typed = re.search(r'消灭 *所有(?:(敌方|友方))?(空军|陆军|坦克|步兵|炮兵|战斗机|轰炸机)', text)
        if not typed:
            return None
        spec = {'side': SIDE_WORDS.get(typed.group(1)), 'types': TYPE_WORDS[typed.group(2)],
                'zone': None, 'exclude_self': False, 'qualifier': None}
    else:
        inner = match.group(5)
        spec = _parse_qualifier(inner)
        if spec is None:
            return None
        spec.update({'side': SIDE_WORDS.get(match.group(1) or match.group(4)), 'types': None,
                     'zone': ZONE_WORDS.get(match.group(2)), 'exclude_self': bool(match.group(3))})
    if spec['side'] is None:
        spec['sides'] = ('self', 'opp')
    else:
        spec['sides'] = (spec['side'],)

    def run(actions_, side_, target=None):
        hits = []
        for relative in spec['sides']:
            victim_side = side_ if relative == 'self' else ('opp' if side_ == 'self' else 'self')
            for inst in list(actions_.gs.players[victim_side].units_on_board()):
                if spec['exclude_self'] and target is not None and inst is target:
                    continue
                facts = actions_.gs.facts
                if spec['types'] and facts.get(inst.card_id)['type'] not in spec['types']:
                    continue
                if spec['zone'] and inst.zone != spec['zone']:
                    continue
                if not _qualifier_ok(actions_, inst, spec):
                    continue
                _destroy_inst(actions_, inst, kind='aoe_destroy', dispatch=False,
                              qualifier=spec.get('qualifier'))
                hits.append(inst.inst)
        actions_.drain_events()
        return {'ok': True, 'hits': hits, 'count': len(hits),
                'note': '所有命中单位已移入弃牌区，再结算已接入死亡能力'}
    return {'name': 'destroy_all_filtered', 'side': spec['side'], 'types': spec['types'],
            'zone': spec['zone'], 'exclude_self': spec['exclude_self'],
            'qualifier': spec.get('qualifier'), 'run': run, 'requires_target': False}


def _bounce(actions_, inst, destination):
    """把场上单位移到其**所有者**的手牌／卡组顶。

    官方（客户端百科截图4）：手牌上限 9，**达到上限后无法增加手牌** —— 因此上限时
    **拒绝执行**，不擅自改成弃牌（那是猜测）。
    """
    player = actions_.gs.players[inst.owner]
    if destination == 'hand' and len(player.hand) >= HAND_LIMIT.value:
        return {'ok': False, 'reason': '其所有者手牌已达上限 %d（官方：无法增加手牌）'
                % HAND_LIMIT.value}
    if player.remove_from_board(inst) is None:
        return {'ok': False, 'reason': '该单位不在场上'}
    if destination == 'hand':
        player.hand.append(inst)
        inst.move_to(HAND)
    else:
        player.deck.insert(0, inst)
        # 轮 242（R47）：放回卡组顶 ⇒ 不再明牌（所有者原文）。
        try:
            import revealed_state as _revealed_state
            _revealed_state.unreveal(actions_.gs, inst)
        except Exception:                                    # noqa: BLE001
            pass
        inst.move_to('deck')
    actions_.mutations.append(_mutation('bounce', inst, destination=destination))
    if destination == 'hand' and getattr(actions_, 'gs', None) is not None:
        # goal 第 25 批：**返回手中事件**（「本单位被返回手中时，…」的唯一派发点）
        from actions import Event
        actions_.gs.log.append(('returned_to_hand', inst.owner, inst.inst))
        actions_.drain_events(Event('returned_to_hand', side=inst.owner, inst=inst))
    return {'ok': True, 'target': inst.inst, 'destination': destination,
            'to_side': inst.owner}


@pattern('bounce_to_hand')
def _bounce_to_hand(actions, side, text, card_id):
    """将[所有]N 个<阵营><兵种>单位返回手牌／将本单位返回手牌／将其返回手牌。

    未核实项（写入回执，不当作已确认）："无法撤退/山地"是否阻挡"返回手牌"——
    本实现**不阻挡**（返回手牌不是撤退），该假设未核实。
    """
    group = re.search(r'将 *(所有|\d+) *个?(.{0,12}?)(?:单位|目标)返回 *(?:其?所有者)?手[中牌]', text)
    self_bounce = re.search(r'将本单位返回 *(?:其?所有者)?手[中牌]', text)
    it_bounce = re.search(r'将其返回 *(?:其?所有者)?手[中牌]', text)
    if not (group or self_bounce or it_bounce):
        return None
    if group:
        if group.group(1) != '所有' and int(group.group(1)) != 1:
            return None
        rest = group.group(2)
        side_word = None
        for word in SIDE_WORDS:
            if rest.startswith(word):
                side_word, rest = word, rest[len(word):]
                break
        if rest and rest not in TYPE_WORDS:
            return None
        spec = {'mode': 'group', 'all': group.group(1) == '所有',
                'side': SIDE_WORDS.get(side_word), 'types': TYPE_WORDS.get(rest)}
    elif self_bounce:
        spec = {'mode': 'self'}
    else:
        # 「…时，将其返回手牌」是**触发效果**，可以编译；但「回合结束时/下个…开始时/直到…，
        # 将其返回手牌」指的是**延迟返回**（对象多半是被"移除"的单位），编译成立即回手就是错的。
        sentence = text[max(text.rfind('。', 0, it_bounce.start()),
                            text.rfind('；', 0, it_bounce.start())) + 1:it_bounce.start()]
        if any(marker in sentence for marker in ('回合结束', '回合开始', '下个', '直到')):
            return None
        if '移除' in text:
            return None
        spec = {'mode': 'target'}

    def run(actions_, side_, target=None):
        if spec['mode'] in ('self', 'target') or not spec['all']:
            if target is None:
                return {'ok': False, 'reason': '该效果需要指定目标'}
            if spec.get('side') and target.owner != spec['side']:
                return {'ok': False, 'reason': '目标阵营不符'}
            types = spec.get('types')
            if types and actions_.gs.facts.get(target.card_id)['type'] not in types:
                return {'ok': False, 'reason': '目标兵种不符'}
            return _bounce(actions_, target, 'hand')
        sides = (spec['side'],) if spec['side'] else (side_, _other(side_))
        results = []
        for victim_side in sides:
            for inst in list(actions_.gs.players[victim_side].units_on_board()):
                if spec['types'] and actions_.gs.facts.get(inst.card_id)['type'] not in spec['types']:
                    continue
                results.append(_bounce(actions_, inst, 'hand'))
        return {'ok': True, 'results': results,
                'unverified': ['无法撤退/山地是否阻挡返回手牌']}
    return {'name': 'bounce_to_hand', 'mode': spec['mode'],
            'requires_target': not (spec['mode'] == 'group' and spec['all']),
            'run': run, 'unverified': ['无法撤退/山地是否阻挡返回手牌']}


@pattern('put_on_deck_top')
def _put_deck_top(actions, side, text, card_id):
    """将 1 个单位返回其所有者卡组顶（复制体与其他范围不编译）。"""
    match = re.search(r'将 *(\d+) *个单位返回 *(?:其)?(?:所有者)?卡组顶', text)
    if not match or int(match.group(1)) != 1:
        return None
    if '的复制' in text:
        return None

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        return _bounce(actions_, target, 'deck_top')
    return {'name': 'put_on_deck_top', 'run': run, 'requires_target': True}


@pattern('suppress_all_typed')
def _suppress_all(actions, side, text, card_id):
    """压制所有[敌方]<兵种/单位>（群体压制）。"""
    match = re.search(r'压制 *所有(?:(敌方|友方))?(单位|目标|空军|陆军|坦克|步兵|炮兵|战斗机|轰炸机)', text)
    if not match:
        return None
    if not match.group(1):
        # 牌文没写阵营时不猜（"压制所有单位"在真实牌池里也没以裸形式出现）
        return None
    spec = {'side': SIDE_WORDS[match.group(1)], 'types': TYPE_WORDS[match.group(2)]}

    def run(actions_, side_, target=None):
        hits = []
        affected_side = side_ if spec['side'] == 'self' else ('opp' if side_ == 'self' else 'self')
        for inst in list(actions_.gs.players[affected_side].units_on_board()):
            if spec['types'] and actions_.gs.facts.get(inst.card_id)['type'] not in spec['types']:
                continue
            inst.pin(actions_.gs)
            actions_.mutations.append(_mutation('suppress', inst))
            hits.append(inst.inst)
        return {'ok': True, 'hits': hits, 'count': len(hits)}
    return {'name': 'suppress_all_typed', 'run': run, 'requires_target': False}


@pattern('suppress_with_adjacent')
def _suppress_adjacent(actions, side, text, card_id):
    """压制/抑制 1 个敌方单位和其相邻单位。"""
    match = re.search(r'(压制|抑制) *1 *个敌方单位和其相邻单位', text)
    if not match:
        return None
    kind = match.group(1)

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        if target.owner != ('opp' if side_ == 'self' else 'self'):
            return {'ok': False, 'reason': '目标阵营不符'}
        if target.zone not in (SUPPORT, FRONTLINE):
            return {'ok': False, 'reason': '目标不在场上'}
        lane = actions_.gs.players[target.owner].lane(target.zone)
        if target not in lane:
            return {'ok': False, 'reason': '目标不在场上'}
        index = lane.index(target)
        hits = []
        for pos in (index - 1, index, index + 1):
            if 0 <= pos < len(lane) and lane[pos] is not None:
                inst = lane[pos]
                if kind == '压制':
                    inst.pin(actions_.gs)
                else:
                    if not _apply_inhibit(actions_, inst)['ok']:
                        continue
                if kind == '压制':
                    actions_.mutations.append(_mutation('suppress', inst, adjacent=True))
                hits.append(inst.inst)
        return {'ok': True, 'kind': kind, 'hits': hits,
                'not_implemented': ['抑制后的完整死亡触发链与客户端校准'] if kind == '抑制' else [],
                'note': '相邻＝同战线左右相邻格（官方：相邻依赖战线位置）'}
    return {'name': 'suppress_with_adjacent', 'kind': kind, 'run': run,
            'requires_target': True}


def _apply_inhibit(actions_, target):
    """状态重置与直接致死清理；不把全卡死亡触发链冒充已实现。"""
    if target.zone not in (SUPPORT, FRONTLINE) or target not in actions_.gs.players[target.owner].units_on_board():
        return {'ok': False, 'reason': '目标不在场上'}
    if not actions_.gs.facts.is_unit(target.card_id):
        return {'ok': False, 'reason': '目标不是单位'}
    # goal 第 26 批（族批实测）：常驻「无法被抑制」此前只看 `protect_flags`，而并列禁制层的标志
    # 并非每条执行路径都会写入 ⇒ 与 `Instance.pin`／`Actions.retreat` 同口径：**查询时读牌文**。
    import effects_restriction_conjunction as _restrictions
    if _restrictions.has_restriction(actions_.gs, target, '无法被抑制'):
        return {'ok': False, 'reason': '目标无法被抑制'}
    target.inhibit()
    actions_.mutations.append(_mutation('inhibit', target))
    destroyed = settle_death(actions_, target, reason='inhibit_defense_reset')
    return {'ok': True, 'target': target.inst, 'destroyed': destroyed,
            'not_implemented': ['抑制后的完整死亡触发链与客户端校准']}


@pattern('inhibit_unit')
def _inhibit(actions, side, text, card_id):
    """抑制 1 个[敌方]单位。

    重置指定属性并屏蔽能力。完整致死触发链仍明确报告未接入。
    """
    match = re.search(r'抑制 *1 *个(敌方)?单位', text)
    if not match:
        return None
    spec = {'side': SIDE_WORDS.get(match.group(1))}

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        if spec['side'] and target.owner != ('opp' if side_ == 'self' else 'self'):
            return {'ok': False, 'reason': '目标阵营不符'}
        return _apply_inhibit(actions_, target)
    return {'name': 'inhibit_unit', 'run': run, 'requires_target': True,
            'not_implemented': ['抑制后的完整致死触发链与客户端校准']}


@pattern('hand_cost_delta')
def _hand_cost_delta(actions, side, text, card_id):
    """使<手牌>的<某类牌>获得 ±N 花费（可带"花费至少为 N"下限）。"""
    match = re.search(r'使 *(友方手牌|敌方手牌|对手手牌)(?:中的([^，。]{1,8}?))? *(?:获得|具有) *([+-])(\d+) *花费',
                      text)
    if not match:
        return None
    who, what, sign = match.group(1), match.group(2), match.group(3)
    value = (-1 if sign == '-' else 1) * int(match.group(4))
    floor_match = re.search(r'花费至少为 *(\d+)', text)
    floor = int(floor_match.group(1)) if floor_match else None
    target_side = 'self' if who == '友方手牌' else 'opp'
    types = None
    if what:
        if what in TYPE_WORDS:
            types = TYPE_WORDS[what]
        elif what == '指令':
            types = ('order',)
        else:
            return None

    def run(actions_, side_, target=None):
        player = actions_.gs.players[target_side]
        changed = []
        for inst in player.hand:
            if types and actions_.gs.facts.get(inst.card_id)['type'] not in types:
                continue
            before = inst.cost_delta
            inst.cost_delta += value
            if floor is not None:
                base = actions_.gs.facts.get(inst.card_id)['cost'] or 0
                if base + inst.cost_delta < floor:
                    inst.cost_delta = before
                    continue
            changed.append(inst.inst)
        return {'ok': True, 'changed': changed, 'delta': value, 'floor': floor,
                'note': '写入实例的 cost_delta，部署费读取时生效'}
    return {'name': 'hand_cost_delta', 'value': value, 'floor': floor, 'run': run,
            'requires_target': False}


@pattern('set_cost_zero')
def _set_cost_zero(actions, side, text, card_id):
    """使某张牌的花费为 0（若同时写了"行动花费为 0"则一并置 0）。

    只编译**有明确对象**的写法（其／本单位／1 个单位）；"行动花费为 0 的步兵"是**目标条件**
    而不是"置 0"，"使所有…行动花费为 0"是群体版——两者都不在这里编译（避免误命中）。
    """
    # goal 轮 58：本模板只处理「把**某个已有目标**的花费置 0」。牌文里若写「加入手中／加入手牌」，
    # 那是「加入并置 0」的另一种形状（`effects_add_named_cost_zero.add_named_cards_cost_zero`）——
    # `7075_aluminium` 此前被本模板抢走 ⇒ 主动效果（加 3 张）整段丢失。这里让位。
    if '加入手中' in text or '加入手牌' in text:
        return None
    target_form = re.search(r'(?:使其|将其|使本单位)花费(?:和行动花费)?为 *0', text)
    # 第 24 轮：允许「使本单位的行动花费为 0」里的那个「的」（抉择支的原文写法）
    action_form = re.search(r'(?:使其|将其|使本单位|使 *1 *个单位的?)的?行动花费为 *0', text)
    if not (target_form or action_form):
        return None
    matched = target_form or action_form
    if text[matched.end():matched.end() + 1] == '的':
        return None          # 「行动花费为 0 的…」是条件，不是效果
    also_action = bool(target_form and '和行动花费' in matched.group(0)) or bool(action_form)

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        base = actions_.gs.facts.get(target.card_id)['cost'] or 0
        if not action_form:
            target.cost_delta = -base
        if also_action:
            op = actions_.gs.facts.get(target.card_id)['operation_cost']
            if type(op) is not int:
                return {'ok': False,
                        'reason': '该单位没有官方行动费记录，无法把行动花费置 0（不猜）'}
            target.action_cost_delta = -op
        actions_.mutations.append(_mutation('set_cost_zero', target,
                                            action=also_action, cost=not action_form))
        return {'ok': True, 'target': target.inst,
                'cost': 0 if not action_form else None,
                'action_cost': 0 if also_action else None}
    return {'name': 'set_cost_zero', 'also_action_cost': also_action, 'run': run,
            'requires_target': True}


@pattern('immunity')
def _immunity(actions, side, text, card_id):
    """免疫授予与严格完整句式的持续被动；其余触发链仍未接入。"""
    hq = re.search(r'(友方|敌方)总部具有免疫', text)
    group = re.search(r'所有友方([^，。]{0,4}?)具有免疫', text)
    single = re.search(r'使 *1 *个友方([^，。]{0,4}?)具有免疫', text)
    plain = re.search(r'具有免疫', text)
    if not (hq or group or single or plain):return None
    if not (hq or group or single) and ('抉择' in text or text[:plain.start()].rstrip().endswith('或')):return None
    passive = passive_spec(text)
    if '回合中' in text and passive is None:return None
    duration = ('friendly_turns' if passive[0]=='友方' else 'enemy_turns') if passive else (
        'until_turn_end' if '直到回合结束' in text else 'this_turn' if '本回合' in text else 'persistent')
    scope = 'hq' if hq else 'target' if single else 'group' if group else 'self'
    types = TYPE_WORDS.get((single or group).group(1), False) if (single or group) else None
    if types is False:return None
    not_wired = ['完整受伤/死亡触发链及官方客户端对照未完成',
                 '复合牌文其他能力、随机目标与触发选择尚未集成']
    def run(actions_, side_, target=None):
        gs=actions_.gs
        if passive:
            if target is None or target.owner!=side_ or target not in gs.players[side_].units_on_board():
                return {'ok':False,'reason':'持续免疫需要真实在场来源'}
            if passive_spec(gs.facts.effective_text(target)) != passive:
                return {'ok':False,'reason':'来源没有该有效持续免疫能力'}
            return {'ok':True,'scope':scope,'source':target.inst,'duration':duration,'passive':True,'not_wired':not_wired}
        until = gs.turn if duration!='persistent' else None
        if scope=='hq':
            affected=side_ if hq[1]=='友方' else ('opp' if side_=='self' else 'self')
            grant_hq(gs.players[affected],until)
            return {'ok':True,'scope':scope,'side':affected,'duration':duration,'not_wired':not_wired}
        if scope in ('self','target'):
            if target is None or target.owner!=side_ or target not in gs.players[side_].units_on_board():
                return {'ok':False,'reason':'目标必须为友方在场单位'}
            if types and gs.facts.get(target.card_id)['type'] not in types:return {'ok':False,'reason':'目标类型不符'}
            grant_unit(target,until)
            return {'ok':True,'scope':scope,'target':target.inst,'duration':duration,'not_wired':not_wired}
        hits=[]
        for inst in gs.players[side_].units_on_board():
            if types and gs.facts.get(inst.card_id)['type'] not in types:continue
            grant_unit(inst,until);hits.append(inst.inst)
        # 轮 341：`lightning_conquest`／`on_the_horizon` 的额外语义（移动并攻击／无法攻击总部）。
        _extra = None
        try:
            import order_permissions_round341 as _op341_immunity
            _extra = _op341_immunity.on_immunity_group(actions_, side_, text)
        except Exception:                                # noqa: BLE001
            _extra = None
        if _extra:
            return {'ok':True,'scope':scope,'hits':hits,'duration':duration,
                    'wired_extra':_extra.get('wired_extra'),'extra':_extra.get('extra')}
        return {'ok':True,'scope':scope,'hits':hits,'duration':duration,'not_wired':not_wired}
    return {'name':'immunity','scope':scope,'duration':duration,'run':run,
            'requires_target':bool(passive) or scope in ('self','target'),'not_wired':not_wired}


@pattern('adjacent_damage')
def _adjacent_damage(actions, side, text, card_id):
    """对其相邻[敌方]目标造成 N 点伤害（相邻＝同战线左右相邻格）。"""
    match = re.search(r'对(?:其)?相邻(?:敌方)?目标造成 *(\d+) *点伤害', text)
    if not match:
        return None
    value = int(match.group(1))

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        lane = actions_.gs.players[target.owner].lane(target.zone)
        index = lane.index(target)
        hits = []
        actual_damage = {}
        for pos in (index - 1, index + 1):
            if 0 <= pos < len(lane) and lane[pos] is not None:
                inst = lane[pos]
                actual_damage[inst.inst] = damage_unit(actions_, inst, value)
                actions_.mutations.append(_mutation('adjacent_damage', inst, value=value))
                hits.append(inst.inst)
        return {'ok': True, 'damage': value, 'damage_requested': value, 'actual_damage': actual_damage, 'hits': hits}
    return {'name': 'adjacent_damage', 'value': value, 'run': run, 'requires_target': True}


@pattern('damage_own_hq')
def _damage_own_hq(actions, side, text, card_id):
    """对友方总部造成 N 点伤害（自伤型代价）。"""
    match = re.search(r'对友方总部造成 *(\d+) *点伤害', text)
    if not match:
        return None
    value = int(match.group(1))

    def run(actions_, side_, target=None):
        actual = damage_hq(actions_, side_, value)
        # 轮 333：`34th_guards`「友方总部受到友方伤害时，手牌里的本单位 -2 花费」。
        try:
            import guards_and_deck as _gad
            _gad.on_friendly_hq_damage(actions_, side_, actual)
        except Exception:                        # noqa: BLE001
            pass
        return {'ok': True, 'damage': actual, 'damage_requested': value, 'hq_after': actions_.gs.players[side_].hq}
    return {'name': 'damage_own_hq', 'value': value, 'run': run, 'requires_target': False}


@pattern('damage_any_hq')
def _damage_any_hq(actions, side, text, card_id):
    """对 1 个总部造成 N 点伤害（未写阵营时按敌方总部处理需谨慎，这里只在明确"1 个总部"时编译）。"""
    match = re.search(r'对 *1 *个总部造成 *(\d+) *点伤害', text)
    if not match:
        return None
    value = int(match.group(1))

    def run(actions_, side_, target=None):
        opponent = _other(side_)
        actual = damage_hq(actions_, opponent, value)
        return {'ok': True, 'damage': actual, 'damage_requested': value, 'target': 'HQ'}
    return {'name': 'damage_any_hq', 'value': value, 'run': run, 'requires_target': False,
            'assumption': '牌文未写阵营，按"敌方总部"处理（未核实）'}


@pattern('reset_attack_power')
def _reset_attack(actions, side, text, card_id):
    """重置被攻击单位的攻击力（清除攻击力修正，回到官方基础值）。"""
    if '重置被攻击单位的攻击力' not in text:
        return None

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        before = target.attack_delta
        target.set_attack_delta(0)
        actions_.mutations.append(_mutation('reset_attack', target, cleared=before))
        return {'ok': True, 'target': target.inst, 'cleared': before}
    return {'name': 'reset_attack_power', 'run': run, 'requires_target': True}


@pattern('set_attack_equal_defense')
def _attack_equal_defense(actions, side, text, card_id):
    """使 1 个友方单位的攻击力等同于其防御力。"""
    if not re.search(r'使 *1 *个友方单位的攻击力等同于其防御力', text):
        return None

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        stats = target.current_stats(actions_.gs.facts, actions_.gs)
        target.set_attack_delta(stats['defense'] - stats['base_attack'])
        return {'ok': True, 'target': target.inst, 'attack': stats['defense']}
    return {'name': 'set_attack_equal_defense', 'run': run, 'requires_target': True}


@pattern('damage_multiplier_vs')
def _damage_multiplier(actions, side, text, card_id):
    """对<一类或多类目标>造成双倍/三倍伤害（被动修正，供战斗层读取）。"""
    match = re.search(r'对([^，。]{1,16}?)造成(双倍|两倍|三倍)伤害', text)
    if not match:
        return None
    tokens = [t.strip() for t in re.split(r'[和或、]', match.group(1)) if t.strip()]
    types = []
    for token in tokens:
        if token in TYPE_WORDS and TYPE_WORDS[token]:
            types.extend(TYPE_WORDS[token])
        elif token == '总部':
            types.append('hq')      # 第四十一批：ot34「对步兵和总部造成双倍伤害」
        elif token == '前线单位':
            types.append('frontline')
        else:
            return None
    multiplier = {'双倍': 2, '两倍': 2, '三倍': 3}[match.group(2)]

    def run(actions_, side_, target=None):
        return {'ok': True, 'passive': 'damage_multiplier_vs', 'types': types,
                'multiplier': multiplier,
                'note': '这是被动修正，应由战斗层读取；本调用只登记'}
    return {'name': 'damage_multiplier_vs', 'types': types, 'multiplier': multiplier,
            'target_types': tuple(types), 'run': run, 'requires_target': False}


@pattern('damage_bonus_vs')
def _damage_bonus(actions, side, text, card_id):
    """对<来源/目标>造成的伤害 ±N（被动修正，供战斗层读取）。"""
    match = re.search(r'([^，。]{0,12}?)造成的伤害 *([+-])(\d+)', text)
    if not match:
        return None
    subject, value = match.group(1), int(match.group(3))
    value = -value if match.group(2) == '-' else value
    spec = {}
    if subject in ('友方指令', '敌方指令'):
        spec['actor'] = 'friendly_order' if subject == '友方指令' else 'enemy_order'
    elif subject == '敌方卡牌':
        spec['actor'] = 'enemy_card'
    elif subject.startswith('对'):
        tokens = [t.strip() for t in re.split(r'[和或、]', subject[1:]) if t.strip()]
        types = []
        for token in tokens:
            if token == '总部':
                types.append('hq')
            elif token in TYPE_WORDS and TYPE_WORDS[token]:
                types.extend(TYPE_WORDS[token])
            else:
                return None
        spec['target_types'] = types
    else:
        return None
    spec['value'] = value

    def run(actions_, side_, target=None):
        return {'ok': True, 'passive': 'damage_bonus_vs', 'spec': spec,
                'note': '这是被动修正，应由战斗层读取；本调用只登记'}
    return {'name': 'damage_bonus_vs', 'spec': spec, 'value': value, 'run': run,
            'requires_target': False}


# ══════════════════════════════════════════════════════════════════════════
# 第七批模板（2026-10-06）：统一触发从句守卫之后补的零散句式
#   目标选择型（将其压制/抑制、使其撤退）／单体防御修正／群体防御修正／
#   分区群体伤害／双方总部伤害／对单位的缩放伤害
# ══════════════════════════════════════════════════════════════════════════

FACTION_WORDS = {'英国': 'Britain', '德国': 'Germany', '苏联': 'Soviet', '日本': 'Japan',
                 '美国': 'USA', '法国': 'France', '意大利': 'Italy', '波兰': 'Poland',
                 '芬兰': 'Finland', '澳新军团': 'Anzac', '中立': 'Neutral'}


# 否定式筛选词（"非法国单位"／"除了…"）语义是**排除**，本工程没有建模 → 一律拒绝
FILTER_NEGATION_PREFIXES = ('非', '除了', '除', '不')

# 第 25 轮（所有者裁定 R22）：「海军」＝卡名以这些海军字母缩写开头；**排除 HMS 塔尔博特**。
NAVY_NAME_PREFIXES = ('IJN', 'HMS', 'KM', 'USS', 'RM', 'ORP')
NAVY_EXCLUDED_CARD = 'hms_talbot'

# 第 26 轮（所有者裁定 R26）：「特种」＝**名单制**。所有者 2026-10-08 逐张给出：
#   第 10 伞兵营／第 1 伞兵营／第 5 伞兵营／第 2 伞兵营／第 6 空降旅／第 7 苏格兰边民营／
#   牛津郡和（白）金汉郡轻步兵团／第 2 伞兵营 C 连／第 1 伞降旅／皇家苏格兰团／
#   女王直属英格兰边民团（**待确认**）＋ 所有英国突击队（第 9／1／43／46／10／3 突击队）。
# 卡池拼写与所有者口述有差异（所有者写"伞兵营"，卡池作"伞兵旅"）；以**卡池 id**为准，
# 差异已在 `artifacts/sim/owner-rulings-20261008/rulings.json` 的 R26 里如实记录并去问。
SPECIAL_UNIT_IDS = frozenset((
    '10th_para_battalion',        # 第 10 伞兵营
    '1st_airborne',               # 第 1 伞兵旅（所有者口述"第 1 伞兵营"）
    '5th_parachute_brigade',      # 第 5 伞兵旅（所有者口述"第 5 伞兵营"）
    '2nd_parachute',              # 第 2 伞兵旅（所有者口述"第 2 伞兵营"）
    '2nd_para_c',                 # 第 2 伞兵营 C 连
    '6th_airlanding_brigade',     # 第 6 空降旅
    '1st_airlanding_brigade',     # 第 1 空降旅（所有者口述"第 1 伞降旅"）
    '7th_scottish_borderers',     # 苏格兰边民团第 7 营
    'ox_and_bucks',               # 牛津郡和白金汉郡轻步兵团
    'royal_scots',                # 皇家苏格兰团
    'kings_own_scottish',         # 英王直属苏格兰边民团（所有者 2026-10-08 确认选 A）
    'no_9_commando',              # 第 9 突击队
    'no_1_commando',              # 第 1 突击队
    'no_3_commando',              # 第 3 突击队
    'no_10_commando',             # 第 10 突击队
    'no_43_commando',             # 第 43 突击队
    'no_46_commando',             # 第 46 突击队（所有者口述"第 46 突击旅"）
))
# 所有者名单里的最后一项：口述「女王直属英格兰边民团」。卡池有两个候选，
# 所有者 2026-10-08 明确回答 **A** ⇒ 取 `kings_own_scottish`（英王直属苏格兰边民团），
# 已并入上面的名单；`queens_own`（女王直属卡梅伦高地人团）**不属于**特种。
SPECIAL_PENDING = ()


def _parse_filter_token(token):
    """单个筛选词 → ('types', (...)) / ('faction', 'Faction') / ('combo', (faction, types))；解析不了 None。

    第二十四批扩展：支持"<阵营><兵种>"拼接（如 `苏联空军`）与逐词后缀剥离
    （如 `英国和美国单位` → 两个阵营并集）。**仍然是拒绝优先**：
    否定式（`非法国`）、引号卡名（`“轻步兵”`——注意它**含**兵种后缀，不能被当兵种）、
    能力词（`隐蔽`／`钳击`／`老兵`／`受伤`）一律返回 None。
    """
    token = (token or '').strip()
    for suffix in ('单位', '卡牌', '目标'):
        if token.endswith(suffix) and len(token) > len(suffix):
            token = token[:-len(suffix)]
    if not token or token.startswith(FILTER_NEGATION_PREFIXES):
        return None
    # ── 第 25 轮：所有者裁定 R21～R23 定义的三个**卡池字段筛选词** ────────────
    #   R21「精英就是卡牌稀有度的精英」      ⇒ rarity == 'Elite'（卡池 275 张）
    #   R22「海军就是名字前带海军字母缩写的」 ⇒ 卡名前缀 IJN／HMS／KM／USS／RM／ORP
    #        （所有者注明**除 HMS 塔尔博特** ⇒ 按 card_id `hms_talbot` 排除）
    #   R23「流亡是指带流亡词条的单位」      ⇒ 卡池 `exile` 字段非空（16 张；多数是波兰阵营）
    if token == '精英':
        return ('rarity', ('Elite',))
    if token == '海军':
        return ('navy', True)
    if token == '流亡':
        return ('exile', True)
    if token == '特种':
        return ('special', True)
    if token in TYPE_WORDS and TYPE_WORDS[token]:
        return ('types', tuple(TYPE_WORDS[token]))
    if token in FACTION_WORDS:
        return ('faction', FACTION_WORDS[token])
    # "<阵营><兵种>" 拼接：只允许"开头是阵营、其余恰好是兵种"，避免"轻步兵"被当兵种
    for word, faction in FACTION_WORDS.items():
        rest = token[len(word):] if token.startswith(word) else ''
        if rest and rest in TYPE_WORDS and TYPE_WORDS[rest]:
            return ('combo', (faction, tuple(TYPE_WORDS[rest])))
    return None


def _parse_unit_filter(text):
    """把"<阵营><兵种>单位"这类过滤器解析成 {'types':..., 'factions':...}；解析不了返回 None。

    这是**拒绝优先**的解析：出现引号卡名、未登记阵营、否定式、或"陆军和总部"这类混合对象
    一律放弃。多个同类词按**并集**处理（`英国和美国单位` → 两个阵营）。
    """
    text = (text or '').strip()
    for suffix in ('单位', '目标'):
        if text.endswith(suffix):
            text = text[:-len(suffix)]
    if not text:
        return {'types': None, 'faction': None, 'factions': None}
    tokens = [t.strip() for t in re.split(r'[和或、]', text) if t.strip()]
    types, factions = [], []
    rarity, navy, exile, special = [], None, None, None
    for token in tokens:
        parsed = _parse_filter_token(token)
        if parsed is None:
            return None
        kind, value = parsed
        if kind == 'types':
            types.extend(value)
        elif kind == 'faction':
            factions.append(value)
        elif kind == 'rarity':
            rarity.extend(value)
        elif kind == 'navy':
            navy = True
        elif kind == 'exile':
            exile = True
        elif kind == 'special':
            special = True
        else:
            faction, sub_types = value
            factions.append(faction)
            types.extend(sub_types)
    if not types and not factions and not rarity and not navy and not exile and not special:
        return None
    spec = {'types': tuple(dict.fromkeys(types)) or None,
            'faction': factions[0] if len(factions) == 1 else None,
            'factions': tuple(dict.fromkeys(factions)) or None}
    # 第 25 轮：新键**只在非空时**出现——保持既有解析结果的字典形状不变
    # （多套测试对 `_parse_unit_filter` 的返回字典做等值断言，凭空加 None 键会误伤它们）。
    if rarity:
        spec['rarity'] = tuple(dict.fromkeys(rarity))
    if navy:
        spec['navy'] = True
    if exile:
        spec['exile'] = True
    if special:
        spec['special'] = True
    return spec


def _filter_ok(actions_, inst, spec):
    facts = actions_.gs.facts.get(inst.card_id)
    # 第 25 轮：`rarity`／`exile` 只存在于**原始卡池记录**（`catalog.cards`），
    # `facts.get()` 返回的是精简行（无这两个字段）——字段筛选词必须读原始记录。
    raw = actions_.gs.facts.catalog.cards.get(inst.card_id, {})
    if spec.get('types'):
        import static_type_rewrite as _strw
        if not _strw.matches_type(actions_.gs.facts, inst, spec['types']):
            return False
    # 第 25 轮：三个卡池字段筛选词（所有者裁定 R21／R22／R23）
    if spec.get('rarity') and (raw.get('rarity') or '') not in spec['rarity']:
        return False
    if spec.get('navy'):
        name = (raw.get('name') or facts.get('name') or '').upper()
        if not name.startswith(NAVY_NAME_PREFIXES) or inst.card_id == NAVY_EXCLUDED_CARD:
            return False
    if spec.get('exile') and not raw.get('exile'):
        return False
    # 第 26 轮（所有者裁定 R26）：「特种」＝显式 id 名单
    if spec.get('special') and inst.card_id not in SPECIAL_UNIT_IDS:
        return False
    factions = spec.get('factions') or ((spec['faction'],) if spec.get('faction') else None)
    if factions and facts['faction'] not in factions:
        return False
    return True


@pattern('suppress_target')
def _suppress_target(actions, side, text, card_id):
    """将其压制／将其抑制（目标由使用者指定）。"""
    match = re.search(r'将其(压制|抑制)', text)
    if not match:
        return None
    kind = match.group(1)

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        if kind == '压制':
            target.pin(actions_.gs)
        else:
            return dict(_apply_inhibit(actions_, target), kind=kind)
        actions_.mutations.append(_mutation('suppress', target))
        result = {'ok': True, 'kind': kind, 'target': target.inst}
        return result
    return {'name': 'suppress_target', 'kind': kind, 'run': run, 'requires_target': True}


@pattern('retreat_target')
def _retreat_target(actions, side, text, card_id):
    """使其撤退／使所有友方单位撤退。

    撤退去向与"无法撤退"挡一切由 `actions.retreat` 按官方规则处理（含山地免疫）。
    """
    # 轮 226／轮 231：**条件升级形态让位**——只对条件层**已实现**的 5 张卡形态让位。
    # 不得用「改为造成 N 点」这类宽匹配：实测会误伤 `armaments`／`mediterranean_raid`／
    # `tactical_strike`／`task_force_44`／`air_defense`／`6th_airlanding_brigade`（编译尺 −5）。
    if re.search(r'(?:若是老兵，使其撤退|若其行动花费为 *0|若有友方空军|若有攻击力不小于 *5 *的友方轰炸机|若其没有相邻单位)', text or ''):
        return None

    single = re.search(r'使其撤退', text)
    group = re.search(r'使所有友方单位撤退', text)
    if not (single or group):
        return None
    spec = {'mode': 'group' if group else 'single'}

    def run(actions_, side_, target=None):
        if spec['mode'] == 'group':
            results = []
            for inst in list(actions_.gs.players[side_].units_on_board()):
                results.append(actions_.retreat(side_, inst))
            return {'ok': True, 'results': results,
                    'blocked': [r['reason'] for r in results if not r['ok']]}
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        return actions_.retreat(target.owner, target)
    return {'name': 'retreat_target', 'mode': spec['mode'], 'run': run,
            'requires_target': spec['mode'] == 'single'}


@pattern('defense_delta')
def _defense_delta(actions, side, text, card_id):
    """使 1 个<过滤器>单位／其／本单位获得 +N 防御力（单体）。

    总部（交给 `hq_defense`）、卡组/手牌范围、引号卡名一律不在这里编译。
    """
    match = re.search(r'使 *(1 *个|一个|其|本单位)([^，。]{0,10}?)获得 *(?:\+)?(\d+) *(?:点)?防御力',
                      text)
    # goal 第 23 批（Agent Team 集成）：**半编译守卫**——本模板只解释"获得 +N 防御力"这一子句，
    # 若同一句还带别的动作子句（实测 `synthetic_rubber`「使 1 个单位获得 +4 防御力，
    # 使其攻击力等同于其防御力。」），只执行前半句就是**静默漏结算** ⇒ 整条拒绝（宁缺勿错）。
    if match and any(verb in text[match.end():] for verb in
                     ('攻击力等同于', '防御力等同于', '并', '且', '然后', '获得 +', '失去')):
        return None
    if not match:
        # 第 24 轮（所有者裁定 R20）：裸写「获得 +N 防御力」（没写对象）＝**作用于本单位**。
        # 与「获得 +4+4」同口径：由执行器把卡本体当 target 传入（`self_instance`）。
        bare = re.fullmatch(r'获得 *\+(\d+) *防御力。?', (text or '').strip())
        if not bare:
            return None
        bare_value = int(bare.group(1))

        def run_bare(actions_, side_, target=None):
            if target is None:
                return {'ok': False, 'reason': '该效果需要自身实例（本单位）'}
            target.defense_delta += bare_value
            actions_.mutations.append(_mutation('defense_delta', target, value=bare_value))
            return {'ok': True, 'defense_delta': bare_value, 'target': target.inst,
                    'basis': 'owner_ruling_official R20：作用于本单位'}
        return {'name': 'defense_delta', 'value': bare_value, 'run': run_bare,
                'requires_target': False, 'self_instance': True,
                'basis': 'owner_ruling_official R20'}
    who, raw_filter, value = match.group(1), match.group(2), int(match.group(3))
    if '总部' in who or '总部' in raw_filter:
        return None
    if any(word in text[max(0, match.start() - 12):match.start()] for word in ('卡组', '手牌', '手中')):
        return None
    spec = _parse_unit_filter(raw_filter)
    if spec is None:
        return None
    spec['self'] = who in ('其', '本单位')

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        if not spec['self'] and not _filter_ok(actions_, target, spec):
            return {'ok': False, 'reason': '目标不符合过滤器（%s）' % (spec,)}
        target.defense_delta += value
        actions_.mutations.append(_mutation('defense_delta', target, value=value))
        return {'ok': True, 'defense': value, 'target': target.inst}
    return {'name': 'defense_delta', 'value': value, 'run': run, 'requires_target': True,
            'filter': {'types': spec['types'], 'faction': spec['faction']}}


@pattern('aoe_defense_friendly')
def _aoe_defense(actions, side, text, card_id):
    """使[前线]所有友方<过滤器>单位获得 +N 防御力（群体）。"""
    match = re.search(r'使 *(前线)? *(?:所有|全部)友方([^，。]{0,10}?)获得 *(?:\+)?(\d+) *(?:点)?防御力',
                      text)
    if not match:
        return None
    zone, raw_filter, value = ZONE_WORDS.get(match.group(1)), match.group(2), int(match.group(3))
    spec = _parse_unit_filter(raw_filter)
    if spec is None:
        return None
    spec['zone'] = zone

    def run(actions_, side_, target=None):
        hits = []
        for inst in actions_.gs.players[side_].units_on_board():
            if spec['zone'] and inst.zone != spec['zone']:
                continue
            if not _filter_ok(actions_, inst, spec):
                continue
            inst.defense_delta += value
            actions_.mutations.append(_mutation('defense_delta', inst, value=value, aoe=True))
            hits.append(inst.inst)
        return {'ok': True, 'defense': value, 'hits': hits, 'count': len(hits)}
    return {'name': 'aoe_defense_friendly', 'value': value, 'run': run,
            'requires_target': False,
            'filter': {'types': spec['types'], 'faction': spec['faction'], 'zone': zone}}


@pattern('damage_scaled_unit')
def _damage_scaled_unit(actions, side, text, card_id):
    """对 1 个敌方单位造成等同于<已建模量>的伤害。"""
    match = re.search(r'对 *1 *个敌方单位造成等同于(.{1,20}?)的伤害', text)
    if not match:
        return None
    ref = match.group(1)

    def run(actions_, side_, target=None):
        gs = actions_.gs
        if '剩余指挥点' in ref or '剩余指挥点数' in ref:
            value = gs.players[side_].command_points
        elif '场上所有卡牌数' in ref:
            value = sum(len(p.units_on_board()) for p in gs.players.values())
        else:
            return {'ok': False, 'reason': '未建模的缩放依据：%s' % ref}
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        actual = damage_unit(actions_, target, value)
        actions_.mutations.append(_mutation('effect_damage', target, value=value, scaled=ref))
        return {'ok': True, 'damage': actual, 'damage_requested': value, 'target': target.inst, 'based_on': ref}
    return {'name': 'damage_scaled_unit', 'based_on': ref, 'run': run, 'requires_target': True}


@pattern('aoe_damage_zone')
def _aoe_damage_zone(actions, side, text, card_id):
    """对<敌方支援阵线|敌方前线|前线>所有单位造成 N 点伤害。"""
    match = re.search(r'对(敌方支援阵线|敌方前线|前线|支援阵线)所有单位造成 *(\d+) *点伤害', text)
    if not match:
        return None
    where, value = match.group(1), int(match.group(2))

    def run(actions_, side_, target=None):
        opponent = _other(side_)
        zone = ZONE_WORDS[where.replace('敌方', '')]
        if where.startswith('敌方'):
            sides = (opponent,)
        else:
            sides = (side_, opponent)
        hits = []
        actual_damage = {}
        # 亡计同批（所有者 A1 读数）：区域群体伤害＝一个批次，同批离场的翻倍来源仍计入
        import death_rules as _dr
        _dr.begin_death_batch(actions_.gs)
        try:
            for victim_side in sides:
                for inst in list(actions_.gs.players[victim_side].units_on_board()):
                    if inst.zone != zone:
                        continue
                    actual_damage[inst.inst] = damage_unit(actions_, inst, value)
                    actions_.mutations.append(_mutation('aoe_damage', inst, value=value, zone=zone))
                    hits.append(inst.inst)
        finally:
            _dr.end_death_batch(actions_.gs)
        return {'ok': True, 'damage': value, 'damage_requested': value, 'actual_damage': actual_damage, 'zone': zone, 'hits': hits}
    return {'name': 'aoe_damage_zone', 'value': value, 'zone': where, 'run': run,
            'requires_target': False}


@pattern('damage_all_targets')
def _damage_all_targets(actions, side, text, card_id):
    """「对所有目标造成 N 点伤害。」→ **双方所有单位 + 双方总部**。

    依据：**所有者裁定 R3（2026-10-08）**原话「目标包含总部，所有包括友方敌方」——
    即"所有"含友方与敌方、"目标"含总部。所有者随后追加裁定：**该回答按官方依据入账**
    （`basis_kind=owner_ruling_official`，视为官方）⇒ 相关卡可标 `officially_verified=true`，
    但依据来源须写明"所有者裁定"（见 artifacts/sim/owner-rulings-20261008/rulings.json）。

    消费点与既有 AOE/总部模板同源：`damage_unit`（含死亡批处理）＋`damage_hq`（含免疫与减伤）。
    """
    match = re.search(r'对所有目标造成 *(\d+) *点伤害', text)
    if not match:
        return None
    value = int(match.group(1))

    def run(actions_, side_, target=None):
        hits, actual_damage = [], {}
        for player in list(actions_.gs.players.values()):
            for inst in list(player.units_on_board()):
                actual_damage[inst.inst] = damage_unit(actions_, inst, value)
                hits.append(inst.inst)
        hq = {}
        for player in list(actions_.gs.players.values()):
            hq[player.side] = damage_hq(actions_, player.side, value)
        return {'ok': True, 'damage': value, 'damage_requested': value,
                'actual_damage': actual_damage, 'hits': hits, 'hq_damage': hq,
                'scope_basis': 'owner_ruling_official: 所有目标＝双方所有单位＋双方总部（所有者 2026-10-08 裁定，视为官方）'}

    return {'name': 'damage_all_targets', 'value': value, 'run': run,
            'requires_target': False,
            'basis': 'owner_ruling_official（2026-10-08 所有者裁定，视为官方）：目标包含总部，所有包括友方敌方'}


@pattern('aoe_both_hq')
def _aoe_both_hq(actions, side, text, card_id):
    """对双方总部造成 N 点伤害。"""
    match = re.search(r'对双方总部造成 *(\d+) *点伤害', text)
    if not match:
        return None
    value = int(match.group(1))

    def run(actions_, side_, target=None):
        actual_damage = {}
        for player in actions_.gs.players.values():
            actual_damage[player.side] = damage_hq(actions_, player.side, value)
        return {'ok': True, 'damage': value, 'damage_requested': value, 'actual_damage': actual_damage,
                'hq': {k: p.hq for k, p in actions_.gs.players.items()}}
    return {'name': 'aoe_both_hq', 'value': value, 'run': run, 'requires_target': False}


# ── 第十八批模板：定向检索抽牌／指挥点槽 ──────────────────────
# 两个模板都由真实亡计牌文驱动（"亡计：抽 1 张“骑兵第二十四联队”。"／
# "亡计：敌方额外获得 1 个指挥点槽。"），同时也是通用句式，故按牌文频次入模板层。


@pattern('draw_named')
def _draw_named(actions, side, text, card_id):
    """抽 N 张“X”：从**本方牌库**中取指定牌加入手牌；牌库里没有就如实失败。

    本项目规范 `DRAW-1`（docs/rules/ITEM-0091-牌文取牌口径.md）：
      ① **命中**＝牌库里**卡名**等于 X 的实例——牌文引用的是卡名，同名不同卡
         （如牌库里同时有 `t34_1942` 与 `t34_1942_b`）**都算命中**；
      ② **取哪一张**＝注入 RNG 时按本局种子随机取（R14），未注入时取牌库第一张；
      ③ **取牌后洗切牌库**（注入 RNG 时；R14）；
      ④ 数量或手牌位不足 ⇒ 整句拒绝、零状态改动（不回退成"取一半"）。
    官方是否另有同名消歧规则本地无从判定，本口径为本项目明文规范。
    """
    match = re.search(r'抽 *(\d+) *张[“"]([^”"]+)[”"]', text)
    if not match:
        return None
    count, name = int(match.group(1)), match.group(2)

    def run(actions_, side_, target=None):
        facts_ = actions_.gs.facts
        player = actions_.gs.players[side_]
        moved = []
        # 第三十九批（独立验证 IND-0091-003）：**整句预检**——数量或手牌位不够时，
        # 一张都不移动，避免"返回 ok=False 却已改状态"的半结算。
        candidates = [inst for inst in player.deck
                      if facts_.get(inst.card_id)['name'] == name]
        if len(candidates) < count:
            return {'ok': False, 'drawn': [], 'name': name,
                    'reason': '牌库里没有足够的“%s”（需要 %d 张，实际 %d 张）'
                              % (name, count, len(candidates))}
        if len(player.hand) + count > HAND_LIMIT.value:
            return {'ok': False, 'drawn': [], 'name': name, 'reason': '手牌已满',
                    'detail': '余 %d 位，需要 %d 张'
                              % (HAND_LIMIT.value - len(player.hand), count)}
        rng = getattr(actions_, 'rng', None)
        for _ in range(count):
            candidates = [inst for inst in player.deck
                          if facts_.get(inst.card_id)['name'] == name]
            if not candidates:
                return {'ok': False, 'reason': '牌库里没有“%s”' % name,
                        'drawn': moved, 'name': name}
            if len(player.hand) >= HAND_LIMIT.value:
                return {'ok': False, 'reason': '手牌已满', 'drawn': moved, 'name': name}
            # R14：同名多张随机取一张（种子化 RNG）；未注入 RNG 时退回牌库第一张并标注
            found = rng.choose(candidates) if rng is not None else candidates[0]
            player.deck.remove(found)
            player.hand.append(found)
            found.move_to(HAND)
            moved.append(found.inst)
            actions_.gs.log.append(('draw_named', side_, found.inst, found.card_id))
        if rng is not None:
            player.deck[:] = rng.shuffle(player.deck)  # R14：取牌后洗切
        from event_hooks import notify_draw
        notify_draw(actions_, side_, len(moved), cards=moved)
        return {'ok': True, 'drawn': moved, 'name': name,
                'rng': ('injected（同名随机＋洗切）' if rng is not None
                        else 'not_injected（取第一张、不洗切）'),
                'named_rule': 'DRAW-1',
                'assumption': ('DRAW-1：按卡名命中（同名不同卡都算），同名多张按种子随机取一张、'
                               '取牌后洗切（R14；本项目规范，官方未写明，未核实）'
                               if rng is not None
                               else 'DRAW-1：按卡名命中（同名不同卡都算），未注入 RNG 时取牌库第一张、'
                                    '不洗切（R14 待 RNG 注入；未核实）')}
    return {'name': 'draw_named', 'count': count, 'card_name': name, 'run': run,
            'requires_target': False, 'named_rule': 'DRAW-1',
            'assumption': ('DRAW-1：抽“X”按卡名命中（同名不同卡都算），同名多张按种子随机取、'
                           '取牌后洗切（本项目规范，官方未写明，未核实）')}


@pattern('grant_cp_slot')
def _grant_cp_slot(actions, side, text, card_id):
    """额外获得 N 个指挥点槽；"敌方额外获得"给对手、"双方额外获得"两边都给。

    槽位硬上限 24（官方：卡牌可突破，自然成长只到 12）——读 `state.SLOT_HARD_CAP`，
    不在这里另写一份上限数字。
    **条件句一律拒绝**："若…额外获得"的条件（最左侧部署、须先消灭目标等）本层
    不建模，按无条件授予会改变资源。
    """
    from state import SLOT_HARD_CAP
    # goal 轮 49：接受「获得 N 个指挥点槽」（无「额外」）——`special_attack` 的亡计内层第二句；
    # 依据：卡池两种写法同义（都加永久槽），共 22 张；**所有者未单独裁定 ⇒ 记为假设**。
    match = re.search(r'(?:额外)?获得 *(\d+) *个指挥点槽', text)
    if not match:
        return None
    # goal 轮 49：守卫扩到**无「额外」**写法（否则 `15th_engineers` 的整卡组合模板会被本模板抢走）。
    if re.search(r'(若|如果|每|当)[^。]*(?:额外)?获得 *\d+ *个指挥点槽', text):
        return None
    value = int(match.group(1))
    scope = ('both' if '双方额外获得' in text
             else 'enemy' if '敌方额外获得' in text else 'self')

    def run(actions_, side_, target=None):
        if scope == 'both':
            who = ('self', 'opp')
        elif scope == 'enemy':
            who = (_other(side_),)
        else:
            who = (side_,)
        out = {}
        # goal 轮 68：**带时限的限制**（「下个敌方回合开始时，敌方无法增加指挥点槽」）
        import timed_restriction as _tres2
        for one in who:
            player = actions_.gs.players[one]
            if _tres2.active(actions_.gs, one, 'no_slot_gain'):
                actions_.gs.log.append(('timed_restriction_blocked_slot', one, value))
                out[one] = {'ok': False, 'reason': '时效限制：该方在其下个回合无法增加指挥点槽',
                            'blocked': 'no_slot_gain'}
                continue
            before = player.slots
            player.slots = min(SLOT_HARD_CAP.value, before + value)
            out[one] = {'requested': value, 'added': player.slots - before,
                        'slots': player.slots}
            # goal 第 4 批（2026-10-16）：**额外槽派发点**——真正加上槽位时排一个
            # `cp_slot_gained` 事件（唯一写入点），供「友方额外获得 1 个指挥点槽时，…」观察者
            # （`cp_slot_observers.CpSlotObserverRule`）消费。自然增长（turn_flow）不走本模板，故不触发。
            if out[one]['added'] > 0:
                from actions import Event
                actions_.queue_event(Event('cp_slot_gained', side=one,
                                           amount=out[one]['added'], source=scope))
        return {'ok': True, 'scope': scope, 'granted': out}
    return {'name': 'grant_cp_slot', 'value': value, 'scope': scope, 'run': run,
            'requires_target': False}

# ── 层模块发现（拆分后：新增模板写在各自的 effects_*.py，本文件不再改动）────
# 必须放在**文件末尾**：先把历史 60 个模板注册完，再按文件名顺序 import 各层模块，
# 这样注册顺序＝拆分前的定义顺序，择优结果逐卡不变（effect_snapshot.py 守卫）。
DISCOVERED_LAYER_MODULES = discover()


# ── 移除族（第 28 轮；依据所有者裁定 R27／R28／R30）─────────────────────
REMOVE_TARGET_RE = re.compile(
    r'^移除 *(?P<count>\d+) *个(?P<who>敌方|友方)?(?P<rest>[^，。]{0,20}?)单位。?$')
REMOVE_RETURN_RE = re.compile(
    r'^移除 *(?P<count>\d+) *个(?P<who>敌方|友方)?(?P<rest>[^，。]{0,20}?)单位。'
    r'下个友方回合开始时，将其返回(?P<dest>战场|手牌)。?$')


def _parse_remove_inner(rest):
    """限定词（攻防/花费…）与兵种／阵营筛选词**互斥**地解析；都解析不出则拒绝。

    返回 (qualifier_spec, filter_spec) 或 None。
    """
    rest = (rest or '').strip()
    if not rest:
        return {}, None
    qualifier = _parse_qualifier(rest)
    if qualifier:
        return qualifier, None
    unit_filter = _parse_unit_filter(rest + '单位')
    if unit_filter is None:
        return None
    return {}, unit_filter


def _remove_target_ok(actions_, side_, target, who, qualifier, unit_filter):
    """目标合法性：阵营词（没写＝任意，裁定 R19）＋限定词＋筛选词（全部认识才通过）。"""
    if target is None:
        return False, '该效果需要指定目标'
    if who:
        want = 'opp' if side_ == 'self' else 'self'
        if who == '敌方' and target.owner != want:
            return False, '目标阵营不符（要求敌方）'
        if who == '友方' and target.owner != side_:
            return False, '目标阵营不符（要求友方）'
    spec = dict(qualifier or {})
    spec.setdefault('side', None)
    if not _qualifier_ok(actions_, target, spec):
        return False, '目标不满足限定条件'
    if unit_filter is not None and not _filter_ok(actions_, target, unit_filter):
        return False, '目标不满足筛选词'
    return True, ''


def _build_remove(text, return_rule, destination=None):
    # goal 第 19 批：剥离触发前缀（「部署：」）与**掩码前缀**（〇〇〇，）后再整句匹配——
    # `effect_lang._matches` 的通用守卫要求"掩码后仍命中"，而本族正则是 `^移除…` 锚定的，
    # 不剥前缀就会让「部署：移除 1 个…敌方单位。」（`ki67_peggy`）永远落在形状表外。
    text = re.sub(r'^(?:部署：|亡计：|指令：|〇+[，,]\s*)', '', (text or '').strip())
    if return_rule is None:
        match = REMOVE_TARGET_RE.fullmatch(text)
    else:
        match = REMOVE_RETURN_RE.fullmatch(text)
        if match:
            # 牌文自己写明回到哪里：战场 ⇒ 支援阵线最右侧（R27）；手牌 ⇒ 手牌
            destination = 'hand' if match.group('dest') == '手牌' else 'support'
    if not match:
        return None
    if int(match.group('count')) != 1:
        return None                      # 只实现"1 个"（多目标形态未建模 → 拒绝）
    rest = match.group('rest')
    who = match.group('who')
    # goal 第 19 批：阵营词写在**限定词之后**也收（`ki67_peggy`「移除 1 个攻击力不大于 3 的敌方单位。」）
    if who is None:
        for word in ('敌方', '友方'):
            if rest.endswith(word):
                who = word
                rest = rest[:-len(word)]
                break
    parsed = _parse_remove_inner(rest)
    if parsed is None:
        return None
    qualifier, unit_filter = parsed

    def run(actions_, side_, target=None):
        ok, why = _remove_target_ok(actions_, side_, target, who, qualifier, unit_filter)
        if not ok:
            return {'ok': False, 'reason': why}
        import removal_rules as _rr
        result = _rr.remove_unit(actions_, target, return_rule=return_rule,
                                 destination=destination or _rr.DEST_SUPPORT,
                                 reason='effect_remove')
        return dict(result, basis='owner_ruling_official R27／R28／R30')

    out = {'name': 'remove_unit' if return_rule is None else 'remove_then_return',
           'run': run, 'requires_target': True, 'limit': 1,
           # 部署侧执行器/会话按此标记传递**玩家自选目标**；`requires_target` 对部署侧的
           # 自指效果（promote 等）也成立，不能拿它当「玩家要选目标」的判据（第 29 轮踩过）。
           'player_target': True,
           'return_rule': return_rule, 'destination': destination,
           'qualifier': (qualifier or {}).get('qualifier'),
           'filter': unit_filter,
           'basis': 'owner_ruling_official R27／R28／R30'}
    if return_rule is not None:
        out['timing'] = '下个友方回合开始时'
    return out


@pattern('remove_unit')
def _remove_unit(actions, side, text, card_id):
    """「移除 1 个[敌方]单位。」——**永久离场**（R27 第 1 条：无返回描述则永不返回）。"""
    if '移除' not in text or '下个' in text:
        return None
    return _build_remove((text or '').strip(), None, None)


@pattern('remove_then_return')
def _remove_then_return(actions, side, text, card_id):
    """「移除 1 个[敌方]单位。下个友方回合开始时，将其返回战场／手牌。」（时机来自牌文）"""
    if '移除' not in text or '返回' not in text:
        return None
    stripped = (text or '').strip()
    built = _build_remove(stripped, 'next_friendly_turn')
    if built is not None:
        return built
    # 掩码容错：掩码守卫会把「下个友方回合开始时，」换成〇〇〇…，句尾仍留「，将其返回战场。」。
    # 在**首个掩码标记处截断**，用截断头（「移除 N 个…单位。」）解释该句——语义仍由**原文**决定
    # （`compile_effect` 取的是原文跑出的模板名与 run），这里只需让守卫看到"可解释"。
    marker = stripped.find('〇')
    if marker > 0:
        return _build_remove(stripped[:marker].rstrip('，, '), None)
    return None


# 「部署：移除 1 个敌方单位，直到本单位离开战场。」（第 29 轮；依据 R27 第 2 条）
REMOVE_UNTIL_SOURCE_RE = re.compile(
    r'^(?:部署：)?移除 *(?P<count>\d+) *个(?P<who>敌方|友方)?'
    r'(?P<rest>[^，。]{0,20}?)单位，直到本单位离开战场。?$')


def _build_remove_until_source(text):
    match = REMOVE_UNTIL_SOURCE_RE.fullmatch((text or '').strip())
    if not match or int(match.group('count')) != 1:
        return None
    parsed = _parse_remove_inner(match.group('rest'))
    if parsed is None:
        return None
    qualifier, unit_filter = parsed
    who = match.group('who')

    def run(actions_, side_, target=None, *, source=None, **_ignored):
        if source is None:
            return {'ok': False, 'reason': '该效果需要来源实例（本单位）'}
        ok, why = _remove_target_ok(actions_, side_, target, who, qualifier, unit_filter)
        if not ok:
            return {'ok': False, 'reason': why}
        import removal_rules as _rr
        result = _rr.remove_unit(actions_, target, return_rule=_rr.RETURN_SOURCE_LOST,
                                 source=source, reason='remove_until_source')
        return dict(result, basis='owner_ruling_official R27 第 2 条')

    return {'name': 'remove_until_source_lost', 'run': run, 'requires_target': True,
            'requires_source': True, 'player_target': True, 'limit': 1,
            'return_rule': 'source_lost',
            'qualifier': (qualifier or {}).get('qualifier'), 'filter': unit_filter,
            'basis': 'owner_ruling_official R27／R28'}


@pattern('remove_until_source_lost')
def _remove_until_source(actions, side, text, card_id):
    """「[部署：]移除 1 个敌方单位，直到本单位离开战场。」——来源失去即**立即返回**（R27 第 2 条）。"""
    if '移除' not in text or '直到本单位离开战场' not in text:
        return None
    return _build_remove_until_source(text)
