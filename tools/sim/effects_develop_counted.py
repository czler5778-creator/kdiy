"""计数开发层：`开发 N 张“<具名>”`（具名池 ＋ 数量的开发写法）。

为什么单独成层：`effects_generate.develop_named` 接的是**从句式**「从“A”、“B”和“C”中
开发 1 张」，而真实牌池里还有**不带"从…中"、直接写数量**的同族写法：

  · 「开发 N 张“<具名>”」——真实牌池实测 N＝1 与 N＝2 各一张（本层命中的卡号/卡名
    一律由调用方按牌文解析，不写进本文件；命中清单冻结在测试里）。

## 实测结论：点名**不足以**唯一定位一张卡 → 如实拒绝（集成反馈后的口径）

卡池里的名字**不是唯一键**：本层点名的那个名字实测对应 **12 张卡号、效果各不相同**
（单体伤害 2 点／5 点／反制…），而牌文只写了名字、`can_create`/`exile`/`import_id`
等字段都没有与"这次开发要哪一张"挂钩的可判别依据。因此：

  · `len(found) == 1`：名字唯一定位 → 生成 N 张，**不掷随机**（池只有一张时没有可随机的余地）；
  · `len(found) > 1`：**整条 `ok=False` 拒绝**，reason 写明同名歧义并给出 `candidates`
    候选卡号列表，**一张都不生成**；不照搬 `add_named_to_hand` 的"取卡池第一张"
    ——把一族效果不同的卡悄悄替换成其中一张是"近似"，本层不做。
  · `len(found) == 0`：卡池里没有该名字 → 同样拒绝。

因此本模板**不使用 rng**（没有"随机 3 选 1"的池可掷），也不需要 `choice`。

## 判定与边界（宁可拒绝也不近似）

1. **整句锚定**：`开发 N 张“X”` 必须落在**子句头**（行首或紧跟在 `：，。；` 之后）且
   子句到文本末尾结束（`_TAIL`）。于是「再开发 1 张“X”」（授予/条件重复型牌文）与
   「…，然后开发 1 张“X”」这类写法一律不命中，不做半编译。
2. **授予他方的引号能力不是本牌效果**：编译前先按编译层同一口径调用
   `effect_lang.strip_granted_abilities`，放进引号里的"再开发…"因此不会被当成立刻开发。
3. **先预检、零半结算**：唯一定位时若手牌空间不足 N 张，**一张都不生成**（`ok=False`），
   也不 new_instance；歧义/缺名同样零状态改动。独立验证方此前抓过"部分成功"这类半结算
   缺陷，这里用整表快照断言兜住。
4. **点名的卡不受 `collectible` 限制**：族里的卡都是衍生卡（实测 `collectible=false`），
   但它们正是这条效果要生成的东西——按名字取，与"随机/筛选生成"的池口径
   （`effects_generate`，只取可收藏卡）不同。
5. **未核实口径写进 `assumption`**：本效果不触碰牌库，故不涉及"抽后洗切"；
   同名歧义未解决（牌文没有可区分的身份字段）；「开发 N 张」的 N 张是否各自独立判定未核实。

本层只通过 `effect_registry.pattern` 注册，不与其它层模块互相 import（`strip_granted_abilities`
只在运行时按需复用编译层那一份），因此新增一层＝新增一个 `effects_*.py`。
"""
import re

from effect_registry import declare_priority, pattern
from facts import HAND, HAND_LIMIT

DEVELOP_SOURCE = ('开发＝从特定卡池中的随机 3 张牌中选择 1 张加入手牌'
                  '（data/mechanics/用户游戏词条规则-2026-10-04.md 能力类 15）')
POOL_NOTE = ('池＝牌文点名的那张卡；同名多卡时**无法唯一定位**（牌文没有可区分的身份字段）'
             '→ 整条拒绝并给出 candidates，不取卡池第一张')
ASSUMPTION = (POOL_NOTE + '；' + DEVELOP_SOURCE +
              '；本效果不触碰牌库，故不涉及抽后洗切；'
              '「开发 N 张」的 N 张是否各自独立判定（以及是否应显示 3 张选 1 张）未核实')

