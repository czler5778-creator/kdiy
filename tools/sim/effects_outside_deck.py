"""R46（轮 244）：登记初始卡组快照 + 「从卡组取花费最低/最高的牌（若在构筑之外则重复）」原语。

覆盖卡：`2nd_west_africa`（抽取花费最低的指令；若构筑之外重复）、`regia_marina`（抽取花费最高的卡牌；若构筑之外重复）。
口径（assumption）：构筑内＝**开局时该方所有区**（卡组＋手牌＋阵线）的卡号快照（模拟器里手牌/阵线是预置的，来源仍是构筑）；
            构筑外判据与 `outside_deck` 同源；"重复"最多 6 次（防失控，超出记日志）。
"""
import re

from effect_registry import declare_priority, pattern

# 编译层 `_matches` 会用**掩码文本**复检（条件从句被替换成 〇+），因此正则必须同时接受两种形态：
# 原文「若是构筑之外的牌，重复此效果。」与掩码「〇〇〇〇〇〇〇〇，重复此效果。」
EXTREME_RE = re.compile(
    r'^(?:部署：)?抽取?花费(?P<extreme>最低|最高)的(?P<scope>指令|卡牌)。'
    r'(?:(?:若(?P<outside>是构筑之外的牌))|〇+)，重复此效果。?$'
    r'|^(?:部署：)?抽取?花费(?P<extreme2>最低|最高)的(?P<scope2>指令|卡牌)。$')

MAX_REPEAT = 6


@pattern('draw_extreme_cost_from_deck')
def _draw_extreme_cost(actions, side, text, card_id):
    match = EXTREME_RE.fullmatch((text or '').strip())
    if match is None:
        return None
    extreme = match.group('extreme') or match.group('extreme2')
    want_low = extreme == '最低'
    scope = match.group('scope') or match.group('scope2')
    repeat_when_outside = bool(match.group('outside'))

    def run(actions_, side_, target=None):
        import outside_deck as _od
        gs = actions_.gs
        player = gs.players[side_]
        drawn = []
        for _ in range(MAX_REPEAT):
            candidates = []
            for index, inst in enumerate(player.deck):
                if scope == '指令' and gs.facts.get(inst.card_id).get('type') != 'order':
                    continue
                cost = gs.facts.get(inst.card_id).get('cost') or 0
                candidates.append((cost, index, inst))
            if not candidates:
                break
            if want_low:
                picked = min(candidates, key=lambda item: (item[0], item[1]))
            else:
                picked = max(candidates, key=lambda item: (item[0], -item[1]))
            _, index, inst = picked
            player.deck.pop(index)
            player.hand.append(inst)
            inst.move_to('hand')
            drawn.append(inst.card_id)
            if not repeat_when_outside:
                break
            outside = _od.is_outside_deck(gs, side_, inst.card_id)
            if outside is not True:
                break
        if not drawn:
            return {'ok': False, 'reason': '卡组里没有符合条件的牌'}
        return {'ok': True, 'drawn': drawn, 'repeat_when_outside': repeat_when_outside,
                'assumption': 'R46：构筑之外＝开局该方各区卡号快照之外；"重复"最多 %d 次' % MAX_REPEAT}
    return {'name': 'draw_extreme_cost_from_deck', 'run': run, 'requires_target': False}


# 轮 247：抽「构筑之外的牌」＋可选复制／加 buff（`seac`／`46th_indian_brigade`）。
# 正则同时接受**掩码形态**（编译层 `_matches` 会用掩码文本复检：「若如此做，获得 +1+1 和闪击。」→ 〇+）。
DRAW_OUTSIDE_RE = re.compile(
    r'^(?:部署：)?抽 *1 *张构筑之外的牌。'
    r'(?:(?:将 *1 *张复制加入手中。))?'
    r'(?:(?:若如此做|〇+)[，,]?获得 *\+(?P<atk>\d+)\+'
    r'(?P<def>\d+) *和闪击。)?'
    r'$')


@pattern('draw_outside_deck_card')
def _draw_outside_deck_card(actions, side, text, card_id):
    raw = (text or '').strip()
    match = DRAW_OUTSIDE_RE.fullmatch(raw)
    if match is None:
        return None
    wants_copy = '复制加入手中' in raw
    atk = int(match.group('atk') or 0)
    defense = int(match.group('def') or 0)
    wants_buff = atk or defense

    def run(actions_, side_, target=None, source=None):
        import outside_deck as _od
        gs = actions_.gs
        player = gs.players[side_]
        chosen = None
        for index, inst in enumerate(player.deck):
            if _od.is_outside_deck(gs, side_, inst.card_id) is True:
                chosen = (index, inst)
                break
        if chosen is None:
            return {'ok': False, 'reason': '卡组里没有「构筑之外的牌」（若如此做之前提不成立）'}
        index, inst = chosen
        player.deck.pop(index)
        player.hand.append(inst)
        inst.move_to('hand')
        result = {'ok': True, 'drawn': inst.card_id, 'copy': None, 'buff': None}
        if wants_copy:
            copy = gs.new_instance(inst.card_id, side_, 'hand')
            player.hand.append(copy)
            result['copy'] = copy.inst
        if wants_buff:
            # 部署路径：加成对象是**被部署单位**（deploy_effects 以 `source=` 传入）；
            # 指令路径无该尾句；兜底才是抽到的牌。
            buff_target = (target if target is not None
                           else source if source is not None else inst)
            buff_target.attack_delta += atk
            buff_target.defense_delta += defense
            flags = getattr(buff_target, 'granted_keywords', None)
            if flags is None:
                flags = set()
                buff_target.granted_keywords = flags
            flags.add('blitz')
            buff_target.removed_keywords.discard('blitz')
            result['buff'] = {'attack': atk, 'defense': defense, 'blitz': True,
                              'target': buff_target.inst}
        return result
    return {'name': 'draw_outside_deck_card', 'run': run, 'requires_target': False,
            'requires_source': bool(wants_buff),
            'condition_modeled': True,
            'assumption': 'R46：构筑之外＝开局该方各区卡号快照之外；「若如此做」= 成功抽到才结算'}

# 轮 247：整句优先（含「获得 +A+B 和闪击」尾巴时不得被 self_buff 抢走）。
declare_priority(('draw_outside_deck_card',))
