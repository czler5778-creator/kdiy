"""L2 逐牌效果目录：把牌文按**触发时机 ＋ 效果类型**分类，供 AI 查询与缺口统计。

为什么需要它：`bond`／`salvage`／`mobilize` 这类"词条"实际是**逐牌机制**（"被收缴"只出现在 4 张牌上），
不存在通用语义。要判断 AI 的机制理解是否可靠，必须先知道**卡池里有多少张牌的效果我实现了**。

本模块只做**分类与统计**，不做执行；执行由 `card_rules` / `action_chain` / 具体牌规则承担。
分类结论带 `implemented` 标记，**未实现的不会被当作已实现**。
"""
import re
from collections import Counter
from choice_registry import CHOICE_CARD_TEXTS

from sources import CARD_TEXT, Sourced

SOURCE_CATALOG = Sourced(
    '效果分类按牌文关键词归类；未实现的一律标 False，不因"词条存在"就算实现',
    CARD_TEXT, '牌文原文分类（本项目口径）')

# 触发时机（按牌文前缀判定，顺序敏感）
# 触发时机：按牌文前缀/关键词判定，**顺序敏感**（先长后短，避免"攻击时"被"使"抢走）
TRIGGERS = (
    ('部署：', '部署时'),
    ('亡计：', '亡计（被消灭时）'),
    ('升为老兵时', '老兵晋升时'),
    ('被敌方指令指向时', '被指定/被攻击时'),
    ('被敌方指向或攻击时', '被指定/被攻击时'),
    ('被敌方指向时', '被指定/被攻击时'),
    ('移至前线时', '移至前线时'),
    ('行动后', '行动后'),
    ('本单位攻击时', '攻击时'),
    ('攻击时', '攻击时'),
    ('友方回合开始时', '回合开始'),
    ('友方回合结束时', '回合结束'),
    ('友方总部受到', '总部受损时'),
    ('友方额外获得', '获得额外槽时'),
    ('友方单位部署', '友方部署时'),
    ('敌方单位部署', '敌方部署时'),
    ('敌方单位被消灭', '敌方被消灭时'),
    ('消灭 1 个', '指令/主动'),
    ('压制 1 个', '指令/主动'),
    ('抑制', '指令/主动'),
    ('移除 1 个', '指令/主动'),
    ('抉择：', '指令/抉择'),
    ('开发 1 张', '指令/主动'),
    ('抽 1 张牌', '指令/主动'),
    ('抽 2 张牌', '指令/主动'),
    ('将 1 个单位', '指令/主动'),
    ('将 1 个“', '指令/主动'),
    ('将 2 个“', '指令/主动'),
    ('钳击：', '钳击（攻击时）'),
    ('一回合一次', '一回合一次型'),
    ('每回合，友方', '每回合型'),
    ('其他友方单位', '友方动作时'),
    ('其他友方', '友方动作时'),
    ('相邻陆军', '持续光环'),
    ('无法撤退或被抑制', '内置限制'),
    ('本单位攻击', '本单位攻击时'),
    ('本单位受到', '本单位受损时'),
    ('本单位消灭', '本单位消灭时'),
    ('本单位造成', '本单位造成伤害时'),
    ('本单位在前线', '位于前线时'),
    ('友方单位被', '友方被消灭时'),
    ('友方亡计', '亡计相关'),
    ('友方使用', '友方使用指令时'),
    ('敌方使用指令', '敌方使用指令时'),
    ('敌方每抽', '敌方抽牌时'),
    ('敌方单位攻击', '敌方攻击时'),
    ('敌方单位移', '敌方移动时'),
    ('额外获得', '获得额外资源时'),
    ('本回合，友方', '本回合型'),
    ('本回合，使', '本回合型'),
    ('指向 1', '指令/主动'),
    ('选择并弃', '指令/主动'),
    ('从 3 张', '指令/选择'),
    ('揭示：', '揭示型'),
    # 客户端百科：「抽取」＝draw_trigger「抽到时向对手展示并触发效果」——是**触发时机**，
    # 不是动作前缀（tools/mechanics/client_encyclopedia.py 第 59 行）。标签由 Lead 裁定新增。
    ('抽取：', '抽到时'),
    ('无法被敌方', '内置限制'),
    ('将 1 个', '指令/主动'),
    ('抽 1 张', '指令/主动'),
    ('若', '条件型（持续）'),
    ('每有', '持续型'),
    ('使', '指令/主动'),
    ('对', '指令/主动'),
)

