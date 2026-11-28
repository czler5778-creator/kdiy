"""虚轴（打法原型）：给"缺少自身机制轴"的卡组一个可核查的解释。

与真实轴的区别：真实轴是"来源→收益"的具体配对（谁提供条件、谁兑现）；虚轴是**原型级**判断——
这套牌整体打算怎么赢。它不替代真实轴，只在真实轴说不清时补上，并明确写出**分量、证据卡与缺口**。

口径（与所有者对齐 2026-10-06）：
  * 5 个原型轴：快攻／中速／控制／跳费／组合技（含 OTK）；
  * 每套报**主＋副最多 2 条**，按强度排序；
  * **双阶段**：`phases` 标出"前期快攻 → 后期中速/终结"这类结构（如日波自炸、英美米色团）；
  * 组合技有**三条腿**，任一成立即算（`via` 写明走的哪条）：
      ① 组件集中度——该轴收益端是少数几张固定牌（卡数 ≤ `COMBO_MAX_PAYOFF_CARDS`、
         前两张占收益端 ≥ `PAYOFF_FOCUS_MIN`、整轴副本 ≤ `COMBO_MAX_FOOTPRINT`）；
      ② 移除收益组合——"单位离开战场"的收益端 ＋ 主动让单位离场的手段（`removal_payoff_combo`）；
      ③ 守护收益组合——低费守护铺场宽度被兑现牌变成攻击力/闪击（`guard_payoff_combo`）；
  * 卡组里已有但未被主标签覆盖的打法线索单列为**子轴**（`sub_axes`），薄弱项参与构筑排序（`sub_axis_gaps`）；
  * 全部阈值来自所有者校准卡组与两个样本（在 `DEVELOPMENT_BASELINE` 与各闸门注释中记录口径与脆弱性）。

不声称：胜率、强度分、克制关系。分量只是"识别到的量"。
"""
import re
from collections import Counter

UNIT_TYPES = ('infantry', 'tank', 'artillery', 'fighter', 'bomber')
# 分量阈值：以 11 套校准卡组的读数定档（见 docs/tasks/2026-10-06-虚轴原型.md 的对照表）。
DIMENSION_KEYS = ('上线铺场', '中费站场', '高费质量', '高攻单位', '解场能力', '资源压制',
                  '补牌与生成', '跳费', '增益贴膜', '防守组件', '总部伤害', '配对组件',
                  '组件集中度', '收益端集中度', '组合技强度指标', '收益端卡数', '低攻单位',
                  '直伤牌数', '高油轴配对', '行动费牌', '坦克占比')
DEVELOPMENT_BASELINE = ('11 套所有者校准卡组（artifacts/item-0015/owner-deck-audit.json）'
                        '的中位数与两端读数为起点；未人评，改阈值须同步改本节与测试')
# 各原型的核心/加分/排除，均带该原型的档位；阈值来自 11 套校准卡组反推。
TEMPLATES = {
    '快攻轴': {'must': {'上线铺场': 6}, 'also': {'增益贴膜': 7, '低攻单位': 8}, 'avoid': {'高费质量': 3},
              '说明': '低费单位前压换场面，通常缺少高费质量'},
    '中速轴': {'must': {'中费站场': 9, '上线铺场': 9}, 'also': {'高攻单位': 5, '高费质量': 3}, 'avoid': {},
              '说明': '前中期就开始站场，靠 3-4 费质量交换建立优势'},
    '控制轴': {'must': {'解场能力': 8}, 'also': {'防守组件': 2, '补牌与生成': 12, '高费质量': 3}, 'avoid': {},
              '说明': '以解场为核心，靠防守与补牌拖到高费'},
    '跳费轴': {'must': {'跳费': 8}, 'also': {'高费质量': 5, '补牌与生成': 12}, 'avoid': {},
              '说明': '加速资源后提前打出高费质量'},
    '组合技轴': {'must': {'组件集中度': 0.5}, 'also': {'补牌与生成': 12}, 'avoid': {'上线铺场': 6},
                '说明': '收益集中在少数配对牌上（含一回合斩杀 OTK 的可能），主要投入不是铺场数量'},
    # 打脸轴（剃头）＝**空军打脸**：飞机直接攻击敌方总部就是打脸，因此它天然与"走路轴"（移动/攻击
    # 后的收益）配合。判据用空军构成而不是只看"对敌方总部造成"文字——实测日德剃头空军 14 副本、
    # 其中 8 张≥4 攻，而其余卡组最多 8 副本；只认文字会把它读成普通快攻。
    '打脸轴(剃头)': {'must': {'空军副本': 12, '空军高攻': 6},
                     'also': {'走路收益副本': 2, '增益贴膜': 4}, 'avoid': {},
                     '说明': '以空军直接攻击敌方总部（剃头）为主要终结手段，可与走路轴配合；'
                             '文字型直伤（对敌方总部造成伤害）也计入本条'},
    # 所有者 2026-10-06 要求新增：美法高油的高油轴 35 配对是它的真实玩法——补"高油轴"。
    '高油轴': {'must': {'高油轴配对': 20, '行动费牌': 8}, 'also': {'补牌与生成': 12}, 'avoid': {},
              '说明': '围绕"行动花费"这一资源做文章：减费、按行动费兑现、重复行动'},
}
# 每维**默认**档位；模板里带显式阈值时以模板为准（同一读数在不同原型用不同档，
# 例如"上线铺场"对快攻是 ≥6、对中速是 ≥9）。由 11 套校准卡组反推并做过单变量敏感性扫描。
THRESHOLDS = {
    '上线铺场': 6, '低攻单位': 8, '中费站场': 9, '高费质量': 3, '高攻单位': 5,
    '解场能力': 8, '资源压制': 2, '补牌与生成': 12, '跳费': 8, '增益贴膜': 7,
    '防守组件': 2, '总部伤害': 1, '配对组件': 1, '组件集中度': 0.5,
    '收益端集中度': 0.8, '组合技强度指标': 0.2, '收益端卡数': 6,
    '直伤牌数': 3, '高油轴配对': 20, '行动费牌': 8,
    '坦克占比': 0.45,
}
# 唯一来源校验：DIMENSION_KEYS 里每个分量都必须在 THRESHOLDS 里有默认档，
# 否则新增分量会静默漏掉默认值（早先这两张表各写一遍，正是"看起来能调、其实没人读"的来源）。
_missing_defaults = [key for key in DIMENSION_KEYS if key not in THRESHOLDS]
assert not _missing_defaults, 'THRESHOLDS 缺少默认档：%s' % _missing_defaults
# "少数固定配对"这条腿的收益端集中度闸门：前两张收益端要占全部收益端 ≥80%。
# 依据：德日移除 1.00、苏英弹药 1.00（均有独立腿，不靠这条）通过；德法控制 0.75、德美大跳 1.00、
# 德意控制 0.36 中只有德美 1.00 会被这条放进来，但它没有移除/守护腿、且配对只有 16——
# 实测把这条设在 0.8 后 11 套基准仍 11/11，德法回到控制轴。
PAYOFF_FOCUS_MIN = 0.8
# 聚焦度 × 整轴集中度 的闸门（见 measure() 里的注释）：低于它就不算"少数固定配对"型组合技。
COMBO_METRIC_MIN = 0.2
# "收益端是少数几张固定牌"的卡数上限（这条腿的离散判据）。
COMBO_MAX_PAYOFF_CARDS = 6
# OTK 引擎标注：终结牌最多几张、合计最少几副本（只有"一两张牌就够斩杀"才算 OTK 引擎）。
OTK_MAX_PAYOFF_CARDS = 3
# 单张终结牌至少带 2 副本才算"引擎"（1 张的终结牌（战争海军）是单发直伤，不是可重复的斩杀引擎）。
OTK_MIN_PAYLOAD_COPIES = 2
# 回槽型终结的一次性量级门槛（固定值时至少这么多指挥点才算 burst；"每有 1 个…"的缩放型不看这条）。
OTK_MIN_KREDIT_BURST = 4
# 打总部型终结牌的单次伤害门槛（所有者 2026-10-06 判定"德意控制被标 OTK"是误报：
# 150 毫米榴弹炮"每部署 1 个单位对敌方总部造成 1 点伤害"是稳态小骚扰，不是 burst 终结）。
OTK_MIN_HQ_DAMAGE = 3
# 部署循环引擎：至少要有这么多副本的"产出部署源"手段，才算能反复触发部署收益。
DEPLOY_LOOP_MIN_SOURCES = 4
# 守护收益组合的宽度闸门（脆弱阈值：由苏英弹药 vs 弹药苏的实测分界取，各一个样本）。
GUARD_COMBO_MIN_COPIES = 18
GUARD_COMBO_MIN_PAYOFFS = 5
# 组合技闸门：收益端至少 4 张副本、整条轴（收益端＋来源端）不超过 10 张副本、前两张收益端占比 ≥0.5。
COMBO_MIN_PAYOFF_COPIES = 4
COMBO_MAX_FOOTPRINT = 10
# 两阶段：前期＝上线铺场≥6 且低费占比 ≤50%；后期＝高攻单位≥5 且高费质量≤3（"靠中攻单位收束"）。
PHASE_EARLY_COPIES = 6
PHASE_EARLY_SHARE_MAX = 0.50
PHASE_LATE_ATTACK_COPIES = 5
PHASE_LATE_BIG_COPIES_MAX = 3
# 并列时（分数相同）的打破顺序：越靠前越"专门"。
ARCHETYPE_SPECIFICITY = {'打脸轴(剃头)': 6, '高油轴': 5, '跳费轴': 4, '控制轴': 3,
                         '组合技轴': 2, '快攻轴': 1, '中速轴': 0}
