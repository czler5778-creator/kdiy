"""**「使用时选靶」的授予批**（ITEM-0091，goal 轮 159；依据所有者裁定 R41/R42）。

依据：
  · **R41**（2026-10-18，原话）：「H2被动触发不会有"需要玩家选靶"的效果，除非特殊点名在使用时
    （指令的使用，单位的部署）进行选靶」⇒ 本批三张都是**指令使用时选靶**的授予型，合法；
  · **R42**：「奋战」＝`fury`（已写入 `keywords.KEYWORD_NAMES`）。

本批三张（此前整卡 unmatched）：
  · `breakout`「使 1 个老兵单位获得奋战和冲击。」（EN「Give a Veteran unit Fervor and Shock.」）
    ⇒ 目标必须是**老兵**（`card_word_filters` 的 `老兵` 口径）；授予 `fury`＋`shock`；
  · `firewall`「使 1 个单位获得：“无法攻击敌方总部”。」⇒ 目标写 `protect_flags` 的 `无法攻击敌方总部`
    （消费者＝`combat.attack` 的 face 分支，经 `has_restriction` 读标志）；
  · `no_retreat`「使 1 个单位获得：“无法撤退或被抑制。”」⇒ 写 `无法撤退`＋`无法被抑制` 两个标志
    （消费者＝`actions.retreat` 与抑制模板，均经 `has_restriction`）。

未核实（写进 ASSUMPTION）：`no_retreat` 的内文「无法撤退或被抑制」按**两个独立限制**同时授予
（"或"在牌文里是并列列举）；引号内文只接**闭集**（未知内文一律不绑定，fail-closed）。
"""
import re

from effect_registry import declare_priority, pattern

import card_word_filters
import keywords as keyword_tools

declare_priority(('grant_veteran_fury_shock', 'grant_quoted_restriction'))

VETERAN_RE = re.compile(r'^使 *1 *个老兵单位获得(?P<words>[^，。]{2,20}) *。?$')
QUOTED_RE = re.compile(r'^使 *1 *个单位获得 *[：:]\s*[“"](?P<inner>[^”"]+)[”"]\s*。?$')

RESTRICTION_FLAGS = {
    '无法攻击敌方总部': ('无法攻击敌方总部',),
    '无法撤退或被抑制': ('无法撤退', '无法被抑制'),
    '无法撤退或被压制': ('无法撤退', '无法被压制'),
}

ASSUMPTION = ('R41：指令使用时选靶合法、被动触发不选靶；引号内文只接闭集（未知不绑定）；'
              '「或」按并列列举⇒同时授予多个限制；「奋战」＝fury（R42）')


def _grant_keywords(target, words_text):
    granted = []
    for word in re.split(r'[和及、]', words_text):
        word = word.strip()
        if not word:
            continue
        key = keyword_tools.attribute_for_word(word)
        if key is None:
            return None, '词条认不出：%s' % word
        flags = getattr(target, 'granted_keywords', None)
        if flags is None:
            flags = set()
            target.granted_keywords = flags
        flags.add(key)
        granted.append(key)
    if not granted:
        return None, '没有可授予的词条'
    return granted, None


@pattern('grant_veteran_fury_shock')
def _grant_veteran(actions, side, text, card_id):
    match = VETERAN_RE.match((text or '').strip())
    if match is None:
        return None
    words_text = match.group('words').strip()

    def run(actions_, side_, target=None, **_ignored):
        if target is None or not hasattr(target, 'card_id'):
            return {'ok': False, 'reason': '需要指定 1 个老兵单位（未给 target）'}
        gs = actions_.gs
        if card_word_filters.matches_word(gs.facts, target, '老兵') is not True:
            return {'ok': False, 'reason': '目标不是老兵单位'}
        granted, error = _grant_keywords(target, words_text)
        if error:
            return {'ok': False, 'reason': error}
        gs.log.append(('grant_keywords', side_, getattr(target, 'inst', None), granted))
        return {'ok': True, 'target': getattr(target, 'inst', None), 'granted': granted,
                'assumption': ASSUMPTION}

    return {'name': 'grant_veteran_fury_shock', 'run': run, 'requires_target': True,
            'player_target': True, 'assumption': ASSUMPTION}


@pattern('grant_quoted_restriction')
def _grant_quoted_restriction(actions, side, text, card_id):
    match = QUOTED_RE.match((text or '').strip())
    if match is None:
        return None
    inner = match.group('inner').strip().rstrip('。')
    flags = RESTRICTION_FLAGS.get(inner)
    if flags is None:
        return None                                   # 未知内文 ⇒ 不绑定（fail-closed）

    def run(actions_, side_, target=None, **_ignored):
        if target is None or not hasattr(target, 'card_id'):
            return {'ok': False, 'reason': '需要指定 1 个单位（未给 target）'}
        store = getattr(target, 'protect_flags', None)
        if store is None:
            store = set()
            target.protect_flags = store
        for flag in flags:
            store.add(flag)
        actions_.gs.log.append(('grant_restriction', side_,
                                getattr(target, 'inst', None), list(flags)))
        return {'ok': True, 'target': getattr(target, 'inst', None), 'flags': list(flags),
                'assumption': ASSUMPTION}

    return {'name': 'grant_quoted_restriction', 'flags': list(flags), 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}
