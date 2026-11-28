# -*- coding: utf-8 -*-
"""**通用触发头派发器**（轮 253 worker B / 共享任务 task-2）。

把 `tools/sim/audit_uncredited.py` 输出的「小触发头族」收成**一张表 + 一个统一入口**：
每个头 1 条**窄 regex**（`fullmatch` 整句，宁缺勿错），执行**完全复用**
`tools/sim/promote_deploy_face.py` 的 `run_face_body`（拆句编译／目标绑定／种子化随机／
每实例每回合一次限频）——本模块**不自带运行时**，只做「认头 → 事件守卫 → 交正文执行 → 记回执」。

## 公开接口（3 个）

  · `plan_trigger_head(text)` → `(head, kind, params) | None`
      `text` 是**卡面牌文原文**（含多句时逐句扫描；`一回合一次，`／`每回合，` 前缀单独记 `params['once']`）。
      `head` ＝ 头名（`HEADS` 表里的 `name`），`kind` ＝ 该头对应的**事件种类**（producer 用），
      `params` 至少含 `body`（送给 `run_face_body` 的正文），另有各头自己的判据字段。
  · `run_trigger(actions, source, plan, event=None)` → receipt dict
      先做**事件守卫**（`event=None` 时不做事件守卫，只做 source/正文守卫），
      再调 `run_face_body(actions, source, body, face_key, promoted=…)`，
      回执 append 到 `gs.trigger_dispatch_triggers`（懒初始化列表）并返回。
  · `fire_trigger(actions, side, event, kind=None)` → receipt 列表
      便捷入口（给 producer 用）：对该方**所有潜在观察者**尝试派发；
      候选＝场上单位（`side` 方）＋ 手牌/弃牌堆里带同名头的卡（反制/被弃掉类）。
      事件种类与头的 `kind` 不一致的观察者直接跳过。

## 覆盖的 14 个头（逐头 1 条 regex）

  | # | head | kind（producer 事件种类） | 真实卡（成功→可观察） |
  | - | ---- | ------------------------ | --------------------- |
  | 1 | `deploy_trigger` | `unit_deployed` | 392nd_rifles／13th_engineers_battalion／hotchkiss_h35（＋les_terribles／rnzaf_kittyhawk） |
  | 2 | `moved_to_frontline` | `unit_moved_to_frontline` | envelop（消灭前线）／missing（消灭被移动者）／36_kradschtzen（+1 攻击力） |
  | 3 | `targeted_by_enemy` | `unit_targeted_by_enemy` | 1005th_rifles／t3485（抽 1 张牌） |
  | 4 | `deck_shuffled` | `deck_shuffled` | 3rd_mixed_regiment（敌方总部 2 伤）／la_division_leclerc（+3+3）／110e_rgiment_motoris（其他友方 +1+1） |
  | 5 | `card_discarded` | `card_discarded` | ki21_sally（抽 2 张）／p1y_ginga（所有敌方目标 1 伤） |
  | 6 | `attacked_enemy_hq` | `attacked_enemy_hq` | dingo（总部 +1 防御＋抽 1）／174th_independent（+1+1＋抽 1）／4tp（消灭本单位） |
  | 7 | `cp_slot_lost` | `cp_slot_lost` | e13a_jake（所有友方 +1+1）／murase_battalion（获得 3 指挥点） |
  | 8 | `counter_triggered` | `counter_triggered` | 87_grenadier（+2+2）／blohm_voss_bv_138（抽 1）／katalina（敌方反制→+2+2） |
  | 9 | `smokescreen_lost` | `smokescreen_lost` | p1y1_model_11（+2+2）／shock_attack（本回合，+2+2）／hirosaki_brigade（+1+1） |
  | 10 | `third_turn_on_board` | `turn_begin` | 14th_guard_rifles／22nd_guards_brigade（**正文不可执行**，见下） |
  | 11 | `first_deploy_this_turn` | `unit_deployed` | french_75／somua_s35（使其 +1+1） |
  | 12 | `enemy_drew_resistance` | `card_drawn` | 1er_bcp（友方抽 1）／27e_dia（敌方总部 2 伤） |
  | 13 | `friendly_combat_damage` | `combat_damage` | vildebeest（敌方总部 2 伤）／6th_airlanding_brigade（**改为…**，拒绝） |
  | 14 | `unit_attacked` | `unit_attacked` | in_the_navy（被攻击者 +1+2）／33rd_livorno_regiment（**若…**，拒绝） |

## 明确不执行的两种情况（fail-closed，回执里写明原因）

  · **正文含条件/替换词**（`若／如果／否则／改为`）⇒ 整条不执行（`skipped='conditional_body'`）。
    例：`unexpected_resistance`（若其具有闪击，改为将其消灭）／`33rd_livorno_regiment`
    （若攻击力大于 1）／`6th_airlanding_brigade`（改为造成 3 点）／`g4m1_betty`／`m36_jackson`。
    理由：`run_face_body` 不带条件槽，执行就是"把条件当无条件"（本仓既定口径）。
  · **正文子句不可编译**：`run_face_body` 会逐子句记 `uncompiled` 并继续，回执里可见（不静默）。

## 已知口径/限制（写进 `assumption`，不当作已核实）

  · **限频继承**：`run_face_body` 对 `(实例, face_key)` **每回合一次**限频，本模块 `face_key`
    ＝ `trigger_dispatch:<head>` ⇒ 同一头每实例每回合最多触发一次。对"本单位攻击敌方总部后"这类
    可多次触发的头，官方是否限频**未核实**；要放开需改共享文件 `promote_deploy_face.py`。
  · **事件契约由 producer 提供**（拿到 event 就按下面的字段守卫；缺字段 ⇒ 拒绝并写原因）：
    - `unit_deployed`：`event.inst`＝被部署实例；`data.order_in_turn`（第 1 个部署 ⇒ 头 11）；
    - `unit_moved_to_frontline`：`event.inst`＝被移动实例；
    - `unit_targeted_by_enemy`：`event.inst`＝被指向实例，`data.by_kind ∈ {'指令','效果'}`（可选）；
    - `deck_shuffled`：`data.side`；`data.ordinal`（本回合第几次洗切，头 4 的"首次"要 `1`）；
    - `card_discarded`：`event.inst`＝被弃实例，`data.by_side`（`因敌方弃掉时` 用）；
    - `attacked_enemy_hq`：`event.inst`＝攻击者，`data.phase ∈ {'when','after'}`；
    - `cp_slot_lost`：`data.side`，`data.count`（失去几个槽）；
    - `counter_triggered`：`data.by_side`＝触发反制的那一方；
    - `smokescreen_lost`：`event.inst`＝失去烟幕的单位；
    - `turn_begin`：`event.inst`＝观察者自身，`data.turns_on_board`（在场第几回合开始）；
    - `card_drawn`：`data.side`＝抽牌方，`data.card_id`＝抽到的卡号（头 12 要"抵抗"）；
    - `combat_damage`：`data.side`＝造成伤害的一方，`data.amount`＝点数；
    - `unit_attacked`：`event.inst`＝被攻击单位，`data.phase`（可选）。
  · `本单位` 类头的观察者**必须是该实例本身**；`友方单位` 类头只看同阵营。
  · 正文执行**以观察者拥有者为施放方**（`run_face_body` 既有口径）。
  · 「其他友方单位」排除观察者自身（字面）；「每回合…首次」＝`data.ordinal == 1`。
"""
import re