# 组合技的集中度**只有一条腿用**：模板里的 '组件集中度': 0.5（见 TEMPLATES）＋规模闸门
# COMBO_MIN_PAYOFF_COPIES / COMBO_MAX_FOOTPRINT；另一条腿是"移除收益组合"，不看集中度。
# 早先另有 CONCENTRATION_MIN=0.66／EARLY_SHARE_MIN 等一套旧阈值，已随校准作废并删除，
# 避免后来人按作废的数值改参（当前阈值以 TEMPLATES 与 PHASE_* 常量为准）。


# 子轴名 → 构筑目标里可能出现的词（用于把"目标里点名子轴"也算成缺口）。
SUB_AXIS_KEYWORDS = {
    '贴膜（相邻/群体加攻防）': ('贴膜', '增益', '相邻', '群体'),
    '走路（友方行动后收益）': ('走路', '行动收益', '机动', '行动'),
    '回手/重用部署': ('回手', '重用部署', '返回手牌', '部署收益'),
    '移除收益': ('移除收益', '离开战场', '亡计'),
    '资源压制（断水）': ('断水', '资源压制', '弃牌'),
}
# "单位离开战场"类收益的原文特征（所有者 2026-10-06 指出的关键组合）。
LEAVE_PAYOFF_PATTERNS = ('不因消灭离开战场', '离开战场时')
# 能让单位离开战场的手段（回手/移除/返回）。含"自移除发生器"：每次攻击后把自己移出战场、
# 下个友方回合回来，于是每回合都能再触发一次"单位离开战场"的收益端
# （所有者 2026-10-06 指出 He 162 蝾螈属此类：后续回合 1 费攻击就能再触发一次移除）。
LEAVE_ENABLER_PATTERNS = ('返回手牌', '返回其手牌', '移除 1 个单位', '移除1个单位',
                          '将所有敌方单位返回', '返回卡组顶', '将其返回',
                          '移除本单位', '将本单位返回手牌',
                          # 所有者 2026-10-06 给的"别4 OTK"：`别-4`「友方部署单位时，**本单位撤退**」——
                          # 撤退也是主动离场方式，漏了它就读不出"每次部署都触发一次离场收益"的循环。
                          '本单位撤退', '撤退本单位')
# 产出**部署源**的手段：把一个单位塞进场（token / 召唤 / 免费部署）。与"每次部署触发离场收益"的
# 循环件（别-4）配起来就是可重复的部署循环——这是"别4 OTK"的启动器，得单独量出来。
UNIT_DEPLOY_PATTERNS = ('加入支援阵线', '加入前线', '召唤', '部署：本回合行动花费为 0', '行动花费为 0 加入')
# 可重复的自移除：牌文写明"移出后会回来"。
REPEATABLE_SELF_REMOVAL = ('直到下个友方回合开始', '友方回合结束时，将本单位返回手牌')


def removal_payoff_combo(catalog, counts, role_of):
    """移除收益组合：把"单位离开战场"的收益端与能让单位离场的手段配对。

    例（所有者给的德日移除）：
      收益端　金泽联队：单位不因消灭离开战场时，对敌方总部造成 2 点伤害
      收益端　Do 17 Z：一回合一次，单位不因消灭离开战场时，获得 2 个指挥点，抽 1 张牌
      手段　　利奥波德（所有敌方单位返回手牌）、转变攻击、夜间攻击（移除→返回→回合结束再回手）
      发生器　He 162 蝾螈：本单位攻击后，移除本单位，**直到下个友方回合开始**——每回合 1 费攻击
              就能再离场一次（可重复）；Me 163 彗星同理（友方回合结束时将本单位返回手牌）
    判据：①至少 1 张收益端；②至少 2 张手段；③两者同时在组内。
    返回 {payoffs, enablers, demand, supply, double_trigger, repeatable}。
    """
    payoffs, enablers, double_trigger, repeatable = [], [], [], []
    for ident, card in catalog.cards.items():
        if ident not in counts:
            continue
        text = card.get('effect') or ''
        if any(pattern in text for pattern in LEAVE_PAYOFF_PATTERNS):
            payoffs.append(ident)
        if any(pattern in text for pattern in LEAVE_ENABLER_PATTERNS):
            enablers.append(ident)
            if text.count('返回') >= 2 or '回合结束时，将其返回' in text:
                double_trigger.append(ident)
            if any(pattern in text for pattern in REPEATABLE_SELF_REMOVAL):
                repeatable.append(ident)
    return {'payoffs': sorted(payoffs), 'enablers': sorted(enablers), 'double_trigger': sorted(double_trigger),
            'repeatable': sorted(repeatable),
            'demand': sum(counts[i] for i in payoffs), 'supply': sum(counts[i] for i in enablers),
            'available': bool(payoffs and len(enablers) >= 2)}


def guard_payoff_combo(catalog, counts, role_of, axes):
    """守护收益组合（第三条腿）：**守护单位本身当收益端**，另有把守护变成战力或闪击的兑现牌。

    例（所有者给的苏英弹药 `%%42|…`）：防御组件 20 张（低费守护铺场），
    收益端「皇家西肯特郡团：其他友方守护单位具有 +2 攻击力和闪击」「罗斯拉夫尔第 909 团：友方步兵具有闪击」
    「KV-1S：其他友方单位每有 1 个对战词条，其具有 +1 攻击力」。
    判据：①守护/防守组件 ≥12 副本；②存在把守护或同类单位变成战力/闪击的兑现牌；
    ③该守护轴组件足够集中（集中度 ≥0.5）。
    **闸门（宽度）**：守卫宽度 ≥18 副本且兑现牌 ≥5 副本才算"守护就是主轴"。
    代价说明：弹药苏（guard 17／兑现 4）刚好卡在门外 → 仍是中速轴（所有者口径）；
    苏英弹药（guard 20／兑现 5）进门 → 组合技轴。两者兑现牌相同（皇家西肯特郡团、罗斯拉夫尔第 909 团），
    差别只在宽度与主投入——这条阈值是从这两套的实测分界取的，只有一个样本支撑，属**脆弱阈值**。
    """
    guard = [i for i in counts if 'guard' in (catalog.cards[i].get('attributes') or [])
             or '守护' in (catalog.cards[i].get('effect') or '')]
    guard_copies = sum(counts[i] for i in guard)
    if guard_copies < 12:
        return {'available': False, 'guard_copies': guard_copies, 'payoff_copies': 0, 'payoffs': []}
    payoffs = []
    guard_types = {catalog.cards[i]['type'] for i in guard}
    type_words = {'infantry': '步兵', 'tank': '坦克', 'artillery': '炮兵',
                  'fighter': '战斗机', 'bomber': '轰炸机'}
    for ident in counts:
        text = catalog.cards[ident].get('effect') or ''
        if '守护' in text and any(word in text for word in ('攻击力', '闪击', '防御力')):
            payoffs.append(ident)   # 把守护本身变成战力（皇家西肯特郡团）
            continue
        if any(word in text for word in ('对战词条', '词条')) and '攻击力' in text:
            payoffs.append(ident)   # 词条流：守护单位普遍带词条，同样把宽度变成战力（KV-1S）
            continue
        # 给"本组守护单位所属的类型"整类发闪击：守护的低攻单位因此能打脸（罗斯拉夫尔第 909 团）
        if '闪击' in text and '友方' in text and any(
                type_words.get(unit_type, '') and type_words[unit_type] in text for unit_type in guard_types):
            payoffs.append(ident)
    payoff_copies = sum(counts[i] for i in payoffs)
    concentration = 0.0
    for axis in axes or []:
        eid = lambda row: row if isinstance(row, str) else row.get('card_id')
        members = [eid(r) for r in (axis.get('core') or []) + (axis.get('support') or [])]
        if sum(counts.get(i, 0) for i in members if i in guard) >= 5:
            payoff = sum(counts.get(eid(r), 0) for r in (axis.get('core') or []))
            source = sum(counts.get(eid(r), 0) for r in (axis.get('support') or []))
            if payoff + source:
                concentration = max(concentration, round(payoff / (payoff + source), 3))
    return {'available': bool(payoffs) and concentration >= 0.5
            and guard_copies >= GUARD_COMBO_MIN_COPIES and payoff_copies >= GUARD_COMBO_MIN_PAYOFFS,
            'guard_copies': guard_copies, 'payoff_copies': payoff_copies,
            'concentration': concentration,
            'payoffs': sorted(payoffs),
            'guard_units': sorted(guard)}