# "已被逐牌规则实现"的牌（随实现进度维护；这里只列已真正实现的）
IMPLEMENTED_CARD_IDS = {
    'beriev_be4': '别-4（部署触发自身撤退）',
    'kanazawa_regiment': '金泽联队（不因消灭离场时打 2）',
    'king_tiger': '虎王坦克（部署或行动后按德国单位数回指挥点）',
    'second_front': '第二战线（移除＋下个敌方回合结束时返回并复制）',
    '30_infantry_regiment': '第 30 步兵团（德国单位行动后本单位 -1 行动花费）',
    'blue_legion': '蓝色军团（按行动实际花费 +1+1）',
    '3_panzergrenadier': '第 3 装甲掷弹兵团（德国单位行动后 +1+1）',
    'panzer_35t': '35(t) 坦克（部署：有友方步兵则 -1 行动花费）',
}

# 逐牌原文冻结＋完整使用费用/选择/区迁移/重放已接入；仍明确保留场景边界。
IMPLEMENTED_CARD_IDS.update({cid: '抉择指令：match_session逐牌执行（场上无单位，指令连锁尚未接入）'
                             for cid in CHOICE_CARD_TEXTS})


# 内容模式：长句条件型（前缀看不出触发时机时用）
CONTENT_TRIGGERS = (
    ('被完全修复时', '被完全修复时'),
    ('单位被完全修复时', '被完全修复时'),
    ('的第三回合开始时', '在场第 N 回合'),
    ('若本单位是本回合唯一部署的单位', '唯一部署时'),
    ('无法攻击或移动', '内置限制'),
    ('无法被压制', '内置限制'),
    ('对抗陆军时', '对抗陆军时'),
    ('对抗攻击力更高的单位时', '对抗高攻单位时'),
    ('消灭对本单位以外的目标造成伤害的敌方单位', '反击型'),
    ('造成的伤害', '伤害修正型'),
    ('行动花费不小于', '费用条件型'),
    ('攻击力不小于', '攻击力条件型'),
    ('部署时', '部署时'),
    ('加入手牌时', '加入手牌时'),
    ('使用“', '友方使用指令时'),
)


# ── 触发结构规则（第二十二批建，第三十四批按 13 张 partial 逐张审计后修订）────
# 前缀表（TRIGGERS）与内容模式（CONTENT_TRIGGERS）之外，partial 牌文里还剩一批
# **句式相同、触发时机可命名**的长句。这里按**句首结构**归类，只返回
# `effect_lang.CLASSIFIED_TRIGGERS` 里**已有**的标签：不新增标签、不改 effect_lang、
# 不把整句模糊匹配进去。
#
# 防放宽硬约束（逐条由 tools/sim/test_sim_effects_catalog.py 守住）：
#   1. 只命名**触发时机**：句首是常驻限制条款／时间窗口／常驻面板修正；
#      句内含「时/后」时序从句的句子也不接手；
#   2. **条件**默认不当触发：只有「条件型（持续）」这一条**既有**目录项例外——
#      句中出现"若"且后半句是**常驻面板/词条修正**的写法（如"友方回合中，若没有敌方
#      空军，具有 +2 攻击力"）才算条件-持续型；「如果／否则」分支一律不归类；
#   3. 含「下个／直到／每回合／回合开始时／回合结束时」等**延迟时序标记**的句子一律不归类
#      ——与 effect_lang.ORDER_TIMING_MARKERS 同一份口径（常量在下方，测试守住不漂移）；
#   4. 规则一律**句首锚定**（`^`），不做整句子串匹配。
CONDITION_WORDS = ('若', '如果', '否则')
# 必须与 effect_lang.ORDER_TIMING_MARKERS 逐字一致；不一致时测试会红。
# （此处不 import effect_lang：effect_lang 在 trigger_known 里惰性 import 本模块，模块级互引会成环。）
DELAYED_TIMING_MARKERS = ('回合开始时', '回合结束时', '下个', '直到', '每回合')

