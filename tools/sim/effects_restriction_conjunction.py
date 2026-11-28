"""并列禁制层：把「无法X或Y」这类**内置禁制**拆成既有原语的组合（T18）。

为什么单列一层：`tools/sim/next_families.py` 实测出"无法撤退或被抑制"这一族；它的形状是
**共享"无法"前缀的并列禁制**，而既有原语只有单项禁制。本层做的是形状泛化：按分隔符拆分句，
**每个分句都必须映射到已有原语**，任一分句映射不出就整条拒绝（绝不只编译一半）。

真实牌文（从卡池按卡号取，不手抄；卡号见测试里的 pin 清单）：

  · 近卫步兵第 10 团：「无法撤退或被抑制。」

## 判据（宁可拒绝也不近似）

1. **整句锚定**：`re.fullmatch` 整段牌文（只放行"部署：／亡计：／指令："结算时机前缀与结尾标点）。
   同一张牌还有别的句子时整条不命中，不做半编译。
2. **"无法"是共享前缀**：按 `或／和／、` 拆成片段，每片补回"无法"（片段自带"无法"时不重复补），
   因此「无法撤退或被抑制」→ `无法撤退` ＋ `无法被抑制`。
3. **只接并列（≥2 个分句）**：单句禁制不属于本族——「无法攻击敌方总部。」「无法被敌方指令指向。」
   已分别由 `cannot_attack_hq`／`cannot_be_targeted_by_order` 负责，本层不抢它们的形状；
   「无法被压制。」这类没有消费者的单句则保持未命中。
4. **闭集映射表**：每个分句必须命中下表；表外分句一律返回 None（整条拒绝）。
5. **先预检后动手**：`run` 先确认拿到自身实例且该实例有 `protect_flags`，通过后才一次性写入；
   拒绝路径一个标志都不改。

## 映射表：每个分句都对应**已有消费者**（本层不新建判定通道）

  · `无法撤退`   → `protect_flags += '无法撤退'`（= `actions.CANNOT_RETREAT`，
    消费者是 `Actions.retreat`：命中即拒绝撤退，见 actions.py）。
  · `无法被抑制` → `protect_flags += '无法被抑制'`，消费者是 `effect_lang._apply_inhibit`
    （见 effect_lang 的抑制模板：命中即返回"目标无法被抑制"）。

**表外的禁制一律拒绝**——引擎里没有消费者，写入标志就是"假装实现"。实测同族/近似卡因此
整条拒绝（逐卡理由见测试）：

  · 步兵第 252 团「无法被压制或被抑制。对抗陆军时，受到的对战伤害 -1。」：
    `无法被压制` 在引擎里没有任何消费者（`facts.Instance.pin` 不查标志、effect_lang 的压制
    模板也不查），且该牌还有第二句；
  · 独立混成第三十八旅团「无法攻击或移动。…」：`无法攻击`／`无法移动` 无消费者
    （`movement.can_act` 只看压制／召唤失调／行动次数），且还有第二、三句；
  · T-34-85 1945「无法被抑制或失去冲击。」：`无法失去冲击` 无消费者（冲击的"失去"未建模）；
  · 虎式坦克 H 型「无法被压制。」／三号坦克 G 型「钳击：无法被压制。」：同上（且是单句）；
  · 马奇诺防线／背水一战「使 1 个单位获得：“无法撤退或被抑制。”」：那是**授予他方**的引号
    能力，`compile_all` 里已被 `strip_granted_abilities` 剥掉，不属于本牌自身的内置禁制。

随机：本层不涉及随机，不消耗 `actions.rng`。
"""
import re

from actions import CANNOT_RETREAT, Mutation
from effect_registry import declare_priority, pattern

# 本层模板的择优顺序（只有一条）。它不与历史模板争抢：唯一的真实正例在加入本层前是
# "未命中"牌（逐卡 pin + 漂移守卫验证），而单句禁制仍归 cannot_attack_hq／
# cannot_be_targeted_by_order（本层要求分句都在映射表内，这两句不在表内）。
PRIORITY = ('restriction_conjunction',)

# `无法被抑制` 的标志名：effect_lang 的抑制模板直接比较这个字面量（没有对外常量），
# 因此这里定义一份并用**执行测试**守住（测试会用既有抑制模板验证标志真的生效）。
CANNOT_BE_INHIBITED = '无法被抑制'

