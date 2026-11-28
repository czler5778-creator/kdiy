"""**A 组批：受伤/计数型攻击光环**（ITEM-0091，goal 轮 158）。

官方 EN：
  · `392nd_rifles_vet`「Your damaged units have +2 attack.」
    中：「所有友方受伤单位具有 +2 攻击力。」
  · `220th_rifles`「Has +2 attack for each damaged unit on the battlefield.」
    中：「每有 1 个受伤单位，具有 +2 攻击力。」

两者此前整卡 unmatched（aura 层缺 `wounded` 目标条件与"战场上受伤单位数"计数 kind）。
本层发射**自描述 aura 规格**（`AURA_MARKER="aura"`），配套 `auras.py` 的两处扩展：
  · `_matches` 的 `qualifier: {'wounded': True}`——目标必须已受伤（当前 damage > 0）；
  · `_count` 的 `kind: 'wounded_battlefield'`——**双方**场上受伤单位数（每帧重算）。

未核实（写进 ASSUMPTION）：「受伤」按**当前伤害 > 0**（不是"曾经受伤"）；
`220th_rifles` 的"战场上"按**双方**场上单位读（EN "on the battlefield"），牌文「受伤单位」未限定阵营。
`kv1s`「Your other units have +1 attack for each of their combat keywords.」**不做**：
"对战词条"的闭集无官方/所有者依据（`KEYWORDS` 里含山地/钳击/隐蔽/动员等非对战词条）⇒ 记承接，不猜。
"""
import re

from effect_registry import declare_priority, pattern

declare_priority(('aura_damaged_friendly_attack', 'aura_per_damaged_battlefield_unit'))

FRIENDLY_RE = re.compile(
    r'^所有友方受伤单位具有 *\+(?P<attack>\d+) *攻击力 *。?$')
COUNT_RE = re.compile(
    r'^每有 *1 *个受伤单位 *[，,]\s*具有 *\+(?P<attack>\d+) *攻击力 *。?$')

ASSUMPTION = ('「受伤」按当前伤害 > 0；`220th_rifles` 的"战场上"按**双方**场上单位计；'
              '「对战词条」闭集无依据 ⇒ `kv1s` 不做（承接）')


@pattern('aura_damaged_friendly_attack')
def _aura_damaged_friendly(actions, side, text, card_id):
    match = FRIENDLY_RE.match((text or '').strip())
    if match is None:
        return None
    attack = int(match.group('attack'))
    aura = {'attack': attack, 'qualifier': {'wounded': True}}

    def run(actions_, side_, target=None, **_ignored):
        return {'ok': True, 'static': True, 'aura': dict(aura), 'assumption': ASSUMPTION}

    return {'name': 'aura_damaged_friendly_attack', 'aura': dict(aura), 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}


@pattern('aura_per_damaged_battlefield_unit')
def _aura_per_damaged_unit(actions, side, text, card_id):
    match = COUNT_RE.match((text or '').strip())
    if match is None:
        return None
    attack = int(match.group('attack'))
    aura = {'attack': attack, 'self_only': True,
            'count': {'kind': 'wounded_battlefield'}}

    def run(actions_, side_, target=None, **_ignored):
        return {'ok': True, 'static': True, 'aura': dict(aura), 'assumption': ASSUMPTION}

    return {'name': 'aura_per_damaged_battlefield_unit', 'aura': dict(aura), 'run': run,
            # **计数头守卫**（effect_lang._matches）：牌文含「每有…具有」时只允许声明 scaling 的模板接手
            'scaling': True,
            'requires_target': False, 'assumption': ASSUMPTION}