from effect_lang import _parse_filter_token
from facts import ON_BOARD
from promote_deploy_face import run_face_body

CONDITIONAL_TOKENS = ('若', '如果', '否则', '改为')
LEAD_PREFIX_RE = re.compile(r'^(?P<once>一回合一次|每回合)[，,]\s*')
RESISTANCE_NAME = '抵抗'
RESISTANCE_ASSUMPTION = '「抵抗」按卡名取卡池第一张；是否应含其衍生/晋升形态未核实'

TRIGGER_ASSUMPTION = (
    '事件契约由 producer 提供（缺字段⇒拒绝，见模块 docstring）；限频继承 run_face_body'
    '（同一头每实例每回合最多一次，官方是否限频未核实）；正文以观察者拥有者为施放方；'
    '正文含 若/如果/否则/改为 时整条不执行（无条件槽）')


def _sentences(text):
    text = (text or '').replace('\r', ' ').replace('\n', ' ').strip()
    if not text:
        return []
    parts = [part.strip() for part in re.split(r'(?<=。)', text) if part.strip()]
    if parts and not parts[-1].endswith('。'):
        # 末句可能没有句号（真实牌文偶发）：补上再匹配
        parts[-1] = parts[-1] + '。'
    return parts


def _event_view(event):
    """把 `actions.Event`／dict 统一成 {'kind','side','inst','data'}；None ⇒ None。"""
    if event is None:
        return None
    if isinstance(event, dict):
        view = dict(event)
        kind = view.pop('kind', None)
        side = view.pop('side', None)
        inst = view.pop('inst', None)
        data = dict(view.pop('data', None) or {})
        data.update({key: value for key, value in view.items()})
        return {'kind': kind, 'side': side, 'inst': inst, 'data': data}
    data = dict(getattr(event, 'data', None) or {})
    return {'kind': getattr(event, 'kind', None), 'side': getattr(event, 'side', None),
            'inst': getattr(event, 'inst', None), 'data': data}


def _owner(inst):
    return getattr(inst, 'owner', None)


def _other(side):
    return 'opp' if side == 'self' else 'self'


def _filter_spec(text):
    """把限定词解析成 spec；判不出返回 None（该头不承接）。

    只认**卡池字段可判**的维度：兵种／国家／词条（`keywords.attribute_for_word`），
    以及 `非<国家>` 否定式；攻击力/行动花费门槛由各头单独解析。
    """
    text = (text or '').strip()
    if not text:
        return {'types': (), 'faction': None, 'not_faction': None,
                'attribute': None, 'not_attribute': None}
    if text.startswith('非'):
        parsed = _parse_filter_token(text[1:])
        if parsed is None or parsed[0] != 'faction':
            return None
        return {'types': (), 'faction': None, 'not_faction': parsed[1],
                'attribute': None, 'not_attribute': None}
    parsed = _parse_filter_token(text)
    if parsed is not None:
        if parsed[0] == 'types':
            return {'types': tuple(parsed[1]), 'faction': None, 'not_faction': None,
                    'attribute': None, 'not_attribute': None}
        if parsed[0] == 'faction':
            return {'types': (), 'faction': parsed[1], 'not_faction': None,
                    'attribute': None, 'not_attribute': None}
        if parsed[0] == 'combo':
            return {'types': tuple(parsed[1][1]), 'faction': parsed[1][0],
                    'not_faction': None, 'attribute': None, 'not_attribute': None}
        return None
    import keywords
    attribute = keywords.attribute_for_word(text)
    if attribute is not None:
        return {'types': (), 'faction': None, 'not_faction': None,
                'attribute': attribute, 'not_attribute': None}
    return None


