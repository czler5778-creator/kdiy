"""Exact declarative event programs; unknown clauses never execute a prefix.

Programs describe routing, guards and target binding separately from effect primitives.
This is a bounded IR, not an arbitrary natural-language compiler or transaction engine.
"""
from dataclasses import dataclass
import re
import effect_lang
from facts import ON_BOARD


@dataclass(frozen=True)
class Step:
    template: str
    body: str
    target: str = "none"
    value: int = 0
    context: str = ""


@dataclass(frozen=True)
class Program:
    event: str
    body: str
    steps: tuple
    conditions: tuple = ("source_on_board", "source_owner")
    source_mode: str = "actor"
    # 第五批：部署观察者族的筛选词（空＝不筛）。运行时用 `keywords`/`effect_lang` 判定，
    # 编译期只确认"这个词有依据可用"，判不出来就整条拒绝。
    filter_word: str = ""


ACTION_REFUND_TEXT = "友方单位行动后，获得行动花费的指挥点。"

HEADS = {
    "act": re.compile(r"^(?:本单位)?行动后[，,]\s*(.+)$"),
    "promoted": re.compile(r"^升为老兵时[，,]\s*(.+)$"),
    "damaged": re.compile(r"^本单位受到伤害时[，,]\s*(.+)$"),
    # 第五批：部署观察者（其他友方流亡单位部署时／友方山地单位加入或部署时／敌方单位部署时…）
    # 第七批放宽：语序「部署**或加入**时」与「加入或部署时」等价（实测 `argyllshire_highlanders`／
    # `caproni_ca_133`／`oxford` 三张只差这个语序）。
    # 第十一批（第 13 轮）：**「单位」可省，但省了就必须带兵种词**——实测 `pak_36`
    # 「敌方坦克部署时，对其造成 1 点伤害。」因缺「单位」二字整条落空。两分支写法保证
    # 「敌方部署时」（既无单位又无兵种词）仍然不匹配（宁缺勿错）。
    # goal 第 12 批（2026-10-16）：「部署**或加入后**」也是同一观察者形状（实测 `1st_infantry_regiment`
    # 「友方步兵部署或加入后，本回合其行动花费为 0。」只用「后」），故时/后两种收尾都收；
    # 正文仍逐子句 fullmatch，未知正文一律不接（宁缺勿错）。
    "deploy": re.compile(r"^(?P<who>其他友方|友方|所有友方|敌方)"
                         r"(?:(?P<filter_unit>[^，。]{0,6}?)单位|(?P<filter_type>[^，。]{1,6}?))"
                         r"(?:加入或|或)?部署(?:或加入)?(?:时|后)[，,]\s*(?P<body>.+)$"),
    # 第六批：回合结束的文本触发头（友方/敌方回合结束时…；无前缀＝任一方回合结束）
    # 第 22 轮：放宽"句首声明子句在前"的情形——实测 `bp43_armored_train`（「无法攻击。友方回合结束时，…」）
    # 与 `uusimaa_regiment`（「友方“游击队员”对总部造成的伤害 +4。友方回合结束时，…」）此前整条匹配不到。
    # 放宽是**有界**的：只允许**一个**长度 ≤40 字、以 `。` 结尾的前置声明句，头本身与正文仍按原样锚定，
    # 因此不会把正文里的「回合结束时」误当头（正文不会出现在 40 字内的句首声明位）。
    "turn_end": re.compile(r"^(?P<decl>[^。]{1,40}。)?\s*(?P<who>友方|敌方)?回合结束时[，,]\s*(?P<body>.+)$"),
}
BODIES = (
    ("draw", re.compile(r"^抽\s*\d+\s*张牌。?$")),
    ("add_named_to_hand", re.compile(r'^将\s*1\s*张[“"]([^”"]+)[”"]加入(?:手中|手牌)。?$')),
    ("grant_cp", re.compile(r"^获得\s*\d+\s*个指挥点。?$")),
    ("damage_hq", re.compile(r"^对敌方总部造成\s*\d+\s*点伤害。?$")),
    ("aoe_damage_all", re.compile(r"^对所有敌方目标造成\s*\d+\s*点伤害。?$")),
)
GROUP_DEFENSE = re.compile(r"^使其他友方单位和友方总部获得\s*\+(\d+)\s*防御力。?$")

