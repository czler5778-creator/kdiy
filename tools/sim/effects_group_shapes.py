"""群体形状补缺（ITEM-0091，goal 第 15 批）：按兵种群体伤害 ＋ 群体重甲授予。

实测缺口（全量分析 family=抉择 的 23 张里，分支缺形状的）：

  · `strategic_focus`「抉择：对所有**陆军** 或 对所有**空军**造成 5 点伤害。」——需要"按兵种筛选的群体伤害"；
  · `men_of_steel`「抉择：使所有友方单位获得 **+1 重甲** 或 将 1 张“铁锤”加入手牌。」——需要"群体重甲授予"。

口径与依据：
  · 「对所有<兵种>造成 N 点伤害」**没有阵营词** ⇒ 沿用本项目既有裁定 **R3**（「所有」＝包含友方与敌方）——
    与 `aoe_damage_all` 的同一口径（那边注释已写明）。
  · 重甲＝`combat.heavy_armor` 读 `facts.effective_attributes`（合并实例的 `granted_keywords`）；
    本模板给每个友方单位挂 `heavyArmorN`，上限仍由 `combat.HEAVY_ARMOR_CAP`＝3 与
    `max(现有, 授予)` 的取最大值语义决定——**未核实**：授予是否应与既有重甲叠加（牌面未说明），
    故 `assumption` 里写明按"取最大值"。
"""
import re

from effect_lang import TYPE_WORDS
from effect_registry import declare_priority, pattern
from facts import FRONTLINE, SUPPORT

declare_priority(('heal_all_group', 'aoe_damage_by_type', 'grant_heavy_armor_group',
                  'group_temporary_attack'))

TYPE_DAMAGE_RE = re.compile(r'^对所有(?P<type>陆军|空军|步兵|坦克|炮兵|战斗机|轰炸机)'
                            r'造成 *(?P<amount>\d+) *点伤害。?$')
HEAVY_ARMOR_GROUP_RE = re.compile(r'^使所有友方单位获得 *\+(?P<value>\d+) *重甲。?$')
HEAL_ALL_RE = re.compile(r'^完全修复 *(?:所有|全体)单位。?$')
GROUP_TEMP_ATTACK_RE = re.compile(
    r'^(?:本回合，)?使所有(?P<side>友方|敌方)单位(?:本回合)?具有 *(?P<value>[-+]\d+) *攻击力。?$')

ASSUMPTION_ALL_SIDES = ('「所有<兵种>」无阵营词 ⇒ 按 R3「所有＝含友方与敌方」作用于双方该类单位')
ASSUMPTION_TEMP = ('「本回合」用实例既有的临时账（`temporary_buffs`，回合号自键，'
                  '`expire_temporary_buffs` 到期回收）；群体修正只作用于该类单位的**场上单位**')
ASSUMPTION_ARMOR = ('按"取最大值"授予重甲（`combat.heavy_armor` 语义）；是否与既有重甲叠加未核实；'
                    '上限沿用 `HEAVY_ARMOR_CAP`＝3')


@pattern('aoe_damage_by_type')
def _aoe_damage_by_type(actions, side, text, card_id):
    match = TYPE_DAMAGE_RE.match((text or '').strip())
    if match is None:
        return None
    word, amount = match.group('type'), int(match.group('amount'))
    types = TYPE_WORDS.get(word)
    if not types:
        return None

    def run(actions_, side_, target=None, **_ignored):
        from damage import damage_unit
        gs = actions_.gs
        hits = []
        for owner in ('self', 'opp'):
            for inst in list(gs.players[owner].units_on_board()):
                if inst.zone not in (SUPPORT, FRONTLINE):
                    continue
                if gs.facts.get(inst.card_id).get('type') not in types:
                    continue
                dealt = damage_unit(actions_, inst, amount, source='效果伤害')
                hits.append({'target': inst.inst, 'card': inst.card_id, 'dealt': dealt})
        return {'ok': True, 'hits': hits, 'damage': amount, 'type_word': word,
                'assumption': ASSUMPTION_ALL_SIDES,
                'basis': 'owner_ruling_official（R3：「所有」＝含友方与敌方）'}

    return {'name': 'aoe_damage_by_type', 'amount': amount, 'type_word': word, 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION_ALL_SIDES}