def _filter_ok(actions, inst, spec):
    """实例是否满足限定词（spec 为 None ⇒ 不承接，返回 False）。"""
    if spec is None or inst is None:
        return False
    facts = actions.gs.facts
    card = facts.get(inst.card_id)
    if spec.get('types') and card['type'] not in spec['types']:
        return False
    if spec.get('faction') and card['faction'] != spec['faction']:
        return False
    if spec.get('not_faction') and card['faction'] == spec['not_faction']:
        return False
    attributes = facts.effective_attributes(inst)
    if spec.get('attribute') and spec['attribute'] not in attributes:
        return False
    if spec.get('not_attribute') and spec['not_attribute'] in attributes:
        return False
    return True


def _attack_of(actions, inst):
    stats = inst.current_stats(actions.gs.facts, actions.gs)
    return stats['attack'] if isinstance(stats, dict) else stats[0]


# ── 头的定义 ─────────────────────────────────────────────────────────────
class TriggerHead:
    """一条触发头：窄 regex（fullmatch 整句）＋参数解析＋事件守卫＋producer 说明。"""

    __slots__ = ('name', 'kind', 'pattern', 'parse', 'guard', 'producer', 'assumption')

    def __init__(self, name, kind, pattern, parse, guard, producer='', assumption=''):
        self.name = name
        self.kind = kind
        self.pattern = re.compile(pattern)
        self.parse = parse
        self.guard = guard
        self.producer = producer
        self.assumption = assumption

    def match(self, sentence):
        found = self.pattern.fullmatch(sentence)
        if found is None:
            return None
        try:
            params = self.parse(found)
        except (TypeError, ValueError):
            return None
        if params is None:
            return None
        params['body'] = (found.group('body') or '').strip()
        if not params['body']:
            return None
        if not params['body'].endswith('。'):
            params['body'] = params['body'] + '。'
        params['assumption'] = self.assumption or TRIGGER_ASSUMPTION
        return params


def _base_params(match):
    params = {}
    if 'once' in match.groupdict():
        params['once'] = match.group('once') is not None
    return params


def _parse_deploy(match):
    params = _base_params(match)
    qualifier = (match.group('qual') or '').strip()
    params['other'] = match.group('other') is not None
    params['side'] = match.group('side')
    params['duration'] = 'this_turn' if match.groupdict().get('duration') else None
    if qualifier:
        found = re.match(r'^(?P<kind>攻击力|行动花费)不小于 *(?P<n>\d+) *的$', qualifier)
        if found is None:
            return None
        key = 'attack_min' if found.group('kind') == '攻击力' else 'action_cost_min'
        params[key] = int(found.group('n'))
    noun = match.groupdict().get('noun') or '单位'
    raw_filter = (match.group('filter') or '').strip()
    if noun != '单位':
        # 「友方坦克部署时」：名词本身就是兵种筛选词，前面不允许再有限定
        if raw_filter:
            return None
        spec = _filter_spec(noun)
    else:
        spec = _filter_spec(raw_filter)
        if spec is None:
            return None          # 有限定词但判不出（如「攻击力更高的」＝相对比较）⇒ 不承接
    params['filter'] = spec
    return params


def _guard_deploy(actions, source, params, ev):
    if ev is None:
        return True, None
    if ev['kind'] not in (None, 'unit_deployed'):
        return False, 'event_kind'
    deployed = ev['inst'] or ev['data'].get('inst')
    if deployed is None:
        return False, 'event_missing_deployed_instance'
    if ev['side'] is not None and ev['side'] != _owner(deployed):
        return False, 'event_side_mismatch'
    if params.get('other') and getattr(deployed, 'inst', None) == getattr(source, 'inst', None):
        return False, 'other_excludes_self'
    side = params.get('side')
    if side == '友方' and _owner(deployed) != source.owner:
        return False, 'side_not_friendly'
    if side == '敌方' and _owner(deployed) == source.owner:
        return False, 'side_not_enemy'
    if params.get('attack_min') is not None and _attack_of(actions, deployed) < params['attack_min']:
        return False, 'attack_min_not_met'
    if params.get('action_cost_min') is not None:
        operation_cost = actions.gs.facts.get(deployed.card_id)['operation_cost']
        if type(operation_cost) is not int or operation_cost < params['action_cost_min']:
            return False, 'action_cost_min_not_met'
    if params.get('filter') is not None and not _filter_ok(actions, deployed, params['filter']):
        return False, 'filter_not_met'
    return True, None


def _parse_frontline(match):
    params = _base_params(match)
    params['side'] = match.group('side')
    raw_filter = (match.group('filter') or '').strip()
    spec = _filter_spec(raw_filter)
    if spec is None:
        return None              # 有限定词但判不出 ⇒ 不承接（宁缺勿错）
    params['filter'] = spec
    params['by_whom'] = match.group('by')
    return params


def _guard_frontline(actions, source, params, ev):
    if ev is None:
        return True, None
    if ev['kind'] not in (None, 'unit_moved_to_frontline'):
        return False, 'event_kind'
    moved = ev['inst'] or ev['data'].get('inst')
    if moved is None:
        return False, 'event_missing_moved_instance'
    if params.get('side') == '友方' and _owner(moved) != source.owner:
        return False, 'side_not_friendly'
    if params.get('side') == '敌方' and _owner(moved) == source.owner:
        return False, 'side_not_enemy'
    if params.get('filter') is not None and not _filter_ok(actions, moved, params['filter']):
        return False, 'filter_not_met'
    return True, None


