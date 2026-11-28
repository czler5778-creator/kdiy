"""「（友方|敌方）使用 <筛选?> 牌/指令 时/后」观察者族的规划器（ITEM-0091 口径 A 第 4 轮）。

本模块**只出规划，不接线**：把牌文头部翻成显式 `PlayedCardProgram`（who／filter／timing／
steps／conditions 建议名），由调用方（Lead）决定事件字段与守卫落点。执行仍统一走
`event_program.execute_program`（本模块不实现任何结算）。

纪律（与 event_program.plan_deploy 同源）：
  · **任一句不可映射 → 整条 None**：正文整段交给 `event_program.plan_body`，它逐子句
    fullmatch，多一个子句、少一个模板都返回 None，本模块不补任何近似。
  · **筛选词判不出来 → 整条 None**：复用 `effect_lang._parse_unit_filter`（阵营/兵种/拼词）
    与 `keywords.attribute_for_word`（词条名）；两边都判不出来的词（海军／情报／降雨／
    风暴／晴天／明牌／构筑之外的…）一律拒绝——本项目 `tools/mvp/derive.py` 已明确
    「海军所属不能仅凭扩展包名推断」，卡池 `attributes` 里也没有这些字段，接了就是猜。
  · **条件句／随机目标／引号具名卡引用先如实拒绝**：条件句（「若…」「花费不小于 4」
    「本回合的第二张」）与随机目标（「随机弃 N 张」「随机对 1 个敌方目标」）都不在本层
    触发域；引号头（「使用“爆破”时」）因为不是「筛选词＋牌/指令」直接 None。
  · **虚词不得混进筛选词**：`使用过/了/第/本回合/若` 这类是体标记或条件，不是筛选词；
    抽取后的筛选词若含这些字样一律判条件句拒绝（否则「若友方使用过指令，获得 +1+1」
    会被误当成本族触发头——这是实测抓到的幻影命中）。

形状（取自卡池真实牌文，逐条见 `artifacts/sim/played-card-*/inventory.json`）：
  · 友方使用指令时，获得 +1 攻击力。                    → who=友方 timing=时 filter=空
  · 敌方使用指令后，其随机弃 1 张牌。                    → 随机目标 → None
  · 使用海军牌时，升为老兵，抽 1 张牌。                  → who=友方（缺省）filter=海军（拒绝）
  · 友方使用英国指令时，抽 1 张牌。                      → filter=英国（阵营，可服务）
  · 友方使用协力牌时，获得 +1+1。                        → filter=协力（词条，可服务）
  · 友方使用中立牌时，使友方总部获得 +1 防御力。          → filter=中立（阵营，可服务）
  · 友方使用卡牌时，获得 +1 行动花费，直到回合结束。        → filter=空，正文不可映射 → None
  · 友方使用降雨牌或风暴牌后，升为老兵。                  → 复合筛选解析失败 → None
  · 友方使用英国指令后，随机对 1 个敌方目标造成 1 点伤害。  → 随机目标 → None
  · 友方使用花费不小于 4 的指令时，…                     → 数值门槛 → None
  · 友方使用本回合的第二张指令时，…                      → 计数条件 → None
  · 敌方指令使用时，…                                  → 头形不匹配 → None
"""
from dataclasses import dataclass
import re

try:                       # 直接跑（python -X utf8 tools/sim/test_sim_*.py）
    from event_program import Step, plan_body
    import effect_lang
    import keywords
except ImportError:        # 包内导入（tools.sim.played_card_program）
    from .event_program import Step, plan_body
    from . import effect_lang
    from . import keywords


TIMING_ON = '时'
TIMING_AFTER = '后'

