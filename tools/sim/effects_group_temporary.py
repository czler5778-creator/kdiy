"""群体临时修正层：`使（所有｜其他｜全体｜全部）友方<筛选>具有 ±N 攻击力/防御力，直到回合结束`。

为什么单列一层：这类句子是**群体**修正，却被历史单体模板 `temporary_buff` 承接
（它按 `获得 +A+B` 命中，且 `requires_target=True`，只改一个目标）——第五十六批加了守卫后
它们退回未命中。实测这批牌（含"抽取："前缀与后续句子）：

  · `4th_alabama`「抽取：使所有友方单位具有 +1 攻击力，直到回合结束。」
  · `burning_sun`「使所有友方空军具有 +3 攻击力，直到回合结束。」
  · `close_combat`「使所有友方步兵具有 +3 攻击力，直到回合结束。」
  · `rally`「使所有友方单位具有 +1 攻击力，直到回合结束。移除其压制。抽 1 张牌。」（群体增益那一句）

## 三条硬口径

1. **整句锚定**：命中的那一句必须被本层语法**整句**解释（句末就是"直到回合结束"）。
   牌文里另有别的句子不影响（`rally` 的第 2／3 句是别的层的事，历史 `draw` 仍会命中它）。
2. **范围词只有一个来源**：`scope`（所有／其他／全体／全部）与筛选词段直接复用
   `effects_aura.STATIC_AURA_HEAD_RE` 的闭集，筛选词解析复用 `effects_aura._parse_unit_filter`
   （后者又是 effect_lang 的同一份口径）。本模块**不定义任何范围词字典/元组**；源码层面的
   静态断言 `_assert_no_second_scope_table()` 在 import 时执行（用 `ast` 扫本文件全部字符串
   字面量，出现范围词即报错）。取不到共享闭集时**拒绝编译**，不自己写一份。
3. **临时修正走既有 `temporary_buffs` 机制**：与历史 `temporary_buff` 逐字同口径——
   `attack_delta`／`defense_delta` 立即写回，并登记 `(当前回合, 攻击增量, 防御增量)`；
   回合结束时由 `turn_flow.TurnFlow.end` 的 `expire_temporary_buffs(gs.turn)` 清除。
   **不新造时长机制**。

## 明确拒绝（真实牌文，测试里逐卡断言不命中）

  · `heatwave`「使所有陆军具有 +2 攻击力，空军具有 +3 攻击力，直到回合结束。」：没有"友方"
    范围词，且同句并列两组范围——"所有陆军"是否含敌方未核实 → 拒绝。
  · `for_the_emperor`「使所有友方日本单位具有 +1 攻击力和 -1 行动花费，直到回合结束。」：
    同句还改**行动花费**，而 `temporary_buffs` 账只有攻/防两个槽，没有行动花费的到期机制
    → 只做攻防那一半就是"部分语义当完整"，整条拒绝。
  · `101st_bezhitsa`「友方回合开始时，使友方单位获得 +2 攻击力，失去 2 个指挥点。」：
    用的是"获得"且**没有"直到回合结束"** → 不是临时修正（Lead 点名的反例）。
  · `model_25`／`old_hares`／`burst_of_fire`：单体写法（"使 1 个…"），不是群体。
  · `blitzkrieg`：是"获得"＋"前线所有友方单位"，且同句改行动花费 → 拒绝。
  · `katzmann_regiment`／`a20_havoc`／`3rd_kure_snlf`／`35th_rifle_regiment`：改的是
    花费／行动花费，不是攻防 → 拒绝。
  · `scatter_tactics`：敌方群体＋"获得"＋句首触发从句 → 归触发层。
  · `defiant_mk_i`／`sd_kfz_2509`／`kawasaki_ki10`：句首是触发从句（归触发层）。
  · `confusion`／`hudson_mk_iii`／`t19_howitzer`／`volunteer_corps`／`b4_203mm_howitzer`：
    控制／词条／移除／"具有 -3 攻击力"（"受到本单位伤害的单位"这种对象不在闭集里）。
"""
import ast
import pathlib
import re

import effects_aura
from actions import Mutation
from effect_registry import build, declare_priority, pattern

# 本层模板的择优顺序（＝定义顺序）；正例加入前全部是未命中牌
PRIORITY = ('group_temporary_stat',)

