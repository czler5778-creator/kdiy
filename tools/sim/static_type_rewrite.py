"""静态类型改写（W-05 观察者/静态余量，轮 147）：`savoia_cavalleria`「也算作是坦克。」

实现口径（assumption，未核实项不猜）：
  · **实例级**判定：对"该单位"做兵种过滤时，`savoia_cavalleria` 同时算作坦克（其原始兵种仍是步兵）；
  · 覆盖消费者（本轮已接线并测试）：`effect_lang._filter_ok`（消灭/压制等筛选词）、
    `effect_lang._damage_typed`（对 1 个敌方坦克造成伤害）、`auras._matches`（"友方坦克"光环）；
  · **未覆盖**（如实登记 limitation）：按**卡池记录**做的池级筛选（开发/搜索/洗入等读
    `catalog.cards[type]` 的路径）不识别该改写——那些路径没有实例；若所有者要求池级也生效，
    需另设卡级类型覆盖表并逐入口接（见台账承接）。
"""
from sources import CARD_TEXT, Sourced

SOURCE = Sourced('savoia_cavalleria 牌文「也算作是坦克。」', CARD_TEXT, '卡面原文')

# 卡 id → 额外计入的兵种（原始兵种保留）
EXTRA_TYPES = {'savoia_cavalleria': ('tank',)}

ASSUMPTION = ('实例级类型改写：该单位参与兵种过滤时额外算作坦克（原始兵种保留）；'
              '已接线消费者＝effect_lang._filter_ok／_damage_typed／auras._matches；'
              '池级（catalog 记录）筛选不覆盖，属 limitation（未核实官方池级口径）')


def extra_types(inst):
    if inst is None:
        return ()
    return EXTRA_TYPES.get(getattr(inst, 'card_id', None), ())


def effective_type(facts, inst):
    """该实例在兵种过滤中**作为主类型**返回的值：非改写卡返回原类型。

    对"算作坦克"的步兵，返回 'tank'（作为主类型参与判定）；需要"原始类型"时用 `facts.get(...)['type']`。
    """
    extras = extra_types(inst)
    if extras:
        return extras[0]
    if inst is None:
        return None
    return facts.get(inst.card_id).get('type')


def matches_type(facts, inst, allowed):
    """实例是否属于 `allowed` 兵种集合（含额外类型）。`allowed` 为 None 表示"单位"不限。"""
    if not allowed:
        return inst is not None
    original = facts.get(inst.card_id).get('type')
    if original in allowed:
        return True
    return any(extra in allowed for extra in extra_types(inst))