# 卡池导出把换行写成了**字面量** `\r\n`（四个字符，不是换行符），于是第二条句子的句首
# 变成 "\r\n亡计：…"，前缀判定全部落空（第二十二批实测因此误判 7 张，如第 106 步兵团）。
# 这里只在**句首**剥掉这类分隔符与空白，句子中间的内容逐字不动。
LEADING_SEPARATOR_RE = re.compile(r'^(?:\\r\\n|\\n|\\r|\r\n|\r|\n|\s)+')

# 常驻限制条款：「无法攻击敌方总部」「防御力无法降为 1 以下」——牌上没有触发时机，只有一条限制。
# goal 第 2 批（2026-10-16）新增两句**纯派发侧常驻条款**（同样"没有触发时机、只有一条常驻规则"）：
#   · 「双方部署无法触发」      → deploy 类触发全体屏蔽（deploy_trigger_modifiers.SUPPRESS_TEXT）
#   · 「友方非指向部署触发两次」→ 自家非指向部署效果体结算两次（同模块 DOUBLE_TEXT）
# 编译侧由 effects_dispatch_marker 出空体标记；执行证据在 test_sim_deploy_trigger_modifiers.py。
RESTRICTION_HEAD_RE = re.compile(
    r'^(?:无法攻击敌方总部|防御力无法降为|双方部署无法触发|友方非指向部署触发两次)')
# `受伤时具有 +4 攻击力`：真触发从句缺逗号，`extract_trigger_clause` 抓不到（"本单位受损时"）。
WOUND_HEAD_RE = re.compile(r'^受伤时')
# `友方回合中，具有 +4 攻击力`／`敌方回合中，友方总部具有免疫`：整回合时间窗口内的常驻修正。
PHASE_HEAD_RE = re.compile(r'^(?:友方|敌方)回合中[，,]')
# 注：`友方指令造成的伤害 +1` 这类常驻伤害修正**不在这里**重复建规则——CONTENT_TRIGGERS
# 已有目录项 ('造成的伤害', '伤害修正型')，且该标签已由 Lead 裁定补进白名单（名字比"持续型"更准）。
# `前线每有 1 个友方单位，具有 +1 攻击力`／`敌方每比友方多 1 个指挥点槽，具有 +1 攻击力`：
# 按**连续计数**缩放的面板修正。计数源可以是本方场面，也可以是双方资源之差——两者都是
# "每帧重算"的常驻状态，触发＝持续（与既有目录项 ('每有','持续型') 同一语义）。
SCALING_HEAD_RE = re.compile(r'^[^，。]{0,16}每(?:有|比)[^，。]{0,16}，')
# 「具有」后面的**常驻面板／词条**：只有这些才算"持续修正"，`具有 ±N 花费` 这类费用改写不算
# （指令牌的费用改写是"打出即结算"，不能标成常驻）。
# goal 第 10 批（2026-10-16）：**行动花费**是另一回事——「友方坦克具有 -1 行动花费」实测 3 张，
# 都是"牌上没有触发时机、只有一条常驻修正"（光环），与上面的「花费」（部署费改写）不同字段，
# 故加入本表；消费点是 `actions.Actions.act()` 的行动费计算（`action_cost_auras.delta_for`）。
PANEL_MODIFIER_RE = re.compile(
    r'具有 *(?:[-+]?\d+ *点?(?:攻击力|防御力|行动花费)|(?:闪击|守护|烟幕|伏击|狂热|重甲))')
