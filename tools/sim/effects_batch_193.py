r"""**轮 193 批：1 张卡 ＋ 慢套件预检工具**（ITEM-0091）。

  · `79th_infantry_regiment`「友方使用晴天牌时，使所有友方单位获得 +2 攻击力，移除其压制。」
    —— 触发面（晴天牌）与第一子句（`aoe_buff_friendly`）已有；本轮补第二子句
    `remove_their_suppression`（「移除其压制」＝把**其受影响的友方单位**的压制/抑制解除）。
    主体由 `used_card_face` 按「，」逐子句编译执行 ⇒ 本模板只需匹配该子句。
  · 工具：`tools/sim/slow_pins_check.py`——只跑 `batch_matches.run_batch` 重算两个慢套件的
    `EXPECTED_BATCH_HASH`／`EXPECTED_TOTAL_STEPS`（约 222s），替代"整套件 534s＋二次全量"。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_combined(('remove_their_suppression',))
declare_priority(('remove_their_suppression',))

REMOVE_SUPPRESSION_RE = re.compile(r'^移除其压制 *。?$')

ASSUMPTION = ('"其"＝同一句里刚被作用的**友方单位全体**（本卡牌文语境），逐个解除压制/抑制；'
              '解除复用既有 `_unpin` 口径（`unpin()` 优先，否则 `suppressed=False`），并触发「压制移除时」待办')


@pattern('remove_their_suppression')
def _remove_their_suppression(actions, side, text, card_id):
    if REMOVE_SUPPRESSION_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        import effects_conditional_combined as _ecc
        gs = actions_.gs
        cleared = []
        for unit in list(gs.players[side_].units_on_board()):
            pinned = bool(getattr(unit, 'suppressed', False)) or bool(getattr(unit, 'pinned', False))
            if not pinned:
                continue
            try:
                _ecc._unpin(actions_, unit)
            except Exception:                                    # noqa: BLE001
                unit.suppressed = False
            cleared.append(getattr(unit, 'inst', None))
        gs.log.append(('remove_their_suppression', side_, cleared))
        return {'ok': True, 'cleared': cleared, 'assumption': ASSUMPTION}

    return {'name': 'remove_their_suppression', 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}
