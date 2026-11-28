"""带符号的双属性面板修正层：**纯效果句**里的 `获得 ±A±B`（至少一个负号）。

为什么单列一层：历史模板 `self_buff` 只认 `获得 +A+B`（正则 `获得 *\\+(\\d+)\\+(\\d+)`），
`temporary_buff`／`aoe_buff_friendly` 也都要求正号。实测卡池里"双属性但带负号"的写法
（`-1-2`／`+2-1`）**没有任何模板命中**，落在未命中里：

  · `root_out_the_enemy`「使所有单位获得 -1-2。」（−1 攻／−2 防，双方场上；**纯效果句**）
  · `119_grenadier_vet`「友方回合结束时，使所有敌方单位获得 -1-2。」（句首是触发从句）
  · `rush_production`「本回合，友方德国单位部署时，使其获得 +2-1。」（句首是时序＋触发从句）

## 范围裁决（Lead 第二十五批，照此实现）

**句首带触发／条件从句或时序标记的句子归各触发层，不归本层。** 本层只接**纯效果句**：

  · 命中：`使<范围>获得 ±A±B`／`获得 ±A±B`，且句首**没有** 若／当／…时，／…后，／
    部署：／亡计：／指令：／本回合／直到／每回合 任何前缀；
  · 拒绝：句首出现上述任何一种前缀的句子。

理由（Lead）：项目原则是"更具体的先匹配"，而本模块的文件名排序在
`effects_turn_end_modifier` 等触发层之前——不排除就会把对方**唯一**的真实正例吸走。
按此裁决，本层今天在卡池里只有 1 张真实正例（`root_out_the_enemy`），如实报告，不放宽锚定。

## 其余口径（同样收紧在"宁可拒绝也不近似"）

1. **整句锚定**（`_sole_effect_match`）：命中句必须是牌文里**唯一**的非从句句；其余句子只允许
   是纯从句。于是「使所有友方山地单位获得 +1+1，抽 1 张山地单位。」（eastern_front_bound）
   这类**后面还有未建模子句**的牌一律不命中。
2. **两个数字都要有，且顺序固定**：`±A±B` 依次落到**攻击力／防御力**（KARDS 的 `+A+B` 读法），
   不猜测、不交换。数字串必须被**整段**吃下（`+2-1、闪击` 这类尾巴拒绝）；任一数字为 0 →
   拒绝（那说明只改一项，属另一形状）。
3. **至少要有一个负号**：`+A+B` 由历史模板 `self_buff` 承担，本层不重复实现——否则同一张牌
   会出现两个模板命中、`compile_all` 结果漂移。
4. **单属性负向（`获得 -N 攻击力`）不实现**：卡池里 3 张（`lost_convoy`／`33rd_livorno_regiment`／
   `b4_203mm_howitzer`）当前都被历史 `attack_delta` 命中，而它把负号读成正号（实测
   `lost_convoy` 的 `value=2`）；那是 effect_lang（Lead 写域）的问题。本层今天写这条只是死代码
   （`attack_delta` 在 `PRIORITY_HEAD`，恒先于本层）→ 拒绝而不是占位。
5. **带时长的写法拒绝**：「直到回合结束」属 `temporary_buff` 的临时修正语义
   （需要 `temporary_buffs` 到期账），本层只做永久面板修正。

## 与 `effects_aura` 的分工

`static_stat_aura` 管"具有 +N 攻击力"的**常驻光环**；本层管"获得 ±A±B"的**一次性面板修正**
（直接写回实例的 `attack_delta`／`defense_delta`）。两者命中集互不相交（测试逐卡冻结）。
"""
import re

from actions import Mutation
from effect_registry import declare_priority, pattern

# 本层模板的择优顺序（＝定义顺序）；见模块 docstring：正例加入前是未命中牌
PRIORITY = ('signed_dual_stat',)

