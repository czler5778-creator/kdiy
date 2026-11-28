r"""**轮 206 批：2 张卡**（ITEM-0091；机制族＝"部署条件分支"）。

  · `bf_109e7_trop`「部署：若有友方坦克或步兵，获得 +1+1。如果两者都有，改为获得 +3+3。」
  · `spitfire_mk_iia`「部署：若有敌方空军，获得 +2+2。否则，获得奋战。」
    —— 两句是**同一效果的分支**（如果…改为／否则…），既有的"条件即全部效果"路径按整句 fail-closed；
    本轮用**整卡模板**自行求值两个分支（声明 `condition_modeled=True`，部署派发放行），
    避免半执行。R42：「奋战」＝`fury`。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_combined(('deploy_branch_buff_ground_or_both', 'deploy_branch_buff_air_else_fury'))
declare_priority(('deploy_branch_buff_ground_or_both', 'deploy_branch_buff_air_else_fury'))
# 松匹配模板（`self_buff` 会在整段文本里找到「获得 +1+1」）⇒ 必须**排在历史头之前**，
# 否则我们的整卡分支模板永远选不中，部署派发回到 fail-closed。

GROUND_BRANCH_RE = re.compile(
    r'^部署 *[：:] *若有友方坦克或步兵 *[，,] *获得 *\+1\+1 *。\s*'
    r'如果两者都有 *[，,] *改为获得 *\+3\+3 *。?$')
AIR_BRANCH_RE = re.compile(
    r'^部署 *[：:] *若有敌方空军 *[，,] *获得 *\+2\+2 *。\s*否则 *[，,] *获得奋战 *。?$')

ASSUMPTION = ('`bf_109e7_trop`：同时有友方坦克与步兵 ⇒ +3+3（**改为**覆盖 +1+1）；两者都没有 ⇒ 零加成；'
              '`spitfire_mk_iia`：敌方空军在场（fighter/bomber）⇒ +2+2，否则获得「奋战」＝`fury`（R42）；'
              '两卡条件在**部署结算时**按当前盘面求值；模板声明 `condition_modeled=True` 由自身执行分支')


@pattern('deploy_branch_buff_ground_or_both')
def _deploy_branch_buff_ground_or_both(actions, side, text, card_id):
    if GROUND_BRANCH_RE.match((text or '').replace('\r', ' ').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        board = gs.players[side_].units_on_board()
        has_tank = any(u.card_id != card_id and gs.facts.get(u.card_id).get('type') == 'tank'
                       for u in board)
        has_infantry = any(u.card_id != card_id and gs.facts.get(u.card_id).get('type') == 'infantry'
                           for u in board)
        self_inst = target if (target is not None and hasattr(target, 'card_id')) else None
        if self_inst is None:
            candidates = [u for u in board if u.card_id == card_id]
            self_inst = candidates[-1] if candidates else None
        if self_inst is None:
            return {'ok': False, 'reason': '找不到刚部署的单位'}
        bonus = 3 if (has_tank and has_infantry) else (1 if (has_tank or has_infantry) else 0)
        if bonus:
            self_inst.attack_delta += bonus
            self_inst.defense_delta += bonus
        gs.log.append(('deploy_branch_buff_ground_or_both', side_, has_tank, has_infantry, bonus))
        return {'ok': True, 'bonus': bonus, 'has_tank': has_tank,
                'has_infantry': has_infantry, 'assumption': ASSUMPTION}

    return {'name': 'deploy_branch_buff_ground_or_both', 'run': run,
            'requires_target': False, 'condition_modeled': True, 'assumption': ASSUMPTION}


@pattern('deploy_branch_buff_air_else_fury')
def _deploy_branch_buff_air_else_fury(actions, side, text, card_id):
    if AIR_BRANCH_RE.match((text or '').replace('\r', ' ').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        enemy = 'opp' if side_ == 'self' else 'self'
        enemy_air = [u for u in gs.players[enemy].units_on_board()
                     if gs.facts.get(u.card_id).get('type') in ('fighter', 'bomber')]
        self_inst = target if (target is not None and hasattr(target, 'card_id')) else None
        if self_inst is None:
            candidates = [u for u in gs.players[side_].units_on_board() if u.card_id == card_id]
            self_inst = candidates[-1] if candidates else None
        if self_inst is None:
            return {'ok': False, 'reason': '找不到刚部署的单位'}
        if enemy_air:
            self_inst.attack_delta += 2
            self_inst.defense_delta += 2
            outcome = {'ok': True, 'branch': 'buff', 'bonus': 2,
                       'enemy_air': [u.inst for u in enemy_air], 'assumption': ASSUMPTION}
        else:
            granted = getattr(self_inst, 'granted_keywords', None)
            if granted is None:
                granted = set()
                self_inst.granted_keywords = granted
            granted.add('fury')
            outcome = {'ok': True, 'branch': 'fury', 'granted': 'fury',
                       'assumption': ASSUMPTION}
        gs.log.append(('deploy_branch_buff_air_else_fury', side_,
                       outcome.get('branch'), getattr(self_inst, 'inst', None)))
        return outcome

    return {'name': 'deploy_branch_buff_air_else_fury', 'run': run,
            'requires_target': False, 'condition_modeled': True, 'assumption': ASSUMPTION}

# 窄部署规则（与 `DeployTailDiscardLeftmostRule` 同构）：整卡分支模板因松匹配模板抢头，
# 编译派发不可靠 ⇒ 由本规则按**正则识别整卡**并在部署事件里直接执行分支求值。
BRANCH_PATTERNS = (('deploy_branch_buff_ground_or_both', GROUND_BRANCH_RE),
                   ('deploy_branch_buff_air_else_fury', AIR_BRANCH_RE))


def plan_deploy_branch(text):
    raw = (text or '').replace('\r', ' ').strip()
    for name, regex in BRANCH_PATTERNS:
        if regex.match(raw) is not None:
            return {'name': name}
    return None


def apply_deploy_branch(actions, event):
    gs = actions.gs
    inst = event.inst
    if inst is None:
        return None
    plan = plan_deploy_branch(gs.facts.effective_text(inst))
    if plan is None:
        return None
    if plan['name'] == 'deploy_branch_buff_ground_or_both':
        outcome = _deploy_branch_buff_ground_or_both(None, None, None, None)
        # 直接复用模板 run（模板实例已由 pattern 注册；这里取 build 结果）
        import effect_registry
        built = effect_registry.build(plan['name'], actions, inst.owner,
                                      gs.facts.effective_text(inst), inst.card_id)
        outcome = built['run'](actions, inst.owner, target=inst)
    else:
        import effect_registry
        built = effect_registry.build(plan['name'], actions, inst.owner,
                                      gs.facts.effective_text(inst), inst.card_id)
        outcome = built['run'](actions, inst.owner, target=inst)
    record = {'source': getattr(inst, 'inst', None), 'card_id': inst.card_id,
              'template': plan['name'], 'result': outcome}
    produced = getattr(gs, 'deploy_triggers', None)
    if produced is None:
        produced = []
        gs.deploy_triggers = produced
    produced.append(record)
    return outcome


class DeployConditionalBranchRule:
    """「部署：若…。如果/否则…」两分支整卡效果（通用执行器编译会被松匹配模板抢走 ⇒ 窄规则先接）。"""

    kind = 'deploy'
    basis = '牌文原文'

    def matches(self, gs, event):
        inst = event.inst
        if inst is None:
            return False
        return plan_deploy_branch(gs.facts.effective_text(inst)) is not None

    def apply(self, actions, event):
        apply_deploy_branch(actions, event)
        return ()
