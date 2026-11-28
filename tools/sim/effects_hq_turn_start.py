"""总部「回合开始」能力（W-02 余量，轮 144）：`front_formation`。

`front_formation`「使友方总部获得：“友方回合开始时，受到 1 点伤害，将 1 个‘T-34 1942’加入支援阵线。
回合结束时，将其消灭。”」

消费者：
  · 回合开始（`turn_flow.begin`）：持有方 HQ 受到 1 点伤害（走既有 `damage.damage_hq` 口径）＋
    把指定卡名的 1 张加入**支援阵线**（空位不足则如实拒绝并记日志）；
  · 回合结束（`turn_flow.end`）：消灭本回合由该能力加入的那张（只销毁它自己，不误伤同名其它实例）。

口径（assumption）：同名多版本取**基础 id**（`t34_1942` 而非 `t34_1942_b`，与轮 143 的解析规则同一实现）；
「受到 1 点伤害」作用于**能力持有方 HQ**；「加入支援阵线」需要空位，无空位则能力本次不生效（如实记录）。
"""
import re

PLAN_RE = re.compile(
    r'^友方回合开始时\s*[，,]\s*受到\s*(?P<damage>\d+)\s*点伤害\s*[，,]\s*'
    r'将\s*1\s*个\s*[‘\'"“]?(?P<name>[^’\'"”]+?)[’\'"”]?\s*加入支援阵线\s*[。]\s*'
    r'回合结束时\s*[，,]\s*将其消灭$')

ASSUMPTION = ('同名多版本取基础 id；「受到 1 点伤害」作用于能力持有方 HQ；'
              '「加入支援阵线」需空位，无空位则本次不生效（如实记录）；回合结束只消灭该能力加入的那张')


def plan_inner(text):
    match = PLAN_RE.match((text or '').strip().rstrip('。'))
    if match is None:
        # 允许句末再带一个句号
        match = PLAN_RE.match((text or '').strip())
    if match is None:
        return None
    return {'kind': 'hq_turn_start_ability', 'damage': int(match.group('damage')),
            'card_name': match.group('name').strip(), 'assumption': ASSUMPTION,
            'consumers': ['turn_flow.begin（回合开始：HQ 伤害＋加入支援阵线）',
                          'turn_flow.end（回合结束：消灭该次加入的单位）']}


def apply_turn_start(actions, side, entry):
    """回合开始：HQ 受 N 点伤害＋加入指定卡到支援阵线；返回可核对读数。"""
    gs = actions.gs
    damage = int(entry.get('damage') or 0)
    applied = {'damage': 0, 'added': None}
    if damage:
        from damage import damage_hq
        damage_hq(actions, side, damage)
        applied['damage'] = damage
    card_name = entry.get('card_name')
    import effects_develop_event as _ede
    card_id = _ede.resolve_named_card(gs, card_name)
    if card_id is None:
        gs.log.append(('hq_turn_start_no_card', side, card_name))
        return applied
    player = gs.players[side]
    if player.free_slots('support') <= 0:
        gs.log.append(('hq_turn_start_no_slot', side, card_name))
        return applied
    inst = gs.new_instance(card_id, side, 'support')
    player.place(inst, 'support')
    entry.setdefault('created', []).append(inst.inst)
    applied['added'] = inst.inst
    gs.log.append(('hq_turn_start_added', side, card_id, inst.inst, card_name))
    return applied


def destroy_created(actions, side, entry):
    """回合结束：消灭本回合由该能力加入的单位（只销毁记录在案的那张）。"""
    gs = actions.gs
    destroyed = []
    for inst_id in list(entry.get('created') or []):
        inst = gs.find(inst_id)
        if inst is not None and getattr(inst, 'zone', None) in ('support', 'frontline'):
            from damage import destroy_unit
            destroy_unit(actions, inst, reason='总部回合开始能力：回合结束消灭')
            destroyed.append(inst_id)
    entry['created'] = []
    if destroyed:
        gs.log.append(('hq_turn_start_destroyed', side, destroyed))
    return destroyed
