"""钳击（Pincer）机制：**配对加成**的登记与消费（ITEM-0091，goal 第 20 批）。

**依据（全部来自项目已归档的官方/所有者口径，无猜测）**：
  · 客户端百科（`artifacts/mechanics/client-encyclopedia-2026-10-04/image-7.png`／机制索引第 225 行）：
    「钳击：部署钳击单位时，可以**选择另一个友方单位作为钳击同伴**，两者将具有钳击加成，
      直到其中一个单位离场或失去钳击。」
  · 所有者/用户词条文档能力 30（同上文字）。
  · PLAYER-005：「两者同时获得钳击效果；任意一者**死亡或受压制**，另一者也失去效果。」
  · PLAYER-006：「**移动到另一条战线仍保留钳击，不要求相邻同线**；任意一方转化成别的卡则钳击效果失去。」

因此钳击＝**部署时建立的配对链接**（不是相邻判定）：`gs.pincer_pairs[inst] = partner_inst`。
本模块提供：
  · `link(gs, unit, partner)`：建立双向链接（两者都必须带钳击）；
  · `active(gs, inst)`：伙伴存在、两者都在场、**都没有被压制**（PLAYER-005）⇒ 生效；
  · `attack_delta` / `defense_delta` / `action_cost_delta` / `keywords`：把「钳击：+N 攻击力／+1 重甲／
    -N 行动花费／伏击／闪击」这类**常驻加成**按当前是否生效返回。

消费点（三处，都是既有写点）：
  · 面板攻防：`facts.Instance.current_stats`（与 `auras` 同一处相加）；
  · 行动费：`actions.Actions.act`（与行动花费光环同一处相加）；
  · 词条（含重甲）：`combat.Combat.keywords`（战斗层的词条读取口）。

「转化则失去」（PLAYER-006）本批不接：转化机制尚未建模（承接里记）。
"""
from __future__ import annotations

import re

PINCER_PREFIX = '钳击：'
BONUS_ATTACK_RE = re.compile(r'^(?:获得\s*)?\+(\d+) *攻击力$')
BONUS_DEFENSE_RE = re.compile(r'^(?:获得\s*)?\+(\d+) *防御力$')
BONUS_HEAVY_RE = re.compile(r'^(?:获得\s*)?\+(\d+) *重甲$')
BONUS_OP_COST_RE = re.compile(r'^(?:获得\s*)?-(\d+) *行动花费$')
BONUS_KEYWORDS = {'伏击': 'ambush', '闪击': 'blitz', '守护': 'guard', '烟幕': 'smokescreen',
                  '狂热': 'fury', '冲击': 'shock', '动员': 'mobilize'}

PINCER_TEMPLATES = frozenset({'pincer_bonus_marker'})

ASSUMPTION = ('钳击＝部署时建立的配对链接（客户端百科＋能力 30＋PLAYER-005/006）；'
              '任一方离场或被压制即失效；移动到别的战线仍保留；「转化则失去」本批不接（转化未建模）')


def pincer_body(text):
    """牌文是「钳击：<加成>。」时返回 `<加成>`，否则 None。"""
    stripped = (text or '').strip()
    if not stripped.startswith(PINCER_PREFIX):
        return None
    body = stripped[len(PINCER_PREFIX):].strip()
    return body[:-1].strip() if body.endswith('。') else body


def parse_bonus(body):
    """把加成文本翻成规格；**说不清就返回 None**（不猜）。"""
    if not body:
        return None
    match = BONUS_ATTACK_RE.match(body)
    if match:
        return {'attack': int(match.group(1))}
    match = BONUS_DEFENSE_RE.match(body)
    if match:
        return {'defense': int(match.group(1))}
    match = BONUS_HEAVY_RE.match(body)
    if match:
        return {'keywords': {'heavyArmor%d' % int(match.group(1))}}
    match = BONUS_OP_COST_RE.match(body)
    if match:
        return {'op_cost': -int(match.group(1))}
    if body in BONUS_KEYWORDS:
        return {'keywords': {BONUS_KEYWORDS[body]}}
    return None


def bonus_for(gs, inst):
    """该实例**自身**的钳击加成规格（不看是否生效）。"""
    if inst is None:
        return None
    return parse_bonus(pincer_body(gs.facts.grant_aware_text(inst)))


