r"""**轮 187 批：1 张卡 ＋ 慢套件计数工具**（ITEM-0091）。

  · `fortunes_of_war`「触发 1 个单位的亡计，视为由友方触发，若是敌方单位，再使其失去亡计。」
    —— `trigger_deathrattle_as_caster`：目标单位的**亡计从句**用 `effect_lang` 编译后，**以施放方为视角**执行一次；
    若目标是敌方单位，再置 `lost_deathrattle`（此后其亡计不再触发）。
    无亡计从句／从句需要目标／编译不出 ⇒ **如实拒绝、零状态改动**。

工具（轮 184/186 两次返工教训固化）：`tools/sim/deploy_counts_sync.py`——复用慢套件自己的 `_scan_card`
跑一遍全卡扫描，聚合 deploy 三计数并**就地改写**慢套件常量；守恒断言（1010／51）。`--check` 供预检门用。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_combined(('trigger_deathrattle_as_caster',))
declare_priority(('trigger_deathrattle_as_caster',))

FORTUNES_RE = re.compile(r'^触发 *1 *个单位的亡计 *[，,]\s*视为由友方触发 *[，,]\s*若是敌方单位 *[，,]\s*再使其失去亡计 *。?$')
DEATHRATTLE_HEAD_RE = re.compile(r'亡计\s*[：:]\s*')

ASSUMPTION = ('"触发亡计"＝把目标的亡计从句编译后以**施放方**为视角执行一次（不移动/不消灭目标）；'
              '"失去亡计"＝置 `lost_deathrattle`（与既有亡计失能口径同源）；'
              '亡计从句需要目标／编译不出 ⇒ 整条拒绝（不猜）')


@pattern('trigger_deathrattle_as_caster')
def _trigger_deathrattle_as_caster(actions, side, text, card_id):
    if FORTUNES_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        import effect_lang
        gs = actions_.gs
        if target is None or not hasattr(target, 'card_id'):
            return {'ok': False, 'reason': '需要指定 1 个单位（未给 target）'}
        printed = (gs.facts.effective_text(target) or '').strip()
        match = DEATHRATTLE_HEAD_RE.search(printed)
        if match is None:
            return {'ok': False, 'reason': '目标没有亡计从句（零状态改动）'}
        body = printed[match.end():].strip()
        body = body.split('。')[0] if '。' in body else body
        compiled = effect_lang.compile_effect(body, gs.facts.get(target.card_id).get('type'))
        if compiled is None:
            return {'ok': False, 'reason': '亡计从句编译不出（%s）' % body}
        if compiled.get('requires_target'):
            return {'ok': False, 'reason': '亡计从句需要目标，无法在此执行（%s）' % body}
        try:
            result = compiled['run'](actions_, side_)
        except Exception as exc:                             # noqa: BLE001
            return {'ok': False, 'reason': '%s: %s' % (type(exc).__name__, exc)}
        removed = False
        if getattr(target, 'owner', None) != side_:
            target.lost_deathrattle = True
            removed = True
        gs.log.append(('fortunes_of_war', side_, getattr(target, 'inst', None), removed))
        return {'ok': True, 'target': getattr(target, 'inst', None), 'inner': body,
                'result': result, 'deathrattle_removed': removed, 'assumption': ASSUMPTION}

    return {'name': 'trigger_deathrattle_as_caster', 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}
