r"""**轮 189 批：2 张卡**（ITEM-0091；机制族＝"授予被动白名单放宽"＋"去重兵种计数光环"）。

  · `long_range_desert_group`「使友方单位获得：“消灭受到本单位伤害的单位。”」
    —— 语义与消费者**都已存在**（模板 `destroy_damaged_by_self`＋`suppress_passives.on_damage` 的消灭分支），
    缺的只是 `grant_ability.GRANT_BOARD_RE` 不接受省略「所有」的写法；本轮放宽后由 `grant_ability` 通道认账。
  · `panzer_iiil`「友方单位每有一种非坦克类型，具有 +1 攻击力。」（EN：Has +1 attack for each non-tank unit type you control）
    —— 自指计数光环：aura `{attack: 1, count: {kind: 'distinct_friendly_types', exclude_types: ['tank']}}`，
    读取方＝既有 `auras.attack_delta`（每次读面板重算）；本层新增 `auras._count` 的 `distinct_friendly_types` 求值。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_combined(('self_attack_per_distinct_friendly_type',))
declare_priority(('self_attack_per_distinct_friendly_type',))

PANZER_RE = re.compile(r'^友方单位每有 *(?:[0-9一二两]+ *)?种非坦克类型 *[，,]\s*具有 *\+1 *攻击力 *。?$')

AURA = {'attack': 1, 'count': {'kind': 'distinct_friendly_types', 'exclude_types': ['tank']}}
ASSUMPTION = ('`panzer_iiil`：EN 为 "Has +1 attack for each non-tank unit type you control" ⇒ **本单位自身**按'
              '"我方场上不同兵种（不含坦克）的去重个数"加成；光环每次读面板重算，单位增减立即生效')


@pattern('self_attack_per_distinct_friendly_type')
def _self_attack_per_distinct_friendly_type(actions, side, text, card_id):
    if PANZER_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        return {'ok': True, 'static': True, 'aura': dict(AURA), 'assumption': ASSUMPTION}

    return {'name': 'self_attack_per_distinct_friendly_type', 'aura': dict(AURA),
            'scaling': True, 'run': run, 'requires_target': False, 'assumption': ASSUMPTION}
