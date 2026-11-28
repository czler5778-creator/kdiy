"""「复制」效果层（ITEM-0091，2026-10-16；goal 第 3 批）。

接通三张 `derivable-now` 的复制牌（原语在 `copy_ops`，本层只做句式与主体判定）：

  · `47th_infantry_regiment_vet`「移至前线时，将 1 个本单位的复制加入相邻处。」 → `copy_self_to_adjacent`
        （由既有 `event_hooks.on_unit_moved` 传被移动者，模板声明 `self_instance`）
  · `sb2c_helldiver`「友方额外获得 1 个指挥点槽时，将 1 张本单位的复制加入手牌。」 → `copy_self_to_hand`
        （**编译已通；执行仍需"获得额外槽时"观察者** ⇒ 欠账写在承接里，不在本层假装已接线）
  · `mother_russia`「将每张本回合被消灭的友方苏联单位的复制加入手牌。」 → `copy_dead_this_turn_to_hand`
        （指令，打出即结算；"本回合被消灭"读 `copy_ops.dead_this_turn`，写入点＝`damage.py`）

编译前的触发从句被 `mask_trigger_clauses` 替换成 `〇`，故三条正则都容忍 `〇+，` 前缀。
拒绝优先：主体说不清（"随机"、未登记阵营、缺主体）一律返回 None。
"""
import re

from copy_ops import copy_to_adjacent, copy_to_hand, dead_this_turn
from effect_lang import FACTION_WORDS
from effect_registry import declare_priority, pattern

declare_priority(('copy_self_to_adjacent', 'copy_self_to_hand', 'copy_dead_this_turn_to_hand'))

MASKED_PREFIX = r'^(?:[^，。]{0,30}[，,]\s*)?'
SELF_ADJACENT_RE = re.compile(MASKED_PREFIX + r'将 *1 *个本单位的复制加入相邻处。?$')
# goal 轮 58：牌文有**两种同义写法**——「加入手牌」（多数）与「加入手中」（`7075_aluminium` 的
# 授予亡计内层）⇒ 一并接受（同义，不是放宽语义）。
SELF_HAND_RE = re.compile(MASKED_PREFIX + r'将 *1 *张本单位的复制加入(?:手牌|手中)。?$')
# goal 第 6 批：杀伤触发里的「将被消灭单位的复制加入手牌。」——主体是**被消灭者**，
# 由 kill 观察者把受害实例当 target 传入（计划声明 `requires_victim`）。
KILLED_HAND_RE = re.compile(MASKED_PREFIX + r'将被消灭单位的复制加入手牌。?$')
DEAD_HAND_RE = re.compile(r'^将每张本回合被消灭的(?P<filter>[^，。]{0,14}?)的复制加入手牌。?$')
# 条件从句守卫（与 turn_flow／event_hooks／deploy_effects 同口径）：
# `442nd_infantry_regiment`「亡计：**若是敌方回合**，将 1 张本单位的复制加入手牌。」这类写法若被
# 掩码后当无条件执行，就会改错状态 ⇒ 出现若/如果/否则一律返回 None（fail-closed，不猜）。
UNMODELED_COND_RE = re.compile(r'若|如果|否则')
# 已建模的条件前缀（goal 第 5 批）：回合归属——「（亡计：）若是敌方/友方回合，<效果>」。
# 求值在 `run` 内做（读 gs.active），条件为假时零改动并如实记录；其余若/如果/否则仍整条拒绝。
TURN_CONDITION_RE = re.compile(r'^(?:亡计：|部署：|指令：)?若(?:是|为)(?P<side>敌方|友方)回合\s*[，,]\s*')


def _split_turn_condition(text):
    """摘出「若是<敌方|友方>回合，」前缀 → (相对方 或 None, 余下正文)。"""
    raw = (text or '').strip()
    match = TURN_CONDITION_RE.match(raw)
    if match is None:
        return None, raw
    return match.group('side'), raw[match.end():].strip()


def _with_condition(run, relative):
    """把回合归属条件包在 `run` 外面：条件为假 ⇒ 零改动并记录。"""
    if relative is None:
        return run

    def runner(actions_, side_, **kwargs):
        want = side_ if relative == '友方' else ('opp' if side_ == 'self' else 'self')
        active = getattr(actions_.gs, 'active', None)
        if active != want:
            return {'ok': True, 'skipped': 'condition_false', 'condition': '若是%s回合' % relative,
                    'active_side': active}
        return run(actions_, side_, **kwargs)

    return runner


