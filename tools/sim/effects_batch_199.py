r"""**轮 199 批：3 张卡**（ITEM-0091；机制族＝"中段部署句"与"按部署位置授予关键字"）。

  · `panzer_iiif`「所有友方德国坦克具有闪击。部署：使其他友方坦克获得 +1+1。」
  · `p1y_ginga`「被弃掉时，对所有敌方目标造成 1 点伤害。部署：对所有敌方目标造成 1 点伤害。」
    —— 两者牌文的部署句**不在句首**，通用 `DeployEffectRule`（前缀匹配）接不到；本轮加
    `DeployTailCompiledRule`：取首个「部署：」之后的**尾部句**交给 `effect_lang` 编译并执行
    （只接 `requires_target=False` 且无未建模条件的尾句；否则 fail-closed 让位）。
  · `27th_mg_battalion`「友方单位从手中最左侧部署时，使其获得闪击，从最右侧时，获得冲击。」
    —— 部署**观察者**（由在场单位结算被部署单位）；读轮 198 写入的 `gs.deploy_context`
    （`leftmost`／`rightmost`）决定授予哪个关键字。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_combined(())
declare_priority(())

TAIL_HEAD = '部署：'
CONDITION_WORDS = ('若', '如果', '否则')

POSITIONAL_GRANT_TEXT = '友方单位从手中最左侧部署时，使其获得闪击，从最右侧时，获得冲击。'
POSITIONAL_GRANT_RE = re.compile(
    r'^友方单位从手中最左侧部署时 *[，,] *使其获得闪击 *[，,] *从最右侧时 *[，,] *获得冲击 *。?$')

TAIL_ASSUMPTION = ('只接"首个「部署：」之后的尾部句可整句编译、无需目标、且无未建模条件"的牌；'
                   '执行与通用 `DeployEffectRule` 同一 `run(actions, side)` 口径；不接则让位（fail-closed）')
POSITION_ASSUMPTION = ('"从手中最左侧/最右侧部署"读 `gs.deploy_context`（`Actions.deploy` 在移除手牌前快照）；'
                       '授予写 `granted_keywords`（与既有授予通道一致）；左右都不满足 ⇒ 不授予')


def plan_tail_deploy(text, card_type=None):
    """若牌文含中段「部署：」且尾部句可整句编译 ⇒ 返回执行计划（否则 None）。"""
    raw = (text or '').replace('\r', ' ').strip()
    if TAIL_HEAD not in raw or raw.startswith(TAIL_HEAD):
        return None
    tail = raw.split(TAIL_HEAD, 1)[1].strip()
    if not tail:
        return None
    if any(word in tail for word in CONDITION_WORDS):
        return None
    import effect_lang
    compiled = effect_lang.compile_effect(tail, card_type)
    if compiled is None:
        return None
    if compiled.get('requires_target') or compiled.get('requires_choice'):
        return None
    return {'kind': 'deploy_tail_compiled', 'tail': tail, 'compiled': compiled,
            'template': compiled.get('name'), 'assumption': TAIL_ASSUMPTION}


def apply_tail_deploy(actions, event):
    gs = actions.gs
    inst = event.inst
    if inst is None:
        return None
    card_type = gs.facts.get(inst.card_id).get('type')
    plan = plan_tail_deploy(gs.facts.effective_text(inst), card_type)
    if plan is None:
        return None
    compiled = plan['compiled']
    # 部分尾句模板需要**施放者实例**（如 `aoe_buff_friendly` 的"其他"要排除来源）；
    # 不支持 target 参数的模板走无参回退。
    try:
        outcome = compiled['run'](actions, inst.owner, target=inst)
    except TypeError:
        outcome = compiled['run'](actions, inst.owner)
    record = {'source': getattr(inst, 'inst', None), 'card_id': inst.card_id,
              'template': plan['template'], 'result': outcome, 'tail': plan['tail']}
    produced = getattr(gs, 'deploy_triggers', None)
    if produced is None:
        produced = []
        gs.deploy_triggers = produced
    produced.append(record)
    return outcome


class DeployTailCompiledRule:
    """「…。部署：<尾部句>」型：尾部句可整句编译时执行（前缀匹配的通用执行器接不到）。"""

    kind = 'deploy'
    basis = '牌文原文'

    def matches(self, gs, event):
        inst = event.inst
        if inst is None:
            return False
        card_type = gs.facts.get(inst.card_id).get('type')
        return plan_tail_deploy(gs.facts.effective_text(inst), card_type) is not None

    def apply(self, actions, event):
        apply_tail_deploy(actions, event)
        return ()


def plan_positional_grant(gs, side, deployed_inst):
    """`27th_mg_battalion` 型：按被部署单位的位置授予闪击/冲击。"""
    if deployed_inst is None:
        return None
    observer = None
    for unit in gs.players[side].units_on_board():
        if unit is deployed_inst:
            continue
        if POSITIONAL_GRANT_RE.match((gs.facts.effective_text(unit) or '').replace('\r', ' ').strip()):
            observer = unit
            break
    if observer is None:
        return None
    context = getattr(gs, 'deploy_context', None) or {}
    if context.get('leftmost'):
        return {'observer': observer, 'keyword': 'blitz', 'position': 'leftmost'}
    if context.get('rightmost'):
        return {'observer': observer, 'keyword': 'impact', 'position': 'rightmost'}
    return {'observer': observer, 'keyword': None, 'position': 'middle'}


class DeployPositionalKeywordRule:
    """友方单位从左/最右部署时，由在场 `27th_mg_battalion` 结算授予关键字。"""

    kind = 'deploy'
    basis = '牌文原文'

    def matches(self, gs, event):
        inst = event.inst
        if inst is None:
            return False
        side = getattr(inst, 'owner', None)
        if side is None:
            return False
        return plan_positional_grant(gs, side, inst) is not None

    def apply(self, actions, event):
        gs = actions.gs
        inst = event.inst
        plan = plan_positional_grant(gs, inst.owner, inst)
        record = {'source': getattr(inst, 'inst', None), 'card_id': inst.card_id,
                  'template': 'deploy_positional_keyword', 'result': None}
        if plan is None or not plan.get('keyword'):
            record['result'] = {'ok': True, 'granted': None,
                                'reason': '非最左/最右部署 ⇒ 零动作',
                                'assumption': POSITION_ASSUMPTION}
        else:
            granted = getattr(inst, 'granted_keywords', None)
            if granted is None:
                granted = set()
                inst.granted_keywords = granted
            granted.add(plan['keyword'])
            record['result'] = {'ok': True, 'granted': plan['keyword'],
                                'position': plan['position'],
                                'assumption': POSITION_ASSUMPTION}
        produced = getattr(gs, 'deploy_triggers', None)
        if produced is None:
            produced = []
            gs.deploy_triggers = produced
        produced.append(record)
        return ()