# ── 文本触发头的正文句式：**逐子句 fullmatch**（多一个子句就不匹配 → 宁缺勿错）──
# (模板名, 整句正则, 目标绑定)
#   none   不需要目标
#   source 观察者自身（"本单位获得…／消灭本单位／将本单位返回手牌"）
#   actor  被部署/被触发的那个单位（"将其…／使其…"）
#   多子句：整段按 `。`／`，` 切分，**每一段都必须命中**，否则整条拒绝（不许半执行）
BODY_SHAPES = (
    ("damage_hq", re.compile(r"^对敌方总部造成\s*\d+\s*点伤害。?$"), "none"),
    ("aoe_both_hq", re.compile(r"^对双方总部造成\s*\d+\s*点伤害。?$"), "none"),
    ("destroy_self", re.compile(r"^消灭本单位。?$"), "source"),
    # goal 第 29 批：条件从句/回合结束族的两个正文（族批交接的 `condition_slot` 簇）。
    # **只留实测能成立的行**：`plan_body` 会拿 fragment 重新 `compile_effect` 并比对模板名，
    # 名不对就是死行；另外「使 1 个敌方单位撤退。」编译成 `retreat_target_filtered` 且需要目标，
    # 而本表的绑定只有 none/source/actor（没有"玩家选目标"档）⇒ 该形状不加入（避免假接线）。
    ("damage_own_hq", re.compile(r"^对友方总部造成\s*\d+\s*点伤害。?$"), "none"),
    ("grant_cp_slot", re.compile(r"^额外获得\s*1\s*个指挥点槽。?$"), "none"),
    # goal 第 22 批：回合结束观察者的自指修复（`222nd_guard_rifles`「钳击：友方回合结束时，完全修复本单位。」）；目标绑定＝观察者自身
    ("heal_or_repair", re.compile(r"^完全修复本单位。?$"), "source"),
    ("bounce_to_hand", re.compile(r"^将本单位返回手牌。?$"), "source"),
    ("draw", re.compile(r"^抽\s*\d+\s*张牌。?$"), "none"),
    ("hq_defense", re.compile(r"^使友方总部获得\s*\+\d+\s*防御力。?$"), "none"),
    ("destroy_target", re.compile(r"^将其消灭。?$"), "actor"),
    # 第十一批（第 13 轮，最低风险措辞族）：观察者牌文的同义宾语位「对其造成 N 点伤害」
    # （`careless_talk`／`pak_36`）。语义＝单体伤害、目标绑定到**被触发的那个单位**（actor），
    # 与「将其消灭」同一目标绑定口径。
    ("damage_any_unit", re.compile(r"^对其造成\s*\d+\s*点伤害。?$"), "actor"),
    ("bounce_to_hand", re.compile(r"^将其返回手牌。?$"), "actor"),
    ("suppress_target", re.compile(r"^将其(?:压制|抑制)。?$"), "actor"),
    ("enemy_discard", re.compile(r"^敌方随机弃\s*\d+\s*张牌。?$"), "none"),
    ("add_named_to_hand", re.compile(r'^将\s*1\s*张[“"][^”"]+[”"]加入(?:手中|手牌)。?$'), "none"),
    ("add_named_to_support", re.compile(r'^将\s*1\s*个[“"][^”"]+[”"]加入支援阵线。?$'), "none"),
    ("attack_delta", re.compile(r"^(?:使其|获得)\s*(?:获得)?\s*[+-]\d+\s*攻击力。?$"), "actor_gain_source"),
    # goal 第 12 批：部署观察者把「（使其）获得 ±N 行动花费」「本回合其行动花费为 0」两形状接进正文表
    # （`p40_n5`／`1st_infantry_regiment`）；目标绑定都到**被部署的那个单位**（actor）。
    ("action_cost_delta", re.compile(r"^(?:使其|获得)\s*(?:获得)?\s*[+-]\d+\s*行动花费。?$"), "actor"),
    ("action_cost_zero_target", re.compile(r"^本回合其行动花费为\s*0。?$"), "actor"),
    ("self_buff", re.compile(r"^(?:使其|获得)\s*(?:获得)?\s*\+\d+\+\d+。?$"), "actor_gain_source"),
    ("grant_keyword", re.compile(r"^使其获得[^，。]{1,6}。?$"), "actor"),
    # 第 22 轮（召唤原语接线，l2-move 的 task-25 点名）：把「将 N 个“X”加入同一阵线。」
    # 接进正文形状表，否则 `25th_infantry_regiment`／`bp43_armored_train`／`uusimaa_regiment`
    # 的回合结束头匹配得到、`plan_body` 却返回 None，模板收不到调用（实测 3 张）。
    # 绑定 `none`：落点是**阵线**而非某个单位，不需要目标。
    # 轮 245：部署观察者把**被部署单位**移到前线（`dornier_do_18g`
    # 「其他友方单位部署时，使其移至前线。」）——绑定 actor，复用 `effects_zone_move`。
    ("move_target_to_frontline", re.compile(r"^使其移至前线。?$"), "actor"),
    ("spawn_same_lane", re.compile(r'^将\s*\d+\s*个[“"][^”"]+[”"]加入同一阵线。?$'), "none"),
)
# 子句切分与连接词（"然后/再/并/且"只是连接，不是效果的一部分）
_CLAUSE_SPLIT_RE = re.compile(r"[。，]")
_CLAUSE_LEAD_RE = re.compile(r"^(?:然后|再|并|且|之后)")