@pattern('copy_self_to_adjacent')
def _copy_self_to_adjacent(actions, side, text, card_id):
    """将 1 个本单位的复制加入相邻处（作用于被移动/被触发的本单位）。"""
    relative, body = _split_turn_condition(text)
    if UNMODELED_COND_RE.search(body):
        return None
    if SELF_ADJACENT_RE.match(body) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '需要本单位实例（自指约定）'}
        result = copy_to_adjacent(actions_.gs, target, mutations=actions_.mutations)
        return dict(result, source=target.inst)

    return {'name': 'copy_self_to_adjacent', 'run': _with_condition(run, relative),
            'requires_target': False, 'self_instance': True,
            'condition': ('若是%s回合' % relative) if relative else None}


@pattern('copy_self_to_hand')
def _copy_self_to_hand(actions, side, text, card_id):
    """将 1 张本单位的复制加入手牌（作用于被触发的本单位）。"""
    relative, body = _split_turn_condition(text)
    if UNMODELED_COND_RE.search(body):
        return None
    if SELF_HAND_RE.match(body) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '需要本单位实例（自指约定）'}
        result = copy_to_hand(actions_.gs, target.card_id, target.owner,
                              mutations=actions_.mutations)
        out = {'ok': True}
        out.update(result)
        out.update(source=target.inst, card_id=target.card_id)
        return out

    return {'name': 'copy_self_to_hand', 'run': _with_condition(run, relative),
            'requires_target': False, 'self_instance': True,
            'condition': ('若是%s回合' % relative) if relative else None}


@pattern('copy_killed_to_hand')
def _copy_killed_to_hand(actions, side, text, card_id):
    """将被消灭单位的复制加入手牌（主体＝**被消灭者**，由杀伤观察者当 target 传入）。"""
    turn_relative, body = _split_turn_condition(text)
    if UNMODELED_COND_RE.search(body):
        return None
    if KILLED_HAND_RE.match(body) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '需要被消灭单位的实例', 'assumption': ASSUMPTION}
        result = copy_to_hand(actions_.gs, target.card_id, side_, mutations=actions_.mutations,
                              reason='copy_killed')
        out = {'ok': True}
        out.update(result)
        out.update(killed=target.inst, card_id=target.card_id)
        return out

    return {'name': 'copy_killed_to_hand', 'run': _with_condition(run, turn_relative),
            'requires_target': True, 'requires_victim': True,
            'condition': ('若是%s回合' % turn_relative) if turn_relative else None}


@pattern('copy_dead_this_turn_to_hand')
def _copy_dead_this_turn_to_hand(actions, side, text, card_id):
    """将每张本回合被消灭的<友方><阵营>单位的复制加入手牌。"""
    turn_relative, body = _split_turn_condition(text)
    if UNMODELED_COND_RE.search(body):
        return None
    match = DEAD_HAND_RE.match(body)
    if match is None:
        return None
    raw = match.group('filter').strip()
    relative, faction, rest = None, None, raw
    for word, value in (('友方', 'self'), ('敌方', 'opp')):
        if rest.startswith(word):
            relative, rest = value, rest[len(word):]
            break
    if relative is None:
        return None
    if rest:
        for suffix in ('单位', '目标'):
            if rest.endswith(suffix):
                rest = rest[:-len(suffix)]
        faction = FACTION_WORDS.get(rest)
        if faction is None:
            return None

    def run(actions_, side_, target=None, **_ignored):
        owner = side_ if relative == 'self' else ('opp' if side_ == 'self' else 'self')
        rows = dead_this_turn(actions_.gs, side=owner, faction=faction)
        made, shortfall = [], 0
        for row in rows:
            result = copy_to_hand(actions_.gs, row['card_id'], side_,
                                  mutations=actions_.mutations, reason='copy_dead_this_turn')
            made.extend(result['made'])
            shortfall += result['shortfall']
            if result['shortfall']:
                break
        return {'ok': True, 'hits': made, 'count': len(made), 'shortfall': shortfall,
                'filter': {'side': owner, 'faction': faction}}

    return {'name': 'copy_dead_this_turn_to_hand',
            'run': _with_condition(run, turn_relative), 'requires_target': False,
            'filter': {'side': relative, 'faction': faction},
            'condition': ('若是%s回合' % turn_relative) if turn_relative else None}
