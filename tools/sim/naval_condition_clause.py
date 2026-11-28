"""**消费端条件从句「若卡组顶是海军牌，…」**（goal 轮 88）。

为什么单独一层：这些指令/部署卡的正文含「若」⇒ 被既有 fail-closed 守卫拦下（**不半执行**，是正确纪律）。
本层只放行**这一种已建模条件**：
  · `strip(text)`：把该条件从句从正文里**剥掉**，返回主句文本（供 `compile_effect`）；
  · `plan(text)`：识别从句类型（额外伤害／额外增益／抽牌／重复主句／洗切；
    `改为造成 N 点伤害` 的**升级幅度**＝N − 主句里的 M）；
  · `apply(actions, side, text, main_result, target)`：条件**真**时执行追加部分（条件假 ⇒ 什么都不做）。

条件判定一律走 `naval_rules.deck_top_has_naval(gs, 施放方)`（静态前缀／lovat 型授予／限时授予；轮 190 由"仅授予面"修正为"牌面实际判定"）。
"""
import re

CLAUSE_RE = re.compile(
    r'[。]?\s*若(?:友方)?卡组顶是海军牌[，,]\s*(?P<what>[^。]+?)。?$')

ASSUMPTION = ('条件判定＝`naval_rules.deck_top_is_naval(施放方)`；「改为造成 N 点」按**升级幅度 N−M** 追加'
              '（M＝主句数值）；条件假时零追加')


def plan(text):
    """识别条件从句 → `{'kind': ...}`；没有则 None。"""
    if not text:
        return None
    match = CLAUSE_RE.search(text)
    if match is None:
        return None
    what = match.group('what').strip()
    if '改为造成' in what:
        numbers = [int(x) for x in re.findall(r'(\d+)', what)]
        return {'kind': 'extra_damage', 'target_value': numbers[0] if numbers else None, 'what': what}
    if '改为获得' in what:
        match_buff = re.search(r'\+(\d+)\+(\d+)', what)
        if match_buff:
            return {'kind': 'extra_buff', 'atk': int(match_buff.group(1)) - 1 if False else None,
                    'upgraded': (int(match_buff.group(1)), int(match_buff.group(2))), 'what': what}
    if '抽' in what and '张牌' in what:
        numbers = [int(x) for x in re.findall(r'(\d+)', what)]
        return {'kind': 'draw', 'count': numbers[0] if numbers else 1, 'what': what}
    if '重复一次' in what:
        return {'kind': 'repeat', 'what': what}
    if '洗切' in what:
        return {'kind': 'shuffle_owner_deck', 'what': what}
    return {'kind': 'unknown', 'what': what}


def strip(text):
    """剥掉已建模的条件从句，返回**主句**文本（供编译）。"""
    if not text:
        return text
    match = CLAUSE_RE.search(text)
    if match is None:
        return text
    return text[:match.start()].rstrip('。') + '。'


