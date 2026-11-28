"""「本回合，所有友方空军具有 +N 攻击力和闪击」类整句模板（W-05 观察者/静态余量，轮 145）。

实测卡：`admiral_yamamoto`「本回合，所有友方空军具有 +1 攻击力和闪击。」（before 编译不出 ⇒ 未接线）。

口径（assumption）：
  · 「所有友方空军」＝结算时**己方场上 type == 'aircraft'** 的单位（不含之后才部署的单位——未核实官方
    是否对"本回合之后部署"也生效，按结算时快照实现并写明）；
  · +N 攻击力走既有**临时增益账本**（`gs.temporary_buffs`，回合结束归还，与 `ura` 同口径）；
  · 「具有闪击」写入 `granted_keywords`，并登记到 `gs.turn_granted_keywords[side]`，回合结束**移除**
    （原本就印刷有闪击的单位不登记，避免误删）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

TEMPLATES = ('turn_friendly_air_attack_and_blitz',)
declare_priority(TEMPLATES)
declare_combined(TEMPLATES)

RE = re.compile(r'^本回合，所有友方空军具有\s*\+\s*(?P<n>\d+)\s*攻击力和闪击。?$')

ASSUMPTION = ('「所有友方空军」＝结算时己方场上 fighter/bomber（引擎空军类型）；不含之后部署的单位（未核实）；'
              '+N 走实例临时账 temporary_buffs（回合结束 expire_temporary_buffs 回收）；闪击写 granted_keywords 并登记回合结束移除'
              '（原本有闪击的单位不登记）')


@pattern('turn_friendly_air_attack_and_blitz')
def _turn_friendly_air_attack_and_blitz(actions, side, text, card_id):
    match = RE.match((text or '').strip())
    if match is None:
        return None
    amount = int(match.group('n'))

    def run(actions_, side_, **_ignored):
        gs = actions_.gs
        player = gs.players[side_]
        buffed, granted = [], []
        ledger = getattr(gs, 'turn_granted_keywords', None)
        if ledger is None:
            ledger = {}
            gs.turn_granted_keywords = ledger
        for unit in player.units_on_board():
            # 引擎的空军类型是 'fighter'/'bomber'（`air.AIR_TYPES`）；此前误写 'aircraft' 会零命中。
            if (gs.facts.get(unit.card_id).get('type') or '') not in ('fighter', 'bomber'):
                continue
            unit.attack_delta += amount
            unit.temporary_buffs.append((gs.turn, amount, 0))   # 实例级临时账（回合结束 expire_temporary_buffs 回收）
            buffed.append(unit.inst)
            printed = {str(attr).split(':')[0] for attr in gs.facts.get(unit.card_id).get('attributes') or []}
            if 'blitz' not in printed:
                unit.granted_keywords.add('blitz')
                ledger.setdefault(side_, []).append((unit.inst, 'blitz'))
                granted.append(unit.inst)
        gs.log.append(('turn_friendly_air_buff', side_, buffed, amount, granted))
        return {'ok': True, 'buffed': buffed, 'attack': amount, 'blitz_granted': granted,
                'assumption': ASSUMPTION}
    return {'name': 'turn_friendly_air_attack_and_blitz', 'run': run,
            'assumption': ASSUMPTION}