# 句首触发／条件从句（与 effect_lang.TRIGGER_HEAD_RE／CONDITION_HEAD_RE 同口径）
_TRIGGER_HEAD_RE = re.compile(r'^([^，。]{2,44}?[时后])[，,]')
_CONDITION_HEAD_RE = re.compile(r'^((?:若|如果)[^，。]{0,40})[，,]')
# 句首时序／结算前缀（Lead 裁决：这些句子归触发层）。含命名触发关键字与 ORDER_TIMING_MARKERS。
_TIMING_PREFIXES = ('回合开始时', '回合结束时', '下个', '直到', '每回合', '本回合',
                    '部署：', '亡计：', '指令：', '抽取：', '揭示：', '钳击：')
CLAUSE_ONLY_RE = re.compile(r'^(?:[^，。]{2,44}?[时后]|(?:若|如果)[^，。]{0,40})[，,]?$')
# 计数依据（T8 的写域）：出现即拒绝
COUNTING_RE = re.compile(r'每|等同于|累计|此前|按[^，。]{0,6}(?:数|量)')

# 「[使<对象>]获得 ±A±B」：对象可缺省（＝自身），数值串交给 BONUS 整段解释
SIGNED_BUFF_RE = re.compile(r'(?:使(?P<object>[^，。；]{0,16}?))?获得 *(?P<bonus>.+)')
SIGNED_BONUS_RE = re.compile(r'(?P<attack>[+-]\d+) *(?P<defense>[+-]\d+)')

# 「获得 ±A±B」的读法与范围口径（未核实项写进返回值）
ASSUMPTION = ('数字顺序按 KARDS 的「+A+B」读法：第一个数落**攻击力**、第二个落**防御力**；'
              '「所有单位」按**双方场上结算时在场的单位**处理（不含手牌/卡组，也不处理之后'
              '才登场的单位）；「所有敌方<筛选>」的筛选复用 effect_lang._parse_unit_filter。'
              '以上均有真实牌文佐证但未与官方规则逐条核对')


def _sentences(text):
    return [part.strip() for part in re.split(r'[。；]', text or '') if part.strip()]


def _starts_triggered(body):
    """句首是否带触发／条件从句或时序／结算前缀（Lead 裁决：这些句子归触发层）。"""
    if _TRIGGER_HEAD_RE.match(body) or _CONDITION_HEAD_RE.match(body):
        return True
    return any(body.startswith(prefix) for prefix in _TIMING_PREFIXES)


def _is_clause_only(sentence):
    """整句只是一个从句——或 effect_lang 统一守卫把它替换成的等长 `〇` 掩码。"""
    stripped = sentence.strip()
    if stripped and set(stripped) <= {'〇'}:
        return True
    return bool(CLAUSE_ONLY_RE.match(stripped))


def _sole_effect_match(text, regex):
    """整张牌只有这一句**纯效果句**时返回该句的 fullmatch，否则 None（拒绝优先）。"""
    matched = None
    for sentence in _sentences(text):
        body = sentence.strip()
        if _starts_triggered(body) or COUNTING_RE.search(body):
            return None
        found = regex.fullmatch(body)
        if found is None:
            if not _is_clause_only(sentence):
                return None          # 还有本层没建模的结算／前缀 → 整条作废
            continue
        if matched is not None:
            return None              # 两句都像本层模板 → 说不清，拒绝
        matched = found
    return matched


def _effect_lang():
    """惰性取 effect_lang（本模块在 effect_lang 的 discover() 里被 import）。"""
    import effect_lang
    return effect_lang


def _parse_unit_filter(raw):
    """筛选词解析**复用** `effect_lang._parse_unit_filter`；取不到就返回 None（调用方拒绝）。"""
    parser = getattr(_effect_lang(), '_parse_unit_filter', None)
    if parser is None:
        return None
    return parser(raw)


