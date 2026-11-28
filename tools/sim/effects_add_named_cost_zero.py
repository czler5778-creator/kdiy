"""「将 N 张“X”加入手中，使其花费为 0（，获得：“亡计：…”）。」（goal 轮 58，`7075_aluminium`）。

**为什么需要独立模板**：`set_cost_zero` 需要**目标**、只改目标花费，从不加手牌 ⇒ 用它会把这句
「加入 3 张」的主动效果整段丢掉（★错模板，两把尺都看不见）。本层按 `add_named_to_hand` 的既有口径
（R8 加入＝凭空造牌；手牌上限按 `HAND_LIMIT`）实现"加入 + 置 0"，并把尾句的亡计授予**刚加入的那些手牌实例**。

未核实（写进 assumption）：加入的实例是否受牌库剩余数量限制（按 R8 不依赖牌库）；授予亡计写在
`gs.granted_deathrattles`（与 `actions._grant_to_board` 同一存储）⇒ 该手牌实例进场后死亡时触发。
"""
import re

from effect_registry import declare_priority, pattern
from facts import HAND, HAND_LIMIT

declare_priority(('add_named_cards_cost_zero',))

# **注意**：`compile_effect` 会先 `strip_granted_abilities`，把「获得：“…”」整段删掉 ⇒
# 本模板看到的往往是「…，使其花费为 0，获得：」这样的**残句**。因此尾部分支要容忍"只有冒号"。
# 真正的授予文本由 `grant_ability.plan_instance_grant(raw)` 从**原文**取，并由 `play_order`
# 挂到主句刚创建的**手牌实例**上（见 `actions.play_order` 的实例授予分支）。
ADD_NAMED_ZERO_RE = re.compile(
    r'^将\s*(?P<count>\d+)\s*张\s*[“"](?P<name>[^”"]+)[”"]\s*加入手中，'
    r'使其花费为\s*0\s*(?:[，,]\s*获得\s*[：:]'
    r'(?:\s*[“"](?P<grant>[^”"]+)[”"])?)?\s*。?\s*$')

DEATHRATTLE_PREFIX = '亡计：'

ASSUMPTION = ('加入＝凭空造牌（词条规则 R8），受手牌上限约束；"使其花费为 0" 用 `cost_delta` 表达；'
              '尾句若以「亡计：」开头则把**内层**登记到刚加入的手牌实例上（同一存储 `gs.granted_deathrattles`）')


@pattern('add_named_cards_cost_zero')
def _add_named_cards_cost_zero(actions, side, text, card_id):
    match = ADD_NAMED_ZERO_RE.match((text or '').strip())
    if match is None:
        return None
    count = int(match.group('count'))
    name = match.group('name').strip()
    grant = (match.group('grant') or '').strip()

    def run(actions_, side_, target=None, **_ignored):
        facts = actions_.gs.facts
        found = [cid for cid, card in facts.catalog.cards.items() if card.get('name') == name]
        if not found:
            return {'ok': False, 'reason': '卡池里没有“%s”' % name, 'name': name}
        cid = found[0]
        base = facts.get(cid)['cost'] or 0
        player = actions_.gs.players[side_]
        room = max(0, HAND_LIMIT.value - len(player.hand))
        make = min(count, room)
        made = []
        for _ in range(make):
            inst = actions_.gs.new_instance(cid, side_, HAND)
            inst.cost_delta = -base                      # 使其花费为 0
            player.hand.append(inst)
            made.append(inst)
        granted = []
        inner = None
        if grant.startswith(DEATHRATTLE_PREFIX):
            inner = grant[len(DEATHRATTLE_PREFIX):].strip()
            store = getattr(actions_.gs, 'granted_deathrattles', None)
            if store is None:
                store = {}
                actions_.gs.granted_deathrattles = store
            for inst in made:
                store.setdefault(inst.inst, []).append({'template': 'deathrattle', 'inner': inner})
                granted.append(inst.inst)
        elif grant:
            # 尾句不是亡计授予 ⇒ **不猜**：只做"加入并置 0"，把未接的尾句如实记进返回值
            actions_.gs.log.append(('add_named_cost_zero_grant_unhandled', card_id, grant[:32]))
        return {'ok': True, 'added': [inst.inst for inst in made], 'cost_zero': True,
                'granted_deathrattle_to': granted, 'grant_inner': inner,
                'not_added': max(0, count - make), 'assumption': ASSUMPTION}

    return {'name': 'add_named_cards_cost_zero', 'count': count, 'card_name': name,
            'run': run, 'requires_target': False, 'assumption': ASSUMPTION}
