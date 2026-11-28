"""**「友方单位升为老兵时」／「友方部署其他攻击力不小于 N 的单位时」两条触发面**（goal 轮 80）。

服务 `heinkel_he_59`（「一回合一次，友方单位升为老兵时，抽 1 张牌，获得 1 个指挥点。」）与
`feldherrnhalle_rifles`（「一回合一次，友方部署其他攻击力不小于 4 的单位时，获得 2 个指挥点。」）。

两处生产点都已存在：
  · 晋升：`promotion.Promotion.promote()`（所有晋升路径的唯一出口，包括「第三次后，升为老兵」）；
  · 部署：`actions.deploy()` 成功占位之后。
本层与轮 74/75/78/79 同法——**直接在生产点触发观察者**，限频复用 `gs.once_per_turn`，正文单独编译。

未核实（写进 assumption）：
  · 「友方单位升为老兵时」含**晋升者自己**（它是"友方单位"的一员）；
  · 「部署**其他**…单位」按字面排除观察者自身；攻击力取**部署后**的当前攻击力（含光环）；
  · 起手/部署失败不触发。
"""
import re

PROMOTE_RE = re.compile(r'^(?:一回合一次[，,]\s*)?友方单位升为老兵时[，,]\s*(?P<body>.+?)。?$')
DEPLOY_STAT_RE = re.compile(
    r'^(?:一回合一次[，,]\s*)?友方部署其他攻击力不小于 *(?P<n>\d+) *的单位时[，,]\s*(?P<body>.+?)。?$')

ASSUMPTION = ('晋升面含晋升者自己；部署面按字面排除观察者自身且用**部署后的当前攻击力**；'
              '限频为每实例每回合一次；正文以该单位拥有者为施放方')


def plan_promote(text):
    if not text:
        return None
    for sentence in [s.strip() for s in text.split('。') if s.strip()]:
        match = PROMOTE_RE.match(sentence + '。')
        if match is not None:
            return {'once_per_turn': sentence.strip().startswith('一回合一次'),
                    'body': match.group('body').strip() + '。'}
    return None


def plan_deploy_stat(text):
    if not text:
        return None
    for sentence in [s.strip() for s in text.split('。') if s.strip()]:
        match = DEPLOY_STAT_RE.match(sentence + '。')
        if match is not None:
            return {'once_per_turn': sentence.strip().startswith('一回合一次'),
                    'attack_min': int(match.group('n')),
                    'body': match.group('body').strip() + '。'}
    return None