def otk_engine(catalog, counts, axes):
    """OTK 引擎标注：**不夺主标签**，只说明"这套牌有一套集中在少数牌上的终结手段"。

    扫描**整个卡组**（不只看轴的收益端——终结引擎常常自己是孤牌，比如虎王坦克没有任何"配对"）：
      ① 终结牌：牌文含"对敌方总部造成…伤害"或"获得 N 个指挥点"（回槽型）；
      ② 集中：终结牌 ≤3 张、前二占 ≥80%；
      ③ 有据可依：每张终结牌要么自身 ≥`OTK_MIN_PAYLOAD_COPIES` 副本（可重复），
         要么组内有**复制/返回类**放大件（`copiers`），要么同轴另有代码里给出的终结牌（≥2 张不再需要外援）。
    实测：日波自炸＝步兵第百四十四联队（亡计打总部，2 副本）；虎王坦克 OTK＝虎王坦克（1 副本）
    ＋第二战线（移除德国陆军、下个敌方回合结束时返回并复制）→ 复制体再次触发回槽。
    """
    copiers = [i for i in counts if any(word in (catalog.cards[i].get('effect') or '')
                                       for word in ('返回并复制', '将 1 个复制', '复制加入'))]
    axis_of = {}
    for axis in axes or []:
        eid = lambda row: row if isinstance(row, str) else row.get('card_id')
        for i in (eid(r) for r in (axis.get('core') or []) + (axis.get('support') or [])):
            if i:
                axis_of.setdefault(i, axis['name'])
    payload = []
    for ident in counts:
        text = catalog.cards[ident].get('effect') or ''
        if '一回合一次' in text:
            continue  # 每回合一次的稳态价值引擎（第 158 补给营），不是 burst 终结
        # 注意：是**指挥点**（一回合的行动预算），不是**指挥点槽**（部署上限）——虎王坦克属前者。
        # 伤害量必须够：`150 毫米榴弹炮`"友方单位部署时，对敌方总部造成 **1** 点伤害"是稳态小骚扰，
        # 不是终结牌——所有者 2026-10-06 判定该 OTK 标注为**误报**。至少 OTK_MIN_HQ_DAMAGE 才算 burst。
        hq_hits = [int(n) for n in re.findall(r'对敌方总部造成 *(\d+) *点伤害', text)]
        if hq_hits and max(hq_hits) >= OTK_MIN_HQ_DAMAGE:
            payload.append(ident)
            continue
        if '对敌方总部造成' in text and not hq_hits:
            # 没有固定数字的写法（如"等同于…"缩放）按缩放型处理，留到下面统一判断。
            if re.search(r'等同于|每有|每张', text):
                payload.append(ident)
                continue
        # 回槽型要有**量级**：单次固定 ≥4，或按数量缩放（"每有 1 个…"）。
        # 实测"亡计：获得 3 个指挥点"（步兵第 55 团）量级不够，会把中速牌组误标 OTK。
        # 注意必须排除"指挥点槽"（第 15 工兵营"每有 1 个单位获得 1 个指挥点槽"曾被误判）。
        fixed = [int(n) for n in re.findall(r'获得 *(\d+) *个指挥点(?!槽)', text)]
        scaling = bool(re.search(r'每有[^。]{0,30}个指挥点(?!槽)', text))
        if scaling or (fixed and max(fixed) >= OTK_MIN_KREDIT_BURST):
            payload.append(ident)
    if not payload or len(payload) > OTK_MAX_PAYOFF_CARDS:
        return {'available': False, 'payoff_cards': [], 'axis': None, 'concentration': 0.0, 'copies': 0}
    copies = sum(counts[i] for i in payload)
    top2 = sum(sorted((counts[i] for i in payload), reverse=True)[:2])
    focus = round(top2 / copies, 3) if copies else 0.0
    if focus < 0.8:
        return {'available': False, 'payoff_cards': [], 'axis': None, 'concentration': focus, 'copies': copies}
    # 有据可依：①多张终结牌本身够；②单张终结牌必须有**复制/返回类**放大件，且是"每有 1 个…"的
    # 缩放型（虎王坦克：每有 1 个友方德国单位获得 2 个指挥点 ＋ 第二战线复制 → 可重复）；
    # 单张固定值回槽（北方铁矿 3 点、德意志帝国银行 5 点）不是可重复的斩杀引擎。
    scaled = [i for i in payload if '每有' in (catalog.cards[i].get('effect') or '')]
    # 有据可依。所有者 2026-10-06 判定"德意控制被标 OTK"是**误报**：150 毫米榴弹炮（1 点/部署）与
    # KM 提尔皮茨号（一次性 4 点）各自成牌、互不配套。所以"≥2 张终结牌"这一条必须加上
    # **它们同属一条轴**（真有组合），否则两张互不相干的打总部牌就会凑成假引擎。
    shared_axis = {}
    for ident in payload:
        name = axis_of.get(ident)
        if name:
            shared_axis.setdefault(name, []).append(ident)
    same_axis_payloads = [ids for ids in shared_axis.values() if len(ids) >= 2]
    grounded = (bool(same_axis_payloads)
                or (bool(copiers) and bool(scaled))
                or (len({axis_of.get(i) for i in payload if axis_of.get(i)}) >= 1
                    and copies >= OTK_MIN_PAYLOAD_COPIES and len(payload) >= 1 and bool(scaled)))
    if not grounded:
        return {'available': False, 'payoff_cards': [], 'axis': None, 'concentration': focus, 'copies': copies}
    axis_names = {axis_of.get(i) for i in payload if axis_of.get(i)}
    # 专用程度：终结牌 ≥2 张，或复制件 ≥2 副本（虎王 OTK 的第二战线是 2 张；德苏老兵只有 1 张）。
    copier_copies = sum(counts[i] for i in copiers)
    dedicated = len(payload) >= 2 or copier_copies >= 2
    return {'available': True, 'axis': '／'.join(sorted(axis_names)) if axis_names else None,
            'concentration': focus, 'copies': copies, 'dedicated': dedicated,
            'payoff_cards': [catalog.cards[i]['name'] for i in payload],
            'copiers': [catalog.cards[i]['name'] for i in copiers],
            'copier_copies': copier_copies,
            'needs_copier': all(counts.get(i, 0) < OTK_MIN_PAYLOAD_COPIES for i in payload)}


def _with_names(catalog, combo):
    """给 removal_combo 补可读卡名：前后端都能直接用（ID 保留给程序，*_names 给显示）。"""
    if not combo:
        return combo
    enriched = dict(combo)
    for key in ('payoffs', 'enablers', 'repeatable', 'double_trigger'):
        enriched[key + '_names'] = [catalog.cards[i]['name'] for i in combo.get(key) or [] if i in catalog.cards]
    return enriched


