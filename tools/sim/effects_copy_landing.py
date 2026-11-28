# -*- coding: utf-8 -*-
"""R57「复制落点」原语（ITEM-0091，2026-10-20；task-4 workerD）。

本模块**只提供原语**（`parse_copy_landing` ＋ `copy_instance`），不注册模板：
落点解析与"凭空造牌"落位是复制族共用的**唯一写点**，由各层/卡片规则按需调用
（接入点见交付报告；本模块不碰任何既有文件）。

## 所有者裁定 R57（`docs/tasks/2026-10-20-ITEM-0091-裁定结果-R53-R61.md`）

  · 复制＝**凭空造牌**：`gs.new_instance` 造全新白板实例（PLAYER-018：不保留原有效果，
    复制体自身卡面效果仍有）；**算卡组外**（R46/R55：不进初始 39 张构筑）。
  · 「加入战场/手牌/牌库」**必须牌文有具体描述**；没写具体落点 ⇒ `parse_copy_landing`
    返回 `None`、`copy_instance` 拒绝（**宁缺勿错，不许猜**）。

## 落点词表（`LANDINGS`，与裁定给出的六个落点一一对应）

  | 落点 | 牌文写法（实测于卡池） | 例子 |
  | --- | --- | --- |
  | `hand` | 「加入手牌／加入手中」 | 「亡计：若是敌方回合，将 1 张本单位的复制加入手牌。」（`442nd_infantry_regiment`） |
  | `support` | 「加入支援阵线」 | 「被完全修复时，将 1 个复制加入支援阵线。」（`60th_infantry_regiment`） |
  | `frontline` | 「加入前线」 | 卡池暂无真实牌（合成场景验证） |
  | `deck_top` | 「（返回/置于）…卡组顶」 | 「将 1 个单位的复制返回其所有者卡组顶。」（`sherwood_foresters`） |
  | `deck_shuffle` | 「洗入卡组／洗入牌库」 | 「随机将手牌中的 1 张指令的复制洗入卡组。」（`double_strength`） |
  | `battlefield` | 「加入战场／置于战场」 | 卡池暂无真实牌（合成场景验证） |

**判据（拒绝优先）**：
  1. 牌文必须含「复制」（无复制的牌文没有"复制落点"可言）；
  2. 只看**最后一个「复制」之后**的文字——落点必须写在复制对象之后（实测牌文都如此，
     这样不会把前面别的子句里的"返回手中"误当落点，例如 `iosef_stalin_ii`
     「本单位**被返回手中**时，将 1 个复制加入支援阵线。」）；
  3. 取**最早出现**的落点词（同一段里出现两个落点时以第一个为准）；
  4. 表外一律 `None`：「加入卡组」（没写顶/洗入，说不清）／「加入相邻处」「加入同一阵线」
     （落点依赖参照单位，不在本原语的六个落点里）／「随机复制手牌中的 1 张单位」
     （连落点都没写）／「复制本单位」——全部**拒绝**，由其它层或后续批次处理。

## `copy_instance` 的落位口径（每项未核实处都写进返回值 `assumption`）

  · `owner` 默认＝**来源实例的 owner**（`copy_unit_onto_owner_deck_top` 同口径）；
    调用方可显式传 `owner=`（例如「洗入**友方**卡组」时 owner＝施放方，而来源是敌方卡组）；
  · 场上落点复用 `spawn_ops.spawn_unit`（前线独占／容量检查／`deployed_turn` 同一写点）；
    手牌落点复用 `copy_ops.copy_to_hand`（手牌上限 9，超出如实报 `shortfall`）；
    卡组顶＝`player.deck.insert(0, …)`（`Deck.draw` 从表头取牌，与 `put_on_deck_top` 同口径）；
    洗入＝加入牌库后按本局种子洗切整副牌库（与 `effect_lang.shuffle_named_into_deck` 同口径）；
  · 「加入战场」未写具体阵线 ⇒ **逐张**先放支援阵线第一个空格、支援阵线满才放前线
    （**未核实**：是否应等同部署／是否该优先前线；写进 assumption）；
  · 不发 `deploy` 事件（牌文写"加入/置于"，不是"部署"——`spawn_ops`／`copy_ops` 同口径）；
    `frontline`／`battlefield` 落点会记 `deployed_turn`＝当前回合（召唤失调口径）。
"""
import re

from facts import DECK

# 裁定给出的六个落点（顺序即返回值词表，不含其它值）
LANDINGS = ('hand', 'support', 'frontline', 'deck_top', 'deck_shuffle', 'battlefield')