def _parse_targeted(match):
    params = _base_params(match)
    params['by_kind'] = match.group('by')
    return params


def _guard_targeted(actions, source, params, ev):
    if ev is None:
        return True, None
    if ev['kind'] not in (None, 'unit_targeted_by_enemy'):
        return False, 'event_kind'
    targeted = ev['inst']
    if getattr(targeted, 'inst', None) != getattr(source, 'inst', None):
        return False, 'not_the_source'
    by_side = ev['data'].get('by_side')
    if by_side is not None and by_side == source.owner:
        return False, 'by_self_side'
    by_kind = ev['data'].get('by_kind')
    if by_kind is not None and params.get('by_kind') not in (None, by_kind):
        return False, 'by_kind_mismatch'
    return True, None


def _parse_shuffle(match):
    params = _base_params(match)
    params['first'] = match.group('first') is not None
    return params


def _guard_shuffle(actions, source, params, ev):
    if ev is None:
        return True, None
    if ev['kind'] not in (None, 'deck_shuffled'):
        return False, 'event_kind'
    side = ev['data'].get('side') if ev['side'] is None else ev['side']
    if side is not None and side != source.owner:
        return False, 'not_own_shuffle'
    if params.get('first'):
        ordinal = ev['data'].get('ordinal')
        first_flag = ev['data'].get('first')
        if not (ordinal == 1 or first_flag is True):
            return False, 'not_first_shuffle_of_turn'
    return True, None


def _parse_discard(match):
    params = _base_params(match)
    params['by'] = 'enemy' if (match.groupdict().get('by') or '') == '因敌方' else None
    return params


def _guard_discard(actions, source, params, ev):
    if ev is None:
        return True, None
    if ev['kind'] not in (None, 'card_discarded'):
        return False, 'event_kind'
    discarded = ev['inst']
    if getattr(discarded, 'inst', None) != getattr(source, 'inst', None):
        return False, 'not_the_source'
    if params.get('by') == 'enemy':
        by_side = ev['data'].get('by_side')
        if by_side is None or by_side == source.owner:
            return False, 'not_discarded_by_enemy'
    return True, None


def _parse_attacked_hq(match):
    params = _base_params(match)
    params['timing'] = 'after' if match.group('phase') == '后' else 'when'
    return params


def _guard_attacked_hq(actions, source, params, ev):
    if ev is None:
        return True, None
    if ev['kind'] not in (None, 'attacked_enemy_hq'):
        return False, 'event_kind'
    attacker = ev['inst']
    if getattr(attacker, 'inst', None) != getattr(source, 'inst', None):
        return False, 'not_the_attacker'
    phase = ev['data'].get('phase')
    if phase is not None and phase != params['timing']:
        return False, 'phase_mismatch'
    return True, None


def _parse_cp_slot(match):
    params = _base_params(match)
    params['count'] = int(match.group('count')) if match.group('count') else None
    return params


def _guard_cp_slot(actions, source, params, ev):
    if ev is None:
        return True, None
    if ev['kind'] not in (None, 'cp_slot_lost'):
        return False, 'event_kind'
    side = ev['data'].get('side') if ev['side'] is None else ev['side']
    if side is not None and side != source.owner:
        return False, 'not_friendly_slot_loss'
    count = ev['data'].get('count')
    if params.get('count') is not None:
        if count is None:
            return False, 'event_missing_count'
        if count < params['count']:
            return False, 'count_not_enough'
    return True, None


def _parse_counter(match):
    params = _base_params(match)
    who = match.groupdict().get('who') or match.groupdict().get('who2')
    params['who'] = 'enemy' if who == '敌方' else 'friendly'
    return params


def _guard_counter(actions, source, params, ev):
    if ev is None:
        return True, None
    if ev['kind'] not in (None, 'counter_triggered'):
        return False, 'event_kind'
    by_side = ev['data'].get('by_side')
    if by_side is None:
        return False, 'event_missing_by_side'
    if params['who'] == 'friendly' and by_side != source.owner:
        return False, 'not_friendly_counter'
    if params['who'] == 'enemy' and by_side == source.owner:
        return False, 'not_enemy_counter'
    return True, None


def _parse_smoke(match):
    params = _base_params(match)
    params['duration'] = 'this_turn' if match.group('duration') else None
    return params


def _guard_smoke(actions, source, params, ev):
    if ev is None:
        return True, None
    if ev['kind'] not in (None, 'smokescreen_lost'):
        return False, 'event_kind'
    loser = ev['inst'] or ev['data'].get('inst')
    if loser is None:
        return False, 'event_missing_instance'
    if _owner(loser) != source.owner:
        return False, 'not_friendly_unit'
    return True, None


def _parse_third_turn(match):
    return _base_params(match)


def _guard_third_turn(actions, source, params, ev):
    if ev is None:
        return True, None
    if ev['kind'] not in (None, 'turn_begin'):
        return False, 'event_kind'
    if getattr(ev['inst'], 'inst', None) != getattr(source, 'inst', None):
        return False, 'not_the_source'
    turns = ev['data'].get('turns_on_board')
    if turns is None:
        return False, 'event_missing_turns_on_board'
    if turns < 3:
        return False, 'turn_on_board_less_than_three'
    return True, None


def _parse_first_deploy(match):
    return _base_params(match)