def card_sub_axes(catalog, ident):
    """单张卡属于哪些子轴（与 sub_axes 同一套判据，避免两处漂移）。"""
    card = catalog.cards.get(ident) or {}
    text = card.get('effect') or ''
    labels = []
    adjacency = '相邻' in text
    unit_buff = any(marker in text for marker in ('获得 +', '具有 +', '获得+', '具有+'))
    # 所有者 2026-10-06：贴膜与角色表 buff 九成重叠（buff 349／子轴 319，仅 buff 66／仅子轴 36），
    # **并入 buff、不再单列**。保留"贴膜"这个来源标注，便于检索与历史对照。
    if adjacency or (unit_buff and '总部' not in text and '指挥点槽' not in text):
        labels.append('buff（含原"贴膜"：相邻/群体加攻防）')
    if re.search(r'(?:友方单位|友方德国单位|本单位|友军)[^。]{0,8}行动(?:后|时)'
                 r'|行动(?:后|时)[^。]{0,10}(?:获得|具有|抽|升为)'
                 r'|移动并攻击|行动花费为 0|额外行动', text):
        labels.append('走路（友方行动后收益）')
    if any(p in text for p in ('返回手牌', '将 1 个单位返回', '将 1 个友方单位返回')):
        labels.append('回手/重用部署')
    if any(p in text for p in LEAVE_PAYOFF_PATTERNS):
        labels.append('移除收益')
    # 卡组污染（所有者 2026-10-06 要求新增）：往**对手卡组**里塞牌，改变对手抽到什么。
    if re.search(r'(?:加入|洗入|置于)[^。]{0,12}敌方卡组|敌方卡组[^。]{0,8}(?:加入|洗入|置于)', text):
        labels.append('卡组污染（往对手卡组塞牌）')
    return labels


def sub_axis_gaps(catalog, counts, role_of):
    """子轴里的**薄弱项**：已有该子轴、但投入明显少于最强子轴。

    供构筑/换卡排序当软加分用（所有者 2026-10-06 要求"子轴参与"）：补已有子轴的缺口
    比另起一条新线更省卡位，所以只奖励"补已有但薄弱的子轴"，不奖励引入全新流派。
    返回 {label: {'copies': n, 'weakest': bool}}；只有 ≥2 条子轴时才有"薄弱"之分。
    """
    present = sub_axes(catalog, counts, role_of)
    return present


def classify_stray(catalog, ident, role_of):
    """散件归类：**单张就能用**的牌按功能归类，并说明"为什么没归轴、什么条件下才有价值"。

    与轴的分工（所有者 2026-10-06 要求把散件理解提升到与轴相当）：
      轴／子轴说的是**关系**（谁提供条件、谁兑现、条件是什么）；散件说的是**功能**（它自己就能完成什么）。
    一个卡位要么进轴（有关系可写），要么进散件（有功能可写）——不允许只留一个名字。
    """
    card = catalog.cards.get(ident) or {}
    text = card.get('effect') or ''
    facts = catalog.official_details(ident)
    role = set(role_of.get(ident, ()))
    cost = facts['cost'] if type(facts['cost']) is int else None
    attack = facts['attack'] if type(facts['attack']) is int else None
    labels = card_sub_axes(catalog, ident)

    def row(bucket, why, when):
        return {'card_id': ident, 'name': card.get('name'), 'bucket': bucket,
                'why_not_axis': why, 'when_valuable': when,
                'sub_axes': labels, 'effect': text[:120]}

    if labels:
        return row('已属子轴', '子轴已把这张牌算进去（它是有配对方向的，不该留在散件里）',
                   '见子轴说明；此处列出便于核对读数是否准确')
    # 空牌文/纯关键词牌（"钳击：伏击"、无效果文本）＝只有身材或关键词，无文字职责可归类。
    if not text.strip() or re.fullmatch(r'[\s。；，、]*', text):
        return row('纯身材件', '没有效果文本，只有花费与身材（或仅有关键词标记），写不出配对或功能',
                   '按曲线与交换需要选；价值完全取决于费用身材比')
    # 老兵/晋升件：靠"升为老兵"改变形态，收益来自形态转换而不是配对。
    if re.search(r'升为老兵|老兵形态', text):
        return row('老兵/晋升件', '收益来自形态转换（官方 BecomesVeteran 关联），不是与某张牌的配对',
                   '需要能促成晋升的条件（攻击消灭、部署坦克等）；条件不满足就是普通身材')
    # 纯关键词牌：整段只由关键词与触发条件组成（钳击／伏击／烟幕／闪击／守护…）。
    if re.fullmatch(r'[\s。；，、]*(?:钳击|伏击|烟幕|闪击|守护|冲击|奋战|重甲|隐蔽|情报|老兵|动员|山地|羁绊|缴获|抑制|天气预报)'
                    r'(?:[：:][\s。；，、]*(?:钳击|伏击|烟幕|闪击|守护|冲击|奋战|重甲|隐蔽|情报|老兵|动员|山地|羁绊|缴获|抑制|天气预报))*[\s。；，、]*',
                    text):
        return row('纯关键词件', '整段只有关键词（或"钳击：另一关键词"），没有条件化收益可写',
                   '关键词本身决定用法：如"钳击：伏击"需要与相邻单位配合才能触发')
    if role & {'draw', 'generation'} or re.search(r'抽 *\d+ *张', text):
        return row('补牌续航件', '只提供手牌周转，不改变场面，写不出"来源→收益"的配对',
                   '手牌打空、需要找关键牌的回合；空手牌组里靠它续上')
    # 纯解场：只要带 removal（含条件性消灭，如"猛袭：消灭 1 个步兵，若…失去 1 个指挥点槽"）就算。
    if 'removal' in role:
        return row('纯解场件', '单张对单个目标起作用，不需要搭档，因此没有配对关系可写',
                   '对手站住关键单位时；解场不足的牌组优先补这类')
    if re.search(r'对(?:所有)?敌方(?:单位|目标)?[^。]{0,12}造成|对敌方总部造成|对其总部造成|随机分配', text):
        return row('直伤/清场件', '伤害按局面结算，不需要与某张牌配合，配对表里查不到它',
                   '对手铺开时（群体伤害）或对手总部可点时（直伤）；己方铺场反而被同类效果拖累')
    if 'buff' in role or ('获得 +' in text and '总部' not in text):
        return row('群体/单体增益件', '增益对象是"场上的单位"而不是特定某张牌，所以进不了配对轴',
                   '场上已有若干单位时收益最大；空场时是死牌，需先解决铺场')
    if role & {'ramp', 'generation'}:
        return row('资源/复制件', '改变资源或复制卡牌，收益与对局长度相关，不绑定某一张搭档',
                   '长局、需要提前上高费或需要第二张关键牌时')
    if any(word in text for word in ('受到的伤害 -', '造成的伤害 -', '无法被', '被反制')) or card.get('type') == 'countermeasure':
        return row('防守技术件', '作用是"减伤/防住",不产生场面收益，因此不构成获益路径',
                   '对手打法明确时（直伤、空军、大单位）；对手换成别的路线就是废卡位')
    if cost is not None and cost >= 6 and not (role & {'draw', 'buff'}):
        return row('高费终结/清场件', '费用高、按局面使用，不依赖某个特定来源',
                   '中后期一次性翻盘；前期抽到基本是废牌，需要跳费或补牌支撑')
    # 阈值/条件件：条件由局面（槽数/手牌位置/阵线/本局累计）决定，而不是与某张牌的固定配对。
    if any(word in text for word in ('若不大于', '不大于', '若上回合', '若前线', '若从手中最左侧', '若敌方',
                                     '若友方先手', '抉择', '每有', '每回合', '本局对战', '一回合一次',
                                     '当本单位', '本单位攻击后', '攻击时', '被消灭时', '离开战场',
                                     '具有闪击', '获得闪击', '等同于',
                                     # 池级覆盖补充：触发型/条件型措辞（行动后、部署时、揭示、钳击、+1+1 等）
                                     '行动后', '部署：', '部署时', '揭示', '钳击', '亡计', '受到伤害',
                                     '被压制', '无法', '当友方', '友方回合', '敌方回合', '若')):
        return row('阈值/条件件', '条件由**局面**决定（手牌位置、阵线、槽数、本局累计），不是与某张牌的固定配对',
                   '满足条件时超值、否则接近白板；构筑时按"能不能稳定满足条件"取舍')
    if cost is not None and attack is not None and attack >= 4:
        return row('单卡身材价值件', '靠身材换资源，不需要搭档或条件',
                   '需要站场与交换时；被解掉就是亏节奏')
    if cost is not None and cost >= 4:
        return row('中费功能件', '费用处于中段、按局面使用，未与其他卡形成固定配对',
                   '按对局补位；不构成主轴，也不能当核心依赖')
    # 兜底：牌文是"触发条件＋数值"或固定姿态（如"对前线单位造成双倍伤害""同一回合移动并攻击"），
    # 单张就能生效、但没有可写进配对表的来源→收益关系。留这一桶是为了不再输出"待核查"占位。
    if text.strip():
        return row('触发/姿态件', '效果按事件或固定姿态生效（触发条件＋数值），没有与特定卡牌的配对关系',
                   '按对局事件出现频率判断价值；触发条件不出现时该卡位基本无收益')
    return row('独立单卡', '既没有配对关系、也没有可归类的功能标签，需要人工补录职责',
               '待核查：请确认它的职责（解场/铺牌/保命/斩杀）与入场时机')


