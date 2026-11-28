"""条件槽 v1（口径 A 第 14 轮，所有者顺序第②步）：把「若<盘面谓词>，<从句>」从 fail-closed 变成**真执行**。

背景与范围（**刻意很窄**）
--------------------------
第 8～13 轮给五条执行路径加了「含未建模条件 ⇒ fail-closed」守卫。那是**正确但保守**：
`ITEM-0091-PARTIAL-COMPILE-CLAUSE-DROP` 一直挂着"条件槽最小实现"。

本模块只做 v1，覆盖**纯盘面谓词**两类（可在执行时刻无歧义求值）：
  · `若有友方<筛选词>`（盘面上是否存在满足筛选词的友方单位）；
  · `若(剩余)指挥点数为/不小于 N`。
**v1 明确不做**（继续 fail-closed，宁可保守）：
  · 依赖**前句结果**的条件（`若其被消灭`／`若如此做`／`若没有`）——需要结果绑定与事件账本；
  · 依赖**回合/构筑历史**的条件（`若是本回合部署的第一个单位`／`若是构筑之外的牌`／`若是唯一友方单位`）；
  · `改为`（替换式）——需要"主句不执行"的替换语义；
  · 目标依赖型条件（`若是坦克` 指**目标**）——需要目标槽先落地。

判据（不猜）：句子切不完、条件形态不认识、**任一子句不可映射** ⇒ 返回 None（整条交回 fail-closed）。
"""
import dataclasses
import re

import effect_lang
from event_program import _filter_ok, _filter_supported, plan_body

# 「若有友方<筛选词>」：筛选词交给 effect_lang 的既有口径（无依据的筛选词会被拒绝）
FRIENDLY_FILTER_RE = re.compile(r'^若有友方(?P<filter>[^，。]{1,10})$')
# 「若(剩余)指挥点数为/不小于/大于等于 N」
# 「若(剩余)指挥点数为 N」＝**精确等于**；「不小于/大于等于 N」＝至少。
# task-22 独立验证指出：早期把两种写法统一按"至少"求值、依据串也写成"不小于"（措辞与语义不符）。
# 现在拆成两个 kind，各自如实求值并写各自的依据串（当前无接线卡用到「为」，但语义必须正确）。
CP_EXACT_RE = re.compile(r'^若(?:剩余)?指挥(?:点|点数)为\s*(?P<n>\d+)$')
CP_AT_LEAST_RE = re.compile(r'^若(?:剩余)?指挥(?:点|点数)(?:不小于|大于等于)\s*(?P<n>\d+)$')
# goal 第 5 批：「若是敌方回合」／「若是友方回合」／「若为敌方回合」——回合归属条件。
SIDE_ACTIVE_RE = re.compile(r'^若(?:是|为)(?P<side>敌方|友方)回合$')
# goal 第 7 批：**本单位本回合消灭过单位**——读 `gs.kills_by_turn`（唯一写入点＝damage.destroy_unit）。
SELF_KILLED_RE = re.compile(r'^若本回合本单位消灭过(?P<side>敌方|友方)?单位$')
# 轮 169（承接）：`7th_recon`「亡计：若敌方手中有明牌，抽 1 张牌。」——明牌账本用 R44（revealed_state）。
ENEMY_HAND_HAS_REVEALED_RE = re.compile(r'^若敌方手中有明牌$')

DEPLOY_HEAD_RE = re.compile(r'^\s*(?:部署|战吼)\s*[：:]\s*(?P<body>.+)$', re.S)
_SENTENCE_SPLIT_RE = re.compile(r'。')

# 条件从句的形状表：**本模块私有**（不改共享 `BODY_SHAPES`，避免影响部署观察者路径）。
# 每条都要求"形状正则命中 **且** 编译出的模板名与形状声明一致"——这是防半编译的关键闸门
# （例如「获得 +1 攻击力和伏击」会被 `attack_delta` 半编译，故不能给它 `grant_keyword` 形状）。
CONSEQUENT_SHAPES = (
    ("draw", re.compile(r'^抽\s*\d+\s*张牌。?$'), 'none'),
    ("add_named_to_hand", re.compile(r'^将\s*1\s*张[“"][^”"]+[”"]加入(?:手中|手牌)。?$'), 'none'),
    ("grant_keyword", re.compile(r'^获得[^，。]{1,10}。?$'), 'actor'),
    ("action_cost_delta", re.compile(r'^获得\s*[-+]\d+\s*行动花费。?$'), 'actor'),
    ("self_buff", re.compile(r'^获得\s*\+\d+\+\d+。?$'), 'actor'),
    ("attack_delta", re.compile(r'^获得\s*[+-]\d+\s*攻击力。?$'), 'actor'),
)


