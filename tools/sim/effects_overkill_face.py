"""「攻击并消灭后，溢出的伤害转移到敌方总部」模板（W-03，轮 122）。

本层只负责**编译认账**：把整句锚定成 `attack_kill_overkill_to_hq`（passive 标记）。
真正的结算在 `combat.attack` 的"攻击并消灭"分支 → `overkill_rule.on_attack_kill`
（唯一派发点，见该模块 assumption）。

两张真实卡（牌文逐字相同）：
  · `756th_regiment`（步兵）
  · `shturmovik_il2m`（轰炸机）
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

TEMPLATES = ('attack_kill_overkill_to_hq',)
declare_priority(TEMPLATES)
# 整句形态（触发＋效果都写进正则）⇒ 避免被其它模板半编译
declare_combined(TEMPLATES)

# 触发头会被 `mask_trigger_clauses` 掩成等长 〇（"本单位攻击并消灭 1 个单位后，"）——
# 整句锚定模板必须在**掩码形态**下也能命中，否则会被掩码守卫丢弃（本项目踩过多次的坑）。
OVERKILL_RE = re.compile(
    r'^(?:(?:本单位)?攻击并消灭\s*1\s*个单位后|〇{2,30})\s*[，,]\s*'
    r'溢出的伤害会?转移到敌方总部。?\s*$')


def _run(_actions, _side, target=None, **_ignored):
    """被动模板：不在通用执行器里改状态（结算点＝combat.attack → overkill_rule）。"""
    return {'ok': True}


@pattern('attack_kill_overkill_to_hq')
def _attack_kill_overkill_to_hq(actions, side, text, card_id):
    if OVERKILL_RE.match((text or '').strip()) is None:
        return None
    return {'name': 'attack_kill_overkill_to_hq', 'run': _run, 'passive': True,
            'consumer': 'overkill_rule.on_attack_kill（combat.attack 的攻击消灭分支）',
            'assumption': '溢出量＝实际伤害−受击前防御力；只在攻击并消灭时触发（友军误伤不触发）'}