_FREQ = r'(?:(?:一回合一次|一回合|每回合|每次|每当)\s*[，,]\s*)?'
_FREQ_PREFIX_RE = re.compile(r'^' + _FREQ)
_QUANTITY = r'(?:\d+\s*张|一张)?'
# 头部：<频率?><谁?><单位?>使用<?张><筛选??><的?><卡牌|指令|命令|牌><时|后>，<正文>
# `who` 可缺省（真实牌「使用海军牌时，升为老兵，抽 1 张牌。」）——缺省按本族既有约定
# （event_hooks.FRIENDLY_ORDER_RE 只认友好方）记 `友方`，并在计划里如实标注 default_who=True。
_PLAYED_HEAD_RE = re.compile(
    r'^' + _FREQ +
    r'(?:(?P<who>友方|敌方|双方)(?P<unit>单位)?)?'
    r'使用' + _QUANTITY +
    r'(?:(?P<prefilter>[^，,。]{1,16}?)\s*的\s*)?'
    r'(?P<card>卡牌|指令|命令|牌)(?P<timing>时|后)[，,]\s*(?P<body>.+)$')
# 同一句但**筛选词跟牌种之间没有「的」**（如「使用海军牌时」）：先剥掉牌种再取筛选。
_STRIPPED_HEAD_RE = re.compile(
    r'^' + _FREQ +
    r'(?:(?P<who>友方|敌方|双方)(?P<unit>单位)?)?'
    r'使用' + _QUANTITY +
    r'(?P<filter>[^，,。]{1,16}?)'
    r'(?P<card>卡牌|指令|命令|牌)(?P<timing>时|后)[，,]\s*(?P<body>.+)$')

_COMPOUND_FILTER_RE = re.compile(r'[或和、]')
_CARD_TOKENS = ('卡牌', '指令', '命令', '牌')
_QUOTED_RE = re.compile(r'[“"][^”"]*[”"]')
# 虚词/比较符/数词：出现在「使用」与牌种之间时是条件、计数或体标记，**不是筛选词**。
# 注意：「本」是**阵营名「日本」的组成部分**，不得整字禁用；「本回合」由 _SELECTOR_CONDITION_RE
# 里的「本回合」单独判定（实测：把「本」写进字符集会把「日本牌」误判成条件句）。
_FORBIDDEN_FILTER_CHARS = r'过了的第若如每当最所任意<>＝=≥≤'
_SELECTOR_CONDITION_RE = re.compile(r'花费|不小于|不大于|攻击力|防御力|指挥点|明牌|隐蔽|本回合')
# 条件/时序从句头：本层不接（但要在清单里与原拒绝区分开）。
_CLAUSE_CONDITION_RE = re.compile(
    r'^(?:若|如果|当|每回合|一回合|下个|第|双方只能|双方|敌方|友方)?'
    r'[^，,。]{0,24}?(?:使用|打出|具有|获得|行动|部署|受到|抽|弃)[^，,。]{0,24}?[时后][，,]')
# 只写在正文里的条件句（如「若是本回合使用的第一张指令，…」「若攻击力不小于 10，…」）——
# 条件标记出现在**任一子句**开头，说明该子句是条件而非效果，后果未建模，先拒绝。
_BODY_CONDITION_RE = re.compile(r'^(?:若|如果|若是|当)')
_BODY_COMPARISON_RE = re.compile(r'不小于|不大于|大于|小于|等于')
_CLAUSE_SPLIT_RE = re.compile(r'[。，]')
_CLAUSE_LEAD_RE = re.compile(r'^(?:然后|再|并|且|之后)')

_SIDE_CONDITIONS = {
    '友方': ('actor_owner_is_played_side',),
    '敌方': ('actor_owner_is_opponent_of_played_side',),
    '双方': ('actor_owner_is_played_side', 'actor_owner_is_opponent_of_played_side',
             'either_played_side_matches'),
}
# 时序：现有 order_played 广播点在**指令结算之后**（match_session.py:255-256）。本字段如实
# 记录牌文写的是「使用时」还是「使用后」，调用方据此选择广播时机或标注口径差异。
_TIMING_CONDITIONS = {TIMING_ON: ('timing_on_play',), TIMING_AFTER: ('timing_after_play',)}