# 条件-持续型：`<时间窗口>，[此前]若<条件>，具有 <面板修正>`。
# 依据：既有目录项 ('若','条件型（持续）') 已经把**句首**"若…"命名为条件-持续型；
# 这里补的是同一语义的**中置**写法（时间窗口在前）。只认"若"（与既有目录项的字面一致），
# "如果/否则"分支不认——它们是分支，不是持续条件。
CONDITIONAL_PANEL_RE = re.compile(
    r'^[^，。]{1,16}[，,] *(?:[^，。]{0,12}?)若[^，。]{1,40}[，,] *具有 *(?P<effect>.+)')
# `友方步兵具有闪击`／`所有敌方反制具有 +2 花费`／`相邻非法国单位具有 +2 攻击力`：
# 句首是群体/相邻单位的常驻面板或词条修正。**排除句首"使"**（那是主动指令"使 X 获得"，
# 触发是被打出，不是常驻光环）。
AURA_HEAD_RE = re.compile(
    r'^(?!使)[^，。]{0,12}(?:友方|敌方|相邻)[^，。]{0,12}具有 *'
    r'(?:[-+]?\d+ *点?)?(?:攻击力|防御力|花费|行动花费|闪击|守护|烟幕|伏击|狂热|重甲)')


def normalize_separators(text):
    """剥掉句首的字面量分隔符（`\\r\\n`）与空白；句子中间逐字保留。"""
    return LEADING_SEPARATOR_RE.sub('', text or '')


def _has_condition(sentence):
    """句中出现「若/如果/否则」＝带条件。除条件-持续型那条规则外，其余规则一律让开。"""
    return any(word in sentence for word in CONDITION_WORDS)


def _has_timing_clause(sentence):
    """句内含「时／后」＝句子里有时序从句，常驻规则一律不接手。

    只修饰语里带"受伤时"的相对从句（`友方单位受伤时具有 +4 攻击力`）也一并让开：
    宁可交给前缀表／从句判定，也不把触发降级成"常驻"。
    """
    return any(char in sentence for char in '时后')


def _is_conditional_panel(sentence):
    """`<时间窗口>，[此前]若<条件>，具有 <面板/词条修正>` → 条件-持续型。

    真实牌（第三十四批逐张审计）：`ki43iib_otsu`「友方回合中，若没有敌方空军，具有 +2 攻击力。」
    ／`m4_sherman_pl`「本回合，若友方使用过流亡牌，具有闪击且行动花费减为 0。」
    ／`type_98_keni`「本回合，此前若有其他友方单位攻击过，具有 +1 攻击力。」
    后半句必须是**常驻面板/词条修正**（`PANEL_MODIFIER_RE`）；"否则…"、"如果…改为…"这类
    **分支**句一律不认（它们的触发是前一句的，属继承问题，不是条件-持续）。
    """
    if '若' not in sentence or '否则' in sentence:
        return False
    match = CONDITIONAL_PANEL_RE.match(sentence)
    if not match:
        return False
    return bool(PANEL_MODIFIER_RE.search('具有 ' + match.group('effect')))



def _is_phase_window(sentence):
    """`X方回合中，<常驻修正>`；后半句若还有别的时序从句（如"移至前线时"）则不抢。

    例：`友方回合中，移至前线时，获得 +1+1，预报` 必须仍由"移至前线时"从句命名，
    不能被这里的"友方回合中"降级成"持续型"。
    """
    head = PHASE_HEAD_RE.match(sentence)
    if not head:
        return False
    return not any(char in sentence[head.end():] for char in '时后若每')


