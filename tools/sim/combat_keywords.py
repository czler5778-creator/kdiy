"""「对战词条」集合登记（W-05 收尾，轮 136）——**官方依据**：KARDS 官方新闻
《Homefront: Combat Keywords》（2025-11-18，本地缓存 `artifacts/mechanics/sources/combat-keywords.txt`）明确
"a defined subset of keywords"，并逐条列出：

  · Ambush（伏击）：被攻击时先结算，若消灭敌人则不受伤害；
  · Blitz（闪击）：部署后立即可行动；
  · Fury（狂热）：每回合可攻击两次；
  · Guard（守护）：保护相邻单位不被直接攻击；
  · Heavy Armor (X)（重甲 X）：受到的单位伤害减少 X；
  · Shock（冲击）：首次攻击不受反击；
  · Smokescreen（烟幕）：移动或攻击前不能被攻击。

因此「对战词条」＝**上面 7 个词条**（`alpine` 等**不在**该子集内，不得计入）。
引擎 attributes 的命名映射：`heavyArmor1/2/3` 都算 **1 个** Heavy Armor 词条。

assumption（未核实项）：被授予的词条（`granted_keywords`／授予牌文带来的 attributes）**计入**——
牌文写"具有 1 个对战词条"，按"当前具有"读；若所有者给出"只看印刷词条"的口径，改 `count()` 一处即可。
"""
from sources import OFFICIAL, Sourced

SOURCE = Sourced(
    '对战词条＝Ambush／Blitz／Fury／Guard／Heavy Armor(X)／Shock／Smokescreen 共 7 个',
    OFFICIAL,
    'KARDS 官方新闻《Homefront: Combat Keywords》(2025-11-18) '
    'artifacts/mechanics/sources/combat-keywords.txt（逐条列出 7 个 Combat Keywords）')

# 官方 7 个词条 → 引擎 attributes 前缀（heavyArmor1/2/3 均属 Heavy Armor 一个词条）
ATTRIBUTE_PREFIXES = ('ambush', 'blitz', 'fury', 'guard', 'heavyArmor', 'shock', 'smokescreen')
KEYWORDS = ('ambush', 'blitz', 'fury', 'guard', 'heavyArmor', 'shock', 'smokescreen')
ASSUMPTION = ('对战词条＝官方 7 个 Combat Keywords（alpine 等不计）；heavyArmor1/2/3 各算 1 个 Heavy Armor；'
              '被授予的词条计入（按"当前具有"读；已写 assumption，若所有者要求只看印刷词条改 count 一处）')


def base_attribute(attribute):
    """`heavyArmor1:...` → `heavyArmor1`（去掉 :value 后缀）。"""
    return str(attribute).split(':')[0]


def count(facts, inst):
    """该实例当前具有的对战词条数（按有效词条集合，去重按官方 7 类；未知 attr 不计）。"""
    if inst is None:
        return 0
    found = set()
    for attribute in facts.effective_attributes(inst):
        base = base_attribute(attribute)
        for prefix in ATTRIBUTE_PREFIXES:
            if base == prefix or base.startswith(prefix):
                found.add('heavyArmor' if prefix == 'heavyArmor' else prefix)
                break
    return len(found)


def has_keyword(facts, inst, keyword):
    for attribute in facts.effective_attributes(inst):
        base = base_attribute(attribute)
        if keyword == 'heavyArmor':
            if base.startswith('heavyArmor'):
                return True
        elif base == keyword:
            return True
    return False