# 分句 → protect_flags 标志（闭集：表外分句一律拒绝）。每个标志名都必须有已存在的消费者。
CLAUSE_FLAGS = (
    ('无法撤退', CANNOT_RETREAT),          # 消费者：Actions.retreat
    ('无法被抑制', CANNOT_BE_INHIBITED),   # 消费者：effect_lang 的抑制执行（_apply_inhibit）
    # goal 第 24 批：`无法被压制` 的消费者已补（`facts.Instance.pin` 按牌文／标志判定）
    ('无法被压制', '无法被压制'),
)

# 整句形状：结算时机前缀（可选）＋ 无法<禁制体>。多句牌文在这里就出局。
_BODY_RE = re.compile(r'^(?:部署：|亡计：|指令：)?\s*(?P<body>无法[^，。；]{1,40}?)\s*。?\s*$')
_SPLIT_RE = re.compile(r'[或和、]')

ASSUMPTION = (
    '禁制＝写入实例 protect_flags 的既有标志名（无法撤退／无法被抑制），由既有消费者读取：'
    '无法撤退由 Actions.retreat 检查、无法被抑制由 effect_lang 的抑制执行检查；本层不新建判定通道。'
    '未核实：①同一单位同时受多条禁制时的表示＝protect_flags 集合（官方是否另有统一的"禁制"字段未知）；'
    '②"无法被指定／无法被攻击"是否与既有 cannot_be_targeted_by_order／选靶判定共用一套，本层不参与；'
    '③禁制是否必须单位在场才生效（本层只写标志、不检查区）；'
    '④"无法被压制"在引擎里没有消费者，因此整条拒绝，不做标志占位')


def _clauses(text):
    """把整段牌文拆成"无法"分句列表；不是整句、或不是并列（<2 个片段）返回 None。"""
    match = _BODY_RE.match(text or '')
    if not match:
        return None
    fragments = [part.strip() for part in _SPLIT_RE.split(match.group('body'))
                 if part.strip()]
    if len(fragments) < 2:
        return None                         # 单句禁制不属于本族（见模块 docstring 第 3 条）
    clauses = []
    for fragment in fragments:
        clause = fragment if fragment.startswith('无法') else '无法' + fragment
        if clause not in clauses:
            clauses.append(clause)
    return clauses


@pattern('restriction_conjunction')
def _restriction_conjunction(actions, side, text, card_id):
    """「无法X或Y」：每个分句都映射到已有禁制原语，否则整条拒绝。

    拒绝（返回 None）：不是整句、不是并列（<2 个分句）、分句映射不出（含"无法被压制／
    无法攻击／无法移动／无法失去冲击"等引擎里没有消费者的写法）。
    拒绝（run 返回 ok=False，零状态改动）：没拿到自身实例、或实例没有 `protect_flags`。
    """
    clauses = _clauses(text)
    if not clauses:
        return None
    table = dict(CLAUSE_FLAGS)
    flags = []
    for clause in clauses:
        flag = table.get(clause)
        if flag is None:
            return None                     # 任一分句映射不出 → 整条不命中
        if flag not in flags:
            flags.append(flag)

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要自身实例', 'assumption': ASSUMPTION}
        current = getattr(target, 'protect_flags', None)
        if current is None:
            return {'ok': False, 'reason': '目标实例没有 protect_flags，无法登记禁制',
                    'assumption': ASSUMPTION}
        # 预检已通过：下面的写入不会失败，拒绝路径不碰任何状态
        current.update(flags)
        if actions_ is not None and hasattr(actions_, 'mutations'):
            actions_.mutations.append(Mutation('restriction_conjunction', target,
                                               flags=list(flags), clauses=list(clauses)))
        return {'ok': True, 'clauses': list(clauses), 'flags': list(flags),
                'target': getattr(target, 'inst', None), 'assumption': ASSUMPTION}

    return {'name': 'restriction_conjunction', 'clauses': list(clauses),
            'flags': list(flags), 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}


# 本层在全局择优顺序里的位置：紧随已有层声明之后（新增层只需改自己的这一行）。
declare_priority(PRIORITY)


