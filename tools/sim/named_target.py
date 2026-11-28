"""牌文「具名指向」的确定性解析（规范 id：`NAMED-1`）。

**为什么需要**：官方牌文只写卡名（"将 1 张“T-34 1942”加入手牌"），而卡池快照里存在
**同名多卡**：`T-34 1942` = `t34_1942` / `t34_1942_b`；`一号坦克 B 型` =
`panzer_ib` / `panzer_ib_vet`；`T-70` = `t70` / `t70_b`；`旋风` = `cyclone` /
`whirlwind`；`惩戒` = `retribution` 家族 12 张。全池 48 组同名多卡。
此前各实现按 `facts.catalog.cards` 的**迭代顺序**取第一张——实测结果正确，但"正确"
依赖 dict 插入顺序这一实现细节，且从未写进规范（独立审查 P3-2 遗留）。

**规范**（`docs/rules/ITEM-0091-牌文取牌口径.md`，规范 id `NAMED-1`）：
  ① **唯一同名** ⇒ 取该卡；
  ② **多个同名** ⇒ 先取**基础版**（非老兵变体：属性层无 `VeteranOf:` 且 id 不以 `_vet` 结尾）；
  ③ **仍多个** ⇒ 取**卡 id 字典序最小**者（稳定、可复现、与快照排序一致）；
  ④ **无同名** ⇒ `ok=False`（调用方如实拒绝、零状态改动；不猜、不退化到"任意一张"）。

基础版优先的既有依据：轮 339 所有者裁定（`panzer_ib_vet` 取基础版 `panzer_ib`，
见 `tools/sim/owner_rulings_round339.py`）与机读裁定 `SP-20261022-panzer-vet-base`
（`tools/mechanics/build_ruling_ledger.py`）。本模块把它提升为**全项目唯一实现**。

**未核实（不因本规范消失）**：官方是否另有消歧规则（例如"取玩家卡组里实际存在的那个版本"）
本地无从判定——219 的 6 条英文按官方公告落定，本口径为**本项目明文规范**，
与官方条文的一致性未证。
"""
import dataclasses

# 规范标识（台账、测试、证据索引统一引用这个 id，不引用注释文字）
RULING_ID = 'NAMED-1'

# 老兵变体的两条判定（实测 44 张卡两者完全一致；仍同时检查，避免单一通道漏判）
VARIANT_ATTR_PREFIX = 'VeteranOf:'
VARIANT_ID_SUFFIXES = ('_vet', '_veteran')

# 规范的一句话摘要（进回执／证据；不得写成"已核实官方"）
NOTE = ('具名指向按 NAMED-1 解析：同名多卡先取基础版（非老兵变体）、再取卡 id 字典序最小；'
        '无同名则如实拒绝（本项目明文规范，非官方原文，与官方条文的一致性未核实）')


@dataclasses.dataclass(frozen=True)
class NamedTarget:
    """一次具名解析的结果。`ok=False` 时 `card_id` 为 None。"""

    ok: bool
    card_name: str
    card_id: str = None
    status: str = 'missing'          # unique | multi | missing
    candidates: tuple = ()
    reason: str = ''
    rule: str = RULING_ID
    note: str = NOTE


def is_variant(facts, card_id):
    """该卡是否为**变体**（老兵版）。两条通道任一命中即为变体。"""
    if any(card_id.endswith(suffix) for suffix in VARIANT_ID_SUFFIXES):
        return True
    for attr in facts.raw_attributes.get(card_id, ()) or ():
        if isinstance(attr, str) and attr.startswith(VARIANT_ATTR_PREFIX):
            return True
    return False


def rank_key(facts, card_id):
    """排序键：`(是否变体, 卡 id)`。非变体在前；同层按 id 字典序。"""
    return (1 if is_variant(facts, card_id) else 0, card_id)


_INDEX_CACHE = {}


def name_index(facts):
    """`{卡名: (按 NAMED-1 排好序的卡 id 元组)}`，按 facts 对象缓存。

    缓存值里同时持有 facts 的强引用，避免 `id()` 被回收后复用导致的错配。
    """
    key = id(facts)
    hit = _INDEX_CACHE.get(key)
    if hit is not None and hit[0] is facts:
        return hit[1]
    grouped = {}
    for card_id, raw in facts.catalog.cards.items():
        grouped.setdefault(raw.get('name'), []).append(card_id)
    index = {}
    for name, ids in grouped.items():
        ordered = tuple(sorted(ids, key=lambda cid: rank_key(facts, cid)))
        index[name] = ordered
    _INDEX_CACHE[key] = (facts, index)
    return index


def same_name_ids(facts, name):
    """该卡名在快照里的全部卡 id（已按 NAMED-1 排序）；没有则空元组。"""
    return name_index(facts).get(name, ())


def resolve(facts, name, predicate=None):
    """卡名 → 唯一卡 id（NAMED-1）。

    `predicate(card_id) -> bool` 可选的**额外**筛选（如"必须是单位"）：先按 NAMED-1
    的顺序筛，再取第一个——保证"基础版优先"在筛选之后仍然成立。
    """
    clean = (name or '').strip()
    if not clean:
        return NamedTarget(False, clean, reason='卡名为空')
    ids = name_index(facts).get(clean, ())
    if not ids:
        return NamedTarget(False, clean, reason='卡池里没有“%s”' % clean)
    if predicate is not None:
        ids = tuple(cid for cid in ids if predicate(cid))
        if not ids:
            return NamedTarget(False, clean, reason='“%s”没有满足筛选条件的版本' % clean,
                               status='filtered-empty')
    status = 'unique' if len(name_index(facts)[clean]) == 1 else 'multi'
    return NamedTarget(True, clean, card_id=ids[0], status=status,
                       candidates=tuple(ids))


def resolve_card_id(facts, name, predicate=None):
    """只要卡 id：解析失败返回 `None`（调用方自己组织拒绝理由）。"""
    target = resolve(facts, name, predicate=predicate)
    return target.card_id if target.ok else None


def contract():
    """机读契约（写进 `data/rules/named-target-contract.json`，供测试与审计比对）。"""
    return {
        'schema': 1,
        'ruling_id': RULING_ID,
        'item': 'ITEM-0091',
        'task': 'DRAW-NAMED',
        'spec_doc': 'docs/rules/ITEM-0091-牌文取牌口径.md',
        'implementation': 'tools/sim/named_target.py',
        'rules': [
            {'step': 1, 'name': 'unique', 'desc': '唯一同名 ⇒ 取该卡'},
            {'step': 2, 'name': 'base_preferred',
             'desc': '多个同名 ⇒ 先取非老兵变体（属性层无 VeteranOf: 且 id 不以 _vet/_veteran 结尾）'},
            {'step': 3, 'name': 'lexicographic_min',
             'desc': '仍多个 ⇒ 取卡 id 字典序最小者（稳定、可复现）'},
            {'step': 4, 'name': 'missing_refused',
             'desc': '无同名 ⇒ 如实拒绝、零状态改动（不猜）'},
        ],
        'variant_channels': {
            'attribute_prefix': VARIANT_ATTR_PREFIX,
            'id_suffixes': list(VARIANT_ID_SUFFIXES),
        },
        'note': NOTE,
        'unverified': ('官方是否另有消歧规则本地无从判定；本口径为本项目明文规范，'
                       '与官方条文的一致性未证'),
        'existing_precedent': {
            'owner_ruling': 'tools/sim/owner_rulings_round339.py（轮 339 所有者裁定：取 panzer_ib）',
            'machine_ruling': 'SP-20261022-panzer-vet-base',
        },
    }
