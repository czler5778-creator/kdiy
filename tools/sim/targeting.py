"""L1 选靶规则：守护、烟幕、战线相邻、反击的类型差异（官方规则，来源标注）。

官方依据（项目规则手册／官方 Wiki）：
- **守护**：相邻的非守护单位（及总部）无法被**轰炸机／炮兵以外**的敌军攻击
- **烟幕**：行动（移动/攻击）前**不能被敌方单位攻击**；仍受指令与效果伤害
- **反击**：**炮兵**攻击时不受伤；**轰炸机**攻击时不受反击（除目标为战斗机）；轰炸机**防御时不造成反击伤害**
- **战线**：步兵／坦克从支援线可攻击敌前线；进入前线后可攻击敌前线及支援线
"""
from facts import FRONTLINE, SUPPORT
from sources import CARD_TEXT, OFFICIAL, Sourced, Undecidable

SOURCE_TARGETING = Sourced(
    '守护：相邻非守护单位不能被轰炸机/炮兵以外的敌军攻击；烟幕：行动前不能被敌方单位攻击；'
    '反击：炮兵与轰炸机（除对战斗机）不受反击，轰炸机防御时不反击；步兵/坦克需进入前线才能攻击敌支援线及总部',
    OFFICIAL, '项目规则手册·战斗词条；官方 Wiki 游戏知识')

RANGED_TYPES = ('artillery', 'bomber')      # 可无视守护的攻击者
NO_COUNTER_WHEN_ATTACKING = ('artillery',)  # 攻击时不受反击
WALKING_TYPES = ('infantry', 'tank')        # 只能打相邻战线


def lane_is_adjacent(origin_zone, target_zone):
    """步兵/坦克的战线可达性；保留旧函数名供既有调用者使用。"""
    return (target_zone == FRONTLINE if origin_zone == SUPPORT else
            target_zone in (FRONTLINE, SUPPORT) if origin_zone == FRONTLINE else False)


def has_keyword(facts, inst, keyword):
    return keyword in facts.effective_attributes(inst)


def guard_protects(facts, lane, target_index):
    """目标是否被**相邻的守护单位**保护（只看左右相邻）。"""
    for offset in (-1, 1):
        index = target_index + offset
        if 0 <= index < len(lane):
            neighbour = lane[index]
            if neighbour is not None and has_keyword(facts, neighbour, 'guard'):
                return True
    return False


def guard_protects_hq(facts, support_lane):
    """总部紧邻支援阵线最左格；该格的守护单位保护总部。"""
    return bool(support_lane and support_lane[0] is not None and
                has_keyword(facts, support_lane[0], 'guard'))


def can_target(facts, attacker, target, target_index=None, target_lane=None):
    """判定攻击者能否指定该目标（返回 (可否, 原因)）。"""
    attacker_type = facts.get(attacker.card_id)['type']
    # ① 烟幕：行动前不能被敌方单位攻击
    if has_keyword(facts, target, 'smokescreen') and not getattr(target, 'lost_smokescreen', False):
        return False, '目标具有烟幕（行动前不能被敌方单位攻击）'
    # ② 空中：地面单位不能攻击空军。
    #    **在战线可达性之前判定**：地面支援线单位对空军**两个判据都不合法**，
    #    先报"不能攻击空军"才是准确归因（旧顺序会把它说成战线问题）。
    import air
    ok_air, why_air = air.can_attack_air(facts, attacker, target)
    if not ok_air:
        return False, why_air
    # ③ 地面步兵/坦克：支援线只能攻击敌前线；我方前线可打敌前线与支援线。
    if attacker_type in WALKING_TYPES and not lane_is_adjacent(attacker.zone, target.zone):
        return False, '步兵／坦克须在前线才能攻击敌方支援阵线'
    # PLAYER-074: fighters in the target lane restrict a bomber's *choice*;
    # interception does not redirect a declared attack. Used or pinned fighters
    # still restrict targeting, and more than one fighter needs no tie-break.
    if (attacker_type == 'bomber' and
            facts.get(target.card_id)['type'] != 'fighter' and
            target_lane is not None and
            any(unit is not None and air.can_intercept(facts, unit, attacker)[0]
                for unit in target_lane)):
        return False, '同阵线有战斗机，轰炸机只能指定该阵线的战斗机'
    # ④ 守护：相邻的非守护单位不能被非远程攻击
    if target_lane is not None and target_index is not None:
        if not has_keyword(facts, target, 'guard') and guard_protects(facts, target_lane, target_index):
            if attacker_type not in RANGED_TYPES:
                return False, '目标被相邻的守护单位保护（仅轰炸机／炮兵可越过）'
    return True, ''


def counter_damage(facts, attacker, target, gs=None):
    """反击伤害：返回 (伤害, 原因)。"""
    attacker_type = facts.get(attacker.card_id)['type']
    target_type = facts.get(target.card_id)['type']
    if attacker_type in NO_COUNTER_WHEN_ATTACKING:
        return 0, '炮兵攻击时不受反击'
    if attacker_type == 'bomber':
        if target_type == 'fighter':
            return target_attack(facts, target, gs), '轰炸机攻击战斗机时会受反击'
        return 0, '轰炸机攻击时不受反击（非战斗机目标）'
    if target_type == 'bomber':
        return 0, '轰炸机防御时不造成反击伤害'
    return target_attack(facts, target, gs), ''


def target_attack(facts, inst, gs=None):
    value = inst.current_stats(facts, gs)['attack']
    return max(0, value)
