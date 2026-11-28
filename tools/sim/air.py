"""L2 空中规则：对空限制与轰炸机的目标选择（官方规则，来源标注）。

所有者裁定 R67（2026-10-22）：「**陆军一直可以攻击空军（不考虑烟幕时）**」。
官方依据（项目规则手册／官方 Wiki）：
- 战斗机只能被战斗机或防空拦截；**地面单位可以攻击空军**（R67 修正旧实现）；
- **轰炸机**可以被**战斗机**攻击（战斗机对轰炸机有优势）；轰炸机**攻击后不受反击**（除目标为战斗机）；
- **炮兵不能攻击空军**；
- 空军单位**不占据前线**（已在 `movement` 限制）。
"""
from facts import FRONTLINE, SUPPORT
from sources import OFFICIAL, Sourced

SOURCE_AIR = Sourced(
    '地面单位（步兵/坦克/炮兵）可以攻击空军（所有者 R67）；战斗机可拦截轰炸机；轰炸机攻击战斗机时会受反击',
    OFFICIAL, '项目规则手册·空军词条；官方 Wiki 游戏知识')

AIR_TYPES = ('fighter', 'bomber')
GROUND_TYPES = ('infantry', 'tank', 'artillery')
AIR_DEFENSE_TYPES = ('fighter',)          # 可拦截空军的类型


def can_attack_air(facts, attacker, target):
    """(可否, 原因)：依照所有者 R67（2026-10-22），**所有单位都可以攻击空军**。

    旧实现"地面单位不能攻击空军"是错误规则；烟幕等限制由既有层处理，不在此处。
    """
    return True, ''


def can_intercept(facts, interceptor, target):
    """战斗机可限制轰炸机的同阵线选靶；不执行伤害改派。"""
    interceptor_type = facts.get(interceptor.card_id)['type']
    target_type = facts.get(target.card_id)['type']
    if target_type != 'bomber':
        return False, '只有轰炸机攻击受战斗机拦截限制'
    return (interceptor_type in AIR_DEFENSE_TYPES,
            '只有战斗机可拦截轰炸机' if interceptor_type not in AIR_DEFENSE_TYPES else '')


def air_targets(facts, side_player, candidate_card_ids):
    """可供空军选择的空中目标（本层只做分类，供回执核对）。"""
    return [cid for cid in candidate_card_ids
            if facts.get(cid)['type'] in AIR_TYPES]