def _parse_object(raw):
    """把「使<对象>获得」的对象串解析成范围规格；解析不了返回 None（拒绝优先）。

    闭集：`空`／`本单位`＝自身，`其`＝指定目标，`所有单位`＝双方场上，
    `所有敌方<筛选>`＝敌方场上（筛选交给 `_parse_unit_filter`）。
    """
    who = re.sub(r'\s+', '', raw or '')
    if who in ('', '本单位'):
        return {'scope': 'self', 'types': None, 'factions': None}
    if who == '其':
        return {'scope': 'target', 'types': None, 'factions': None}
    if who == '所有单位':
        return {'scope': 'both', 'types': None, 'factions': None}
    if who.startswith('所有敌方'):
        spec = _parse_unit_filter(who[len('所有敌方'):])
        if spec is None:
            return None
        factions = spec.get('factions') or ((spec['faction'],) if spec.get('faction') else None)
        return {'scope': 'enemy', 'types': spec.get('types') or None,
                'factions': tuple(factions) if factions else None}
    return None


def _other(side):
    return 'opp' if side == 'self' else 'self'


def _context_ok(actions_):
    return actions_ is not None and getattr(actions_, 'gs', None) is not None


def _matches(card, spec):
    if spec.get('types') and card.get('type') not in spec['types']:
        return False
    if spec.get('factions') and card.get('faction') not in spec['factions']:
        return False
    return True


@pattern('signed_dual_stat')
def _signed_dual_stat(actions, side, text, card_id):
    """`[使<对象>]获得 ±A±B`（至少一个负号、句首无触发前缀）：A 落攻击力、B 落防御力。"""
    head = _sole_effect_match(text, SIGNED_BUFF_RE)
    if head is None:
        return None
    spec = _parse_object(head.group('object'))
    if spec is None:
        return None
    bonus = SIGNED_BONUS_RE.fullmatch(head.group('bonus').strip())
    if bonus is None:
        return None
    attack, defense = int(bonus.group('attack')), int(bonus.group('defense'))
    if not attack or not defense:
        return None                      # 任一项为 0 → 其实只改一项，属另一形状
    if attack > 0 and defense > 0:
        return None                      # 正号写法留给 self_buff／aoe_buff_friendly

    def run(actions_, side_, target=None):
        if not _context_ok(actions_):
            return {'ok': False, 'reason': '缺少对局上下文，无法改写面板',
                    'scope': spec['scope'], 'attack': attack, 'defense': defense,
                    'assumption': ASSUMPTION}
        gs = actions_.gs
        base = {'scope': spec['scope'], 'attack': attack, 'defense': defense,
                'assumption': ASSUMPTION}
        if spec['scope'] == 'self':
            if target is None:
                return dict(base, ok=False, reason='该效果需要自身实例')
            targets = [target]
        elif spec['scope'] == 'target':
            if target is None:
                return dict(base, ok=False, reason='该效果需要指定目标')
            targets = [target]
        elif spec['scope'] == 'both':
            targets = [inst for actual in ('self', 'opp')
                       for inst in gs.players[actual].units_on_board()]
        else:                            # enemy
            targets = list(gs.players[_other(side_)].units_on_board())
        hits, skipped = [], []
        for inst in targets:
            if not _matches(gs.facts.get(inst.card_id), spec):
                skipped.append(inst.inst)
                continue
            inst.attack_delta += attack
            inst.defense_delta += defense
            actions_.mutations.append(Mutation('signed_stat_buff', inst,
                                               attack=attack, defense=defense))
            hits.append(inst.inst)
        return dict(base, ok=True, hits=hits, skipped=skipped)
    return {'name': 'signed_dual_stat', 'attack': attack, 'defense': defense,
            'scope': spec['scope'], 'types': spec['types'], 'factions': spec['factions'],
            'run': run, 'requires_target': spec['scope'] in ('self', 'target'),
            'assumption': ASSUMPTION}


# 本层在全局择优顺序里的位置：顺序＝定义顺序（层内注册顺序）
declare_priority(PRIORITY)