# ── 范围词闭集：**只有一个来源**（effects_aura 的共享头段正则）────────────
_SCOPE_GROUP_RE = re.compile(r'\(\?P<scope>([^)]+)\)')
_SHARED = getattr(effects_aura, 'STATIC_AURA_HEAD_RE', None)
_SCOPE_GROUP = _SCOPE_GROUP_RE.search(_SHARED.pattern) if _SHARED is not None else None
# 只**读取**共享闭集，不定义本地表；空元组＝共享闭集不可用时整层拒绝编译
SCOPE_WORDS = tuple(_SCOPE_GROUP.group(1).split('|')) if _SCOPE_GROUP else ()


def _derive_exclude_source_word():
    """问出共享实现里"哪一档范围词表示**排除来源**"，本模块不写死那个词。

    做法：给 `effects_aura` 的静态光环构造器逐个喂范围词（**用变量拼**，不落字面量），
    看哪一个产出 `exclude_source=True`。取不到就返回 None → 整层拒绝编译。
    """
    for word in SCOPE_WORDS:
        compiled = build('static_stat_aura', None, None,
                         '%s友方单位具有 +1 攻击力。' % word, None)
        if compiled and compiled.get('exclude_source'):
            return word
    return None


# 共享实现里表示"排除来源"的那一档（None＝推不出来，整层拒绝编译）
EXCLUDE_SOURCE_WORD = _derive_exclude_source_word()


def _assert_no_second_scope_table():
    """静态断言：本模块**没有第二张范围词表**（范围词只来自 effects_aura 的闭集）。

    做法：读本文件源码 → `ast` 取全部**字符串字面量**（注释与 docstring 天然不在其中），
    命中下面任一条即报错：
      · 某个字面量**恰好等于**一个范围词（＝元组/字典里的表元素，如 `('所有', '其他')`）；
      · 某个字面量里出现**两个以上**不同范围词（＝拼出来的词表或 `所有|其他|…` 交替式）。
    只是行文里提到一个范围词（如说明文字里的"排除来源那一档"）不算表，放行。
    词表本身是从 effects_aura 读来的，本函数不写死任何范围词。
    """
    source = pathlib.Path(__file__).read_text(encoding='utf-8')
    tree = ast.parse(source)
    # 说明文字（模块/函数/类 docstring）不算"表"：本层文档本来就要列举范围词
    docstrings = set()
    for node in ast.walk(tree):
        body = getattr(node, 'body', None)
        if (isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                and body and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)):
            docstrings.add(id(body[0].value))
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
            continue
        if id(node) in docstrings:
            continue
        words = [word for word in SCOPE_WORDS if word and word in node.value]
        if node.value in SCOPE_WORDS or len(set(words)) > 1:
            raise AssertionError(
                'effects_group_temporary 不得自带范围词表：字面量 %r 命中 %s'
                '（范围词只有一个来源：effects_aura.STATIC_AURA_HEAD_RE）'
                % (node.value, sorted(set(words))))
    return True


# import 时执行（响亮失败）：本模块源码里不允许出现范围词字面量
_assert_no_second_scope_table()

# 结算时机前缀：不是效果本身，允许出现在效果句首（`4th_alabama` 的"抽取："）
EFFECT_PREFIXES = ('部署：', '亡计：', '指令：', '抽取：', '揭示：', '钳击：')
# 句末时长（唯一接受的时长写法；不新造时长机制）
UNTIL_END = '直到回合结束'
# 数值段：±N 攻击力/防御力 ＋ 句末"直到回合结束"
BONUS_RE = re.compile(r'(?P<sign>[+-])(?P<value>\d+) *(?:点)?(?P<attr>攻击力|防御力)'
                      r' *[，,]? *' + UNTIL_END)

ASSUMPTION = ('临时修正走既有 temporary_buffs 账：立即写回 attack_delta／defense_delta，并登记'
              '(当前回合, 攻击增量, 防御增量)，由 turn_flow 回合结束时的 expire_temporary_buffs'
              '清除（与历史 temporary_buff 同口径）；范围词与筛选词分别复用'
              ' effects_aura.STATIC_AURA_HEAD_RE 与 effects_aura._parse_unit_filter（单一来源）；'
              '要求排除来源的那一档（共享闭集里 exclude_source=True）以调用方传入的 target 为'
              '来源，未传 target 时按"不排除"处理并标注 source_known=False')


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