@pattern('grant_heavy_armor_group')
def _grant_heavy_armor_group(actions, side, text, card_id):
    match = HEAVY_ARMOR_GROUP_RE.match((text or '').strip())
    if match is None:
        return None
    value = int(match.group('value'))

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        granted = []
        for inst in list(gs.players[side_].units_on_board()):
            if inst.zone not in (SUPPORT, FRONTLINE):
                continue
            flags = getattr(inst, 'granted_keywords', None)
            if flags is None:
                flags = set()
                inst.granted_keywords = flags
            flags.add('heavyArmor%d' % value)
            granted.append(inst.inst)
        gs.log.append(('grant_heavy_armor_group', side_, value, sorted(granted)))
        return {'ok': True, 'value': value, 'granted': granted,
                'assumption': ASSUMPTION_ARMOR}

    return {'name': 'grant_heavy_armor_group', 'value': value, 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION_ARMOR}


@pattern('heal_all_group')
def _heal_all_group(actions, side, text, card_id):
    """「完全修复所有单位。」——没有阵营词 ⇒ 按 R3「所有＝含友方与敌方」修复双方全部单位。

    为什么另立一条：既有 `heal_or_repair` 是**单体**模板（需要指定目标），
    「完全修复所有单位」若复用它会以"该效果需要指定目标"拒绝；这里按群体语义补齐。
    """
    if HEAL_ALL_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        healed = []
        for owner in ('self', 'opp'):
            for inst in list(gs.players[owner].units_on_board()):
                if not inst.damage:
                    continue
                before = inst.damage
                inst.damage = 0
                actions_.mutations.append(type(actions_.mutations[0])('repair', inst, amount=before)
                                          if actions_.mutations else
                                          __import__('actions').Mutation('repair', inst, amount=before))
                healed.append({'target': inst.inst, 'card': inst.card_id, 'amount': before})
        gs.log.append(('heal_all_group', side_, len(healed)))
        return {'ok': True, 'healed': healed, 'count': len(healed),
                'assumption': ASSUMPTION_ALL_SIDES,
                'basis': 'owner_ruling_official（R3：「所有」＝含友方与敌方）'}

    return {'name': 'heal_all_group', 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION_ALL_SIDES}


@pattern('group_temporary_attack')
def _group_temporary_attack(actions, side, text, card_id):
    """「（本回合，）使所有<友方|敌方>单位（本回合）具有 ±N 攻击力。」——群体临时攻击力修正。

    实测两条来源形状（`barrage` 敌方 -4／`plan_d` 友方 +2）。实现复用实例既有的**临时账**
    （`inst.temporary_buffs` 的 `(turn, attack, defense)` 三元组），到期由
    `Instance.expire_temporary_buffs` 回收 —— 与单体 `temporary_buff` 同一机制，不另立一套。
    """
    match = GROUP_TEMP_ATTACK_RE.match((text or '').strip())
    if match is None:
        return None
    relative, value = match.group('side'), int(match.group('value'))

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        wanted = side_ if relative == '友方' else ('opp' if side_ == 'self' else 'self')
        touched = []
        for inst in list(gs.players[wanted].units_on_board()):
            if inst.zone not in (SUPPORT, FRONTLINE):
                continue
            inst.attack_delta += value
            inst.temporary_buffs.append((gs.turn, value, 0))
            touched.append(inst.inst)
        gs.log.append(('group_temporary_attack', side_, relative, value, sorted(touched)))
        return {'ok': True, 'value': value, 'side_relative': relative, 'touched': touched,
                'temporary_until_turn': gs.turn, 'assumption': ASSUMPTION_TEMP}

    return {'name': 'group_temporary_attack', 'value': value, 'side_relative': relative,
            'run': run, 'requires_target': False, 'assumption': ASSUMPTION_TEMP}
