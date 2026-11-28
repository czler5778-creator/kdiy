"""回合结束**群体**修正层：`<…>回合结束时，使<范围>获得 ±A±B`。

## 为什么单列一层

拆分后新增模板只写在各自的 `effects_*.py` 里，由 `effect_registry.discover()` 按文件名自动
发现（**不需要也不得**修改 effect_lang.py／effect_registry.py）。本层只处理一类句式：
**触发从句是"回合结束"**、效果是"使<范围>获得带符号属性修正"。

与相邻层的分工（都不越界）：

  · `effects_buff_signs`（task-16，形状层）：泛化 `获得 ±A±B` **形状本身**；
  · 本层：只吃**句首带"回合结束时"触发从句**的那一份，且范围必须是**已建模的群体范围**；
  · `effects_aura`（T7）／`effects_scaling`（T8）：静态光环与按计数缩放的动态值——本层
    **不**碰计数（出现"每有／等同于／累计"整条拒绝）。

## 判定口径（三条，都收紧在"宁可拒绝也不近似"）

1. **整句锚定 + 整张牌只有这一句效果**（`_sole_match`）：命中句必须是牌文里唯一的非从句句；
   其余句子只允许是纯触发／条件从句（含 effect_lang 统一守卫产生的等长 `〇` 掩码）。
   只编译其中一句会把"部分语义"当完整。
2. **范围词复用 `effects_aura` 的既有闭集表**（`parse_range` → `effects_aura._parse_subject`），
   本模块**不另写第二张表**；只接受其中**已建模的群体范围**（`scope == 'units'` 且 `all`）。
   单目标（"1 个友方单位"）在回合结束触发里没有玩家选择输入；"所有单位"（双方）与
   "相邻单位"不在闭集表里 —— 一律拒绝。
3. **说不清的一律拒绝**：带条件从句（若／如果／否则）、含 `随机`、含延迟／时长词
   （直到／下个／本回合）、关键字授予（动员／烟幕…）、含属性名的混合串
   （"和 -1 行动花费"）一律整条拒绝。数值只接受三种整段可解释的写法：
   `±A±B`（连写，两属性各一）／`±N 攻击力`／`±N 防御力`；**裸 `±N`**（没写属性名）
   语义不清，同样拒绝。

## 触发接线（本模块只交付效果体）

`run` 直接改写范围内单位的 `attack_delta`／`defense_delta`，并在返回值里标明
`needs_turn_end_hook=True`：**何时**在回合结束阶段调用由 `turn_flow.py`／`triggers.py`
负责接线，本模块不改那两个文件，也不改 `card_rules.py`。

## 未核实口径（写进返回值 assumption，不当作已核实）

  · 官方未给持续时长条文：本实现按**永久面板修正**写入（不是 `temporary_buffs`）；
  · 只作用于**结算瞬间在场**的单位，之后部署的单位不受影响；
  · 群体范围里的阵营是**相对触发方**解析（`side_` 的 self/opp），未核实是否按牌面所有者固定。

## 实测

本形状在真实卡池里只有 1 张：`119_grenadier_vet`「友方回合结束时，使所有敌方单位获得 -1-2。」
同族的近邻（逐条拒绝，见测试文件 REFUSED）：
  · `507th_pir`「…随机使 1 个友方步兵获得 +2 攻击力。」——`随机`＋单目标；
  · `2e_rima`「…使相邻单位获得动员。」——范围不在闭集表＋授予关键字；
  · `shadow_strike`「…使其获得烟幕。」——单目标＋关键字；
  · `me_bf_110`「…若前线有友方单位，获得 +1+1。」——条件从句＋自身（非群体）；
  · `18e_rgiment`「…若本单位是本回合唯一部署的单位，使行动花费为 0。」——条件＋非本形状。
"""
import re

from actions import Mutation
from effect_registry import declare_priority, pattern

TEMPLATE = 'turn_end_range_modifier'

# 触发从句：**回合结束**（可带友方／敌方前缀）。"下个…"属延迟时序，整条拒绝（见 REFUSED_WORDS）。
# 第四十九批：把「友方／敌方」前缀**捕获**下来，供接线判断在谁的回合结束触发
TURN_END_CLAUSE_RE = re.compile(r'^(?P<turns>友方|敌方)?回合结束时[，,]')
# effect_lang.mask_trigger_clauses 把句首从句替换成**等长 `〇`**：掩码文本也必须命中，
# 否则统一触发从句守卫会把本层判成"只在触发从句里命中"而整条丢弃（见 effect_lang._matches）。
MASKED_HEAD_RE = re.compile(r'^〇+[，,]')
# 结算前缀不是效果本身，允许出现在句首（与 effects_aura／effects_targeting 同口径）
EFFECT_PREFIXES = ('部署：', '亡计：', '指令：')