def engine_verify(catalog, counts):
    """机制级引擎核验（所有者 2026-10-06 亲口描述的"别4 OTK"）。

    这不是完整对局模拟器，而是把所有者描述的三步机制拆成**可核查的前提与算术**：
      ① `监视`"选择 1 张手牌。将其转换为 1 个单位"——把手牌变成单位，用来凑出**多张**别-4；
      ② `别-4`"友方单位具有 -2 花费"——**在场上**的别-4 给后续部署减费，所以第 2 张 1 费、
         第 3 张 0 费（3-2-2）；
      ③ `背水一战`"使 1 个单位获得：无法撤退或被抑制"——贴住其中 1 张别-4 让它**不被自己的触发撤走**，
         于是后续部署触发的撤退只能回手另一张 → 两张别-4 可以反复互放，不必重新付 3 费；
      ④ `金泽联队`"单位不因消灭离开战场时，对敌方总部造成 2 点伤害"——每次撤退离场都扣 2 血。
    返回前提是否齐备、减费后各张的实际花费、可重复性，以及**时序（来自所有者口述，待实测）**。
    """
    def find(pred):
        return [i for i in counts if pred(catalog.cards[i].get('effect') or '')]

    reducers = find(lambda t: re.search(r'友方单位具有 *-\d+ *花费', t))
    self_removers = find(lambda t: '友方部署单位时' in t and re.search(r'本单位撤退|本单位返回手牌', t))
    returners = find(lambda t: '返回手牌' in t or '本单位撤退' in t)
    protectors = find(lambda t: '无法撤退' in t or '不可撤退' in t)
    # 监视的原文是「选择 1 张手牌。将其转换为 1 个单位」——句号分隔，所以不能要求“转换”紧跟在手牌后。
    transformers = find(lambda t: '选择' in t and '手牌' in t and '转换' in t)
    leave_payoffs = find(lambda t: any(pat in t for pat in LEAVE_PAYOFF_PATTERNS))
    reductions = []
    for ident in reducers:
        reductions += [int(n) for n in re.findall(r'友方单位具有 *-(\d+) *花费',
                                                  catalog.cards[ident].get('effect') or '')]
    cap = max(reductions) if reductions else 0
    base = 3
    for ident in reducers:
        if catalog.cards[ident]['type'] == 'fighter':
            base = catalog.cards[ident]['cost'] or 0
    copies_needed = 3
    costs = [max(0, base - cap * k) for k in range(copies_needed)]
    # 稳态成本（所有者 2026-10-06 修正）：铺垫完成后**场上有 2 张减费件**，此后每张都是 0 费。
    # 我原先把"第 2 张 1 费"当成了每轮成本，因此错算出"一回合约 9 次"的上限——实际是**无限循环**。
    steady_cost = max(0, base - cap * (copies_needed - 1))
    setup_cost = sum(costs)
    # 每轮伤害：一轮＝两张循环件各撤退一次；离场收益件的数值从牌文读取（金泽联队＝2）。
    per_leave = 0
    for ident in leave_payoffs:
        per_leave = max(per_leave,
                        max([int(n) for n in re.findall(r'对敌方总部造成 *(\d+) *点伤害',
                                                        catalog.cards[ident].get('effect') or '')] or [0]))
    per_iteration = per_leave * 2
    prerequisites = {
        '减费件': [catalog.cards[i]['name'] for i in reducers],
        '自撤退件': [catalog.cards[i]['name'] for i in self_removers],
        '可返回手牌': [catalog.cards[i]['name'] for i in returners],
        '防撤退保护': [catalog.cards[i]['name'] for i in protectors],
        '手牌转单位': [catalog.cards[i]['name'] for i in transformers],
        '离场收益': [catalog.cards[i]['name'] for i in leave_payoffs],
    }
    missing = [key for key, value in prerequisites.items() if not value]
    available = not missing
    sequence = []
    if available:
        name = catalog.cards[reducers[0]]['name']
        sequence = [
            '① 监视把手牌转成单位，凑出 %d 张%s' % (copies_needed, name),
            '② 先下第 1 张（%d 费，场上无同名件时无减费）' % costs[0],
            '③ 背水一战贴住第 1 张，使其"无法撤退"——它不再被自己的触发撤走',
            '④ 下第 2 张：场上已有 1 张，费用 %d - %d = %d' % (base, cap, costs[1]),
            '⑤ 下第 3 张：场上已有 2 张，费用 %d - 2×%d = %d' % (base, cap, costs[2]),
            '⑥ 第 3 张的触发撤退只能回手第 2 张 → 第 2 张再次可下（此时场上仍是两张减费件，费用 %d），如此反复'
            % steady_cost,
            '⑦ 每次撤退都由离场收益件扣 2 点总部伤害',
            '⑧ 稳态：场上是两张减费件，第 2、3 张轮流回手 → 每轮都是 %d 费，**单回合次数不受指挥点限制**'
            % steady_cost,
        ]
    return {'available': available, 'missing': missing, 'prerequisites': prerequisites,
            'base_cost': base, 'reduction_cap': cap, 'deploy_costs': costs,
            'setup_cost': setup_cost, 'steady_cost': steady_cost,
            'unbounded_within_turn': bool(available and steady_cost == 0),
            'damage_per_leave': per_leave, 'damage_per_iteration': per_iteration,
            'one_turn_damage': ('不受指挥点限制：每轮 %d 次离场 × %d 点＝%d 点，次数只受回合时限约束'
                                % (2, per_leave, per_iteration)) if (available and steady_cost == 0)
                               else ('稳态不成立（每轮还需 %d 费），一回合能循环几次取决于指挥点'
                                     % steady_cost),
            'copies_needed': copies_needed, 'sequence': sequence,
            'verdict': ('前提齐备：铺垫 %s 费（%s）后进入 **%d 费稳态**——循环可在一回合内反复进行，'
                        '次数只受回合时限约束，**不受指挥点限制**'
                        % (setup_cost, '→'.join(str(c) for c in costs), steady_cost)) if available
                       else '缺少前提：%s' % '、'.join(missing),
            'scope': '机制级核验：核对牌文前提与减费算术，**不模拟完整对局**（场位与对手干扰未验证）；'
                     '时序按所有者口述记录；"无限"指不受指挥点限制，实际次数受回合时限约束',
            'source': '所有者 2026-10-06 口述；牌文已逐条核对（监视／别-4／背水一战／金泽联队）'}