def plan_clause(fragment):
    """从句 → `(template, 原文, 绑定)`；任一处不成立返回 None（不猜）。"""
    text = (fragment or '').strip().rstrip('。').strip()
    if not text:
        return None
    for template, pattern, binding in CONSEQUENT_SHAPES:
        if not pattern.match(text):
            continue
        compiled = effect_lang.compile_effect(text, 'order')
        if not compiled or compiled['name'] != template:
            continue
        if binding in ('actor', 'source') and not compiled.get('requires_target'):
            continue
        if binding == 'none' and compiled.get('requires_target'):
            continue
        return (template, text, binding)
    return None


@dataclasses.dataclass(frozen=True)
class Condition:
    """一条被识别的条件（`kind` 决定求值方式，`text` 保留原文便于记账）。"""

    kind: str
    text: str
    filter_word: str = ''
    threshold: int = 0
    relative: str = ''

    def basis(self):
        if self.kind == 'cp_at_least':
            return '指挥点数不小于 %d' % self.threshold
        if self.kind == 'cp_exact':
            return '指挥点数等于 %d' % self.threshold
        if self.kind == 'side_is_active':
            return '当前行动方是%s回合' % (self.relative or '友方')
        if self.kind == 'self_killed_this_turn':
            return '本单位本回合消灭过%s单位' % (self.relative or '')
        if self.kind == 'enemy_hand_has_revealed':
            return '敌方手中有明牌'
        return '盘面存在友方%s单位' % (self.filter_word or '')


def parse_condition(sentence):
    """句子 → `Condition`；不认识就 None（不猜）。"""
    text = (sentence or '').strip().rstrip('，,').strip()
    if not text.startswith('若'):
        return None
    match = FRIENDLY_FILTER_RE.match(text)
    if match:
        word = match.group('filter').strip()
        # 筛选词必须**有依据可用**：判不出来就整条不接（与部署观察者同口径）
        if not _filter_supported(word):
            return None
        return Condition('friendly_has_filter', text, filter_word=word)
    match = CP_EXACT_RE.match(text)
    if match:
        return Condition('cp_exact', text, threshold=int(match.group('n')))
    match = CP_AT_LEAST_RE.match(text)
    if match:
        return Condition('cp_at_least', text, threshold=int(match.group('n')))
    # goal 第 5 批（2026-10-16）：**回合归属**条件——「若是敌方回合」／「若是友方回合」／「若为…」。
    # 求值读 `gs.active`（与 `immunity.py` 同一处口径），不另写一份"当前是谁的回合"。
    match = SIDE_ACTIVE_RE.match(text)
    if match:
        return Condition('side_is_active', text, relative=match.group('side'))
    match = SELF_KILLED_RE.match(text)
    if match:
        return Condition('self_killed_this_turn', text, relative=match.group('side') or '')
    if ENEMY_HAND_HAS_REVEALED_RE.match(text):
        return Condition('enemy_hand_has_revealed', text)
    return None


def evaluate(condition, facts, gs, side, actions=None, actor=None):
    """在**执行时刻**求值（返回 `(bool, 依据)`，依据写进日志便于核验）。"""
    if condition.kind == 'cp_at_least':
        cp = int(gs.players[side].command_points)
        ok = cp >= condition.threshold
        return ok, '指挥点数 %d %s %d' % (cp, '≥' if ok else '<', condition.threshold)
    if condition.kind == 'cp_exact':
        cp = int(gs.players[side].command_points)
        ok = cp == condition.threshold
        return ok, '指挥点数 %d %s %d' % (cp, '=' if ok else '≠', condition.threshold)
    if condition.kind == 'friendly_has_filter':
        hits = []
        for inst in gs.players[side].units_on_board():
            # task-22 独立验证指出：被部署单位**已在场**（`Actions.deploy` 先 place 再发事件），
            # 若它自己就匹配自己的筛选词，会把自己算进去。既有同短语先例（`DeployInfantryDiscount`）
            # 的口径是**排除 event.inst**；这里对齐先例：`actor` 不参与本条件。
            if actor is not None and inst is actor:
                continue
            if _filter_ok(actions, inst, condition.filter_word):
                hits.append(inst.inst)
        return bool(hits), '友方（不含本单位）满足「%s」的单位：%s' % (
            condition.filter_word, ','.join(hits) or '无')
    if condition.kind == 'side_is_active':
        relative = getattr(condition, 'relative', None) or '友方'
        want = side if relative == '友方' else ('opp' if side == 'self' else 'self')
        active = getattr(gs, 'active', None)
        ok = active == want
        return ok, '当前行动方 %s，条件要求 %s' % (active, want)
    if condition.kind == 'self_killed_this_turn':
        killer_side = getattr(actor, 'owner', side)
        relative = getattr(condition, 'relative', '')
        if relative == '敌方':
            expected = 'opp' if killer_side == 'self' else 'self'
        elif relative == '友方':
            expected = killer_side
        else:
            expected = None
        rows = []
        for row in (getattr(gs, 'kills_by_turn', None) or {}).get(gs.turn, []):
            if row.get('killer') != getattr(actor, 'inst', None):
                continue
            if expected is not None and row.get('victim_owner') != expected:
                continue
            rows.append(row)
        return bool(rows), '本单位本回合消灭的单位：%s' % (
            ','.join(row.get('victim') or '' for row in rows) or '无')
    if condition.kind == 'enemy_hand_has_revealed':
        # R44：明牌＝revealed_state 账本（情报补看会写账本）；这里只做「敌方手牌中是否有明牌」。
        import revealed_intel_bridge as bridge
        enemy = 'opp' if side == 'self' else 'self'
        amount = bridge.count(gs, enemy)
        return amount > 0, '敌方明牌 %d 张' % amount
    return False, '未支持的条件'


