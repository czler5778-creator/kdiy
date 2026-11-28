"""L1 场景构造器：从卡组代码/ID 搭建可执行状态。

这是 L0 做不到的关键一步——把"哪些牌在手上、哪些在场上、哪张被贴了保护"变成对象。
"""
from facts import DISCARD, FRONTLINE, HAND, SUPPORT
from state import GameState


def build_state(facts, spec, hq_defense=20):
    """按 spec 搭建状态。

    spec = {
      'self': {'hand': [card_id 或 (card_id, 数量)], 'deck': [...],
               'support': [card_id 或 None, ...], 'frontline': [...],
               'protect': {支援阵线索引: ['无法撤退']}, 'slots': 12, 'cp': 12},
      'opp': {...}
    }
    未出现在 spec 里的区留空。
    """
    gs = GameState(facts, hq_defense=hq_defense)
    for side in ('self', 'opp'):
        block = (spec or {}).get(side) or {}
        player = gs.players[side]
        if 'slots' in block:
            player.slots = block['slots']
        if 'cp' in block:
            player.command_points = block['cp']
        for card_id in _expand(block.get('hand')):
            player.hand.append(gs.new_instance(card_id, side, HAND))
        for card_id in _expand(block.get('deck')):
            player.deck.append(gs.new_instance(card_id, side, DISCARD if False else 'deck'))
        for zone_key, zone in (('support', SUPPORT), ('frontline', FRONTLINE)):
            lane = block.get(zone_key) or []
            for index, card_id in enumerate(lane):
                if not card_id:
                    continue
                inst = gs.new_instance(card_id, side, zone)
                player.place(inst, zone, index)
                if zone == FRONTLINE:
                    # 预置前线**也是一次占领**：不补记会让「发现敌人」等读
                    # `occupied_frontline` 的判据把已有占线读成"没有前线"。
                    player.occupied_frontline = True
        protect = block.get('protect') or {}
        for index, flags in protect.items():
            lane = player.lane(SUPPORT)
            target = lane[int(index)]
            if target is None:
                raise ValueError('protect 指向空的支援阵线格 %s' % index)
            target.protect_flags.update(flags)
        # 轮 244（R46）：登记**开局时该方所有区**的卡号快照（构筑内）。模拟器里手牌/阵线是预置的，
        # 其来源仍是构筑 ⇒ 一并计入「构筑之内」，其余一律「构筑之外」。
        try:
            import outside_deck as _outside_deck
            _ids = [inst.card_id for inst in player.hand]
            _ids += [inst.card_id for inst in player.deck]
            for _zone in (SUPPORT, FRONTLINE):
                _ids += [inst.card_id for inst in player.lane(_zone) if inst is not None]
            _outside_deck.mark_initial_deck(gs, side, _ids)
        except Exception:                                # noqa: BLE001
            pass
    return gs


def _expand(items):
    out = []
    for item in items or []:
        if isinstance(item, tuple):
            card_id, count = item
            out.extend([card_id] * int(count))
        else:
            out.append(item)
    return out


def describe(gs):
    """给测试与回执用的可读状态快照（**显示卡名**，便于人工核对区与保护状态）。"""
    facts = gs.facts

    def label(inst):
        if inst is None:
            return '空'
        return facts.get(inst.card_id)['name']
    lines = []
    for side in ('self', 'opp'):
        player = gs.players[side]
        lines.append('%s: CP=%d 槽=%d HQ=%d' % (side, player.command_points, player.slots, player.hq))
        for zone, zone_label in ((SUPPORT, '支援阵线'), (FRONTLINE, '前线')):
            cells = ['[%d]%s' % (index, label(inst))
                     for index, inst in enumerate(player.lane(zone))]
            lines.append('  %s: %s' % (zone_label, ' '.join(cells)))
        lines.append('  手牌: %s' % '、'.join(label(i) for i in player.hand))
        flags = [(label(i), sorted(i.protect_flags)) for i in player.units_on_board() if i.protect_flags]
        if flags:
            lines.append('  保护状态: %s' % flags)
    return '\n'.join(lines)