_SIDE_CONDITIONS = {
    "友方": ("source_owner", "actor_friendly"),
    "所有友方": ("source_owner", "actor_friendly"),
    "其他友方": ("source_owner", "actor_other_friendly"),
    "敌方": ("actor_enemy",),
}
# 回合结束头的阵营模式：友方＝**本方**回合结束（event.side == 持有者），敌方＝对方回合结束
_TURN_END_CONDITIONS = {
    "友方": "source_own_turn_end",
    "敌方": "source_enemy_turn_end",
    "": "turn_end_any",
}


def _filter_supported(word):
    """编译期判断筛选词是否有依据可用（不查具体实例，只看"这个词我们认得"）。"""
    if not word:
        return True
    if effect_lang._parse_unit_filter(word) is not None:
        return True
    import keywords
    return keywords.attribute_for_word(word) is not None


def plan_body(body):
    """把正文切成子句，**每一句都要落到形状表**；任一句不落 → 返回 None（整条不执行）。"""
    fragments = [f.strip() for f in _CLAUSE_SPLIT_RE.split(body or "") if f.strip()]
    if not fragments:
        return None
    steps = []
    for fragment in fragments:
        fragment = _CLAUSE_LEAD_RE.sub("", fragment).strip()
        hit = None
        for template, pattern, binding in BODY_SHAPES:
            if not pattern.match(fragment):
                continue
            if binding == "actor_gain_source":
                binding = "actor" if fragment.startswith("使其") else "source"
            compiled = effect_lang.compile_effect(fragment, "order")
            if not compiled or compiled["name"] != template:
                continue
            # 目标绑定为 source／actor 时，模板必须真的需要目标（否则说明正文被错绑）
            if binding in ("source", "actor") and not compiled.get("requires_target"):
                continue
            hit = (template, fragment, binding)
            break
        if hit is None:
            return None
        steps.append(hit)
    return tuple(steps)


def plan_deploy(text):
    """部署观察者：把「<谁><筛选?>单位…部署时，<正文>」翻成显式 Program（整句/逐子句匹配）。"""
    match = HEADS["deploy"].fullmatch((text or "").strip())
    if not match:
        return None
    filter_word = match.group("filter_unit")
    if filter_word is None:
        filter_word = match.group("filter_type") or ""
    filter_word = filter_word or ""
    # 筛选词必须**有依据可用**：判不出来就整条拒绝，绝不放到运行时静默不触发
    if not _filter_supported(filter_word):
        return None
    # 纯规则澄清句（"可影响隐蔽单位。"）不携带效果，先剥掉再匹配
    body = "".join(part for part in re.split(r"(?<=。)", match.group("body").strip())
                   if part.strip() and not effect_lang.RULE_CLARIFICATION_RE.match(part.strip()))
    steps = plan_body(body)
    if not steps:
        return None
    conditions = ("source_on_board",) + _SIDE_CONDITIONS[match.group("who")] \
        + ("actor_matches_filter",)
    return Program("deploy", body,
                   tuple(Step(t, b, tgt) for t, b, tgt in steps),
                   conditions, "side_observer", filter_word)