def split_conditional(sentence):
    """「若<条件>，<从句>」→ (condition, 从句原文)；不成立返回 None。"""
    text = (sentence or '').strip().rstrip('，,').strip()
    if not text.startswith('若'):
        return None
    parts = re.split(r'[，,]', text, maxsplit=1)
    if len(parts) != 2 or not parts[1].strip():
        return None
    condition = parse_condition(parts[0])
    if condition is None:
        return None
    consequent = parts[1].strip().rstrip('。').strip()
    if not consequent:
        return None
    return condition, consequent


def plan_deploy_conditional(text, card_type=None):
    """部署正文 → 显式条件计划；不满足 v1 范围就 None（交回 fail-closed）。

    两种形状都支持（实测部署条件卡只有这两种）：
      · 两段式：`部署：<主句>。若<条件>，<从句>。`（有主句，条件成立时**追加**从句）
      · 整句条件：`部署：若<条件>，<从句>。`（没有主句，条件成立时才执行从句）
    """
    match = DEPLOY_HEAD_RE.match((text or '').strip())
    if not match:
        return None
    body = match.group('body').strip()
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(body) if s.strip()]
    if not sentences:
        return None
    if len(sentences) >= 2:
        main_text = sentences[0].rstrip('。').strip()
        split = split_conditional(sentences[1])
        if split is None:
            return None
        condition, consequent = split
        # 只支持"主句＋条件从句"两段式；还有第三句就交回 fail-closed
        if len([s for s in sentences[2:] if s.strip()]) > 0:
            return None
        main_steps = plan_body(main_text)
        if not main_steps:
            return None
        kind = 'also'
    else:
        split = split_conditional(sentences[0])
        if split is None:
            return None
        condition, consequent = split
        main_text = ''
        main_steps = ()
        kind = 'only'
    clause = plan_clause(consequent)
    if clause is None:
        return None
    consequent_steps = (clause,)
    return {'main': main_steps, 'condition': condition, 'consequent': consequent_steps,
            'main_text': main_text, 'consequent_text': consequent, 'kind': kind}


def run_steps(actions, side, steps, actor, record):
    """按 `plan_body` 的绑定执行（none／actor／source 三种；v1 里 actor 就是被部署实例）。"""
    results = []
    for template, fragment, binding in steps:
        compiled = effect_lang.compile_effect(fragment, 'order')
        if compiled is None or compiled['name'] != template:
            return {'ok': False, 'reason': '步骤编译失败：%s' % fragment}
        kwargs = {}
        if binding in ('actor', 'source'):
            if actor is None:
                return {'ok': False, 'reason': '需要实例但事件没有主体'}
            kwargs['target'] = actor
        elif compiled.get('requires_target'):
            # 与 `execute_program` 同口径：需要目标的模板不得绑成 none（否则是错执行）
            return {'ok': False, 'reason': '该效果需要指定目标（v1 不接）：%s' % fragment}
        try:
            outcome = compiled['run'](actions, side, **kwargs)
        except Exception as exc:                                # noqa: BLE001
            outcome = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
        results.append({'template': template, 'binding': binding, 'result': outcome})
        record.append({'template': template, 'binding': binding, 'body': fragment,
                       'result': outcome})
    return {'ok': True, 'steps': results}