# 效果体：使<范围>获得<数值串>；范围整段交给闭集表，数值串交给 BONUS 正则**整段解释**
RANGE_GAIN_RE = re.compile(r'^使 *(?P<who>[^，。；]{1,16}?) *获得 *(?P<bonus>[^，。；]{1,14})$')
BONUS_PAIR_RE = re.compile(r'^(?P<a_sign>[+-])(?P<a>\d+)(?P<b_sign>[+-])(?P<b>\d+)$')
BONUS_ATTACK_RE = re.compile(r'^(?P<sign>[+-])(?P<value>\d+) *点?攻击力$')
BONUS_DEFENSE_RE = re.compile(r'^(?P<sign>[+-])(?P<value>\d+) *点?防御力$')
# 条件从句：本层不做条件槽（由 Lead 统一做），出现即整条拒绝
CONDITION_WORDS = ('若', '如果', '否则')
# 说不清的形态：随机选择／延迟与时序词（含"直到回合结束"这种**时长**写法）
REFUSED_WORDS = ('随机', '直到', '本回合', '下个', '下回合')
# 整句只是一个从句（用于放行别的句子）；从句内不允许逗号
CLAUSE_ONLY_RE = re.compile(r'^(?:[^，。]{2,44}?[时后]|(?:若|如果)[^，。]{0,40})[，,]?$')

ASSUMPTION = ('官方未给持续时长条文：本实现按**永久面板修正**写入 attack_delta／defense_delta'
              '（不是 temporary_buffs）；只作用于结算瞬间**在场**的单位，之后部署的单位不受影响；'
              '群体的阵营按**触发方**相对解析（未核实是否按牌面所有者固定）')
HOOK_NOTE = ('本模板只交付效果体：needs_turn_end_hook=True，由 turn_flow／triggers 在回合结束'
             '阶段调用 run；本模块不改 turn_flow.py／triggers.py／card_rules.py')
TEMPLATE_NOTE = '回合结束触发的群体面板修正（触发接线未在本模块完成，见 needs_turn_end_hook）'


def _sentences(text):
    return [part.strip() for part in re.split(r'[。；]', text or '') if part.strip()]


def _strip_prefix(sentence):
    out = (sentence or '').strip()
    changed = True
    while changed:
        changed = False
        for prefix in EFFECT_PREFIXES:
            if out.startswith(prefix):
                out = out[len(prefix):].strip()
                changed = True
    return out


def _is_clause_only(sentence):
    """整句只是一个从句——或 effect_lang 统一守卫留下的等长 `〇` 掩码。"""
    stripped = (sentence or '').strip()
    if stripped and set(stripped) <= {'〇'}:
        return True
    return bool(CLAUSE_ONLY_RE.match(stripped))


def parse_range(who):
    """把范围词交给 `effects_aura` 的**既有闭集表**解析；解析器不可用或范围未建模 → None。

    这是本层唯一的范围词来源：**不另写第二张表**（否则两张表必然漂移）。只接受
    "已建模的群体范围"（`scope == 'units'` 且 `all`）：单目标在回合结束触发里没有玩家
    选择输入，总部不是面板修正对象，两者都拒绝。
    """
    import effects_aura
    parser = getattr(effects_aura, '_parse_subject', None)
    if parser is None:
        return None                      # 表被改名/不可导入 → 拒绝编译，不自己猜
    spec = parser(who, False)
    if not spec or spec.get('scope') != 'units' or not spec.get('all'):
        return None
    return spec


def parse_bonus(raw):
    """把数值串整段解释为 `(攻击力修正, 防御力修正)`；解释不了返回 None。

    只接受三种写法：`±A±B`（连写）／`±N 攻击力`／`±N 防御力`。裸 `±N` 没写属性名，
    无法判定改哪一项 —— 拒绝（不猜）。
    """
    text = (raw or '').strip()
    pair = BONUS_PAIR_RE.fullmatch(text)
    if pair:
        attack = int(pair.group('a')) * (1 if pair.group('a_sign') == '+' else -1)
        defense = int(pair.group('b')) * (1 if pair.group('b_sign') == '+' else -1)
        return attack, defense
    attack_only = BONUS_ATTACK_RE.fullmatch(text)
    if attack_only:
        value = int(attack_only.group('value'))
        return (value if attack_only.group('sign') == '+' else -value), 0
    defense_only = BONUS_DEFENSE_RE.fullmatch(text)
    if defense_only:
        value = int(defense_only.group('value'))
        return 0, (value if defense_only.group('sign') == '+' else -value)
    return None


