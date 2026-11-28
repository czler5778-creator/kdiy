"""goal 轮 120（W-01 部署/打出选靶族）：**带盘面条件的部署选靶撤退**（`hummel`／`list_regiment`）。

牌文（library-v218 zh-Hans，逐字）：
  · `hummel`「部署：若有友方坦克，使 1 个敌方单位撤退。」
  · `list_regiment`「部署：若友方占领了前线，使 1 个敌方单位撤退。」

为什么单独一层：`condition_slot.plan_deploy_conditional` 的 `CONSEQUENT_SHAPES` 只收录
抽牌／加牌／词条／费用／增益这几类从句，**没有"使…撤退"** ⇒ 这两张返回 None，部署执行器按
「若/如果/否则 ⇒ fail-closed」**零状态改动**（正确但未接；见 `effects_trigger_timing_batch` 的
条件槽 C 类清单）。本层按 `actions._CONDITION_AWARE_TEMPLATES` 的先例：**整句锚定 + 自带条件
求值**，模板返回 `condition_modeled=True`，由 `deploy_effects` 的 fail-closed 守卫放行。

边界（写进 assumption，未核实项不猜）：
  · 条件是**盘面谓词**——hummel「有友方坦克」＝己方场上存在 `type == 'tank'` 的单位；
    list_regiment「友方占领了前线」＝己方前线有单位（`state.frontline_occupied_by`，
    同一时间只有一方占线）。手牌／牌库里的牌不计；
  · 条件为假 ⇒ **跳过从句、零状态改动**（部署本身照常成功）；
  · 目标必须由玩家指定（`player_target`），且必须是**敌方场上单位**；不满足则如实拒绝、零改动；
  · 撤退写点复用 `Actions.retreat`（唯一入口），不另写位置逻辑。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern
from facts import FRONTLINE, SUPPORT

TEMPLATES = ('if_friendly_tank_retreat_enemy', 'if_frontline_retreat_enemy')
declare_priority(TEMPLATES)
# 两张都是**整句**（条件＋从句都写进正则）⇒ 声明整句形态，避免半编译
declare_combined(TEMPLATES)

ASSUMPTION = ('条件是盘面谓词（友方场上是否有坦克／友方是否占领前线），在部署效果结算时读取；'
              '条件为假只跳过从句、不产生任何状态改动；目标是玩家自选的敌方场上单位，'
              '撤退走 Actions.retreat。')

# 条件**逐字**锚定（不用宽泛的「若…」）——避免把「若有友方坦克和步兵」这类未建模条件误接。
TANK_RETREAT_RE = re.compile(
    r'^(?:部署|战吼)\s*[：:]\s*若有友方坦克\s*[，,]\s*使\s*1\s*个敌方单位撤退。?$')
FRONTLINE_RETREAT_RE = re.compile(
    r'^(?:部署|战吼)\s*[：:]\s*若友方占领了?前线\s*[，,]\s*使\s*1\s*个敌方单位撤退。?$')


def _friendly_tank_on_board(gs, side):
    """己方场上是否有坦克（`type == 'tank'`）。"""
    for inst in gs.players[side].units_on_board():
        if gs.facts.get(inst.card_id).get('type') == 'tank':
            return True
    return False


def _frontline_occupied(gs, side):
    from state import frontline_occupied_by
    return frontline_occupied_by(gs, side)


def _run_retreat(actions_, side_, target, condition=True):
    if target is None:
        return {'ok': False, 'reason': '该效果需要指定目标'}
    if getattr(target, 'owner', None) == side_:
        return {'ok': False, 'reason': '目标必须是敌方单位'}
    if getattr(target, 'zone', None) not in (SUPPORT, FRONTLINE):
        return {'ok': False, 'reason': '目标必须是场上单位'}
    out = {'ok': True, 'condition': condition, 'target': target.inst,
           'assumption': ASSUMPTION}
    out['retreat'] = actions_.retreat(target.owner, target)
    return out


@pattern('if_friendly_tank_retreat_enemy')
def _if_friendly_tank_retreat_enemy(actions, side, text, card_id):
    if TANK_RETREAT_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        ok = _friendly_tank_on_board(gs, side_)
        if not ok:
            return {'ok': True, 'condition': False, 'skipped': True, 'assumption': ASSUMPTION}
        return _run_retreat(actions_, side_, target, ok)
    return {'name': 'if_friendly_tank_retreat_enemy', 'run': run,
            'requires_target': True, 'player_target': True,
            'condition_modeled': True, 'condition': 'friendly_tank_on_board'}


@pattern('if_frontline_retreat_enemy')
def _if_frontline_retreat_enemy(actions, side, text, card_id):
    if FRONTLINE_RETREAT_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        ok = _frontline_occupied(gs, side_)
        if not ok:
            return {'ok': True, 'condition': False, 'skipped': True, 'assumption': ASSUMPTION}
        return _run_retreat(actions_, side_, target, ok)
    return {'name': 'if_frontline_retreat_enemy', 'run': run,
            'requires_target': True, 'player_target': True,
            'condition_modeled': True, 'condition': 'frontline_occupied'}
