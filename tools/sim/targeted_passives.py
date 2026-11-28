"""**被指向／被攻击**触发的常驻能力（goal 轮 52）。

形状：「(被)敌方(指向或攻击|指向|攻击)本单位时，<内层>」——内层必须是**已能编译**的效果
（本例 `decoy_tactics` 授予来的 `enemy_discard`：「敌方随机弃 1 张牌。」）。

判定点与指向加费**同一处**（既有基础设施）：
  · `actions.play_order` —— 敌方指令**指向**该单位时；
  · `combat.attack`    —— 敌方单位**攻击**该单位时。

纪律：只对**敌方**（`source_side != inst.owner`）触发；内层编译不出 ⇒ **不执行也不静默**（记日志）。
读印刷文本与 `granted_ability_text` **逐段**判定（不拼接——拼接串会让锚定整段的形状失配，轮 50 的坑）。
"""
import re

from facts import FRONTLINE, SUPPORT

# 两种写法：`decoy_tactics`「被敌方指向或攻击时，…」与加费形状「敌方指向或攻击本单位时，…」
HEAD_RE = re.compile(r'^(?:被)?敌方(?:指向或攻击|指向|攻击)(?:本单位)?时[，,]\s*')


def _fragments(gs, inst):
    out = [(gs.facts.effective_text(inst) or '').strip()]
    out.extend((frag or '').strip() for frag in (getattr(inst, 'granted_ability_text', None) or []))
    return out


def find_inner(gs, inst):
    """返回该单位当前生效的「被指向/被攻击」内层文本；没有则 `None`。

    轮 312：面可以出现在**非首句**（如 `layforce`「友方非英国卡牌具有 +1 花费。被敌方指向或攻击时，
    获得 +1+1。」）⇒ 逐句按 HEAD_RE 匹配，而不是只匹配整段开头。
    """
    for text in _fragments(gs, inst):
        if not text:
            continue
        for sentence in [s.strip() for s in text.split("。") if s.strip()]:
            match = HEAD_RE.match(sentence + "。")
            if match is not None and sentence[match.end():].strip():
                return sentence[match.end():].strip()
    return None


def on_targeted(actions, target, mode, source_side):
    """`mode` ∈ {'order','attack'}；`source_side` 是**引发方**（指向/攻击的一方）。"""
    inst = getattr(target, 'inst', None)
    if inst is None or getattr(target, 'zone', None) not in (SUPPORT, FRONTLINE):
        return None
    if getattr(target, 'owner', None) == source_side:
        return None                      # 只有**敌方**指向/攻击才触发
    inner = find_inner(actions.gs, target)
    if inner is None:
        return None
    import effect_lang
    compiled = effect_lang.compile_effect(inner)
    if compiled is None:
        actions.gs.log.append(('targeted_passive_uncompiled', inst, inner[:32]))
        return None
    kwargs_ = {}
    if compiled.get('requires_target'):
        kwargs_['target'] = target          # 「获得 +1+1」这类内层主语是本单位
    result = compiled['run'](actions, target.owner, **kwargs_)
    actions.gs.log.append(('targeted_passive', inst, mode, inner[:32]))
    return {'inst': inst, 'mode': mode, 'inner': inner, 'template': compiled['name'],
            'result': result,
            'note': '被指向/被攻击触发；消费点＝play_order 与 combat.attack 的同一判定处'}