def _guard_first_deploy(actions, source, params, ev):
    if ev is None:
        return True, None
    if ev['kind'] not in (None, 'unit_deployed'):
        return False, 'event_kind'
    deployed = ev['inst'] or ev['data'].get('inst')
    if deployed is None:
        return False, 'event_missing_deployed_instance'
    if _owner(deployed) != source.owner:
        return False, 'not_friendly_deploy'
    order = ev['data'].get('order_in_turn')
    if order is None:
        return False, 'event_missing_order_in_turn'
    if order != 1:
        return False, 'not_first_deploy_of_turn'
    return True, None


def _parse_resistance(match):
    return _base_params(match)


def _guard_resistance(actions, source, params, ev):
    if ev is None:
        return True, None
    if ev['kind'] not in (None, 'card_drawn'):
        return False, 'event_kind'
    side = ev['data'].get('side') if ev['side'] is None else ev['side']
    if side is not None and side == source.owner:
        return False, 'drawn_by_self'
    card_id = ev['data'].get('card_id')
    if card_id is None:
        return False, 'event_missing_card_id'
    facts = actions.gs.facts
    if facts.get(card_id)['name'] != RESISTANCE_NAME:
        return False, 'not_resistance'
    return True, None


def _parse_combat_damage(match):
    params = _base_params(match)
    params['amount'] = int(match.group('n'))
    return params


def _guard_combat_damage(actions, source, params, ev):
    if ev is None:
        return True, None
    if ev['kind'] not in (None, 'combat_damage'):
        return False, 'event_kind'
    side = ev['data'].get('side') if ev['side'] is None else ev['side']
    if side is not None and side != source.owner:
        return False, 'not_friendly_damage'
    amount = ev['data'].get('amount')
    if amount is None:
        return False, 'event_missing_amount'
    if amount < params['amount']:
        return False, 'amount_not_enough'
    return True, None


def _parse_attacked(match):
    params = _base_params(match)
    params['who'] = match.group('who')
    return params


def _guard_attacked(actions, source, params, ev):
    if ev is None:
        return True, None
    if ev['kind'] not in (None, 'unit_attacked'):
        return False, 'event_kind'
    attacked = ev['inst'] or ev['data'].get('inst')
    if attacked is None:
        return False, 'event_missing_instance'
    if params['who'] == '本单位':
        if getattr(attacked, 'inst', None) != getattr(source, 'inst', None):
            return False, 'not_the_source'
    elif _owner(attacked) != source.owner:
        return False, 'not_friendly_unit'
    return True, None