def plan_turn_end(text):
    """回合结束观察者：把「（友方|敌方）回合结束时，<正文>」翻成显式 Program。"""
    match = HEADS["turn_end"].fullmatch((text or "").strip())
    if not match:
        return None
    where = match.group("who") or ""
    body = "".join(part for part in re.split(r"(?<=。)", match.group("body").strip())
                   if part.strip() and not effect_lang.RULE_CLARIFICATION_RE.match(part.strip()))
    steps = plan_body(body)
    if not steps:
        return None
    conditions = ("source_on_board", _TURN_END_CONDITIONS[where])
    return Program("turn_end", body,
                   tuple(Step(t, b, tgt) for t, b, tgt in steps),
                   conditions, "side_observer")


def plan_event(kind, text, facts=None):
    if kind == "deploy":
        return plan_deploy(text)
    if kind == "turn_end":
        return plan_turn_end(text)
    if kind == "action_completed" and (text or "").strip() == ACTION_REFUND_TEXT:
        return Program(kind, ACTION_REFUND_TEXT, (Step("action_cp_refund", ACTION_REFUND_TEXT, context="paid_cost"),),
                       ("source_on_board", "source_owner", "actor_owner", "paid_cost"), "friendly_observer")
    head = HEADS.get(kind)
    match = head.fullmatch((text or "").strip()) if head else None
    if not match:
        return None
    body = match[1].strip()
    if kind == "act":
        if body == "升为老兵。":
            return Program(kind, body, (Step("promote", body, "source"),),
                           ("source_on_board", "source_owner", "source_actor"))
        for name, pattern in (("self_buff", r"获得\s*\+\d+\+\d+。?"),
                              ("attack_delta", r"获得\s*\+\d+\s*攻击力。?"),
                              ("action_cost_delta", r"获得\s*[+-]\d+\s*行动花费。?")):
            if re.fullmatch(pattern, body):
                return Program(kind, body, (Step(name, body, "source"),),
                               ("source_on_board", "source_owner", "source_actor"))
        return None
    compound = GROUP_DEFENSE.fullmatch(body) if kind == "promoted" else None
    if compound:
        value = int(compound[1])
        return Program(kind, body, (
            Step("other_friendly_defense", "", "other_friendly", value),
            Step("hq_defense", "使友方总部获得 +%s 防御力。" % value)))
    for expected, pattern in BODIES:
        # The damaged family starts with draw only; expanding a family is explicit.
        if kind == "damaged" and expected != "draw":
            continue
        if not pattern.fullmatch(body):
            continue
        compiled = effect_lang.compile_effect(body, "order")
        if not compiled or compiled["name"] != expected or compiled.get("requires_target"):
            return None
        if expected == "add_named_to_hand" and facts is not None:
            ids = [cid for cid in facts.catalog.cards
                   if facts.get(cid)["name"] == compiled["card_name"]]
            if len(ids) != 1:
                return None
        conditions = ("source_on_board", "source_owner")
        if kind == "damaged":
            conditions += ("positive_damage",)
        return Program(kind, body, (Step(expected, body),), conditions)
    return None


def _filter_ok(actions, actor, word):
    """部署观察者的筛选词判定：阵营/兵种走 `effect_lang`，词条走 `keywords`；判不出来 → False。"""
    if not word:
        return True
    spec = effect_lang._parse_unit_filter(word)
    if spec is not None:
        return effect_lang._filter_ok(actions, actor, spec)
    import keywords
    verdict = keywords.has_word(actions.gs.facts, actor, word)
    return bool(verdict) if verdict is not None else False