@dataclass(frozen=True)
class PlayedCardProgram:
    """「使用 X 牌时/后」观察者的显式计划（不可变）。

    steps 与 `event_program.Step` 同形（template／body／target），可直接喂
    `execute_program`；conditions 是**建议名**，落点由调用方决定。
    """
    who: str                 # 友方｜敌方｜双方
    filter: str              # 筛选词原文；'' 表示无筛选（任意牌）
    timing: str              # 时｜后
    steps: tuple             # (Step, ...)
    conditions: tuple        # 建议的条件名（含 event_program 既有名与新建议名）
    card_kind: str           # 指令｜命令｜牌｜卡牌（牌文原样）
    frequency: str           # '' ｜ 一回合一次 ｜ 每回合 …（牌文原样；建议由调用方落占用记录）
    body: str                # 正文原文
    default_who: bool = False  # True＝牌文没写「友方/敌方」，本规划器按 friendly 缺省


def _extract_card_filter(raw):
    """从字符串里剥掉量词「N 张/一张」、牌种「牌/指令/命令/卡牌」与结尾「的」，取出筛选词。"""
    text = (raw or '').strip()
    text = re.sub(r'^(?:\d+\s*张|一张)\s*', '', text).strip()
    changed = True
    while changed:
        changed = False
        for token in _CARD_TOKENS:
            if text.endswith(token):
                text = text[:-len(token)].strip()
                changed = True
    if text.endswith('的'):
        text = text[:-1].strip()
    return text


def filter_supported(word):
    """筛选词**有依据可用**吗（只看"这个词我们认得"，不查具体实例）。

    空词＝无筛选（任意牌）→ True。其余走两条既有路径：
      · `effect_lang._parse_unit_filter`（阵营／兵种／<阵营><兵种> 拼接）
      · `keywords.attribute_for_word`（词条中文名 → 卡池属性键）
    两边都判不出来 → False（调用方据此整条拒绝，不得静默不触发）。
    """
    if not word:
        return True
    if _QUOTED_RE.search(word):
        return False
    if re.search('[%s]' % _FORBIDDEN_FILTER_CHARS, word):
        return False          # 体标记/条件/计数/比较符不是筛选词
    if effect_lang._parse_unit_filter(word) is not None:
        return True
    return keywords.attribute_for_word(word) is not None


def _body_has_condition(body):
    """正文里是否有条件子句（子句开头「若/如果/当」或含比较式）——有 → 本层不接。"""
    for fragment in _CLAUSE_SPLIT_RE.split(body or ''):
        fragment = _CLAUSE_LEAD_RE.sub('', fragment).strip()
        if not fragment:
            continue
        if _BODY_CONDITION_RE.match(fragment) or _BODY_COMPARISON_RE.search(fragment):
            return True
    return False


def _refusal(text):
    """本层不接时给出**具体原因**（供逐卡清单分类；不影响正常路径）。"""
    stripped = (text or '').strip()
    if not stripped:
        return 'empty_text'
    head = stripped.split('，')[0].split(',')[0]
    if _QUOTED_RE.search(head):
        return 'quoted_named_card'
    freq = _FREQ_PREFIX_RE.match(stripped)
    if freq and not stripped[freq.end():].strip():
        return 'empty_trigger'
    if '随机' in stripped:
        return 'random_target'
    for pattern in (_PLAYED_HEAD_RE, _STRIPPED_HEAD_RE):
        match = pattern.match(stripped)
        if not match:
            continue
        raw = (match.group('prefilter') if pattern is _PLAYED_HEAD_RE
               else match.group('filter')) or ''
        word = _extract_card_filter(raw)
        if re.search('[%s]' % _FORBIDDEN_FILTER_CHARS, word) or \
                _SELECTOR_CONDITION_RE.search(word):
            return 'condition_clause'
        if word and not filter_supported(word):
            return 'unsupported_filter'
        return 'unmapped_clause'
    if _CLAUSE_CONDITION_RE.match(stripped):
        return 'condition_clause'
    return 'not_this_family'