HEADS = (
    TriggerHead(
        'deploy_trigger', 'unit_deployed',
        r'^(?P<once>一回合一次[，,]\s*|每回合[，,]\s*)?(?P<duration>本回合，)?(?P<other>其他)?'
        r'(?P<qual>(?:攻击力|行动花费)不小于 *\d+ *的)?(?P<side>友方|敌方)?'
        r'(?P<filter>[^，。]{0,6}?)(?P<noun>单位|坦克|步兵|炮兵|空军|战斗机|轰炸机|陆军)'
        r'部署时[，,]\s*(?P<body>.+?)。?$',
        _parse_deploy, _guard_deploy,
        producer='actions.Actions.deploy()（部署成功占位后）／可并列 promote_deploy_face.fire_deploy_stat；'
                 '带 order_in_turn 让头 11 复用同一事件'),
    TriggerHead(
        'moved_to_frontline', 'unit_moved_to_frontline',
        r'^(?P<once>一回合一次[，,]\s*)?(?P<by>被)?(?P<side>友方|敌方)?'
        r'(?P<filter>[^，。]{0,8}?)单位移至前线时[，,]\s*(?P<body>.+?)。?$',
        _parse_frontline, _guard_frontline,
        producer='event_hooks.on_unit_moved（移前线观察者已接线的同一派发点）／effects_zone_move 的移动出口'),
    TriggerHead(
        'targeted_by_enemy', 'unit_targeted_by_enemy',
        r'^(?P<once>一回合一次[，,]\s*)?被敌方(?P<by>指令|效果|部署)指向时[，,]\s*(?P<body>.+?)。?$',
        _parse_targeted, _guard_targeted,
        producer='actions.Actions.play_order（敌方指令目标确定后）／targeting_surcharge 同一目标点'),
    TriggerHead(
        'deck_shuffled', 'deck_shuffled',
        r'^(?P<once>一回合一次[，,]\s*|每回合[，,]\s*)?友方'
        r'(?P<first>首次)?洗切(?:友方)?卡组时[，,]\s*(?P<body>.+?)。?$',
        _parse_shuffle, _guard_shuffle,
        producer='洗切出口（Deck.rng.shuffle 的调用点：effect_lang._shuffle_named 等）——'
                 '需 Lead 定一个统一洗切派发点，事件带 side／ordinal'),
    TriggerHead(
        'card_discarded', 'card_discarded',
        r'^(?P<once>一回合一次[，,]\s*)?(?:友方)?(?:(?P<by>因敌方)(?:弃掉|弃牌)时|被弃掉时)[，,]\s*(?P<body>.+?)。?$',
        _parse_discard, _guard_discard,
        producer='弃牌出口（effect_lang._enemy_discard／Deck.draw 的手牌溢出／actions 的弃牌）——'
                 '需 Lead 定统一 discard 派发点，事件带 by_side'),
    TriggerHead(
        'attacked_enemy_hq', 'attacked_enemy_hq',
        r'^(?P<once>一回合一次[，,]\s*)?本单位攻击敌方总部(?P<phase>时|后)[，,]\s*(?P<body>.+?)。?$',
        _parse_attacked_hq, _guard_attacked_hq,
        producer='combat.Combat.attack 的敌方总部（face）分支（伤害造成前/后各一次，事件带 phase）'),
    TriggerHead(
        'cp_slot_lost', 'cp_slot_lost',
        r'^(?P<once>一回合一次[，,]\s*)?友方失去 *(?P<count>\d+ *)?个?指挥点槽时[，,]\s*(?P<body>.+?)。?$',
        _parse_cp_slot, _guard_cp_slot,
        producer='effect_lang._lose_cp（唯一扣槽原语）／actions 的槽变更处，事件带 side 与 count'),
    TriggerHead(
        'counter_triggered', 'counter_triggered',
        r'^(?P<once>一回合一次[，,]\s*)?(?:每次)?(?:(?P<who>友方|敌方)反制触发时|触发(?P<who2>友方|敌方)反制时)[，,]\s*(?P<body>.+?)。?$',
        _parse_counter, _guard_counter,
        producer='反制激活/触发处（actions.play_order 的 counter 分支／turn_flow），事件带 by_side'),
    TriggerHead(
        'smokescreen_lost', 'smokescreen_lost',
        r'^(?P<once>一回合一次[，,]\s*)?(?P<duration>本回合，)?友方单位失去烟幕时[，,]\s*(?P<body>.+?)。?$',
        _parse_smoke, _guard_smoke,
        producer='keywords.lose_smokescreen 的调用方（已 drain smokescreen_lost 事件）——'
                 '在 event_hooks 现有 smokescreen_lost 消费点并列调用'),
    TriggerHead(
        'third_turn_on_board', 'turn_begin',
        r'^(?P<once>一回合一次[，,]\s*)?在场上的第三回合开始时[，,]\s*(?P<body>.+?)。?$',
        _parse_third_turn, _guard_third_turn,
        producer='turn_flow.begin（按 inst.deployed_turn 算"在场第几回合"，事件带 turns_on_board）'),
    TriggerHead(
        'first_deploy_this_turn', 'unit_deployed',
        r'^(?P<once>一回合一次[，,]\s*|每回合[，,]\s*)?友方部署第一个单位时[，,]\s*(?P<body>.+?)。?$',
        _parse_first_deploy, _guard_first_deploy,
        producer='actions.Actions.deploy()（同一部署事件，带 order_in_turn=1）'),
    TriggerHead(
        'enemy_drew_resistance', 'card_drawn',
        r'^(?P<once>一回合一次[，,]\s*)?敌方抽取[“"]抵抗[”"]时[，,]\s*(?P<body>.+?)。?$',
        _parse_resistance, _guard_resistance,
        producer='deck.Deck.draw（抽牌出口）／drawn_card_effects 的消费点，事件带 side 与 card_id'),
    TriggerHead(
        'friendly_combat_damage', 'combat_damage',
        r'^(?P<once>一回合一次[，,]\s*)?友方单位造成 *(?P<n>\d+) *点对战伤害时[，,]\s*(?P<body>.+?)。?$',
        _parse_combat_damage, _guard_combat_damage,
        producer='combat／damage.damage_unit 的**对战伤害**结算点，事件带 side 与 amount'),
    TriggerHead(
        'unit_attacked', 'unit_attacked',
        r'^(?P<once>一回合一次[，,]\s*)?(?P<who>本单位|友方单位)被攻击时[，,]\s*(?P<body>.+?)。?$',
        _parse_attacked, _guard_attacked,
        producer='combat.Combat.attack（攻击方确定、伤害造成前）'),
)

HEADS_BY_NAME = {head.name: head for head in HEADS}
HEADS_BY_KIND = {}
for _head in HEADS:
    HEADS_BY_KIND.setdefault(_head.kind, []).append(_head)


def plan_trigger_head(text):
    """牌文 → `(head, kind, params)`；认不出返回 None（宁缺勿错）。

    逐句扫描（多句牌文里触发头可以是第 1 句，也可以是第 2 句，如 `supply_chain`）；
    `一回合一次，`／`每回合，` 前缀单独记进 `params['once']`。
    """
    sentences = _sentences(text)
    for index, sentence in enumerate(sentences):
        candidate = sentence
        once = False
        lead = LEAD_PREFIX_RE.match(candidate)
        if lead is not None:
            once = True
            candidate = candidate[lead.end():].strip()
        # 轮 263：族 F（战斗/受伤头）——同样只对白名单卡启用。
        try:
            import head_plans_combat as _hp_f
            import dispatch_verified as _dv_f
            _f_plan = _hp_f.plan_head(candidate) if _dv_f.verified(candidate) else None
        except Exception:                            # noqa: BLE001
            _f_plan = None
        if _f_plan is not None:
            _f_head, _f_kind, _f_params = _f_plan
            if once:
                _f_params['once'] = True
            _f_params['planner'] = 'combat_family'
            return _f_head, _f_kind, _f_params
        # 轮 263：**头族分级**——只有 `dispatch_verified` 白名单里的卡才走族 E（deploy_filtered），
        # 避免抢既有 `deploy_trigger` 头（轮 262 合并时 halifax 被抢的教训）。
        try:
            import head_plans_deploy_filtered as _hp_e
            import dispatch_verified as _dv_e
            _e_plan = _hp_e.plan_head(candidate) if _dv_e.verified(candidate) else None
        except Exception:                            # noqa: BLE001
            _e_plan = None
        if _e_plan is not None:
            _e_head, _e_kind, _e_params = _e_plan
            if once:
                _e_params['once'] = True
            _e_params['planner'] = 'deploy_filtered'
            _e_params.setdefault('follow_sentences', list(sentences[index + 1:]))
            return _e_head, _e_kind, _e_params
        for head in HEADS:
            params = head.match(candidate)
            if params is None:
                continue
            if once:
                params['once'] = True
            # 后续句：触发头所在句之后还有句子时，如实记下（回执不再"静默丢掉后半张牌"）。
            # 后续句里出现 若/如果/否则/改为 ⇒ 条件分支无槽可放 ⇒ 整条**不执行**（fail-closed）。
            follow = sentences[index + 1:]
            params['follow_sentences'] = list(follow)
            if any(_conditional_body(item) for item in follow):
                params['refuse'] = 'conditional_follow_up'
            else:
                params['refuse'] = None
            return head.name, head.kind, params
    return None