# ── 单句常驻禁制的**编译标记**（goal 第 24 批）──────────────────────────────
# 「无法被压制。」（`tiger_ih`）／「无法被抑制。」这类**没有"执行时机"的常驻禁制**，
# 语义由消费者在**查询时**从牌文读取（`facts.Instance.pin`／`effect_lang._apply_inhibit`／
# `Actions.retreat`），因此这里只登记空体标记，让编译尺如实看到"该牌文已被接住"。
# 允许**前导禁制子句**：`无法被压制或被抑制。对抗陆军时，受伤 -1。` 这类多子句牌文里，
# 本模板只认第一段禁制（其余子句归各自的层），与族批的「子句级」接线同一口径。
STANDING_RESTRICTION_RE = re.compile(
    r'^(?:部署：|亡计：|指令：)?'
    r'(?P<body>无法(?:被压制|被抑制|撤退)(?:[或和、](?:无法)?(?:被压制|被抑制|撤退))*)'
    r'(?=[。，,；;]|$)')

STANDING_ASSUMPTION = ('常驻禁制按**牌文**在查询时判定（`facts.Instance.pin`／抑制执行／撤退检查），'
                       '不需要"先在部署时执行一次效果"；本模板只作编译标记（state_changed=False）。')


@pattern('restriction_standing_marker')
def _restriction_standing_marker(actions, side, text, card_id):
    match = STANDING_RESTRICTION_RE.match((text or '').strip())
    if match is None:
        return None
    clause = match.group('body')

    def run(actions_, side_, target=None, **_ignored):
        return {'ok': True, 'clause': clause, 'state_changed': False,
                'dispatch_ref': 'rules:Instance.pin／effect_lang._apply_inhibit／Actions.retreat（按牌文判定）',
                'assumption': STANDING_ASSUMPTION}

    return {'name': 'restriction_standing_marker', 'clause': clause, 'run': run,
            'requires_target': False, 'assumption': STANDING_ASSUMPTION}


# ── 常驻限制的**唯一判定入口**（goal 第 26 批）────────────────────────────
# 为什么需要它：并列禁制层的 `run` 并非每条执行路径都会调用（族批实测：某张并列禁制卡
# 部署后 `protect_flags` 仍为空）⇒ 只查标志会**静默失效**。
# 三个消费者（`facts.Instance.pin`／`Actions.retreat`／`effect_lang` 抑制执行）
# 统一改调本函数：标志（被效果授予）∪ 牌文（自身常驻），并兼容并列续写形
# （「无法撤退**或**被抑制」里第二个分句不带「无法」）。
CONTINUATION_FORMS = {
    CANNOT_RETREAT: ('无法撤退',),
    CANNOT_BE_INHIBITED: ('无法被抑制', '或被抑制', '和抑制', '与抑制'),
    '无法被压制': ('无法被压制', '或被压制', '和压制', '与压制'),
    # goal 第 26 批：这两条的"授予通道"存在但**牌文常驻**从未写入标志 ⇒ 消费者同样按牌文兜底
    '无法攻击敌方总部': ('无法攻击敌方总部', '无法攻击总部'),
    '无法被敌方指令指向': ('无法被敌方指令指向', '无法被指令指向', '无法被敌方指令指定'),
}


def has_restriction(gs, inst, flag):
    """该实例是否受 `flag` 限制（标志 ∪ 牌文常驻；含并列续写形；再扣掉**被忽略**的旗标）。"""
    if gs is not None and inst is not None:
        # goal 轮 54：限制的**否定光环**（`nara_regiment`「所有友方单位忽略"无法攻击敌方总部"。」）
        import restriction_ignore
        if flag in restriction_ignore.ignored_flags(gs, inst):
            return False
    # 轮 341：`on_the_horizon` 授予的「无法攻击敌方总部」——实例级账（本回合有效）。
    try:
        import order_permissions_round341 as _op341_restrict
        if _op341_restrict.restriction_active(gs, inst, flag):
            return True
    except Exception:                                # noqa: BLE001
        pass
    if flag in (getattr(inst, 'protect_flags', None) or set()):
        return True
    text = (gs.facts.effective_text(inst) or '') if gs is not None else ''
    return any(form in text for form in CONTINUATION_FORMS.get(flag, (flag,)))