def _parse_unit_filter(raw):
    """筛选词解析**复用** effects_aura._parse_unit_filter（同一份口径）；取不到就拒绝。"""
    parser = getattr(effects_aura, '_parse_unit_filter', None)
    if parser is None:
        return None
    return parser(raw)


def _match_head(sentence):
    """整句锚定：该句（剥掉结算前缀与句首"使"）必须被共享头段整句解释。"""
    if _SHARED is None:
        return None                      # 共享闭集不可用 → 整层拒绝编译
    body = _strip_prefix(sentence)
    if body.startswith('使'):
        body = body[1:].strip()
    if UNTIL_END not in body:
        return None
    return _SHARED.fullmatch(body)


def _other(side):
    return 'opp' if side == 'self' else 'self'


def _matches(gs, inst, spec):
    card = gs.facts.get(inst.card_id)
    if spec.get('types') and card.get('type') not in spec['types']:
        return False
    if spec.get('factions') and card.get('faction') not in spec['factions']:
        return False
    return True


@pattern('group_temporary_stat')
def _group_temporary_stat(actions, side, text, card_id):
    """使（所有｜其他｜全体｜全部）友方<筛选>具有 ±N 攻击力/防御力，直到回合结束。"""
    head = None
    for sentence in _sentences(text):
        found = _match_head(sentence)
        if found is None:
            continue
        if head is not None:
            return None                  # 两句都像本层模板 → 说不清，拒绝
        head = found
    if head is None:
        return None
    scope = head.groupdict().get('scope')
    if scope not in SCOPE_WORDS:
        return None                      # 范围词必须来自共享闭集
    if EXCLUDE_SOURCE_WORD is None:
        return None                      # 推不出"排除来源"那一档 → 拒绝编译（不猜）
    bonus = BONUS_RE.fullmatch(head.group('bonus').strip())
    if bonus is None:
        return None                      # 数值段没被整段解释（如"和 -1 行动花费"）→ 拒绝
    value = int(bonus.group('value'))
    if not value:
        return None                      # ±0 是空操作 → 拒绝
    amount = value if bonus.group('sign') == '+' else -value
    attr = bonus.group('attr')
    attack = amount if attr == '攻击力' else 0
    defense = amount if attr == '防御力' else 0
    filter_text = head.group('filter')
    spec = _parse_unit_filter(filter_text)
    if spec is None:
        return None
    types = spec.get('types') or None
    factions = spec.get('factions') or ((spec['faction'],) if spec.get('faction') else None)
    spec = {'types': tuple(types) if types else None,
            'factions': tuple(factions) if factions else None,
            'exclude_source': scope == EXCLUDE_SOURCE_WORD}

    def run(actions_, side_, target=None):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法改写面板',
                    'attack': attack, 'defense': defense, 'scope': scope,
                    'assumption': ASSUMPTION}
        gs = actions_.gs
        source = getattr(target, 'inst', None) if spec['exclude_source'] else None
        hits, skipped = [], []
        for inst in gs.players[side_].units_on_board():
            if source is not None and inst.inst == source:
                continue
            if not _matches(gs, inst, spec):
                skipped.append(inst.inst)
                continue
            inst.attack_delta += attack
            inst.defense_delta += defense
            inst.temporary_buffs.append((gs.turn, attack, defense))
            actions_.mutations.append(Mutation('group_temporary_buff', inst,
                                               attack=attack, defense=defense,
                                               expires_at_turn=gs.turn))
            hits.append(inst.inst)
        return {'ok': True, 'attack': attack, 'defense': defense, 'scope': scope,
                'filter': filter_text, 'hits': hits, 'skipped': skipped,
                'expires_at_turn': gs.turn, 'source_known': target is not None,
                'assumption': ASSUMPTION}
    return {'name': 'group_temporary_stat', 'attack': attack, 'defense': defense,
            'scope': scope, 'filter': filter_text, 'types': spec['types'],
            'factions': spec['factions'], 'exclude_source': spec['exclude_source'],
            'until': UNTIL_END, 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}


# 本层在全局择优顺序里的位置：顺序＝定义顺序（层内注册顺序）
declare_priority(PRIORITY)