def _conditional_body(body):
    return tuple(token for token in CONDITIONAL_TOKENS if token in (body or ''))


def _event_summary(ev):
    if ev is None:
        return None
    summary = {'kind': ev['kind'], 'side': ev['side'],
               'inst': getattr(ev['inst'], 'inst', ev['inst'])}
    for key, value in ev['data'].items():
        if key in ('inst', 'deployed', 'card'):
            summary[key] = getattr(value, 'inst', value)
        else:
            summary[key] = value
    return summary


def _receipts(gs):
    store = getattr(gs, 'trigger_dispatch_triggers', None)
    if store is None:
        store = []
        gs.trigger_dispatch_triggers = store
    return store


def run_trigger(actions, source, plan, event=None):
    """按 `plan` 派发一次触发：事件守卫 → 正文执行 → 回执。

    返回回执 dict（`fired` 表示是否真的执行了正文）；不适用/被拒绝也返回回执并 append，
    便于 producer 与回执口径逐条看到"为什么没跑"。
    """
    if plan is None:
        return None
    head_name, kind, params = plan
    ev = _event_view(event)
    gs = getattr(actions, 'gs', None)
    receipt = {'head': head_name, 'kind': kind, 'event': _event_summary(ev),
               'card_id': getattr(source, 'card_id', None),
               'source': getattr(source, 'inst', None), 'fired': False,
               'skipped': None, 'result': None, 'assumption': TRIGGER_ASSUMPTION}
    store = _receipts(gs) if gs is not None else None
    if source is None:
        receipt['skipped'] = 'missing_source'
        if store is not None:
            store.append(receipt)
        return receipt
    if params.get('planner') == 'combat_family':
        try:
            import head_plans_combat as _hp_f_run
            # 去掉 planner 再交回，避免"族 F 委派既有头 → 又回到本函数"的无限递归。
            _f_params2 = dict(params)
            _f_params2.pop('planner', None)
            return _hp_f_run.run_head(actions, source, (head_name, kind, _f_params2), event)
        except Exception as _f_exc:                 # noqa: BLE001
            if store is not None:
                store.append(dict(receipt, skipped='combat_family_error:%s' % _f_exc))
            return receipt
    delegated = None
    if params.get('planner') == 'deploy_filtered':
        try:
            import head_plans_deploy_filtered as _hp_e_run
            delegated = _hp_e_run
        except Exception:                            # noqa: BLE001
            delegated = None
    head = HEADS_BY_NAME.get(head_name)
    if head is None and delegated is None:
        receipt['skipped'] = 'unknown_head'
        if store is not None:
            store.append(receipt)
        return receipt
    # 轮 283：`refuse='conditional_body'` 的正文若动态数值层能认领 ⇒ 放行（不半执行：由该层整段执行）。
    if params.get('refuse') == 'conditional_body':
        try:
            import effects_dynamic_amount_face as _dyn_refuse
            if _dyn_refuse.plan(params.get('body') or '') is not None:
                params = dict(params)
                params['refuse'] = None
        except Exception:                            # noqa: BLE001
            pass
    if params.get('refuse'):
        receipt['skipped'] = params['refuse']
        receipt['follow_sentences'] = list(params.get('follow_sentences') or [])
        if store is not None:
            store.append(receipt)
        return receipt
    if delegated is not None:
        ok, reason = delegated.guard_event(actions, source, params, ev)
    else:
        ok, reason = head.guard(actions, source, params, ev)
    if not ok:
        receipt['skipped'] = 'event_guard:%s' % reason
        if store is not None:
            store.append(receipt)
        return receipt
    # 轮 282：双分支正文（「若在场上…若在手中…」）由动态数值层按观察者所在区执行；
    # 它在 `_conditional_body` 眼里是条件正文，先让专用层认领，认领成功就不走条件拒绝。
    _body_pre = params.get('body') or ''
    _dyn_plan_pre = None
    try:
        import effects_dynamic_amount_face as _dyn_pre
        _dyn_plan_pre = _dyn_pre.plan(_body_pre)
    except Exception:                                # noqa: BLE001
        _dyn_plan_pre = None
    tokens = [] if _dyn_plan_pre is not None else _conditional_body(_body_pre)
    if tokens:
        receipt['skipped'] = 'conditional_body'
        receipt['conditional_tokens'] = list(tokens)
        gs.log.append(('trigger_dispatch_refused', source.inst, head_name, 'conditional'))
        if store is not None:
            store.append(receipt)
        return receipt
    # 「其他友方单位」/「被移动的单位」等：正文里的「使其/将其」绑定到事件里的那个实例。
    promoted = None
    if ev is not None:
        promoted = ev['inst'] or ev['data'].get('inst')
    if promoted is None:
        promoted = source
    body = params.get('body') or ''
    face_key = 'trigger_dispatch:%s' % head_name
    # 轮 279：**动态数值正文**（「等同于其行动花费/攻击力」）需要事件实例的数值 ⇒ 先给专用层。
    _dyn_result = None
    try:
        import effects_dynamic_amount_face as _dyn_face
        if _dyn_face.plan(body) is not None:
            _dyn_result = _dyn_face.run(actions, source, promoted, body)
    except Exception as _dyn_exc:                       # noqa: BLE001
        _dyn_result = {'ok': False, 'reason': 'dynamic_amount_error: %s' % _dyn_exc}
    if _dyn_result is not None:
        result = _dyn_result
    else:
        # 轮 299：正文＝「使（其他/所有）友方单位获得 +A+B」⇒ 群体永久增益执行器（`110e`）。
        try:
            import group_buff_and_discard_draw as _gbd_body
            _group_plan = _gbd_body.plan_group_buff(body)
        except Exception:                            # noqa: BLE001
            _gbd_body = None
            _group_plan = None
        # 轮 298：正文就是「具有 ±N 行动花费，直到回合结束」时，回退到临时行动花费执行器。
        try:
            import temporary_op_cost as _toc_self_body
            _self_plan_body = _toc_self_body.plan_self_op_cost(body)
        except Exception:                            # noqa: BLE001
            _self_plan_body = None
        if _group_plan is not None:
            result = _gbd_body.run_group_buff(actions, source, body) or {}
        elif _gbd_body is not None and _gbd_body.plan_discard_landing(body) is not None:
            # 轮 299：弃牌落点改写（`g4m1_betty` 加入支援阵线／`m36_jackson` 加入战场）。
            result = _gbd_body.run_discard_landing(actions, source, body) or {}
        elif _gbd_body is not None and _gbd_body.plan_draw_self(body) is not None:
            # 轮 299：`m4a1`「抽取此牌」——从卡组/弃牌堆移到手牌。
            result = _gbd_body.run_draw_self(actions, source) or {}
        elif _self_plan_body is not None:
            result = _toc_self_body.run_self_op_cost(actions, source, body) or {}
        else:
            result = run_face_body(actions, source, body, face_key, promoted=promoted)
    receipt['fired'] = bool(result) and not result.get('skipped')
    receipt['result'] = result
    if result.get('skipped'):
        receipt['skipped'] = 'body:%s' % result['skipped']
    receipt['body'] = body
    if params.get('follow_sentences'):
        receipt['unhandled_follow'] = list(params['follow_sentences'])
    if gs is not None:
        gs.log.append(('trigger_dispatch', source.inst, head_name, receipt['fired']))
    if store is not None:
        store.append(receipt)
    return receipt