# 落点词表：每个落点的牌文写法（中文引号/直引号无关，这里只认汉字写法）
_LANDING_PATTERNS = (
    ('hand', (r'加入(?:友方|己方|本方|其所有者)?手牌',
              r'加入(?:友方|己方|本方|其所有者)?手中',
              r'(?:置于|放置于)(?:友方|己方)?手牌')),
    ('support', (r'加入(?:友方|己方|本方)?支援阵线',
                 r'(?:置于|放置于)(?:友方|己方)?支援阵线')),
    ('frontline', (r'加入(?:友方|己方|本方)?前线',
                   r'(?:置于|放置于)(?:友方|己方)?前线')),
    ('deck_top', (r'卡组顶', r'牌库顶')),
    ('deck_shuffle', (r'洗入(?:友方|己方|本方)?卡组', r'洗入(?:友方|己方|本方)?牌库',
                      r'洗入卡组')),
    ('battlefield', (r'加入(?:友方|己方|本方)?战场',
                     r'(?:置于|放置于)(?:友方|己方)?战场')),
)

COPY_ASSUMPTION = (
    '依据所有者裁定 R57：复制＝凭空造牌（gs.new_instance 造全新白板实例，PLAYER-018），'
    '且算**卡组外**（R46/R55：不进初始 39 张构筑）；落点**必须写在牌文里**——没写具体落点就'
    'parse=None、copy_instance 拒绝（宁缺勿错）。「加入/置于」不发 deploy 事件、只记 '
    'deployed_turn＝当前回合（spawn_ops／copy_ops 同口径）；复制体 owner 默认＝来源实例 owner，'
    '调用方可显式传 owner=。「加入战场」未写具体阵线 ⇒ 逐张先放支援阵线、满则前线（未核实）。'
)


def parse_copy_landing(text):
    """牌文 → 六个落点之一；没有具体描述返回 `None`（R57：不许猜）。

    判据见模块 docstring：必须含「复制」；只看**最后一个「复制」之后**的文字；
    取最早出现的落点词；表外写法一律 `None`。
    """
    text = (text or '').strip()
    if not text or '复制' not in text:
        return None
    tail = text[text.rfind('复制'):]
    best = None                       # (position, landing)
    for landing, patterns in _LANDING_PATTERNS:
        for pattern in patterns:
            match = re.search(pattern, tail)
            if match is None:
                continue
            if best is None or match.start() < best[0]:
                best = (match.start(), landing)
    return None if best is None else best[1]


def _log(gs, row):
    gs.log.append(row)


def _mutation(actions, inst, **detail):
    from actions import Mutation
    if actions is not None and hasattr(actions, 'mutations'):
        actions.mutations.append(Mutation('copy_instance', inst, **detail))


def _place_hand(actions, card_id, owner, reason):
    """复制进手牌：复用 `copy_ops.copy_to_hand`（手牌上限口径的唯一写点）。"""
    import copy_ops
    gs = actions.gs
    result = copy_ops.copy_to_hand(gs, card_id, owner, mutations=None, reason=reason)
    if not result.get('made'):
        return {'ok': False, 'made': [], 'shortfall': 1,
                'reason': result.get('reason') or '手牌已满'}
    copy = gs.find(result['made'][0]) or gs.players[owner].hand[-1]
    _mutation(actions, copy, landing='hand', card_id=card_id, owner=owner, source=reason)
    _log(gs, ('copy_instance', owner, copy.inst, card_id, 'hand', None))
    return {'ok': True, 'made': [copy.inst], 'shortfall': 0}


def _place_on_board(actions, card_id, owner, zone, index, reason):
    """场上落点：复用 `spawn_ops.spawn_unit`（前线独占／容量／deployed_turn 同一写点）。"""
    import spawn_ops
    result = spawn_ops.spawn_unit(actions, owner, card_id, zone=zone, index=index)
    if not result.get('ok'):
        return {'ok': False, 'made': [], 'shortfall': 1, 'reason': result.get('reason')}
    copy = actions.gs.find(result['inst'])
    _mutation(actions, copy, landing=result.get('zone'), card_id=card_id, owner=owner,
              source=reason, slot=result.get('slot'))
    _log(actions.gs, ('copy_instance', owner, result['inst'], card_id, result.get('zone'),
                      result.get('slot')))
    return {'ok': True, 'made': [result['inst']], 'shortfall': 0,
            'zone': result.get('zone'), 'slot': result.get('slot')}


def _place_deck_top(actions, card_id, owner, reason):
    """复制置于卡组顶（表头；`Deck.draw` 从表头取牌）。"""
    gs = actions.gs
    player = gs.players[owner]
    copy = gs.new_instance(card_id, owner, DECK)
    player.deck.insert(0, copy)
    _mutation(actions, copy, landing='deck_top', card_id=card_id, owner=owner, source=reason)
    _log(gs, ('copy_instance', owner, copy.inst, card_id, 'deck_top', 0))
    return {'ok': True, 'made': [copy.inst], 'shortfall': 0, 'zone': DECK, 'slot': 0}