def one_turn_budget(catalog, counts, otk, loop):
    """一回合可行性（所有者 2026-10-06 质疑："你是否考虑了 OTK 的一回合要求（指挥点限制）"）。

    原判据只看"终结牌是否存在＋是否集中"，**完全不看能不能在一回合内打完**——这是实质缺口。
    这里给出可核查的预算表，而不是下"是 OTK/不是 OTK"的结论：
      ① `cp_per_turn=12`（一回合指挥点上限）；
      ② 终结牌与循环件的**启动成本**（要在同一回合付清）；
      ③ 一回合能额外拿到的指挥点：固定值（`一回合一次` 的每回合只算一次）与"每有 N 个…"的
         **缩放型**（标为可重复，但明确"场上有多少单位未定，不能当成无限"）；
      ④ 指挥点槽（部署上限）来源；
      ⑤ `fits_one_turn`：仅当"启动成本 ≤ 12 ＋ 可重复来源存在"时才为 True（保守：不算缩放能滚多大）。
    不承诺斩杀线，也不声称胜率；缩放型"滚不滚得起来"取决于实际场面。
    """
    CP_PER_TURN = 12
    costs, cp_fixed, cp_repeat, cp_scaling, slots = [], 0, [], [], 0
    for ident in counts:
        text = catalog.cards[ident].get('effect') or ''
        name = catalog.cards[ident]['name']
        fixed = [int(n) for n in re.findall(r'获得 *(\d+) *个指挥点(?!槽)', text)]
        scaling = bool(re.search(r'每有[^。]{0,30}个指挥点(?!槽)', text))
        once = '一回合一次' in text
        slot_gain = [int(n) for n in re.findall(r'获得 *(\d+) *个指挥点槽', text)]
        if fixed:
            if once:
                cp_fixed += max(fixed)
            else:
                cp_repeat.append({'card': name, 'per': max(fixed)})
        if scaling:
            cp_scaling.append(name)
        if slot_gain:
            slots += max(slot_gain) * counts[ident]
    # 如果这套牌有"机制级引擎核验"（多张同名件互放，如别4 OTK 的 3 张），启动成本必须按
    # **引擎实际需要的张数**算，而不是只算 1 张——别4 OTK 真实启动＝3+1+0＝4（3 张别-4）。
    engine = engine_verify(catalog, counts)
    for ident in counts:
        name = catalog.cards[ident]['name']
        if ident in (otk.get('payoff_cards_ids') or []) or name in (otk.get('payoff_cards') or []):
            costs.append({'card': name, 'role': '终结牌', 'cost': catalog.cards[ident]['cost']})
        if name in (loop.get('triggers') or []):
            copies = engine.get('copies_needed') or 1
            engine_cost = engine.get('deploy_costs') or []
            total = sum(engine_cost[:copies]) if engine.get('available') else (catalog.cards[ident]['cost'] or 0)
            costs.append({'card': name, 'role': '循环件（需 %d 张，实际费用 %s）'
                                                % (copies, '→'.join(str(c) for c in engine_cost[:copies]) or '—'),
                          'cost': total})
    start_cost = sum(row['cost'] or 0 for row in costs)
    repeatable = bool(cp_repeat or cp_scaling)
    fits = start_cost <= CP_PER_TURN and (start_cost < CP_PER_TURN or repeatable or slots > 0)
    # 机制级引擎进入 0 费稳态时，"能不能在一回合内打完"这个问题的答案是"不受指挥点限制"——
    # 必须把这一点显式写出来，否则读表的人会以为还受 12 点约束（我第一版就是这么错的）。
    steady = (engine.get('steady_cost') if engine.get('available') else None)
    unbounded = bool(engine.get('unbounded_within_turn'))
    return {'cp_per_turn': CP_PER_TURN, 'start_cost': start_cost, 'costs': costs,
            'steady_cost': steady, 'unbounded_within_turn': unbounded,
            'cp_fixed_this_turn': cp_fixed, 'cp_repeatable': cp_repeat, 'cp_scaling': cp_scaling,
            'cp_slots': slots, 'repeatable_source': repeatable, 'fits_one_turn': bool(fits),
            'verdict': (('铺垫 %d 费后进入 0 费稳态：一回合次数**不受指挥点限制**（只受回合时限）'
                         % start_cost) if unbounded else
                        ('启动成本 %d ≤ 一回合上限 %d，且有一回合内可重复的指挥点来源'
                         % (start_cost, CP_PER_TURN)) if (start_cost <= CP_PER_TURN and repeatable) else
                        ('启动成本 %d ≤ 一回合上限 %d，但一回合内没有可重复来源，只够付一次'
                         % (start_cost, CP_PER_TURN)) if start_cost <= CP_PER_TURN else
                        ('启动成本 %d **超出一回合上限 %d**：至少需要两回合铺垫'
                         % (start_cost, CP_PER_TURN))),
            'scope': '预算表：指挥点上限 12／启动成本／可重复来源。缩放型来源标为可重复但**不承诺**'
                     '它能滚到多大（取决于实际场面）；本层不下"是/不是 OTK"的结论，也不声称胜率'}


def deployment_loop(catalog, counts, axes=None):
    """部署循环引擎（所有者 2026-10-06 给的"别4 OTK"）：

    牌文 A：每次**友方部署单位**时触发收益（`别-4`"友方部署单位时，本单位撤退"＋`金泽联队`
            "单位不因消灭离开战场时，对敌方总部造成 2 点伤害"）。
    牌文 B：**产出部署源**的手段（`监视`"将 1 张手牌转换为 1 个单位"、`海军步兵第 3 旅`
            "将 1 个轻步兵加入支援阵线"、`机动防御`"将 2 个 T-70 加入支援阵线"）。
    两者并存时，只要 A 的离场是可重复的（每次部署都撤退/回手），就能反复触发收益——这才是
    这套牌"以一回合多次部署收束"的真实引擎。它与 `removal_payoff_combo`（把单位**移除**换收益）
    是**相反方向**：这里离场的是循环件自己，收益来自"它又回来了"。
    """
    deploy_triggers, enablers, repeatable = [], [], []
    for ident in counts:
        text = catalog.cards[ident].get('effect') or ''
        if any(word in text for word in ('友方部署单位时', '友方单位部署时', '友方部署时',
                                         '友方单位部署或加入', '部署或加入后')):
            if re.search(r'本单位(?:撤退|返回手牌)|将其?返回|移除本单位', text) or \
                    any(word in text for word in LEAVE_PAYOFF_PATTERNS):
                deploy_triggers.append(ident)
        if any(pattern in text for pattern in UNIT_DEPLOY_PATTERNS):
            enablers.append(ident)
        if any(pattern in text for pattern in LEAVE_ENABLER_PATTERNS) and \
                re.search(r'友方部署单位时|友方单位部署时|友方部署时', text):
            repeatable.append(ident)
    demand = sum(counts[i] for i in enablers)
    supply = sum(counts[i] for i in deploy_triggers)
    available = bool(deploy_triggers) and demand >= DEPLOY_LOOP_MIN_SOURCES
    return {'available': available,
            'triggers': [catalog.cards[i]['name'] for i in deploy_triggers],
            'enablers': [catalog.cards[i]['name'] for i in enablers],
            'repeatable': [catalog.cards[i]['name'] for i in repeatable],
            'demand': demand, 'supply': supply,
            'relation': '每次部署触发离场收益；收益端与产出部署源同轴',
            'scope': '标出可重复的部署循环；是否真能无限循环取决于减费与手上资源，本层不承诺无限',
            'uncharged': False}


def sub_axes(catalog, counts, role_of):
    """卡组里**已经存在**但没被虚轴主标签覆盖的打法线索（所有者 2026-10-06 要求）。

    同时给出 `weakest`（副本数 ≤ 最强子轴一半）：界面与排序都用同一个函数，
    避免"只有 sub_axis_gaps 里才有薄弱标记、classify 输出里没有"的两套读数。

    例：德芬车主标签是快攻轴，但它同时有
      buff（含原"贴膜"）：Sd KFz 222「相邻陆军具有 +1 攻击力」、装甲楔形阵、古德里安、洛塔组织、闪电战
      走路：第 30 步兵团（"友方德国单位行动后，本单位获得 -1 行动花费"）、第 3 装甲掷弹兵团（同条件 +1+1）
    这些是**轴级线索**，不是原型，所以单列成子轴，避免"只给一个主标签"掩盖卡组的实际打法。
    """
    groups = {  # 判据本体在 card_sub_axes（单卡），这里只说明每条的判据来源，避免两处漂移
        'buff（含原"贴膜"：相邻/群体加攻防）': '牌文含"相邻"，或让单位自身/友方单位获得攻防（给总部/指挥点槽的不算）',
        '走路（友方行动后收益）': '牌文含"…行动后/行动时获得"、"移动并攻击"、"行动花费为 0"、"额外行动"',
        '回手/重用部署': '牌文含"返回手牌/将 1 个单位返回"',
        '移除收益': '牌文含"不因消灭离开战场/离开战场时"',
        '卡组污染（往对手卡组塞牌）': '牌文含"加入/洗入敌方卡组"',
        '资源压制（断水）': '角色表 denial',
    }
    result = {}
    for ident in counts:
        labels = card_sub_axes(catalog, ident)
        if 'denial' in role_of.get(ident, ()) and '资源压制（断水）' not in labels:
            labels.append('资源压制（断水）')
        for label in labels:
            info = result.setdefault(label, {'cards': [], 'copies': 0, 'count': 0})
            info['cards'].append(catalog.cards[ident]['name'])
            info['copies'] += counts[ident]
            info['count'] += 1
    # 薄弱标记与 sub_axis_gaps 用同一条规则（副本数 ≤ 最强子轴一半），两处读数一致。
    if len(result) >= 2:
        strongest = max(info['copies'] for info in result.values())
        for info in result.values():
            info['weakest'] = info['copies'] * 2 <= strongest
    return result