def apply(actions, side, text, main_result, target=None, compiled=None):
    """条件**真**时执行追加；返回回执（条件假/未识别则空 dict）。"""
    plan_ = plan(text)
    if plan_ is None:
        return {}
    gs = actions.gs
    import naval_rules
    active, _basis = naval_rules.deck_top_has_naval(gs, side)
    base = {'kind': plan_['kind'], 'condition': 'deck_top_naval', 'active': bool(active),
            'what': plan_['what'], 'assumption': ASSUMPTION}
    if not active:
        gs.log.append(('naval_condition_false', side, plan_['kind']))
        return base
    enemy_side = 'opp' if side == 'self' else 'self'
    if plan_['kind'] == 'extra_damage':
        # 「改为造成 N 点」：主句已按 M 打；条件真时对**同一批目标**补 N−M。
        # 主句模板（aoe_damage_all_enemies）会对"所有敌方单位"结算 ⇒ 追加同范围。
        from damage import damage_unit
        main_amount = None
        if isinstance(main_result, dict):
            for key in ('amount', 'damage', 'value'):
                value = main_result.get(key)
                if isinstance(value, int):
                    main_amount = value
                    break
        amount = plan_['target_value']
        delta = 1 if main_amount is None else max(0, amount - main_amount)
        hits = []
        for unit in list(gs.players[enemy_side].units_on_board()):
            damage_unit(actions, unit, delta)
            hits.append({'inst': unit.inst, 'damage': unit.damage})
        base.update({'applied': True, 'delta': delta, 'hits': hits})
        gs.log.append(('naval_condition_applied', side, plan_['kind'], delta))
        return base
    if plan_['kind'] == 'extra_buff':
        upgraded = plan_.get('upgraded') or (2, 2)
        delta_atk, delta_def = upgraded[0] - 1, upgraded[1] - 1
        touched = []
        for unit in gs.players[side].units_on_board():
            unit.attack_delta += delta_atk
            unit.defense_delta += delta_def
            touched.append(unit.inst)
        base.update({'applied': True, 'delta': (delta_atk, delta_def), 'touched': touched})
        gs.log.append(('naval_condition_applied', side, plan_['kind'], delta_atk))
        return base
    if plan_['kind'] == 'draw':
        deck = getattr(actions, 'deck', None)
        if deck is None:
            base.update({'applied': False, 'reason': '未接入牌库'})
            return base
        out = deck.draw(side, plan_['count'], actions)
        base.update({'applied': True, 'drawn': out.get('drawn')})
        gs.log.append(('naval_condition_applied', side, plan_['kind'], plan_['count']))
        return base
    if plan_['kind'] == 'repeat':
        runs = []
        for _ in range(1):
            if compiled is None or not compiled.get('run'):
                break
            kwargs = {}
            if compiled.get('requires_target') and target is not None:
                kwargs['target'] = target
            try:
                runs.append(compiled['run'](actions, side, **kwargs))
            except TypeError:
                runs.append(compiled['run'](actions, side))
        base.update({'applied': bool(runs), 'runs': runs})
        gs.log.append(('naval_condition_applied', side, plan_['kind'], len(runs)))
        return base
    if plan_['kind'] == 'shuffle_owner_deck':
        deck = getattr(actions, 'deck', None)
        owner = getattr(target, 'owner', None) if target is not None else None
        if deck is None or owner is None:
            base.update({'applied': False, 'reason': '缺牌库或目标归属'})
            return base
        player = gs.players[owner]
        player.deck = deck.rng.shuffle(player.deck)
        base.update({'applied': True, 'shuffled': owner, 'deck_size': len(player.deck)})
        gs.log.append(('naval_condition_applied', side, plan_['kind'], owner))
        return base
    base.update({'applied': False, 'reason': '未建模的条件从句形状'})
    gs.log.append(('naval_condition_unmodeled', side, plan_['what'][:24]))
    return base

# ── 部署侧的"条件即全部效果"形状（goal 轮 89，`1st_san_marco`）────────────────────
DEPLOY_COND_RE = re.compile(
    r'^\s*(?:部署|战吼)\s*[：:]\s*若(?:友方)?卡组顶是海军牌[，,]\s*(?P<body>.+?)。?$')

ASSUMPTION_DEPLOY = ('"条件即全部效果"的部署形状：条件真 ⇒ 按正文（`+A+A` 与"闪击"）施加到本单位；'
                     '条件假 ⇒ 零效果（该条件已建模，不再 fail-closed）')


def plan_deploy(text):
    """部署条件形状 → `{'body': str}`；否则 None。"""
    if not text:
        return None
    match = DEPLOY_COND_RE.match(text.strip())
    if match is None:
        return None
    return {'body': match.group('body').strip() + '。'}


def apply_deploy(actions, side, text, inst):
    """条件真 ⇒ 给**被部署的本单位**施加正文；返回回执（不适用则空 dict）。"""
    plan_ = plan_deploy(text)
    if plan_ is None or inst is None:
        return {}
    gs = actions.gs
    import naval_rules
    active, _basis = naval_rules.deck_top_has_naval(gs, side)
    receipt = {'kind': 'deploy_naval_condition', 'active': bool(active),
               'body': plan_['body'], 'assumption': ASSUMPTION_DEPLOY}
    if not active:
        gs.log.append(('naval_deploy_condition_false', side, getattr(inst, 'inst', None)))
        receipt['applied'] = False
        return receipt
    applied = []
    buff = re.search(r'获得 *\+(\d+)\+(\d+)', plan_['body'])
    if buff:
        atk, defense = int(buff.group(1)), int(buff.group(2))
        inst.attack_delta += atk
        inst.defense_delta += defense
        applied.append({'buff': (atk, defense)})
    if '闪击' in plan_['body']:
        keywords = getattr(inst, 'granted_keywords', None)
        if keywords is None:
            keywords = set()
            inst.granted_keywords = keywords
        keywords.add('blitz')
        applied.append({'keyword': 'blitz'})
    receipt.update({'applied': bool(applied), 'parts': applied})
    gs.log.append(('naval_deploy_condition_applied', side, getattr(inst, 'inst', None), applied))
    return receipt
