"""**被授予的亡计**内层模板（ITEM-0091，goal 第 33 批）。

`retribution_j`「使 1 个友方单位获得：“亡计：将 1 张复制加入所有者手牌。”」——授予通道
（`grant_ability.plan_grant` 的 `targets='one_friendly'`）会把内层模板名与原文挂到**玩家指定的那个单位**上，
该单位死亡时由 `death_rules.resolve_death` 按 `run(actions, inst.owner, target=inst)` 执行。

本层只补内层形状：既有 `effects_copy.copy_self_to_hand` 只认「将 1 张**本单位**的复制加入手牌。」
（`sb2c_helldiver` 的触发句），而授予亡计里写的是「将 1 张复制加入**所有者**手牌。」⇒ 需要本模板。
写点复用 `effects_copy.copy_to_hand`（不新开路径）；「所有者」＝死亡实例的 `owner`（与 `side_` 可能不同：
被授予的可能是敌方单位，故一律用 `target.owner`）。
"""
import re

from effect_registry import declare_priority, pattern

declare_priority(('copy_self_to_owner_hand',))

OWNER_HAND_RE = re.compile(r'^将\s*1\s*张复制加入所有者手牌。?$')

ASSUMPTION = ('「所有者」＝死亡实例的 `owner`（授予对象可能是敌方单位）；'
              '复制写点复用 `effects_copy.copy_to_hand`；手牌满时按该函数的既有口径处理')


@pattern('copy_self_to_owner_hand')
def _copy_self_to_owner_hand(actions, side, text, card_id):
    if OWNER_HAND_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '需要本单位实例（亡计自指约定）', 'assumption': ASSUMPTION}
        from effects_copy import copy_to_hand
        owner = getattr(target, 'owner', None) or side_
        result = copy_to_hand(actions_.gs, target.card_id, owner, mutations=actions_.mutations,
                              reason='granted_deathrattle')
        out = {'ok': True, 'owner': owner, 'source': getattr(target, 'inst', None),
               'card_id': target.card_id, 'assumption': ASSUMPTION}
        out.update(result)
        return out

    return {'name': 'copy_self_to_owner_hand', 'run': run, 'requires_target': False,
            'self_instance': True, 'assumption': ASSUMPTION}
