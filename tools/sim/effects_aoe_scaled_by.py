r"""群体缩放伤害族：`对所有敌方目标造成等同于<友方X数>的伤害`。

为什么单列一层：拆分后新增模板写在各自的 `effects_*.py`，由
`effect_registry.discover()` 按文件名自动发现——**不需要也不得**修改 effect_lang.py。

## 承接的真实牌（Lead 用 tools/sim/next_families.py 实测选出，本族 2 张）

  · regia_aeronautica（意大利皇家空军）「对所有敌方目标造成等同于友方空军数的伤害。」
        → 友方空军数＝本方场上 type ∈ (fighter, bomber) 的单位数
  · the_empire_strikes（帝国进击）「对所有敌方目标造成等同于友方轰炸机数 +1 的伤害。」
        → 友方轰炸机数 + 1

拆分前这 2 张都是"未命中"：历史 `aoe_damage_all` 只认**固定数值**
（`对所有敌方(?:单位|目标)造成 *(\d+) *点伤害`），"造成等同于…"没有数字，所以不命中。

## 判定与边界（宁可拒绝也不近似）

1. **整句锚定**：牌文必须**只有这一句**效果句（`。；` 切分后恰好 1 句），允许句首的
   结算时机前缀（部署：／亡计：／指令：，与 effects_targeting 同口径——前缀不是效果本身）。
   同句还带别的结算、或牌文另有未建模句子的，一律不命中（不做半编译）。
2. **缩放依据只允许已建模的计数**：`友方<过滤>数`，过滤词表**复用**
   `effect_lang._parse_unit_filter`（同一份口径，不重写第二张词表）：已登记兵种
   （空军／陆军／战斗机／轰炸机／步兵／坦克／炮兵）、已登记阵营（英国／德国／…／中立）、
   以及两者的并集（"空军或步兵"、"美国单位"）；`单位` 裸词＝本方全部场上单位。
   引号卡名、未登记词（精英／海军／特种／主国／流亡／明牌…）由该解析器**拒绝**。
   取不到该解析器时**拒绝编译**、取不到运行期校验器（`_filter_ok`）时**拒绝执行**
   （与 effects_targeting 同口径，不自己猜一份，也不把"校验器缺失"降级成"计数 0"）。
3. **只允许 `+N` 修正**：牌文写 `-N` 的写法（本族无真实正例）不命中——伤害量算出负数
   没有已建模口径，不猜。
4. **敌方目标＝敌方场上单位**：与历史 `aoe_damage_all` 完全同口径（**不含**敌方总部），
   敌方场上没有单位时不把伤害转移到总部。
5. **说不清的依据一律拒绝**（真实反例，见测试）：
   act_on_the_intel「…等同于敌方明牌数量的伤害。」（明牌数未建模）、
   stars_stripes「对敌方支援阵线所有单位造成等同于该阵线单位数的伤害。」（阵线单位数＋
   "对…所有单位"形状不同）、ijn_shinano「造成等同于所有单位数的伤害，随机分配至所有敌方目标。」
   （双方合计＋随机分配，形状不同）。

## 未核实口径（写进编译结果与每次执行的 `assumption`，不当作已核实）

见 `ASSUMPTION`：计数含施放者自身（牌文无"其他"）；被抑制／压制／隐蔽的单位**仍计入**；
"敌方目标"不含敌方总部。

随机：本模板不涉及随机（不调用 `actions.rng`，也不用 Python 全局 random）。
"""
import re

from actions import Mutation
from damage import damage_unit
from effect_registry import declare_priority, pattern

# 本层只有一条模板；声明顺序＝定义顺序（文件末尾交给注册表）
PRIORITY = ('aoe_scaled_by_friendly_count',)

# 结算时机前缀（不是效果本身，允许出现在效果句首；与 effects_targeting 同口径）
EFFECT_PREFIXES = ('部署：', '亡计：', '指令：')

