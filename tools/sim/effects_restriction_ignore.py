"""限制的**否定光环**：「所有友方单位忽略“<旗标>”。」（goal 轮 54，`nara_regiment`）。

依据：旗标名表只有一份（`effects_restriction_conjunction.CONTINUATION_FORMS` 的键），本层不另写一份；
`<旗标>` 命不中该表 ⇒ **如实拒绝**（不猜"忽略什么"）。
执行侧由唯一消费者 `restriction_ignore.ignored_flags` 在 `has_restriction` 里扣除。
"""
import re

from effect_registry import declare_priority, pattern

declare_priority(('ignore_restriction_aura',))

IGNORE_AURA_RE = re.compile(
    r'^(?:所有|全部)友方单位忽略\s*[“"](?P<flag>[^”"]+)[”"]\s*。?$')

ASSUMPTION = ('"忽略"按**本方场上来源在场即生效**的常驻否定实现；只否定旗标表里已有的旗标；'
              '来源被移除或来源方不是本方时立即失效（每次判定重新扫描）')


@pattern('ignore_restriction_aura')
def _ignore_restriction_aura(actions, side, text, card_id):
    match = IGNORE_AURA_RE.match((text or '').strip())
    if match is None:
        return None
    flag_text = match.group('flag').strip()
    from effects_restriction_conjunction import CONTINUATION_FORMS
    flag = next((key for key, forms in CONTINUATION_FORMS.items()
                 if flag_text == key or flag_text in forms), None)
    if flag is None:
        return None                      # 旗标表里没有 ⇒ 如实拒绝（不猜）
    spec = {'ignored_flag': flag}

    def run(actions_, side_, target=None, **_ignored):
        return {'ok': True, 'state_changed': False, 'spec_only': True,
                'dispatch_ref': 'rules:restriction_ignore.ignored_flags（has_restriction 里扣除）',
                'aura': dict(spec), 'assumption': ASSUMPTION}

    return {'name': 'ignore_restriction_aura', 'run': run, 'requires_target': False,
            'state_changed': False, 'aura': dict(spec), 'assumption': ASSUMPTION}
