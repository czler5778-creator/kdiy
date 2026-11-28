"""派发侧牌的**编译标记**（ITEM-0091，2026-10-16；goal 第 2 批）。

三句真实牌文的语义**已经在派发层实现**，`effect_lang` 侧此前一律返回 None（该测试原写「不猜」）：

  · `114th_infantry_regiment`「友方亡计触发两次。」        → `death_rules.MULTIPLIER_TEXT`（早已实现且有回归）
  · `b26_marauder`「友方非指向部署触发两次。」              → `deploy_trigger_modifiers.DOUBLE_TEXT`（本批落地）
  · `petlyakov_pe2ft`「双方部署无法触发。」                 → `deploy_trigger_modifiers.SUPPRESS_TEXT`（本批落地）

本层给这三句一个**空体标记模板**：它的 `run` 只回报"这条语义由派发层执行"（`dispatch_ref`），
**不做任何状态改动**——避免"编译通过"被误当成"这里执行了效果"，也避免与派发层重复结算。

口径升级说明：以前"没有模板"被当作"未实现"；现在改成"有标记模板 ＋ 派发层实现"，
卡片因此可以被两把尺记入 complete，而**执行证据仍由派发层的回归**（`test_sim_death_clause.py`、
`test_sim_deploy_trigger_modifiers.py`）承担。
"""
import re

from effect_registry import declare_priority, pattern

declare_priority(('dispatch_marker',))

MARKERS = {
    '友方亡计触发两次': 'rules:death_rules.MULTIPLIER_TEXT（亡计额外触发，已实现）',
    '友方非指向部署触发两次': 'rules:deploy_trigger_modifiers.DOUBLE_TEXT（部署效果体结算两次）',
    '双方部署无法触发': 'rules:deploy_trigger_modifiers.SUPPRESS_TEXT（deploy 类触发全体屏蔽）',
}
MARKER_RE = re.compile(r'^\s*(?P<text>%s)。?\s*$' % '|'.join(re.escape(key) for key in MARKERS))


@pattern('dispatch_marker')
def _dispatch_marker(actions, side, text, card_id):
    """整句锚定上面三句之一 → 空体标记（语义在派发层）。"""
    match = MARKER_RE.match(text or '')
    if match is None:
        return None
    key = match.group('text')
    ref = MARKERS[key]

    def run(actions_, side_, **_ignored):
        return {'ok': True, 'marker': key, 'dispatch_ref': ref, 'state_changed': False,
                'note': '该句的语义由派发层执行；本模板只作编译标记（不产生效果）'}

    return {'name': 'dispatch_marker', 'marker': key, 'dispatch_ref': ref,
            'run': run, 'requires_target': False}