# 整句：对所有敌方目标造成等同于友方<过滤>数[ +N]的伤害
# 反例（都不命中，见测试）：'对 1 个敌方目标造成等同于敌方明牌数量的伤害。'
#                          '对敌方支援阵线所有单位造成等同于该阵线单位数的伤害。'
#                          '造成等同于所有单位数的伤害，随机分配至所有敌方目标。'
AOE_SCALED_BY_RE = re.compile(
    r'对所有敌方目标造成等同于友方(?P<by>[^，。]{1,12}?)数(?P<mod>\s*\+\s*\d+\s*)?的伤害')

ASSUMPTION = ('计数＝本方**场上**单位中满足该兵种/阵营过滤者（含施放者自身，牌文无"其他"）；'
              '被抑制/压制/隐蔽的单位仍计入（未核实）；"敌方目标"沿用 aoe_damage_all 口径'
              '＝敌方场上单位、不含敌方总部（未核实）；敌方场上无单位时不转移伤害到总部')


def _sole_effect_sentence(text):
    """整句锚定：恰好一句效果句时返回（剥掉句首结算前缀），否则 None。"""
    sentences = [part.strip() for part in re.split(r'[。；]', text or '') if part.strip()]
    if len(sentences) != 1:
        return None
    out = sentences[0]
    changed = True
    while changed:
        changed = False
        for prefix in EFFECT_PREFIXES:
            if out.startswith(prefix):
                out = out[len(prefix):].strip()
                changed = True
    return out


def _parse_filter(raw):
    """把"空军"／"苏联单位"／"空军或步兵"解析为 {'types','faction','factions'}；说不清返回 None。

    过滤词表**复用** effect_lang._parse_unit_filter（单一实现）。惰性 import：本模块在
    effect_lang 的 `discover()` 里被 import，模块级 import 会造成半初始化依赖。取不到该
    解析器时返回 None → 整条模板不命中（不猜一份解析规则）。
    """
    import effect_lang
    parser = getattr(effect_lang, '_parse_unit_filter', None)
    if parser is None:
        return None
    return parser(raw)


def _filter_checker():
    """取 effect_lang._filter_ok（兵种／阵营校验的**单一实现**）；取不到返回 None。

    取不到时调用方必须**拒绝执行**：把"校验器不可用"降级成"没有任何单位通过"会静默把
    伤害算成 0，那是近似而不是拒绝。
    """
    import effect_lang
    return getattr(effect_lang, '_filter_ok', None)


@pattern('aoe_scaled_by_friendly_count')
def _aoe_scaled_by_friendly_count(actions, side, text, card_id):
    """对所有敌方目标造成等同于<友方X数>（＋N）的伤害。

    正例 regia_aeronautica／the_empire_strikes；判定与未核实口径见模块 docstring。
    """
    sentence = _sole_effect_sentence(text)
    if sentence is None:
        return None
    match = AOE_SCALED_BY_RE.fullmatch(sentence)
    if not match:
        return None
    raw = match.group('by').strip()
    spec = _parse_filter(raw)
    if spec is None:
        return None
    modifier = int(re.sub(r'\s+', '', match.group('mod'))[1:]) if match.group('mod') else 0
    based_on = '友方%s数' % raw

    def run(actions_, side_, target=None):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法统计友方场上单位'}
        checker = _filter_checker()
        if checker is None:
            return {'ok': False, 'reason': '兵种/阵营过滤校验器不可用，拒绝执行（不猜）'}
        count = sum(1 for inst in actions_.gs.players[side_].units_on_board()
                    if checker(actions_, inst, spec))
        value = count + modifier
        opponent = 'opp' if side_ == 'self' else 'self'
        hits, actual = [], {}
        for inst in list(actions_.gs.players[opponent].units_on_board()):
            actual[inst.inst] = damage_unit(actions_, inst, value)
            actions_.mutations.append(Mutation('aoe_damage', inst, value=value,
                                               scaled_by=based_on))
            hits.append(inst.inst)
        return {'ok': True, 'damage': value, 'damage_requested': value,
                'count': count, 'modifier': modifier, 'based_on': based_on,
                'hits': hits, 'actual_damage': actual, 'assumption': ASSUMPTION}

    return {'name': 'aoe_scaled_by_friendly_count', 'based_on': based_on,
            'filter': {'types': spec['types'], 'faction': spec['faction'],
                       'factions': spec['factions']},
            'modifier': modifier, 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}


declare_priority(PRIORITY)
