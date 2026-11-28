"""弃牌类整句模板（W-02 余量批次补充，轮 140）。

本批接通 `feigned_retreat`（「弃掉全部手牌。使友方总部获得：“友方单位部署时，抽 1 张牌。”」）**主句**：
「弃掉全部手牌。」——此前主句没有模板（既有 `discard_all_hand_then_add_named_per_card` 只接复合句），
导致整卡在 `play_order` 里连主句都执行不了。弃牌口径＝进 `discard` 区（与引擎既有弃牌同口径）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

TEMPLATES = ('discard_all_hand',)
declare_priority(TEMPLATES)
declare_combined(TEMPLATES)

RE = re.compile(r'^弃掉全部手牌。?$')

ASSUMPTION = ('"弃掉全部手牌"＝当前全部手牌进入 discard 区（与既有弃牌同口径）；'
              '弃牌顺序＝手牌原顺序（弃牌堆顺序不影响可观测状态）')


@pattern('discard_all_hand')
def _discard_all_hand(actions, side, text, card_id):
    if RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, **_ignored):
        gs = actions_.gs
        player = gs.players[side_]
        from actions import Mutation
        discarded = []
        # 注意：`play_order` 在模板 run **之后**才把手牌里的本指令移走 ⇒ 这里必须排除本指令自身，
        # 否则会把"正在打出的这张"也弃掉、导致 play_order 的移除步骤失败（本轮实测）。
        # 排除口径与既有 `_hand_range` 一致：与**本次命中的牌文**逐字相同的手牌实例（同卡多份全部排除，
        # 取舍未核实，已写进 assumption）。
        own = (text or '').strip()
        playing = getattr(actions_, 'playing_inst', None)
        for inst in list(player.hand):
            if playing is not None and inst is playing:
                continue
            if own and (gs.facts.effective_text(inst) or '').strip() == own:
                continue
            player.hand.remove(inst)
            inst.move_to('discard')
            player.discard.append(inst)
            discarded.append(inst.inst)
            actions_.mutations.append(Mutation('discard', inst, reason='弃掉全部手牌'))
        gs.log.append(('discard_all_hand', side_, discarded))
        return {'ok': True, 'discarded': discarded, 'count': len(discarded),
                'assumption': ASSUMPTION}
    return {'name': 'discard_all_hand', 'run': run, 'assumption': ASSUMPTION}
