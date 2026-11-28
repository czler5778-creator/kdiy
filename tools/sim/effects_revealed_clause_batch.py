"""**明牌条件子句批**（ITEM-0091，goal 轮 168；修轮 167 发现的半执行）。

两张卡（此前被旧模板**半执行**：第二句条件被静默丢弃）：
  · `punish`「敌方随机弃 1 张牌。若是明牌，友方抽 1 张牌。」
    —— 旧模板 `enemy_discard` 只做前半句；本层整句锚定：随机弃 1 张（与 `_enemy_discard` 同一写点：
    `hand.remove` ＋ `move_to('discard')` ＋ `discard.append` ＋ Mutation），
    **弃之前**判定该牌是否明牌（显式揭示账本 ∪ 情报可见槽位，`revealed_intel_bridge`）；是则友方抽 1 张。
  · `7th_recon`「亡计：若敌方手中有明牌，抽 1 张牌。」
    —— 条件子句 `若敌方手中有明牌，抽 1 张牌。` 此前被 `draw` 命中（条件被丢）。本层提供
    `draw_if_enemy_revealed`，供亡计分发层（`death_clause`，需其接受该条件种类）与普通上下文复用。

ASSUMPTION：明牌判定用 `revealed_intel_bridge`（显式账本 ∪ 情报可见，R42）；抽牌写点与 `effect_lang._draw` 同源
（`deck` 顶取牌 → `hand`）；弃牌写点与 `_enemy_discard` 同源。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern
from facts import HAND

import random_ops
import revealed_intel_bridge as bridge
import revealed_state

# **整句锚定**：这两条正则都覆盖整张牌的正文（含第二句条件），必须声明为 combined，
# 否则子句模板（`enemy_discard` 用 re.search／`draw`）会先被选中，导致"条件被静默丢弃"的半执行。
declare_combined(('discard_random_enemy_then_draw_if_revealed', 'draw_if_enemy_revealed'))
declare_priority(('discard_random_enemy_then_draw_if_revealed', 'draw_if_enemy_revealed'))

# 注意：`effect_lang._matches` 会把触发/条件从句掩成「〇〇〇〇」后再跑一遍模板，
# 整句正则**必须同时接受掩码形**（轮 152/154 的同一教训）。
PUNISH_RE = re.compile(
    r'^敌方随机弃 *1 *张牌 *。\s*(?:若是明牌|〇+)\s*[，,]\s*友方抽 *1 *张牌 *。?$')
DRAW_IF_REVEALED_RE = re.compile(
    r'^(?:亡计[：:]\s*)?(?:若敌方手中有明牌|〇+)\s*[，,]\s*抽 *1 *张牌 *。?$')

ASSUMPTION = ('明牌判定＝`revealed_intel_bridge`（显式账本 ∪ 情报可见，R42）；'
              '弃牌写点同 `enemy_discard`、抽牌写点同 `_draw`')


def _draw_one(actions, side):
    """从牌库顶抽 1 张（与 `effect_lang._draw` 同源写点）。"""
    gs = actions.gs
    player = gs.players[side]
    if not player.deck:
        gs.log.append(('draw', side, 'empty'))
        return {'ok': False, 'reason': '牌库为空'}
    card = player.deck.pop(0)
    card.move_to(HAND)
    player.hand.append(card)
    try:
        import event_hooks
        event_hooks.notify_draw(gs, side, card)
    except Exception:                                    # noqa: BLE001
        pass
    gs.log.append(('draw', side, card.inst))
    return {'ok': True, 'drawn': card.inst}


def _enemy_hand_revealed_count(gs, enemy):
    return bridge.count(gs, enemy)


@pattern('discard_random_enemy_then_draw_if_revealed')
def _punish_full(actions, side, text, card_id):
    if PUNISH_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        from effect_lang import _mutation
        gs = actions_.gs
        enemy = 'opp' if side_ == 'self' else 'self'
        player = gs.players[enemy]
        if not player.hand:
            return {'ok': False, 'reason': '敌方手牌为空'}
        # 弃之前的"明牌"判定：显式账本 ∪ 情报可见槽位（按当前手牌位置）
        visible = {getattr(inst, 'inst', id(inst)) for inst in bridge.revealed_in_hand(gs, enemy)}
        for inst in revealed_state.revealed_in_hand(gs, enemy):
            visible.add(getattr(inst, 'inst', id(inst)))
        rng = random_ops.effect_rng(actions_)
        chosen = rng.choose(player.hand)
        was_revealed = getattr(chosen, 'inst', id(chosen)) in visible
        player.hand.remove(chosen)
        chosen.move_to('discard')
        player.discard.append(chosen)
        actions_.mutations.append(_mutation('discard', chosen, reason='punish'))
        gs.log.append(('punish_discard', side_, enemy, chosen.inst, was_revealed))
        # 轮 299：**统一弃牌回执钩子**（此处原无 card_discarded 派发；`m4a1`/`g4m1_betty` 依赖它）。
        try:
            import group_buff_and_discard_draw as _gbd_punish
            _gbd_punish.on_enemy_discard(actions_, enemy, chosen, side_)
        except Exception:                            # noqa: BLE001
            pass
        result = {'ok': True, 'discarded': chosen.inst, 'was_revealed': was_revealed}
        if was_revealed:
            result['draw'] = _draw_one(actions_, side_)
        return result

    return {'name': 'discard_random_enemy_then_draw_if_revealed', 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}


@pattern('draw_if_enemy_revealed')
def _draw_if_enemy_revealed(actions, side, text, card_id):
    if DRAW_IF_REVEALED_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        enemy = 'opp' if side_ == 'self' else 'self'
        amount = _enemy_hand_revealed_count(gs, enemy)
        if amount <= 0:
            return {'ok': True, 'condition': False, 'drawn': None,
                    'reason': '敌方手中没有明牌（条件不成立，零动作）'}
        return {'ok': True, 'condition': True, 'drawn': _draw_one(actions_, side_)}

    return {'name': 'draw_if_enemy_revealed', 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}