def has_pincer(gs, inst):
    """该实例是否**带钳击**（牌文以「钳击：」开头即可，不要求加成可解析）。"""
    if inst is None:
        return False
    return pincer_body(gs.facts.grant_aware_text(inst)) is not None


def link(gs, unit, partner):
    """建立双向钳击链接；两者都必须带钳击，否则拒绝（返回 (ok, why)）。"""
    if unit is None or partner is None or unit is partner:
        return False, '钳击需要两个不同的单位'
    if not has_pincer(gs, unit) or not has_pincer(gs, partner):
        return False, '双方都必须带钳击'
    if unit.owner != partner.owner:
        return False, '钳击同伴必须是友方单位'
    store = getattr(gs, 'pincer_pairs', None)
    if store is None:
        store = {}
        gs.pincer_pairs = store
    store[unit.inst] = partner.inst
    store[partner.inst] = unit.inst
    gs.log.append(('pincer_link', unit.inst, partner.inst))
    # 轮 323：`91st_astrakhan`「本单位获得钳击加成时，获得 +1+2。」（链接建立即'获得加成'）
    try:
        from actions import actions_for_gs as _afg_pincer
        _actions_pincer = _afg_pincer(gs)
        if _actions_pincer is not None:
            import state_trigger_family_round3 as _st3_pincer
            _st3_pincer.on_pincer_gained(_actions_pincer, unit.owner, unit)
            _st3_pincer.on_pincer_gained(_actions_pincer, partner.owner, partner)
    except Exception:                            # noqa: BLE001
        pass
    return True, ''


def partner_of(gs, inst):
    store = getattr(gs, 'pincer_pairs', None) or {}
    partner_id = store.get(inst.inst)
    if partner_id is None:
        return None
    return gs.find(partner_id)


def active(gs, inst):
    """钳击是否生效：伙伴在场且双方都在场、都未被压制（PLAYER-005）。"""
    from facts import FRONTLINE, SUPPORT
    if not has_pincer(gs, inst):
        return False
    if getattr(inst, 'suppressed', False):
        return False
    partner = partner_of(gs, inst)
    if partner is None or partner.zone not in (SUPPORT, FRONTLINE):
        return False
    if inst.zone not in (SUPPORT, FRONTLINE):
        return False
    if getattr(partner, 'suppressed', False):
        return False
    return has_pincer(gs, partner)


def _bonus(gs, inst):
    if not active(gs, inst):
        return None
    return bonus_for(gs, inst)


def attack_delta(gs, inst):
    spec = _bonus(gs, inst) or {}
    return int(spec.get('attack', 0))


def defense_delta(gs, inst):
    spec = _bonus(gs, inst) or {}
    return int(spec.get('defense', 0))


def action_cost_delta(gs, inst):
    spec = _bonus(gs, inst) or {}
    return int(spec.get('op_cost', 0))


def keywords(gs, inst):
    spec = _bonus(gs, inst) or {}
    return set(spec.get('keywords') or ())

def gated_text(gs, inst):
    """返回 `(用于匹配触发头的文本, 是否允许执行)`。

    非钳击牌文原样返回且允许执行；「钳击：<body>。」返回 `<body>。` 与当前是否生效。
    触发面上的钩子用它对**同一份口径**做"剥前缀 + 查配对"，避免每个钩子各写一份。
    """
    text = (gs.facts.grant_aware_text(inst) or '') if inst is not None else ''
    body = pincer_body(text)
    if body is None:
        return text, True
    return (body + '。'), active(gs, inst)


def immune_to_pin(gs, inst):
    """「钳击：无法被压制。」在配对生效时免疫压制（`Instance.pin` 的消费点）。"""
    body = pincer_body(gs.facts.grant_aware_text(inst) or '')
    if body is None or '无法被压制' not in body:
        return False
    return active(gs, inst)


SURCHARGE_BODY_RE = re.compile(r'^敌方(?:指向或攻击|指向|攻击)本单位时，\+(\d+) *花费$')


def surcharge(gs, target):
    """「钳击：敌方指向或攻击本单位时，+N 花费。」在配对生效时给出加费值（否则 0）。"""
    if target is None or getattr(target, 'inst', None) is None:
        return 0
    body = pincer_body(gs.facts.grant_aware_text(target) or '')
    if body is None:
        return 0
    match = SURCHARGE_BODY_RE.match(body)
    if match is None:
        return 0
    return int(match.group(1)) if active(gs, target) else 0