def _is_scaling_passive(sentence):
    """`<连续计数>每有/每比 N 个…，具有 <面板>`：连续缩放的面板修正。

    计数源可以是**本方场面**（"前线每有 1 个友方单位"）也可以是**双方资源之差**
    （"敌方每比友方多 1 个指挥点槽"）——两者都是"每帧重算"的常驻状态，触发＝持续。
    以下形式**一律不收**（否则会把别层的语义抢过来）：
      · `敌方每有 1 张手牌，具有 -1 花费`／`每有 1 个友方流亡单位，具有 -2 花费`
        （**费用**改写；指令牌的这类写法是"打出即结算"，不是常驻面板）；
      · `每溢出 1 情报，对敌方总部造成 1 点伤害`（事件计数＋伤害，不是面板修正）。
    """
    if _has_timing_clause(sentence):
        return False
    head = SCALING_HEAD_RE.match(sentence)
    if not head:
        return False
    return bool(PANEL_MODIFIER_RE.search(sentence))


# goal 第 13 批（2026-10-16）：「压制/抑制（被|受到）本单位伤害/攻击的单位[和其相邻单位]」是
# **常驻被动**（牌面没有触发时机，只在"本单位造成伤害/发起攻击"时生效），与"具有…"的光环同类：
# 归到既有的 `持续光环` 标签；真正的结算在 `suppress_passives`（消费点＝伤害/攻击写点）。
# goal 第 29 批：「消灭受到本单位对战伤害的单位。」与压制/抑制**同一消费点**
# （`suppress_passives.on_damage`，只是效果换成消灭）⇒ 同属常驻被动/持续光环。
# 不补这条会让同文的三张（`sissi`／`no_1_commando`／`white_guard`）被判"触发未知"，
# 与"被动已接线"自相矛盾（`2nd_para_c` 因带「钳击：」前缀而有依据）。
SUPPRESS_PASSIVE_HEAD_RE = re.compile(
    r'^(?:压制|抑制|消灭)(?:受到?|被)本单位(?:对战)?(?:伤害|攻击)的单位(?:和其相邻单位)?。?$')


def _is_suppress_passive(sentence):
    return bool(SUPPRESS_PASSIVE_HEAD_RE.match(sentence or ''))


def _is_aura(sentence):
    """句首是群体/相邻单位的常驻面板或词条修正（`具有 …`）→ 持续光环。"""
    return not _has_timing_clause(sentence) and bool(AURA_HEAD_RE.match(sentence))


def structure_trigger(sentence):
    """按句首结构命名触发时机；命中返回 (标签, 规则名)，否则 (None, None)。

    返回的标签**必定**已存在于 `effect_lang.CLASSIFIED_TRIGGERS`（有测试守住）。
    顺序：延迟时序守卫 → 条件-持续型 → 条件守卫（其余规则都不接手条件句）→ 各常驻规则。
    """
    text = sentence or ''
    if any(marker in text for marker in DELAYED_TIMING_MARKERS):
        return None, None
    if _is_conditional_panel(text):
        return '条件型（持续）', 'conditional_panel'
    if _has_condition(text):
        return None, None
    if RESTRICTION_HEAD_RE.match(text):
        return '内置限制', 'restriction_head'
    if _is_suppress_passive(text):
        return '持续光环', 'suppress_passive_head'
    if WOUND_HEAD_RE.match(text):
        return '本单位受损时', 'wound_head'
    if _is_phase_window(text):
        return '持续型', 'phase_window'
    if _is_scaling_passive(text):
        return '持续型', 'scaling_passive'
    if _is_aura(text):
        return '持续光环', 'aura_head'
    return None, None


def classify_trigger(effect):
    text = normalize_separators(effect)
    if text.strip() == '':
        return '无牌文'
    for key, label in TRIGGERS:
        if text.startswith(key) or ('：' + key) in text[:6]:
            return label
    for key, label in CONTENT_TRIGGERS:
        if key in text:
            return label
    label, _ = structure_trigger(text)
    if label:
        return label
    return '其它（长句条件）'