def _place_deck_shuffle(actions, card_id, owner, reason):
    """复制洗入卡组：加入牌库后按本局种子洗切整副牌库（与 shuffle_named_into_deck 同口径）。"""
    gs = actions.gs
    player = gs.players[owner]
    deck = getattr(actions, 'deck', None)
    if deck is None or getattr(deck, 'gs', None) is not gs:
        return {'ok': False, 'made': [], 'shortfall': 1,
                'reason': '未接入整局牌库上下文，无法按牌文洗切（零改动）'}
    copy = gs.new_instance(card_id, owner, DECK)
    player.deck.append(copy)
    player.deck = deck.rng.shuffle(player.deck)
    _mutation(actions, copy, landing='deck_shuffle', card_id=card_id, owner=owner, source=reason)
    _log(gs, ('copy_instance', owner, copy.inst, card_id, 'deck_shuffle', None))
    return {'ok': True, 'made': [copy.inst], 'shortfall': 0, 'zone': DECK,
            'deck_size': len(player.deck)}


def copy_instance(actions, source_inst, landing, owner=None, count=1, zone=None, index=None,
                  reason='copy'):
    """R57 复制原语：**凭空造** `count` 份来源卡号的复制体并按 `landing` 落位。

    参数：`source_inst`＝被复制的实例（只读它的 `card_id`；原件不变）；
    `landing` 必须是 `LANDINGS` 之一（先 `parse_copy_landing(text)` 解析，没写就传 None ⇒ 拒绝）；
    `owner` 默认＝`source_inst.owner`；`count` 为正整数；`zone`/`index` 仅供 `battlefield`
    落点显式指定阵线（不传则支援阵线优先）。
    返回 `{'ok', 'landing', 'card_id', 'owner', 'made', 'count', 'shortfall', 'reason',
    'assumption'}`；任何拒绝路径**零状态改动**。
    """
    base = {'name': 'copy_instance', 'landing': landing,
            'card_id': getattr(source_inst, 'card_id', None),
            'owner': owner, 'made': [], 'shortfall': 0, 'assumption': COPY_ASSUMPTION}
    if actions is None or getattr(actions, 'gs', None) is None:
        return dict(base, ok=False, reason='缺少对局上下文，无法造复制体')
    if source_inst is None:
        return dict(base, ok=False, reason='缺少被复制的来源实例')
    card_id = getattr(source_inst, 'card_id', None)
    if not card_id:
        return dict(base, ok=False, reason='来源实例没有卡号')
    gs = actions.gs
    if card_id not in getattr(gs.facts.catalog, 'cards', {}):
        return dict(base, ok=False, reason='卡池里没有 %r（不猜）' % (card_id,))
    if landing not in LANDINGS:
        return dict(base, ok=False,
                    reason='牌文没有写出具体复制落点（R57：没写落点不许猜）')
    if owner is None:
        owner = source_inst.owner
    if owner not in gs.players:
        return dict(base, ok=False, reason='未知阵营：%r' % (owner,))
    if type(count) is not int or count <= 0:
        return dict(base, ok=False, reason='复制数量必须是正整数（收到 %r）' % (count,))
    base.update(owner=owner)

    made, shortfall, details = [], 0, []
    for _ in range(count):
        if landing == 'hand':
            piece = _place_hand(actions, card_id, owner, reason)
        elif landing in ('support', 'frontline'):
            piece = _place_on_board(actions, card_id, owner, landing, index, reason)
        elif landing == 'battlefield':
            piece = _place_on_board(actions, card_id, owner, zone or 'support', index, reason)
            if not piece.get('ok') and zone is None:
                piece = _place_on_board(actions, card_id, owner, 'frontline', None, reason)
        elif landing == 'deck_top':
            piece = _place_deck_top(actions, card_id, owner, reason)
        else:                                        # deck_shuffle
            piece = _place_deck_shuffle(actions, card_id, owner, reason)
        details.append(piece)
        if piece.get('ok'):
            made.extend(piece.get('made') or [])
        else:
            shortfall += 1
            if landing == 'deck_shuffle' and not made:
                # 洗切上下文缺失属"整条前置不成立"：一份都没造 ⇒ 如实拒绝（零改动）
                return dict(base, ok=False, reason=piece.get('reason'),
                            details=details, shortfall=count)
    reason_text = None
    if not made:
        reason_text = (details[0].get('reason') if details else None) or '复制体无处可放（零改动）'
    return dict(base, ok=bool(made), made=made, count=len(made), shortfall=shortfall,
                reason=reason_text, details=details,
                zones=[piece.get('zone') for piece in details if piece.get('zone')],
                slots=[piece.get('slot') for piece in details if 'slot' in piece])