# 轮 254：部署序号账本（按 gs 身份 + 回合键，避免往 GameState 挂属性）。
_DEPLOY_ORDERS = {}


# 轮 260：洗切序号账本（「每回合首次洗切」判定用）。
_SHUFFLE_ORDERS = {}


def next_shuffle_order(gs, side):
    key = (id(gs), side, getattr(gs, 'turn', 0))
    value = _SHUFFLE_ORDERS.get(key, 0) + 1
    _SHUFFLE_ORDERS[key] = value
    return value


def next_deploy_order(gs, side):
    key = (id(gs), side, getattr(gs, "turn", 0))
    value = _DEPLOY_ORDERS.get(key, 0) + 1
    _DEPLOY_ORDERS[key] = value
    return value


def fire_trigger(actions, side, event, kind=None):
    """便捷入口（给 producer）：对该方潜在观察者逐个尝试派发，返回回执列表。

    候选＝该方**场上单位**＋该方**手牌/弃牌堆**里带可识别触发头的卡（反制／被弃掉类）；
    只保留与 `event` 种类一致的头（`kind` 可显式指定，缺省取 `event.kind`）。
    """
    ev = _event_view(event)
    event_kind = kind or (ev['kind'] if ev else None)
    # 轮 281：**反制触发类手牌被动**的唯一记账点（`fire_trigger` 是反制派发的公共入口；
    # 调用方对两侧各派发一次，这里只在 `side == by_side`（反制拥有方）那一次记账，避免重复）。
    if event_kind == 'counter_triggered':
        try:
            import effects_hand_passive as _hp_counter
            _by_side = (ev or {}).get('data', {}).get('by_side')
            if _by_side is not None and side == _by_side:
                _hp_counter.note(actions.gs, 'counter_triggered', _by_side)
        except Exception:                            # noqa: BLE001
            pass
    player = actions.gs.players.get(side)
    if player is None:
        return []
    candidates = list(player.units_on_board())
    for zone in (player.hand, player.discard):
        for inst in zone:
            if inst not in candidates:
                candidates.append(inst)
    receipts = []
    # 轮 254（Lead 接入）：**只对 dispatch_verified 白名单里的牌**派发，避免未接入的卡被误执行。
    try:
        import dispatch_verified as _dv_gate
    except Exception:                                     # noqa: BLE001
        _dv_gate = None
    for inst in candidates:
        _text = actions.gs.facts.effective_text(inst) or ''
        if _dv_gate is not None and not _dv_gate.verified(_text):
            continue
        plan = plan_trigger_head(_text)
        if plan is None:
            continue
        head, head_kind, _params = plan
        if event_kind is not None and head_kind != event_kind:
            continue
        receipt = run_trigger(actions, inst, plan, event)
        if receipt is not None:
            receipts.append(receipt)
    return receipts