# 子句头：**行首**，或紧跟在 ：；／空白 之后。
# 第四十七批（独立验证 IND-0091-005）：**不再允许逗号之后**——
# 掩码只替换从句正文、保留逗号，于是「若是海军，开发 1 张…」这种**条件从句**原本会
# 以"〇〇〇，开发…"通过守卫，却拿到原文那次编译结果而**当成无条件立刻开发**。
# 逗号前必有先行从句＝效果带条件 → 本层不接（条件槽未建模）。
# 注意：Python re 不支持变宽 look-behind，故用**前缀分组**而非环视。
_CLAUSE_HEAD = r'(?:^|[：；\s])'
# 子句尾：命中片段之后只允许句号／分号／空白
_TAIL = r'(?:[。；\s])*$'
_DEVELOP_COUNTED_RE = re.compile(
    _CLAUSE_HEAD + r'开发 *(?P<count>\d+) *张[“"](?P<name>[^”"]+)[”"]' + _TAIL)


def _strip_granted(text):
    """与编译层同口径：先剥离"授予他方"的引号能力（放进引号的"再开发…"就在里面）。"""
    from effect_lang import strip_granted_abilities
    return strip_granted_abilities(text or '')


def _resolve_pool(facts, name):
    """按卡名取**全部**同名卡（保留卡池迭代顺序，供 candidates 回执）。"""
    return [cid for cid, raw in facts.catalog.cards.items() if raw.get('name') == name]


@pattern('develop_counted')
def _develop_counted(actions, side, text, card_id):
    """开发 N 张“X”：名字唯一定位时生成 N 张；同名歧义或名字不存在时整条拒绝。

    `count < 1`、名字为空、或整句不锚定一律返回 None（不编译）。
    `requires_choice=False`：池不唯一时不是"给调用方选"，而是**拒绝**（不猜）。
    """
    match = _DEVELOP_COUNTED_RE.search(_strip_granted(text))
    if not match:
        return None
    count = int(match.group('count'))
    if count < 1:
        return None
    name = match.group('name').strip()
    if not name:
        return None

    def run(actions_, side_, target=None):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法判定开发池',
                    'assumption': ASSUMPTION}
        pool = _resolve_pool(actions_.gs.facts, name)
        player = actions_.gs.players[side_]
        base = {'name': name, 'count': count, 'pool_size': len(pool),
                'assumption': ASSUMPTION}
        if not pool:
            return dict(base, ok=False, reason='卡池里没有“%s”' % name,
                        candidates=[], added=[], developed=[])
        if len(pool) > 1:
            # 同名歧义：说不清是哪一张 → 整条拒绝，一张都不生成
            return dict(base, ok=False, candidates=list(pool), added=[], developed=[],
                        reason='同名歧义：卡池里有 %d 张同名“%s”，牌文没有可区分的身份字段'
                               % (len(pool), name))
        # 预检：唯一定位时才可能生成；不足就一张都不生成（绝不半结算）
        free = HAND_LIMIT.value - len(player.hand)
        if free < count:
            return dict(base, ok=False, candidates=[], added=[], developed=[],
                        reason='手牌空间不足：需要 %d 张，仅剩 %d 格' % (count, free))
        made = []
        for _ in range(count):
            inst = actions_.gs.new_instance(pool[0], side_, HAND)
            player.hand.append(inst)
            actions_.gs.log.append(('develop_counted', side_, inst.inst, pool[0]))
            made.append(inst.inst)
        return dict(base, ok=True, candidates=[], developed=[pool[0]] * count, added=made)

    return {'name': 'develop_counted', 'count': count, 'card_name': name, 'run': run,
            'requires_target': False, 'requires_choice': False,
            'assumption': ASSUMPTION}


# 本层在全局择优顺序里的位置（本层只此一条，与 effects_generate.develop_named 形状不相交）
declare_priority(('develop_counted',))