def _run_body(actions, inst, body, face_key, promoted=None):
    """统一执行：限频 → 编译正文 → 执行。返回 receipt 或 None。

    正文可能是**复合句**（如「抽 1 张牌，获得 1 个指挥点。」）——整句编译只会认领其中一半
    （本轮实测：整句胜者是 `grant_cp`，`draw` 被丢）。故按「，」拆成子句**逐句编译执行**，
    每句的编译结果都记进回执（不可编译的子句如实记 `uncompiled`，不静默）。
    """
    gs = actions.gs
    limit = getattr(gs, 'once_per_turn', None)
    if limit is None:
        limit = {}
        gs.once_per_turn = limit
    key = '%s|%s' % (inst.inst, face_key)
    if limit.get(key) == gs.turn:
        gs.log.append(('%s_limited' % face_key, inst.inst, gs.turn))
        return {'card_id': inst.card_id, 'source': inst.inst, 'skipped': 'once_per_turn'}
    import effect_lang as _el
    clauses = [c.strip() for c in body.replace('。', '，').split('，') if c.strip()]
    if len(clauses) <= 1:
        clauses = [body.replace('。', '').strip()]
    runs = []
    for clause in clauses:
        text = clause if clause.endswith('。') else clause + '。'
        compiled = _el.compile_effect(text)
        if compiled is None or not compiled.get('run'):
            runs.append({'clause': text, 'uncompiled': True})
            gs.log.append(('%s_body_uncompiled' % face_key, inst.inst, text[:24]))
            continue
        # 轮 248：**正文目标绑定**——「本单位…」→观察者自身；「使其…」→晋升单位（R41：被动不选靶）。
        kwargs = {}
        if compiled.get('requires_target') or compiled.get('self_instance'):
            if clause.startswith('本单位') or clause.startswith('本卡'):
                kwargs['target'] = inst
            elif clause.startswith('使其') or clause.startswith('将其'):
                kwargs['target'] = promoted if promoted is not None else inst
            elif clause.startswith('对其'):
                # 轮 254（workerB 报告）：部署/移动观察者正文「对其造成…」→被触发单位。
                kwargs['target'] = promoted if promoted is not None else inst
            elif clause.startswith('升为') or clause.startswith('消灭本单位'):
                # 所有者 2026-10-25 澄清：12th_guards_mechanised 是**观察者自己**升为老兵并抽 2 张；
                # 主语＝观察者自身，不是被部署单位。
                kwargs['target'] = inst
            elif clause.startswith('获得') or clause.startswith('具有'):
                # 轮 249：无主语的增益句（「获得 +1+1」「获得 +1 攻击力」）⇒ 观察者自身。
                kwargs['target'] = inst
        # 轮 248：随机敌方目标（「随机对 1 个敌方目标造成 N 点伤害。」）——
        # 按 R41，被动触发不选靶，由引擎用种子化 RNG 选目标；
        # 假定口径＝敌方单位（总部未纳入，承接里注明）。
        if (clause.startswith("随机对") and "敌方目标" in clause
                and compiled.get("requires_target") and "target" not in kwargs):
            rng = getattr(getattr(actions, "deck", None), "rng", None)
            pool = sorted((u for side2, pl in actions.gs.players.items()
                           if side2 != inst.owner for u in pl.units_on_board()),
                          key=lambda u: u.inst)
            if rng is not None and pool:
                kwargs["target"] = rng.choose(pool)
            else:
                runs.append({"clause": clause, "skipped": "no_random_target"})
                gs.log.append(("%s_no_random_target" % face_key, inst.inst))
                continue
        # 轮 249：随机**友方**目标（「随机完全修复 1 个友方单位。」）
        if (clause.startswith("随机") and "友方单位" in clause
                and compiled.get("requires_target") and "target" not in kwargs):
            rng = getattr(getattr(actions, "deck", None), "rng", None)
            pool = sorted(actions.gs.players[inst.owner].units_on_board(),
                          key=lambda u: u.inst)
            if rng is not None and pool:
                kwargs["target"] = rng.choose(pool)
            else:
                runs.append({"clause": clause, "skipped": "no_random_friendly_target"})
                continue
        try:
            out = compiled['run'](actions, inst.owner, **kwargs)
        except Exception as exc:                              # noqa: BLE001
            out = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
        runs.append({'clause': text, 'template': compiled['name'], 'result': out})
    limit[key] = gs.turn
    gs.log.append(('%s_fired' % face_key, inst.inst, len(runs)))
    return {'card_id': inst.card_id, 'source': inst.inst, 'runs': runs,
            'templates': [r.get('template') for r in runs], 'assumption': ASSUMPTION}


def run_face_body(actions, inst, body, face_key, promoted=None):
    """对外复用入口（与 `_run_body` 同一实现）。"""
    return _run_body(actions, inst, body, face_key, promoted=promoted)


def fire_promote(actions, side, promoted=None):
    """该方有单位晋升后调用。返回回执列表。"""
    gs = actions.gs
    receipts = []
    for inst in gs.players[side].units_on_board():
        plan_ = plan_promote(gs.facts.effective_text(inst) or '')
        if plan_ is None:
            continue
        receipt = _run_body(actions, inst, plan_['body'], 'promote_face', promoted=promoted)
        if receipt is not None:
            receipts.append(receipt)
    return receipts


def fire_deploy_stat(actions, side, deployed):
    """该方部署了一个单位后调用；`deployed`＝刚部署的实例。返回回执列表。"""
    gs = actions.gs
    stats = deployed.current_stats(gs.facts, gs=gs)
    attack = stats['attack'] if isinstance(stats, dict) else stats[0]
    receipts = []
    for inst in gs.players[side].units_on_board():
        plan_ = plan_deploy_stat(gs.facts.effective_text(inst) or '')
        if plan_ is None:
            continue
        if inst.inst == getattr(deployed, 'inst', None):
            continue                                  # 「部署**其他**…单位」
        if attack < plan_['attack_min']:
            continue
        receipt = _run_body(actions, inst, plan_['body'], 'deploy_stat_face')
        if receipt is not None:
            receipts.append(receipt)
    return receipts
