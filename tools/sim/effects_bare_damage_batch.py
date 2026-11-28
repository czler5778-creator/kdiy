"""**裸伤害子句**（goal 轮 117）：「（部署：）造成 N 点伤害。」

官方 EN（`a6m2_zero`）：「Deployment: Deal 1 damage.」——**需要选靶**的部署伤害。
本模板只匹配**整张牌就是这一句**的形态（`carrier_battle`／`swift_victory` 的「造成 3 点伤害。」只是首句，
另有未编译的次句 ⇒ 本模板不匹配它们，避免把半句当整卡）。

透传标志（与 `effects_fight_batch` 同一机制）：`player_target: True` ⇒ `deploy_effects` 把 deploy 事件的
target 传进来；`requires_target: True` ⇒ 指令路径由调用方给 target。
未核实（写进 assumption）：牌文没写选靶对象范围 ⇒ 本实现要求"场上单位"（含友方）；HQ 目标暂不支持（fail-closed）。
"""
import re

from effect_registry import declare_priority, pattern

declare_priority(('deal_damage_target',))

DAMAGE_RE = re.compile(
    r'^(?:部署\s*[：:]\s*)?造成 *(?P<amount>\d+) *点伤害\s*。?$')

ASSUMPTION = ('只接"整张牌就是这一句"的形态（多句卡不匹配，避免半句当整卡）；'
              '选靶范围未核实 ⇒ 只支持场上单位（含友方），HQ 目标 fail-closed')


@pattern('deal_damage_target')
def _deal_damage_target(actions, side, text, card_id):
    match = DAMAGE_RE.match((text or '').strip())
    if match is None:
        return None
    amount = int(match.group('amount'))
    if amount <= 0:
        return None

    def run(actions_, side_, target=None, **_ignored):
        if target is None or not hasattr(target, 'card_id'):
            return {'ok': False, 'reason': '造成伤害需要指定 1 个单位目标（未给 target）'}
        from damage import damage_unit
        result = damage_unit(actions_, target, amount, source='效果')
        return {'ok': True, 'target': getattr(target, 'inst', None), 'amount': amount,
                'result': result, 'assumption': ASSUMPTION}

    return {'name': 'deal_damage_target', 'amount': amount, 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}