def measure(catalog, deck, role_of=None, axes=None, must_concentration=0.5):
    """把一副牌量成虚轴分量；每项都保留证据卡，避免只给数字。

    `role_of` 可传入调用方已算好的角色表（键为 card_id）；不传时用**卡池原始字段**计算，
    不能用 `official_details`——后者把牌文放在 `text` 而不是 `effect`，会让角色表全空。
    """
    counts = Counter({e['card_id']: e['count'] for e in deck['cards']})
    facts = {i: catalog.official_details(i) for i in counts}
    if role_of is None:
        from understanding import _roles
        cards = {i: {**catalog.cards[i], 'count': n} for i, n in counts.items()}
        role_of = _roles(cards)
    copies = lambda ids: sum(counts[i] for i in sorted(set(ids)))
    ids = lambda pred: [i for i in counts if pred(i)]
    units = [i for i in counts if facts[i]['type'] in UNIT_TYPES]
    cheap = [i for i in units if type(facts[i]['cost']) is int and facts[i]['cost'] <= 2]
    mid = [i for i in units if type(facts[i]['cost']) is int and 3 <= facts[i]['cost'] <= 4]
    big = [i for i in units if type(facts[i]['cost']) is int and facts[i]['cost'] >= 5]
    weak = [i for i in units if type(facts[i]['attack']) is int and facts[i]['attack'] <= 2]
    strong = [i for i in units if type(facts[i]['attack']) is int and facts[i]['attack'] >= 4]
    removal = ids(lambda i: 'removal' in role_of.get(i, []))
    denial = ids(lambda i: 'denial' in role_of.get(i, []))
    sustain = ids(lambda i: 'draw' in role_of.get(i, []) or 'generation' in role_of.get(i, []))
    ramp = ids(lambda i: 'ramp' in role_of.get(i, []))
    buff = ids(lambda i: 'buff' in role_of.get(i, []))
    guard = [i for i in counts if 'guard' in (catalog.cards[i].get('attributes') or [])
             or '守护' in (catalog.cards[i].get('effect') or '')]
    # 打脸轴：指向敌方总部的伤害。牌文有多种写法——"对敌方总部造成"、"对其总部造成"、
    # "使敌方总部受到"；只认第一种会漏掉日德剃头的主力（新发田联队/宇都宫联队"敌方使用指令时，
    # 对其总部造成 N 点伤害"），实测总部伤害 3/直伤牌 2 而非正确的 10/4。
    hq = ids(lambda i: re.search(r'(?:对|使)(?:敌方|其|对方)?总部(?:造成|受到)',
                                 catalog.cards[i].get('effect') or ''))
    # 返场能力（所有者 2026-10-06 对德芬车的判断）：靠坦克出伤、但**没有前线**时，坦克打不到敌方总部，
    # 被清场后很难返场。两个量：①坦克/炮兵在单位副本里的占比；②"移至前线时/位于前线时"这类**前线收益**。
    tank_ids = [i for i in units if facts[i]['type'] in ('tank', 'artillery')]
    # 只认"**位于**前线时才有收益"的写法。`前线.{0,6}(?:获得|具有)` 会把 `闪电战`"使前线所有友方单位
    # 获得 +3 攻击力"（给前线的增益，不是返场能力）误算进来——所有者明确说德芬车没有前线。
    frontline_payoff = ids(lambda i: re.search(r'移至前线时|位于前线时|在前线时|占据前线时|若本单位在前线',
                                               catalog.cards[i].get('effect') or ''))
    # 剃头＝空军打脸：飞机直接攻击敌方总部，所以打脸轴要看空军构成（实测日德剃头空军 14 副本、8 张≥4攻）。
    air = [i for i in units if facts[i]['type'] in ('fighter', 'bomber')]
    air_strong = [i for i in air if type(facts[i]['attack']) is int and facts[i]['attack'] >= 4]
    # 打脸轴：指向敌方总部的伤害副本数 + 直伤类牌张数（前者算副本，后者算张数）。
    burn_copies = copies(hq)
    oil_cards = ids(lambda i: re.search(r'行动花费|行动费', catalog.cards[i].get('effect') or ''))
    pairs = 0
    combo_cards = []
    oil_pairs = 0
    concentration = 0.0
    payoff_focus = 0.0
    combo_score_metric = 0.0
    combo_concentration_ok = False
    payoff_card_count = 0
    combo_axis_name = None
    evidence_ids_for_focus = []
    if axes:
        for axis in axes:
            eid = lambda row: row if isinstance(row, str) else row.get('card_id')
            members = [eid(row) for row in (axis.get('core') or []) + (axis.get('support') or [])]
            pairs = max(pairs, axis.get('pair_count') or 0)
            if '高油' in axis['name']:
                oil_pairs = max(oil_pairs, axis.get('pair_count') or 0)
            combo_cards.extend(i for i in members if i)
            payoff_ids = [i for i in (eid(r) for r in (axis.get('core') or [])) if i]
            source_ids = [i for i in (eid(r) for r in (axis.get('support') or [])) if i]
            payoff = copies(payoff_ids)
            source = copies(source_ids)
            if payoff + source:
                concentration = max(concentration, round(payoff / (payoff + source), 3))
            if payoff:
                # 收益端是否集中在少数牌上（前两张占全部收益端的比例）。
                top2 = sum(sorted((counts[i] for i in payoff_ids), reverse=True)[:2])
                focus = round(top2 / payoff, 3)
                axis_concentration = round(payoff / (payoff + source), 3)
                metric = round(focus * axis_concentration, 3)
                # "组件集中度"这条腿的定义就是**收益端是少数几张固定牌**：
                #   德日移除 回手轴收益端 7 张、聚焦 0.40（它另有独立的移除收益腿）
                #   德法控制 回手轴收益端 8 张、聚焦 0.40 —— 两套数值完全相同，光靠加权阈值分不开，
                #   必须用"收益端卡数"这个离散判据；德美大跳 跳费轴收益端 2 张、聚焦 1.00，
                #   但整轴集中度只有 0.125，同样要卡住。
                if len(payoff_ids) <= COMBO_MAX_PAYOFF_CARDS and focus >= PAYOFF_FOCUS_MIN \
                        and axis_concentration >= must_concentration \
                        and payoff + source <= COMBO_MAX_FOOTPRINT:
                    combo_concentration_ok = True
                if metric > combo_score_metric:
                    combo_score_metric = metric
                    payoff_focus = focus
                    payoff_card_count = len(payoff_ids)
                    combo_axis_name = axis['name']
                    evidence_ids_for_focus = payoff_ids
    values = {
        '上线铺场': copies(cheap), '中费站场': copies(mid), '高费质量': copies(big),
        '高攻单位': copies(strong), '低攻单位': copies(weak), '解场能力': copies(removal),
        '资源压制': copies(denial), '补牌与生成': copies(sustain), '跳费': copies(ramp),
        '增益贴膜': copies(buff), '防守组件': copies(guard), '总部伤害': copies(hq),
        '配对组件': pairs, '组件集中度': concentration, '收益端集中度': payoff_focus,
        '组合技强度指标': combo_score_metric, '收益端卡数': payoff_card_count,
        '直伤牌数': len(hq), '高油轴配对': oil_pairs, '行动费牌': copies(oil_cards),
        '空军副本': copies(air), '空军高攻': copies(air_strong),
        '坦克副本': copies(tank_ids), '前线收益': copies(frontline_payoff),
        # 坦克/炮兵在**单位副本**里的占比：德芬车 52%（其余卡组 ≤33%）——这是"靠坦克出伤"的可量判据。
        '坦克占比': round(copies(tank_ids) / copies(units), 3) if copies(units) else 0.0,
    }
    values['走路收益副本'] = sum(
        info['copies'] for label, info in (sub_axes(catalog, dict(counts), role_of) or {}).items()
        if label.startswith('走路'))
    evidence = {
        '上线铺场': cheap, '中费站场': mid, '高费质量': big, '高攻单位': strong, '低攻单位': weak,
        '解场能力': removal, '资源压制': denial, '补牌与生成': sustain, '跳费': ramp,
        '增益贴膜': buff, '防守组件': guard, '总部伤害': hq,
        '配对组件': sorted(set(combo_cards)),
        # 收益端集中度取的是"最聚焦那条轴"的收益端，用它的收益端牌当证据。
        '收益端集中度': sorted(set(evidence_ids_for_focus)),
    }
    unit_copies = copies(units) or 1
    removal_combo = removal_payoff_combo(catalog, counts, role_of)
    guard_combo = guard_payoff_combo(catalog, counts, role_of, axes)
    return {'values': values, 'evidence': evidence, 'units': units,
            'unit_copies': copies(units),
            'early_share': round(copies(cheap) / unit_copies, 3),
            'late_share': round(copies(big) / unit_copies, 3),
            'removal_combo': removal_combo,
            'guard_combo': guard_combo,
            'counts': dict(counts), 'combo_concentration_ok': combo_concentration_ok}


