"""具名加入战场族：「将 N 个“<具名>”加入战场，若可能，加入前线」（T14）。

为什么单列一层：这是提速批次里 `tools/sim/next_families.py` **实测选出**的族（可解锁 ≤2 张），
由两张真实牌驱动；形状与既有的 `add_named_to_support`（加入**支援阵线**）不同——牌文写的落点
是"战场"，并额外要求"若可能，加入前线"。真实牌文（从卡池按卡名取，不手抄；卡号见测试的 pin 清单）：

  · 空中掩护：「将 2 个“F2A 水牛”加入战场，若可能，加入前线。」
  · USS 约克城号：「将 4 个“F2A 水牛”加入战场，若可能，加入前线。」

## 判定与边界（宁可拒绝也不近似）

1. **整句锚定**：`re.fullmatch` 整段牌文（只放行"部署：／亡计：／指令："结算时机前缀与结尾标点）。
   同一张牌还有别的句子、或命中片段之后还有子句时，整条不命中（不半编译）。
2. **"若可能"的后半句必须逐字是"加入前线"**。最接近的真实反例是 交战线
   「将 2 张“轻步兵”加入战场，**若可能，将其中 1 张加入前线**。」——"将其中 1 张"只把其中
   **一张**放进前线，与"每张都尝试前线"不是同一条规则；本层拒绝，留给未命中。
3. **裸写法拒绝**：「将 N 个“X”加入战场。」没写落点（战场＝前线还是支援阵线）→ 说不清；
   本模板要求"若可能，加入前线"子句**必须存在**。
4. **具名卡在运行时解析**（与 `effect_lang.add_named_to_*` 同口径，统一走 `named_target`
   的 `NAMED-1`）：按卡名在卡池里找，同名多卡先取基础版、再取卡 id 字典序最小；卡池里没有、
   或那张卡不是单位 → 如实拒绝、零状态改动。
5. **空位不足 → 整条拒绝、零状态改动**：先算"本方前线空格数＋支援阵线空格数"，不足 count 张
   就一张都不放（不挤掉既有单位、也不擅自改落点）。

## 执行口径（未说明项一律写进返回值 `assumption`，不当作已核实）

  · 落点＝**逐张**判定：每张优先放本方**前线第一个空格**，前线满员后放**支援阵线第一个空格**。
    **前线独占已核实并接线**：对方占线时本方前线可用格位为 0（`state.preferred_slots`，
    与 `GameState.claim_frontline` 同口径），因此"若可能，加入前线"退化为全部落支援阵线。
    "加入战场"是否等同"部署"、满员时的官方处理仍未核实——本层只按牌文写的
    "若可能，加入前线"与可用格位判定。
  · **不扣指挥点**：牌文没有花费字样（同池对照 Ki-61 三式战改 飞燕 显式写"花费…指挥点加入战场"）。
  · **不发 `deploy` 事件**，只记 `deployed_turn`＝当前回合（召唤失调口径，见 movement.py），
    与 `effect_lang.add_named_to_support`／`effects_generate` 的"加入支援阵线"同口径。
  · **不使用随机**：本族牌文没有"随机"字样；顺序固定（先前线后支援阵线、格位从 0 起），
    不消耗 `actions.rng`。

本层只通过 `effect_registry.pattern` 注册，由 `effect_registry.discover()` 按文件名自动发现，
不 import 其它层模块，也不改 effect_lang.py。
"""
import re

import named_target
from actions import Mutation
from effect_registry import declare_priority, pattern
from facts import FRONTLINE, SUPPORT
from state import preferred_slots

# 本层模板的择优顺序（只有一条，写在同一次 declare_priority 里；它不与任何历史模板争抢：
# 两张正例在加入本层前都是"未命中"牌，已由测试逐卡 pin + 漂移守卫验证）。
PRIORITY = ('add_named_to_battlefield',)

# 整句形状：结算时机前缀（可选）＋ 将 N 个“<具名>”加入战场，若可能，加入前线。
# 结尾只允许标点与空白；"若可能，将其中 1 张加入前线"因为多出"将其中 1 张"而不命中。
_BATTLEFIELD_RE = re.compile(
    r'^(?:部署：|亡计：|指令：)?\s*将 *(?P<count>\d+) *个 *[“"](?P<name>[^”"]+)[”"]'
    r'加入战场，\s*若可能，\s*加入前线\s*。?\s*$')

