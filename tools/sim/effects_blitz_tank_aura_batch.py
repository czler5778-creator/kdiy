"""**`panzer_iiie`**（ITEM-0091，goal 轮 157）：「其他友方闪击坦克具有 +2 攻击力。」

官方 EN：`Other friendly Blitz tanks have +2 attack.`（牌文写「其他」⇒ 排除来源自身）

此前整卡 unmatched（没有"带词条过滤的静态攻击光环"模板）。本层发射**自描述 aura 规格**
（`effect_lang` 的 `AURA_MARKER='aura'` 契约，由 `auras.py` 消费，读取方＝`Instance.current_stats`）：
  · `attack: 2`；`types: ('tank',)`；`word: '闪击'`（词判定复用 `card_word_filters`，与 aura 现成通道一致）；
  · `exclude_source: True`（「其他」）。

未核实（写进 ASSUMPTION）："闪击"按**当前属性/词条**判（`effective_attributes` 与 `card_word_filters` 同口径），
不含"临时授予本回合闪击"的过期语义；"坦克"经 `static_type_rewrite`（「也算作坦克」）口径参与过滤。
"""
import re

from effect_registry import declare_priority, pattern

declare_priority(('aura_other_friendly_blitz_tank_attack',))

AURA_RE = re.compile(
    r'^其他友方(?P<word>[^，。]{1,6})坦克具有 *\+(?P<attack>\d+) *攻击力 *。?$')

WORD_MAP = {'闪击': '闪击'}

ASSUMPTION = ('"闪击"按当前属性/词条判（与 aura 通道同口径）；"坦克"经 static_type_rewrite 口径；'
              '「其他」⇒ exclude_source 排除来源自身')


@pattern('aura_other_friendly_blitz_tank_attack')
def _aura_blitz_tank_attack(actions, side, text, card_id):
    match = AURA_RE.match((text or '').strip())
    if match is None:
        return None
    word = WORD_MAP.get(match.group('word').strip())
    if word is None:
        return None
    attack = int(match.group('attack'))
    aura = {'attack': attack, 'types': ('tank',), 'word': word, 'exclude_source': True}

    def run(actions_, side_, target=None, **_ignored):
        return {'ok': True, 'static': True, 'aura': dict(aura), 'assumption': ASSUMPTION}

    return {'name': 'aura_other_friendly_blitz_tank_attack', 'aura': dict(aura),
            'run': run, 'requires_target': False, 'assumption': ASSUMPTION}