def execute_program(actions, event, program, *, source=None):
    """Validate routing/bindings and compile every step before any mutation."""
    gs = actions.gs
    source = event.inst if source is None else source
    if event.kind != program.event:
        return {"ok": False, "reason": "事件不匹配"}
    for guard in program.conditions:
        if guard == "source_on_board":
            valid = (source is not None and source.owner in gs.players
                     and source.zone in ON_BOARD
                     and any(i is source for i in gs.players[source.owner].units_on_board()))
        elif guard == "source_owner":
            valid = source is not None and event.side == source.owner
        elif guard == "source_actor":
            valid = source is event.inst
        elif guard == "actor_owner":
            valid = event.inst is not None and event.inst.owner == event.side
        elif guard == "actor_on_board":
            actor = event.inst
            valid = (actor is not None and actor.owner == event.side
                     and actor.zone in ON_BOARD
                     and any(i is actor for i in gs.players[event.side].units_on_board()))
        elif guard == "paid_cost":
            cost = event.data.get("cost")
            valid = type(cost) is int and cost >= 0
        elif guard == "positive_damage":
            amount = event.data.get("amount")
            valid = isinstance(amount, int) and not isinstance(amount, bool) and amount > 0
        elif guard in ("actor_friendly", "actor_enemy", "actor_other_friendly"):
            # 部署观察者：被部署单位相对**观察者**的阵营
            actor = event.inst
            if actor is None or source is None:
                valid = False
            else:
                same = actor.owner == source.owner
                if guard == "actor_friendly":
                    valid = same
                elif guard == "actor_other_friendly":
                    valid = same and actor is not source
                else:
                    valid = not same
        elif guard == "actor_matches_filter":
            actor = event.inst
            if actor is None:
                valid = False
            else:
                valid = _filter_ok(actions, actor, program.filter_word)
        elif guard in ("source_own_turn_end", "source_enemy_turn_end", "turn_end_any"):
            # 回合结束头：event.side＝**本次结束回合**的那一方
            if source is None:
                valid = False
            elif guard == "turn_end_any":
                valid = True
            elif guard == "source_own_turn_end":
                valid = event.side == source.owner
            else:
                valid = event.side != source.owner
        else:
            valid = False
        if not valid:
            return {"ok": False, "reason": "条件未满足或未支持", "condition": guard}
    prepared = []
    for step in program.steps:
        if step.template == "other_friendly_defense":
            if step.target != "other_friendly" or type(step.value) is not int or step.value < 0:
                return {"ok": False, "reason": "群防计划无效"}
            targets = tuple(i for i in gs.players[source.owner].units_on_board() if i is not source)
            prepared.append((step, targets))
        else:
            if step.target not in ("none", "source", "actor") or step.context not in ("", "paid_cost"):
                return {"ok": False, "reason": "目标绑定未支持"}
            if step.target == "actor" and event.inst is None:
                return {"ok": False, "reason": "事件没有主体（actor）"}
            if step.context == "paid_cost" and (type(event.data.get("cost")) is not int or event.data["cost"] < 0):
                return {"ok": False, "reason": "行动费用无效"}
            compiled = effect_lang.compile_effect(step.body, "order")
            if not compiled or compiled["name"] != step.template or (compiled.get("requires_target") and step.target == "none"):
                return {"ok": False, "reason": "效果计划未完整支持"}
            prepared.append((step, compiled))
    results = []
    for step, operation in prepared:
        if step.template == "other_friendly_defense":
            from actions import Mutation
            for inst in operation:
                inst.defense_delta += step.value
                actions.mutations.append(Mutation("defense_delta", inst, value=step.value, aoe=True))
            result = {"ok": True, "defense": step.value, "hits": [i.inst for i in operation]}
        else:
            if step.target == "source":
                kwargs = {"target": source}
            elif step.target == "actor":
                kwargs = {"target": event.inst}
            else:
                kwargs = {}
            if step.context == "paid_cost":
                if type(event.data.get("cost")) is not int or event.data["cost"] < 0:
                    return {"ok": False, "reason": "行动费用无效"}
                kwargs["cost"] = event.data["cost"]
            result = operation["run"](actions, source.owner, **kwargs)
        results.append(result)
        if not result.get("ok"):
            return {"ok": False, "reason": "执行原语拒绝", "steps": results}
    if len(results) == 1:
        return results[0]
    return {"ok": True, "steps": results}
