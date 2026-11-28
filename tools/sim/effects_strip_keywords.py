"""「使 1 个单位失去 <词条>…」＝剥夺词条（ITEM-0091，goal 第 18 批）。

实测来源：`magic`「抉择：完全修复 1 个单位 或 使 1 个单位失去守护、伏击和烟幕。」
（另一支「完全修复 1 个单位。」早有锚定）。

词条映射与 `effect_lang.grant_keyword` **同一张表**（闪击/守护/烟幕/伏击/狂热/冲击/动员），
落地写点也复用既有实例字段：`removed_keywords`（`grant_keyword` 授予时会 `discard` 它），
烟幕额外置 `lost_smokescreen`（引擎里"失去烟幕"就是这一位）。

边界（未核实）：牌面「失去 A、B 和 C」一次给多个词条时逐个登记；不处理"失去全部词条"这种写法。
"""
import re

from effect_registry import declare_priority, pattern

declare_priority(('strip_keywords',))

STRIP_RE = re.compile(r'^(?:使|令|让) *(?:1 *个)?(?P<who>[^，。]{0,10}?)失去(?P<list>[^，。]{1,30})。?$')
KEYWORD_TABLE = {'闪击': 'blitz', '守护': 'guard', '烟幕': 'smokescreen', '伏击': 'ambush',
                 '狂热': 'fury', '冲击': 'shock', '动员': 'mobilize'}
KEYWORD_WORDS = '|'.join(KEYWORD_TABLE)

ASSUMPTION = '一次给多个词条时逐个登记；「失去全部词条」等写法不接（未核实）'


def _parse_keywords(raw):
    """把「守护、伏击和烟幕」切成词条列表；出现未登记词条就整条拒绝。"""
    tokens = [token for token in re.split(r'[、,，和及]', raw) if token.strip()]
    out = []
    for token in tokens:
        token = token.strip()
        if token not in KEYWORD_TABLE:
            return None
        out.append(token)
    return out or None


@pattern('strip_keywords')
def _strip_keywords(actions, side, text, card_id):
    match = STRIP_RE.match((text or '').strip())
    if match is None:
        return None
    words = _parse_keywords(match.group('list'))
    if not words:
        return None
    who = match.group('who').strip()

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        # goal 轮 111：**「无法失去冲击」**（`t3485_1945`「无法被抑制或失去冲击。」）——
        # 该卡对"失去冲击"免疫：冲击不在可失去清单里，其余词条照常剥离
        effective_words = list(words)
        if '冲击' in effective_words:
            try:
                import static_rule_faces as _srf_shock
                if _srf_shock.cannot_lose_shock(actions_.gs, target):
                    effective_words = [w for w in effective_words if w != '冲击']
                    actions_.gs.log.append(('lose_shock_blocked', side_,
                                            getattr(target, 'inst', None)))
                    if not effective_words:
                        return {'ok': True, 'target': getattr(target, 'inst', None),
                                'stripped': [], 'blocked': ['shock'],
                                'reason': '该单位无法失去冲击'}
            except Exception:                                # noqa: BLE001
                pass
        flags = getattr(target, 'removed_keywords', None)
        if flags is None:
            flags = set()
            target.removed_keywords = flags
        stripped = []
        for word in effective_words:
            flag = KEYWORD_TABLE[word]
            flags.add(flag)
            granted = getattr(target, 'granted_keywords', None)
            if granted:
                granted.discard(flag)
            if flag == 'smokescreen':
                target.lost_smokescreen = True
            stripped.append(flag)
        actions_.gs.log.append(('strip_keywords', side_, target.inst, sorted(stripped)))
        return {'ok': True, 'target': target.inst, 'stripped': sorted(stripped),
                'who': who, 'assumption': ASSUMPTION}

    return {'name': 'strip_keywords', 'keywords': words, 'run': run,
            'requires_target': True, 'assumption': ASSUMPTION}