def plan_played_card_detailed(text):
    """带原因版本：返回 (PlayedCardProgram|None, reason|None)。"""
    stripped = (text or '').strip()
    if not stripped:
        return None, 'empty_text'
    if '随机' in stripped:
        return None, 'random_target'
    if _QUOTED_RE.search(stripped.split('，')[0].split(',')[0]):
        return None, 'quoted_named_card'
    match = _PLAYED_HEAD_RE.match(stripped) or _STRIPPED_HEAD_RE.match(stripped)
    if not match:
        return None, _refusal(stripped)
    raw_filter = (match.group('prefilter') if match.re is _PLAYED_HEAD_RE
                  else match.group('filter')) or ''
    if _QUOTED_RE.search(raw_filter):
        return None, 'quoted_named_card'
    if re.search('[%s]' % _FORBIDDEN_FILTER_CHARS, raw_filter) or \
            _SELECTOR_CONDITION_RE.search(raw_filter):
        return None, 'condition_clause'
    if _COMPOUND_FILTER_RE.search(raw_filter) and not filter_supported(raw_filter):
        # 「降雨牌或风暴牌」这类复合筛选：任一子词判不出来就整条拒绝，不做部分匹配。
        return None, 'unsupported_filter'
    filter_word = _extract_card_filter(raw_filter)
    if not filter_supported(filter_word):
        return None, 'unsupported_filter'
    body = match.group('body').strip()
    if not body:
        return None, 'empty_body'
    if _body_has_condition(body):
        return None, 'condition_clause'
    planned = plan_body(body)
    if not planned:
        return None, 'unmapped_clause'
    steps = tuple(Step(template, fragment, target) for template, fragment, target in planned)
    who = match.group('who') or '友方'
    default_who = match.group('who') is None
    timing = match.group('timing')
    frequency = ''
    freq = _FREQ_PREFIX_RE.match(stripped)
    if freq:
        frequency = freq.group(0).strip().rstrip('，,')
    conditions = ('source_on_board', 'source_owner') + _SIDE_CONDITIONS[who] \
        + _TIMING_CONDITIONS[timing] + ('actor_matches_played_filter',)
    if frequency:
        conditions += ('frequency_not_exhausted',)
    return (PlayedCardProgram(who=who, filter=filter_word, timing=timing, steps=steps,
                              conditions=conditions, card_kind=match.group('card'),
                              frequency=frequency, body=body,
                              default_who=default_who), None)


def plan_played_card(text):
    """把「(友方|敌方)(单位)?使用(<筛选>)?(指令|命令|牌)时/后，<正文>」翻成 `PlayedCardProgram`。

    返回 None＝本层不接（形状不支持、筛选词判不出来、或**任一句正文不可映射**）。
    """
    program, _ = plan_played_card_detailed(text)
    return program


def describe():
    """给回执／清单用的自述（本层支持什么、明确不接什么）。"""
    return {
        'module': 'played_card_program',
        'plans': '「(友方|敌方|双方)(单位)?使用(<筛选>)?(指令|命令|卡牌|牌)时/后，<正文>」',
        'filter_basis': ['effect_lang._parse_unit_filter（阵营/兵种）',
                         'keywords.attribute_for_word（词条名）',
                         '空筛选＝任意牌'],
        'refuses': {
            'quoted_named_card': '引号具名卡引用（「使用“爆破”时」）',
            'condition_clause': '条件/计数/数值门槛/体标记（「花费不小于 4」「本回合的第二张」「使用过」）',
            'random_target': '随机目标细则未核实（「随机弃 N 张」「随机对 1 个敌方目标」「随机分配至…」）',
            'unmapped_clause': '正文里任一句落不到 plan_body 形状表',
            'unsupported_filter': '筛选词既非阵营/兵种也非已登记词条（海军/情报/降雨/风暴/晴天/明牌…）',
            'not_this_family': '不是本族触发头（头形不匹配且不含使用从句）',
        },
        'note': '只出规划；执行走 event_program.execute_program，conditions 是建议名，落点由调用方定。',
    }
