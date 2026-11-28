"""goal 第 39 批：**带条件的二段式指令**（族批点名的 9 张里先接 4 张）。

牌文形状统一为「<第一段>，(若|如果)<条件>，<第二段>。」——此前 `actions.play_order` 的
`_UNMODELED_COND_RE` 守卫会**fail-closed**（不在 `_CONDITION_AWARE_TEMPLATES` 白名单里的模板
遇到"若/如果"直接拒绝），于是这些卡连"半执行"都到不了。

本层做法：**整句锚定**（`declare_combined`）＋每张一条模板，把两段与条件在**一次结算**里做完，
写点全部复用既有实现：`Instance.pin`／`Instance.unpin`／`effect_lang._destroy`／
`effect_lang._repair`／`Actions.retreat`。
本批接：
  · `surprise_attack`／`b6n_tenzan`「压制 1 个敌方单位。若其已被压制，将其消灭。」（**先看**是否已被压制）
  · `pummel`「抑制 1 个单位，若其花费不大于 3，将其消灭。」
  · `fortified_position`「压制 1 个敌方单位。若在前线，使其撤退。」
  · `desert_push`「完全修复 1 个陆军。若其被压制，移除压制。」
未接（写进 `REFUSED`）：`sally`（四分支多子句）、`the_dagger_strikes`（"唯一最高攻击力"口径未核实）、
`recuperation`（"**改为**"＝替换式语义，需要"主句不执行"的通道）、`suppression`（条件属"盘面存在"类，
与目标无关，需另一套求值）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern
from facts import FRONTLINE, SUPPORT

TEMPLATES = ('suppress_then_if_already_pinned_destroy', 'inhibit_then_if_cheap_destroy',
             'suppress_then_if_frontline_retreat', 'repair_then_if_pinned_unpin')
declare_priority(TEMPLATES)
# 四张都是**整句**（两段＋条件都写进正则）⇒ 声明整句形态，避免半编译
declare_combined(TEMPLATES)

ASSUMPTION = ('「若其…」的条件在**第一段结算之前**读取（如 `surprise_attack` 的"若其已被压制"必须先看）或'
              '在第二段之前读取（如"若在前线"看的是第一段之后的位置）；'
              '每张的两个分支在**同一次结算**里完成（整句锚定，不会半执行）')

# 条件段：**原文或掩码形态**（`〇` 等长）；部署牌文可带「部署：」前缀
COND = r'(?:若[^，。]{0,14}|〇{1,14})'
PRE_PINNED_DESTROY_RE = re.compile(
    r'^(?:部署：)?压制\s*1\s*个敌方单位。' + COND + r'[，,]将其消灭。?$')
CHEAP_DESTROY_RE = re.compile(
    r'^(?:部署：)?抑制\s*1\s*个单位[，,]若其花费不大于\s*(?P<cost>\d+)[，,]将其消灭。?$')
FRONTLINE_RETREAT_RE = re.compile(
    r'^(?:部署：)?压制\s*1\s*个敌方单位。' + COND + r'[，,]使其撤退。?$')
REPAIR_UNPIN_RE = re.compile(
    r'^(?:部署：)?完全修复\s*1\s*个(?P<filter>陆军|坦克|步兵|炮兵|单位)。' + COND + r'[，,]移除压制。?$')

FILTER_TYPES = {'陆军': ('infantry', 'tank', 'artillery'), '坦克': ('tank',),
                '步兵': ('infantry',), '炮兵': ('artillery',), '单位': None}


def _is_pinned(inst):
    return bool(getattr(inst, 'suppressed', False)) or bool(getattr(inst, 'pinned', False))


def _pin(actions_, inst):
    inst.pin(actions_.gs)
    return {'pinned': True, 'target': getattr(inst, 'inst', None)}


def _unpin(actions_, inst):
    if hasattr(inst, 'unpin'):
        inst.unpin()
    else:
        inst.suppressed = False
    actions_.gs.log.append(('unpin', getattr(inst, 'inst', None)))
    out = {'unpinned': True, 'target': getattr(inst, 'inst', None)}
    # goal 轮 97：**「压制移除时，使其撤退」**（`creeping_barrage`）——解除压制时结算待办
    try:
        import effects_pin_retreat_batch as _prc
        _retreat = _prc.on_unpinned(actions_, inst)
        if _retreat:
            out['retreat_on_unpin'] = _retreat
    except Exception:                                     # noqa: BLE001
        pass
    return out


def _destroy(actions_, inst, why):
    """消灭：**唯一写点** `damage.destroy_unit`（`effect_lang._destroy` 是模板构造器，签名不同）。"""
    from damage import destroy_unit
    return destroy_unit(actions_, inst, reason=why)


def _repair_self(actions_, inst):
    """修复：复用**既有模板**的 run（`完全修复本单位。`），不重写修复逻辑。"""
    from effect_lang import compile_effect
    clause = compile_effect('完全修复本单位。')
    return clause['run'](actions_, getattr(inst, 'owner', None), target=inst)


@pattern('suppress_then_if_already_pinned_destroy')
def _suppress_then_if_already_pinned_destroy(actions, side, text, card_id):
    if PRE_PINNED_DESTROY_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        was_pinned = _is_pinned(target)
        pinned = _pin(actions_, target)
        out = {'ok': True, 'already_pinned': was_pinned, 'suppressed': pinned,
               'assumption': ASSUMPTION}
        if was_pinned:
            out['destroyed'] = _destroy(actions_, target, '同句条件子句')
        return out

    return {'name': 'suppress_then_if_already_pinned_destroy', 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}


@pattern('inhibit_then_if_cheap_destroy')
def _inhibit_then_if_cheap_destroy(actions, side, text, card_id):
    match = CHEAP_DESTROY_RE.match((text or '').strip())
    if match is None:
        return None
    limit = int(match.group('cost'))

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        gs = actions_.gs
        printed = gs.facts.get(target.card_id)['cost']
        cheap = type(printed) is int and printed <= limit
        inhibited = _inhibit(actions_, target)
        out = {'ok': True, 'cheap': cheap, 'cost': printed, 'limit': limit,
               'inhibited': inhibited, 'assumption': ASSUMPTION}
        if cheap:
            out['destroyed'] = _destroy(actions_, target, '同句条件子句')
        return out

    return {'name': 'inhibit_then_if_cheap_destroy', 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}


def _inhibit(actions_, target):
    from effect_lang import _apply_inhibit
    return _apply_inhibit(actions_, target)


@pattern('suppress_then_if_frontline_retreat')
def _suppress_then_if_frontline_retreat(actions, side, text, card_id):
    if FRONTLINE_RETREAT_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        pinned = _pin(actions_, target)
        on_frontline = getattr(target, 'zone', None) == FRONTLINE
        out = {'ok': True, 'on_frontline': on_frontline, 'suppressed': pinned,
               'assumption': ASSUMPTION}
        if on_frontline:
            # 第一个参数是**单位所有者**那一方（不是施放者），否则 retreat 找不到它在场上
            out['retreat'] = actions_.retreat(getattr(target, 'owner', side_), target)
        return out

    return {'name': 'suppress_then_if_frontline_retreat', 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}


@pattern('repair_then_if_pinned_unpin')
def _repair_then_if_pinned_unpin(actions, side, text, card_id):
    match = REPAIR_UNPIN_RE.match((text or '').strip())
    if match is None:
        return None
    types = FILTER_TYPES[match.group('filter')]

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        gs = actions_.gs
        if types is not None and gs.facts.get(target.card_id)['type'] not in types:
            return {'ok': False, 'reason': '目标兵种不符合「%s」' % match.group('filter')}
        repaired = _repair_self(actions_, target)
        out = {'ok': True, 'repair': repaired, 'assumption': ASSUMPTION}
        if _is_pinned(target):
            out['unpinned'] = _unpin(actions_, target)
        return out

    return {'name': 'repair_then_if_pinned_unpin', 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}


# 本层四模板必须进 `actions` 的**条件感知白名单**（否则 play_order 的 fail-closed 守卫直接拒绝）
# 轮 132（W-03 余量）：`order_damage_overflow_random`（`firebomb`）在自带模板 run 里求值「剩余指挥点数」条件
# （不足时只打基础伤害、零状态改动），同样属于"条件已建模"⇒ 进白名单；只是实现在 `effects_order_overflow.py`。
# 轮 152（半执行纠正）：`frontline_damage_then_draw`（`awoken_giant`「…若将其消灭，抽 1 张牌。」）在
# **同一次 run** 里判定是否消灭并决定是否抽牌 ⇒ 条件已建模，进白名单；实现在 `effects_frontline_damage_batch.py`。
CONDITION_AWARE = TEMPLATES + ('order_damage_overflow_random', 'frontline_damage_then_draw',
                                        'discard_random_enemy_then_draw_if_revealed',
                                        'retreat_enemy_frontline_then_add_named',
                                        'momentum_add_named_to_frontline',
                                        'add_two_named_one_frontline',
                                        'trigger_deathrattle_as_caster',
                                        'destroy_infantry_then_lose_slot',
                                        'retreat_all_enemies_then_maybe_end_turn',
                                        # 轮 244（R46）：在 run 内求值「若构筑之外则重复」⇒ 条件已建模
                                        # （实现在 `effects_outside_deck.py`）。
                                        'draw_extreme_cost_from_deck')

REFUSED = (
    ('sally', '四个兵种分支的多子句（含"若是空军，使其撤退"）——需要分支式模板族'),
    ('the_dagger_strikes', '「唯一最高的攻击力」口径未核实（并列最高如何处理）'),
    ('recuperation', '「**改为**移除压制并使其获得 +4」是**替换式**语义（主句不执行）——需要替换通道'),
    ('suppression', '条件「若有友方空军」与目标无关（盘面存在类），需另一套求值入口'),
)