def classify_effect(effect):
    """效果类型（可多标签）。"""
    text = effect or ''
    tags = []
    if re.search(r'造成 *\d+ *点伤害', text):
        tags.append('伤害')
    if '抽' in text and '牌' in text:
        tags.append('抽牌')
    if re.search(r'获得 *[-+]?\d+', text) or '+1+1' in text or '-1-1' in text:
        tags.append('增益/减益')
    if '撤退' in text:
        tags.append('撤退')
    if '消灭' in text:
        tags.append('消灭')
    if '指挥点' in text:
        tags.append('指挥点')
    if '花费' in text:
        tags.append('费用修正')
    if '升为老兵' in text:
        tags.append('老兵晋升')
    if '修复' in text:
        tags.append('修复')
    if '解除' in text or '抑制' in text:
        tags.append('抑制/解除')
    if '加入手牌' in text or '加入支援阵线' in text or '洗入卡组' in text:
        tags.append('生成/检索')
    if '前线' in text:
        tags.append('前线相关')
    if '防御力' in text:
        tags.append('总部防御')
    if re.search(r'伤害 *[-+]\d+', text) or '造成的伤害' in text:
        tags.append('伤害修正')
    if '完全修复' in text or '修复' in text:
        tags.append('修复')
    if '行动花费为 0' in text or '行动花费' in text:
        tags.append('行动费修正')
    if '压制' in text:
        tags.append('压制')
    if '隐蔽' in text:
        tags.append('隐蔽')
    if '收缴' in text:
        tags.append('收缴')
    if '动员' in text:
        tags.append('动员')
    if '指向' in text:
        tags.append('被指定触发')
    if '总部' in text and '受到' in text:
        tags.append('总部受损触发')
    return tags or ['未分类']


class EffectCatalog:
    def __init__(self, facts):
        self.facts = facts
        self.rows = []
        for card_id in facts.catalog.cards:
            card = facts.get(card_id)
            effect = card.get('effect') or ''
            self.rows.append({
                'card_id': card_id, 'name': card['name'], 'cost': card['cost'],
                'type': card['type'], 'faction': card['faction'],
                'trigger': classify_trigger(effect), 'tags': classify_effect(effect),
                'implemented': card_id in IMPLEMENTED_CARD_IDS,
                'why_implemented': IMPLEMENTED_CARD_IDS.get(card_id),
            })

    def stats(self):
        total = len(self.rows)
        by_trigger = Counter(r['trigger'] for r in self.rows)
        by_tag = Counter(tag for r in self.rows for tag in r['tags'])
        implemented = sum(1 for r in self.rows if r['implemented'])
        with_effect = sum(1 for r in self.rows if (self.facts.get(r['card_id']).get('effect') or '').strip())
        return {
            'total_cards': total,
            'with_effect_text': with_effect,
            'implemented': implemented,
            'scenario_limited_choice_cards': len(CHOICE_CARD_TEXTS),
            'officially_verified': False,
            'implemented_rate': round(implemented / total, 4) if total else 0.0,
            'by_trigger': dict(by_trigger.most_common()),
            'by_tag': dict(by_tag.most_common()),
            'note': 'implemented 只统计**已真正写出规则**的牌；词条存在不等于实现。'
                    '18张抉择限无场上单位场景，不能解释为任意场景/完整交互已实现或客户端已验证',
        }

    def unimplemented_with_tags(self, tags=('伤害', '抽牌'), limit=20):
        """最值得优先实现的牌：出现频率高的效果类型但尚未实现。"""
        rows = [r for r in self.rows
                if not r['implemented'] and any(t in r['tags'] for t in tags)]
        rows.sort(key=lambda r: (r['cost'] if isinstance(r['cost'], int) else 99, r['name']))
        return rows[:limit]

    def query(self, trigger=None, tag=None, implemented=None, limit=50):
        rows = self.rows
        if trigger:
            rows = [r for r in rows if r['trigger'] == trigger]
        if tag:
            rows = [r for r in rows if tag in r['tags']]
        if implemented is not None:
            rows = [r for r in rows if r['implemented'] is implemented]
        return rows[:limit]