NAME_AMBIGUITY_NOTE = named_target.NOTE
BATTLEFIELD_ASSUMPTION = (
    '逐张判定落点：每张优先放本方前线第一个空格，前线满员后放支援阵线第一个空格；'
    '前线独占已按官方单一战线口径接线（对方占线时前线可用格位为 0，全部落支援阵线）；'
    '“加入战场”是否等同“部署”、满员时的官方处理未核实；不扣指挥点；'
    '不发 deploy 事件、只记 deployed_turn＝当前回合；'
    '本族牌文没有“随机”字样，顺序固定（前线→支援阵线、格位从 0 起），不消耗 rng')


@pattern('add_named_to_battlefield')
def _add_named_to_battlefield(actions, side, text, card_id):
    """将 N 个“<具名>”加入战场：前线优先，前线满员后落支援阵线。

    拒绝（返回 None）：不是整句、没有"若可能，加入前线"子句、count 不为正整数。
    拒绝（run 返回 ok=False，且零状态改动）：卡池没有该卡名、该卡不是单位、战场空位不足。
    """
    match = _BATTLEFIELD_RE.match(text or '')
    if not match:
        return None
    count = int(match.group('count'))
    if count <= 0:
        return None                     # "将 0 个…"不是效果；不承认 0 张的写法
    name = match.group('name')
    assumption = BATTLEFIELD_ASSUMPTION + '；' + NAME_AMBIGUITY_NOTE

    def run(actions_, side_, target=None):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法把具名卡加入战场',
                    'card_name': name, 'assumption': assumption}
        facts = actions_.gs.facts
        named_ = named_target.resolve(facts, name)
        if not named_.ok:
            return {'ok': False, 'reason': '卡池里没有“%s”' % name,
                    'card_name': name, 'assumption': assumption}
        named_id = named_.card_id
        if not facts.is_unit(named_id):
            return {'ok': False, 'reason': '“%s”不是单位，无法加入战场' % name,
                    'card_name': name, 'card_id': named_id, 'assumption': assumption}

        gs = actions_.gs
        player = gs.players[side_]
        # 先把格位全部算好，再创建实例：任何一步说不清都在**改动状态之前**返回。
        # 前线独占：只有**对方**占线时本方前线可用格位为 0；己方已占线时本方空格照常可用
        # （见 `state.frontline_joinable`／`preferred_slots`）。
        front_slots_all = preferred_slots(gs, side_, FRONTLINE)
        support_slots_all = preferred_slots(gs, side_, SUPPORT)
        if len(front_slots_all) + len(support_slots_all) < count:
            return {'ok': False,
                    'reason': '战场没有足够空位（前线 %d＋支援阵线 %d，需要 %d 张）'
                              % (len(front_slots_all), len(support_slots_all), count),
                    'card_name': name, 'card_id': named_id, 'placed': [],
                    'assumption': assumption}
        in_front = min(count, len(front_slots_all))
        front_slots = front_slots_all[:in_front]
        support_slots = support_slots_all[:count - in_front]
        if len(front_slots) + len(support_slots) < count:      # 与上面同义的双保险
            return {'ok': False, 'reason': '战场没有足够空位，未放置任何一张',
                    'card_name': name, 'card_id': named_id, 'placed': [],
                    'assumption': assumption}

        placed = []
        for slot in front_slots:
            placed.append(_put(actions_, player, named_id, side_, FRONTLINE, slot, name))
        for slot in support_slots:
            placed.append(_put(actions_, player, named_id, side_, SUPPORT, slot, name))
        return {'ok': True, 'card_name': name, 'card_id': named_id,
                'count': count, 'in_frontline': in_front, 'in_support': count - in_front,
                'placed': placed, 'assumption': assumption}

    return {'name': 'add_named_to_battlefield', 'count': count, 'card_name': name,
            'run': run, 'requires_target': False, 'assumption': assumption}


def _put(actions_, player, named_id, side_, zone, slot, name):
    """在预检过的空格位造一个全新实例并落位（不扣费、不发 deploy 事件）。"""
    gs = actions_.gs
    inst = gs.new_instance(named_id, side_, zone)
    placed = player.place(inst, zone, slot)
    if placed is None:                 # 预检后不可达；真出现就抛错而不是静默改状态
        raise AssertionError('预检过的空格位 %s#%d 已被占用' % (zone, slot))
    inst.deployed_turn = gs.turn       # 召唤失调口径（见模块 docstring）
    actions_.mutations.append(Mutation('add_named_to_battlefield', inst,
                                       card_name=name, zone=zone, slot=placed))
    gs.log.append(('add_named_to_battlefield', side_, inst.inst, named_id, zone, placed))
    return {'inst': inst.inst, 'zone': zone, 'slot': placed}


# 本层在全局择优顺序里的位置：紧随已有层声明之后（新增层只需改自己的这一行）。
declare_priority(PRIORITY)