def _sole_match(text):
    """整张牌只有这一句效果（且触发从句是"回合结束"、效果是本层形状）时返回该句的 fullmatch。

    与 `effects_aura._sole_effect_match` 同一形状：其余句子只允许是纯从句／`〇` 掩码；
    出现任何本层没建模的句子就整条作废（不半编译）。
    """
    matched = None
    for sentence in _sentences(text):
        body = _strip_prefix(sentence)
        clause = TURN_END_CLAUSE_RE.match(body)
        if clause:
            body = body[clause.end():]
        elif MASKED_HEAD_RE.match(body):
            body = MASKED_HEAD_RE.sub('', body)
        else:
            if not _is_clause_only(sentence):
                return None              # 还有本层没建模的结算 → 整条作废
            continue
        found = RANGE_GAIN_RE.fullmatch(body.strip())
        if found is None:
            return None                  # 触发对了、效果不是本层形状 → 整条拒绝
        if matched is not None:
            return None                  # 两句都像本层模板 → 说不清，拒绝
        matched = found
    return matched


def _other(side):
    return 'opp' if side == 'self' else 'self'


def _actual_sides(side_, relative_sides):
    out = []
    for relative in relative_sides:
        actual = side_ if relative == 'self' else _other(side_)
        if actual not in out:
            out.append(actual)
    return out


def _context_ok(actions_):
    return actions_ is not None and getattr(actions_, 'gs', None) is not None


# ── 模板：回合结束时，使<群体范围>获得 ±A±B ─────────────────────────────────
# 正例（真实牌文，卡池唯一一张）：119_grenadier_vet
#     「友方回合结束时，使所有敌方单位获得 -1-2。」
# 反例（真实牌文；逐卡断言不命中）见模块 docstring 与测试文件 REFUSED。
@pattern(TEMPLATE)
def _turn_end_range_modifier(actions, side, text, card_id):
    """`<（友方|敌方）>回合结束时，使<群体范围>获得 ±A±B`（回合结束触发的群体面板修正）。"""
    raw = text or ''
    if any(word in raw for word in CONDITION_WORDS):
        return None                      # 条件槽由 Lead 统一做，本层不自己发明
    if any(word in raw for word in REFUSED_WORDS):
        return None                      # 随机／延迟／时长写法不是本层形状
    match = _sole_match(raw)
    if not match:
        return None
    spec = parse_range(match.group('who'))
    if spec is None:
        return None                      # 范围不在既有闭集表里 → 拒绝
    bonus = parse_bonus(match.group('bonus'))
    if bonus is None:
        return None
    attack, defense = bonus
    if not attack and not defense:
        return None                      # ±0±0 没有语义

    def run(actions_, side_, target=None):
        base = {'name': TEMPLATE, 'subject': spec['label'], 'attack': attack,
                'defense': defense, 'needs_turn_end_hook': True, 'hook': HOOK_NOTE}
        # 预检：上下文／阵营不合格时**零状态改动**
        if not _context_ok(actions_):
            return dict(base, ok=False, reason='缺少对局上下文，无法改写面板')
        if side_ not in ('self', 'opp'):
            return dict(base, ok=False, reason='阵营未知（side=%r），拒绝改写面板' % (side_,))
        hits = []
        for actual in _actual_sides(side_, spec['sides']):
            for inst in list(actions_.gs.players[actual].units_on_board()):
                if attack:
                    inst.attack_delta += attack
                if defense:
                    inst.defense_delta += defense
                actions_.mutations.append(
                    Mutation(TEMPLATE, inst, attack=attack, defense=defense))
                hits.append(inst.inst)
        return dict(base, ok=True, hits=hits, sides=_actual_sides(side_, spec['sides']),
                    assumption=ASSUMPTION)

    # 第四十九批：接线所需的"触发方"——友方回合结束＝**持有者自己**的回合；敌方回合结束＝对手回合。
    # 无前缀时按 any（两类回合结束都触发）。掩码形式拿不到前缀，但其结果会被守卫丢弃。
    clause = TURN_END_CLAUSE_RE.search(text or '')
    trigger_side = {'友方': 'self', '敌方': 'opp'}.get(
        clause.group('turns') if clause else None, 'any')
    return {'name': TEMPLATE, 'subject': spec['label'], 'scope': spec['scope'],
            'attack': attack, 'defense': defense, 'run': run,
            'requires_target': False, 'needs_turn_end_hook': True,
            'trigger_side': trigger_side,
            'assumption': ASSUMPTION, 'note': TEMPLATE_NOTE, 'hook': HOOK_NOTE}


# 本层在全局择优顺序里的位置：顺序＝定义顺序（层内注册顺序），不改历史头。
declare_priority((TEMPLATE,))
