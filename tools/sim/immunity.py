"""永久、当回合授予与有效在场来源的免疫查询。"""
import re
from facts import SUPPORT, FRONTLINE
PASSIVE = re.compile(r'^(友方|敌方)回合中，(友方总部)?具有免疫。?$')
# 轮 182（`hel`）：**被授予**的原文「友方总部具有免疫。」（无回合前缀）——只给 `passive_active` 用，
# 不并入 `PASSIVE`（宽口径会改变 `effect_lang` 的 grant 判别路径，已实测回归）。
GRANTED_PASSIVE = re.compile(r'^(友方总部|总部)具有免疫。?$')
def passive_spec(text):
    match=PASSIVE.fullmatch(text)
    return (match[1], 'hq' if match[2] else 'self') if match else None


def granted_passive_spec(text):
    """被授予原文的被动规格（轮 182 `hel`）：总部免疫按**友方**方判定。"""
    return ('友方', 'hq') if GRANTED_PASSIVE.fullmatch((text or '').strip()) else None

def passive_active(gs, source, scope):
    if source not in gs.players[source.owner].units_on_board():return False
    # 轮 182：**被授予**的被动（`hel`）也要生效——印刷文本按原口径，授予文本逐条按 GRANTED_PASSIVE。
    spec=passive_spec(gs.facts.effective_text(source))
    if not spec:
        for part in (getattr(source, 'granted_ability_text', None) or []):
            spec = granted_passive_spec(part)
            if spec:
                break
    if not spec or spec[1]!=scope:return False
    turn_side=source.owner if spec[0]=='友方' else ('opp' if source.owner=='self' else 'self')
    return gs.active==turn_side

def unit_immune(gs, inst):
    return (inst.immunity or 'immune' in gs.facts.effective_attributes(inst)
            or (inst.immunity_until is not None and gs.turn<=inst.immunity_until)
            or passive_active(gs,inst,'self'))
def hq_immune(gs, side):
    player=gs.players[side]
    return ('免疫' in player.protect_flags
            or (player.immunity_until is not None and gs.turn<=player.immunity_until)
            or any(passive_active(gs,source,'hq') for source in player.units_on_board()))
def grant_unit(inst, turn=None):
    if turn is None:inst.immunity=True
    else:inst.immunity_until=max(inst.immunity_until or turn,turn)
def grant_hq(player, turn=None):
    if turn is None:player.protect_flags.add('免疫')
    else:player.immunity_until=max(player.immunity_until or turn,turn)
def expire(gs, turn):
    cleared=[]
    for obj in [*gs.players.values(),*gs.all_instances()]:
        if obj.immunity_until is not None and obj.immunity_until<=turn:
            obj.immunity_until=None
            cleared.append(getattr(obj,'inst',getattr(obj,'side',None)))
    return cleared