def classify(catalog, deck, role_of=None, axes=None, strays=None):
    """虚轴判定：主＋副最多 2 条，附双阶段与缺口。"""
    measured = measure(catalog, deck, role_of, axes,
                       must_concentration=TEMPLATES['组合技轴']['must']['组件集中度'])
    if strays:
        measured['strays'] = list(strays)
    values = measured['values']
    otk_result = otk_engine(catalog, measured.get('counts') or {}, axes)
    loop_result = deployment_loop(catalog, measured.get('counts') or {}, axes)
    removal_combo = measured.get('removal_combo') or {}
    scored = []
    for name, spec in TEMPLATES.items():
        must, also, avoid = spec['must'], spec['also'], spec['avoid']
        if name == '组合技轴':
            # 组合技有三条腿：①组件集中度（少数固定配对）；②**移除收益组合**（单位离开战场的收益端
            # ＋主动让单位离场的手段，可一回合多次触发）；③**守护收益组合**（低费守护铺场宽度 →
            # 被兑现牌变成攻击力/闪击/词条）。任一成立即算，不必都满足。
            # "组件集中度"这条腿由 measure 判定（收益端卡数 ≤6、聚焦度 ≥0.8、整轴集中度达标），
            # 这里直接取它，不再跨轴重算（早先跨轴取最大值会把德法控制误判成组合技）。
            concentration_ok = bool(measured.get('combo_concentration_ok'))
            removal = removal_combo or {}
            removal_ok = bool(removal.get('available'))
            guard = measured.get('guard_combo') or {}
            guard_ok = bool(guard.get('available'))
            # 所有者 2026-10-06 判定：守护类卡组（弹药苏／苏英弹药）**均为中速轴**——守护是同一类卡组的
            # 不同实现方式，不该因此夺走"中速"这个标签。故"守护收益组合"只**标注**（理解页/AI 仍可见），
            # **不再**作为组合技轴的一条腿。
            if not (concentration_ok or removal_ok):
                continue
            legs = [leg for leg, ok in (('组件集中度', concentration_ok), ('移除收益组合', removal_ok)) if ok]
            # 移除收益腿的强度由"收益端副本数"决定：需求越多，越接近一回合多段的爆发（OTK 倾向）。
            demand = removal.get('demand', 0) if removal_ok else 0
            removal_bonus = 0
            if removal_ok:
                removal_bonus = (1 if demand >= 3 else 0) + (1 if demand >= 4 else 0)
            # 守护收益腿：守护宽度越大越典型（≥16 副本再给一档）。
            guard_bonus = 0
            if guard_ok:
                guard_bonus = (1 if guard.get('guard_copies', 0) >= 12 else 0) + \
                              (1 if guard.get('guard_copies', 0) >= 16 else 0)
            # "上线铺场多"只对"靠少数固定配对"的组合技是反证；移除收益型本来就需要铺场与手段并存。
            penalty = 0 if removal_ok else sum(1 for key, limit in avoid.items() if values[key] >= limit)
            # 守护腿只加说明、不加分（它已不是判定腿）。
            bonus = sum(1 for key, limit in also.items() if values[key] >= limit) + removal_bonus + guard_bonus
            score = round(min(1.0, (1 + bonus - penalty) / (1 + len(also))), 3)
            margin = round(sum(min(1.0, values[key] / limit) for key, limit in must.items()) / len(must), 3)
            if removal_ok:
                margin = round(min(1.0, demand / max(1, COMBO_MIN_PAYOFF_COPIES)), 3)
            elif guard_ok:
                margin = round(min(1.0, guard.get('guard_copies', 0) / 12), 3)
            scored.append({'axis': name, 'score': score, 'intent': spec['说明'], 'hits': 1 + bonus,
                           'margin': margin, 'via': '+'.join(legs),
                           'removal_combo': {'payoffs': [catalog.cards[i]['name'] for i in removal.get('payoffs', [])],
                                             'enablers': [catalog.cards[i]['name'] for i in removal.get('enablers', [])],
                                             'double_trigger': [catalog.cards[i]['name'] for i in removal.get('double_trigger', [])],
                                             'demand': demand},
                           'guard_combo': {'guard_copies': guard.get('guard_copies', 0),
                                           'payoff_copies': guard.get('payoff_copies', 0),
                                           'concentration': guard.get('concentration', 0),
                                           'payoffs': [catalog.cards[i]['name'] for i in guard.get('payoffs', [])]},
                           'core': [(key, values[key], limit) for key, limit in must.items()],
                           'bonus': [(key, values[key]) for key, limit in also.items() if values[key] >= limit],
                           'gaps': [key for key, limit in also.items() if values[key] < limit],
                           'evidence': {key: [catalog.cards[i]['name'] for i in measured['evidence'].get(key, [])[:4]]
                                        for key in list(must) + list(also)}})
            continue
        if not all(values[key] >= limit for key, limit in must.items()):
            continue
        bonus = sum(1 for key, limit in also.items() if values[key] >= limit)
        penalty = sum(1 for key, limit in avoid.items() if values[key] >= limit)
        score = round((1 + bonus - penalty) / (1 + len(also)), 3)
        # margin＝核心达标程度（离阈值多近），用于并列时区分"勉强过"与"远超过"。
        margin = round(sum(min(1.0, values[key] / limit) for key, limit in must.items()) / len(must), 3)
        gaps = [key for key, limit in also.items() if values[key] < limit]
        scored.append({'axis': name, 'score': score, 'intent': spec['说明'], 'hits': 1 + bonus,
                       'margin': margin, 'via': '模板',
                       'core': [(key, values[key], limit) for key, limit in must.items()],
                       'bonus': [(key, values[key]) for key, limit in also.items() if values[key] >= limit],
                       'gaps': gaps,
                       'evidence': {key: [catalog.cards[i]['name'] for i in measured['evidence'].get(key, [])[:4]]
                                    for key in list(must) + list(also)}})
    # 平分时：先看加分命中数，再看核心余量（margin），最后按专门性——不依赖轴名排序。
    scored.sort(key=lambda row: (-row['score'], -row['hits'], -row['margin'],
                                 -ARCHETYPE_SPECIFICITY.get(row['axis'], 0), row['axis']))
    # 两阶段（所有者口径）：
    #   前期相位＝上线铺场 ≥6 且低费占比 ≤50%（前期是铺场相位，不是"低费占多数"）；
    #   后期相位＝高攻单位 ≥5 且高费质量 ≤3（靠中攻单位收束，而不是靠高费大牌）。
    # 实测这条把两阶段精确落在日波自炸与英美米色团（原规则 10/11 全中，属过宽）。
    combo = next((row for row in scored if row['axis'] == '组合技轴'), None)
    early_phase = (values['上线铺场'] >= PHASE_EARLY_COPIES
                   and measured['early_share'] <= PHASE_EARLY_SHARE_MAX)
    late_phase = (values['高攻单位'] >= PHASE_LATE_ATTACK_COPIES
                  and values['高费质量'] <= PHASE_LATE_BIG_COPIES_MAX)
    phases = []
    if early_phase:
        phases.append('前期：上线铺场 %d 张、低费单位占比 %.0f%%'
                      % (values['上线铺场'], measured['early_share'] * 100))
    if late_phase:
        phases.append('后期：高攻单位 %d 张、高费质量 %d 张（转向中攻质量收束）'
                      % (values['高攻单位'], values['高费质量']))
    return {'primary': scored[0]['axis'] if scored else '未命中',
            'secondary': scored[1]['axis'] if len(scored) > 1 else None,
            'ranked': scored[:2], 'all_hits': [row['axis'] for row in scored],
            'values': values, 'phases': phases,
            'removal_combo': _with_names(catalog, removal_combo),
            'guard_combo': (dict(guard, available=True,
                                 payoffs=[catalog.cards[i]['name'] for i in guard.get('payoffs', [])])
                            if guard.get('available') else guard),
            'sub_axes': sub_axes(catalog, measured.get('counts') or {}, role_of) if role_of else {},
            'stray_breakdown': ({'cards': [classify_stray(catalog, i, role_of)
                                           for i in (measured.get('strays') or [])],
                                 'note': '散件＝该卡位单张就能完成功能（无需配对）；轴说的是关系，散件说的是功能'}
                                if role_of else {}),
            'deployment_loop': loop_result,
            'engine_verify': engine_verify(catalog, measured.get('counts') or {}),
            'one_turn_budget': one_turn_budget(catalog, measured.get('counts') or {},
                                               otk_result, loop_result),
            'otk_engine': otk_result,
            'two_phase': bool(early_phase and late_phase),
            'two_phase_rule': '前期＝上线铺场≥6 且低费占比≤50%；后期＝高攻≥5 且高费质量≤3',
            'combo_available': bool(combo), 'concentration': values['组件集中度'],
            'scope': '原型级判断：分量来自卡牌原文与面板，阈值取自 11 套校准卡组；'
                     '不是强度分、不是胜率，也不含对手信息'}
