"""「压制／抑制」余量形状 ＋ 治疗／修复复核（ITEM-0091，族批：压制抑制＋修复）。

本批只接**整句可解释且有既有写点**的形状；说不出的一律返回 None（拒绝理由见文末「本批拒绝」）。
写点**不另立**：压制＝`Instance.pin(gs)`、抑制＝`effect_lang._apply_inhibit`、伤害＝`damage.damage_unit`。

实测三类（牌文取自 `facts.CardFacts()`，非手抄）：

  · 「（敌方单位移至前线时，）压制前线所有单位并对他们造成 1 点伤害。」——`hold_the_line`（坚守阵线·反制）。
    口径有**既有裁定＋既有接线**，不是本层新猜的：
      - 所有者裁定：`docs/tasks/2026-10-11-ITEM-0020-八组规则答复与防重复整理.md` 写明
        「`hold_the_line`『坚守阵线』**压制双方前线所有单位并各造成 1 伤害**」；
      - 执行点（唯一）：`movement.py` 的 `known_frontline_counter` → `hold_the_line` 分支
        （先对双方前线单位 `pin`，再逐个 `damage_unit(..., 1)`）。
    本模板的 `run` 是**编译侧孪生**：同一口径、同一顺序、同一写点。反制的**执行**仍走 `movement.py`
    按牌文原文消费（`play_order` 只收 `type == 'order'`，反制不经它结算）⇒ 这里不会造成重复结算；
    `test_sim_suppress_heal_batch` 同时跑两条路并断言状态一致。
    这条原语也是 `strafing` 抉择支「压制前线所有单位。」缺的那一条（抉择锚定表在
    `effects_choice.py`，属共享文件，本批不改，交 Lead）。
  · 「抑制所有敌方单位。」——`the_white_death` 第一子句（第二子句「将 1 个具有闪击的…」由历史模板
    `grant_keyword` 承接）。历史 `suppress_all_typed` 只吃「压制」，抑制侧此前只有单体 `inhibit_unit`；
    本模板与它成对：同样**要求阵营词**（没写阵营不猜），同样按兵种词收窄。
  · 「抑制其相邻单位。」——`vicious_salvo` 第二子句（第一子句由历史 `damage_any_unit` 承接）。
    宾语是**代词「其」**＝前一句的那个目标 ⇒ `requires_target=True`，由调用方把同一目标透传；
    相邻＝同一战线内实例下标 ±1（与 `effects_suppress_shapes` / `suppress_passives` 同口径）。

## 本批拒绝（连理由留档；全部实测过牌文与现有消费者）
  · `tottori_regiment`「所有单位无法被修复。」——修复路径**没有『禁疗』消费者**：唯一写点
    `effect_lang._repair` 不查任何状态。要接必须改 effect_lang（共享）⇒ 拒，交 Lead。
  · `tiger_ih`「无法被压制。」／`252nd_rifles_vet`「无法被压制或被抑制。」／
    `t3485_1945`「无法被抑制或失去冲击。」——`Instance.pin` 只查 `pincer_rules.immune_to_pin`
    （钳击配对），**永久**「无法被压制」没有消费者；「无法被抑制」虽有 `protect_flags` 消费者，
    但这几张牌都另有说不清的分句（并列禁制／失去冲击）⇒ 整条拒绝（与
    `effects_restriction_conjunction` 的既有裁定一致）。
  · `14_panzergrenadier_vet`「友方被压制的单位可以行动。」——要改 `Movement.can_act` 的压制门（共享）⇒ 交 Lead。
  · `wirbelwind`「本单位在前线时，敌方空军进入战场时会被压制。」——需要「进入战场」事件的被动消费点；
    `suppress_passives` 只有伤害／攻击两个消费点 ⇒ 共享文件，交 Lead。
  · `exhaust_all_options`「压制下回合部署或加入的敌方单位。」——需要「下回合部署」挂账＋部署钩子 ⇒ 交 Lead。
  · `forced_surrender`「所有被压制的敌方单位额外压制一回合。」——`Instance.pin` 取 max 且重复压制不叠加，
    **不能**延长期限；延长＝直接写 `pin_expires_turn` ＝另立一份压制语义 ⇒ 拒。
  · `rally`「移除其压制。」／`desert_push`「若其被压制，移除压制。」——引擎没有「解除压制」写点
    （只有 `facts.Instance.expire_pin(turn)` 的到期回收）⇒ 拒，交 Lead 加 `unpin()`。
  · `under_fire`「对 1 个敌方单位和其相邻目标造成 1 点伤害。压制受到此伤害的单位。」——跨句绑定
    「此伤害」，且**第一句在池里没有任何模板**（缺相邻伤害形状）⇒ 整条拒，不做半编译。
  · `jungle_fever`「本回合，使所有单位获得 +3 攻击力。压制未攻击的友方单位。」——第一句（群体**临时
    单属性**攻击力）在池里没有任何模板，整卡只有第二句可解释 ⇒ 半编译，按「多子句整段可解释才接」拒；
    等群体临时单属性形状落地后，这里的第二句模板（按 `attack_used == 0` 或 `gs.attacked_by_turn` 筛）
    才可补。
  · `strafing`「抉择：消灭 1 个炮兵 或 压制前线所有单位。」——分支锚定表在 `effects_choice.py`（共享）
    ⇒ 本层只提供原语 `suppress_frontline_all`，锚定条目（一行）交 Lead。
  · 「修复 N 点」——所有者裁定**卡池里不存在**该措辞（`test_sim_owner_rulings.
    test_no_partial_repair_phrasing_exists` 卡池扫描为空）⇒ 本层不建该形状，也不按『没说完全就减 N』猜。
  · 「完全修复所有…」群体修复句被**历史模板** `heal_or_repair`（`re.search` 无锚定）吃掉且
    `requires_target=True`（单体）⇒ 16 张群体修复句被误判为『单体、需指定目标』（读数见交付报告）。
    历史模板在择优顺序**头部**，层模块只能排在后面 ⇒ 层里加模板既抢不到又会造成同句双命中，
    必须改 effect_lang（共享）⇒ 拒，交 Lead。
"""
import re

from effect_lang import SIDE_WORDS, TYPE_WORDS
from effect_registry import declare_priority, pattern
from facts import FRONTLINE, SUPPORT

declare_priority(('suppress_frontline_all', 'inhibit_all_typed',
                  'inhibit_adjacent_of_target'))

# 前缀容忍：原文的触发从句（「敌方单位移至前线时，」）与 `mask_trigger_clauses` 的掩码形态
# （「〇〇〇〇〇〇〇〇〇，」）都要能命中——`_matches` 要求掩码后仍命中，否则命中被丢弃。
GENERIC_PREFIX = r'^(?:[^，。]{0,20}[，,]\s*)?'

FRONTLINE_ALL_RE = re.compile(
    GENERIC_PREFIX + r'压制前线所有单位'
    r'(?:并对(?:其|他们|它们)造成 *(?P<amount>\d+) *点伤害)?。?$')

# 与历史 `suppress_all_typed` 同形（那边只吃「压制」）：**不锚定**，因为真实牌常把群体压制写在
# 多子句牌文的第一句（同一张牌的其它子句由别的模板承接，`compile_all` 逐条收集）。
INHIBIT_ALL_RE = re.compile(r'抑制 *所有(?:(?P<side>敌方|友方))?'
                            r'(?P<type>单位|目标|空军|陆军|坦克|步兵|炮兵|战斗机|轰炸机)')

# 代词宾语「其」＝前一句的目标；相邻＝同战线实例下标 ±1。
INHIBIT_ADJACENT_RE = re.compile(r'抑制 *(?:其|该单位的)相邻单位')

FRONTLINE_RULING = ('docs/tasks/2026-10-11-ITEM-0020-八组规则答复与防重复整理.md'
                    '（所有者裁定：压制双方前线所有单位并各造成 1 伤害）')
FRONTLINE_DISPATCH_REF = 'movement.py: known_frontline_counter（前线反制消费点，唯一）'

ASSUMPTION_FRONTLINE = ('牌文没写阵营 ⇒ 按既有裁定「前线所有单位」＝**双方**前线单位；'
                        '顺序＝先全体压制、再逐个造成伤害（与 movement.py 的反制分支一致）；'
                        '本模板 run 是编译侧孪生，反制执行仍由 movement.py 按原文消费')
ASSUMPTION_INHIBIT_ALL = ('抑制口径沿用 `_apply_inhibit`（重置指定三属性并移除现有能力，不吞死亡结算）；'
                          '牌文没写阵营时不猜（与 `suppress_all_typed` 同纪律）')
ASSUMPTION_ADJACENT = ('「其」＝前一句的目标，由调用方透传；相邻＝同一战线内实例下标 ±1'
                       '（与 effects_suppress_shapes／suppress_passives 同口径）')


def _apply(actions, inst, kind):
    """压制／抑制的唯一写点分派（与 `effects_suppress_shapes._apply` 同一形状）。"""
    if kind == '压制':
        inst.pin(actions.gs)
        return {'ok': True, 'kind': kind, 'target': inst.inst, 'suppressed': True}
    from effect_lang import _apply_inhibit
    return dict(_apply_inhibit(actions, inst), kind=kind, target=inst.inst)


def _neighbors(gs, inst):
    """同一战线内实例下标 ±1（与既有两份实现同口径）。"""
    player = gs.players[inst.owner]
    lane = player.lane(inst.zone)
    if inst not in lane:
        return []
    index = lane.index(inst)
    out = []
    for offset in (-1, 1):
        position = index + offset
        if 0 <= position < len(lane):
            out.append(lane[position])
    return out


@pattern('suppress_frontline_all')
def _suppress_frontline_all(actions, side, text, card_id):
    """「压制前线所有单位[并对其造成 N 点伤害]。」（前线反制；抉择支同句）。"""
    match = FRONTLINE_ALL_RE.match((text or '').strip())
    if match is None:
        return None
    raw_amount = match.group('amount')
    amount = int(raw_amount) if raw_amount is not None else None

    def run(actions_, side_, target=None, **_ignored):
        from actions import Mutation
        from damage import damage_unit
        gs = actions_.gs
        victims = [inst for player in gs.players.values()
                   for inst in player.units_on_board() if inst.zone == FRONTLINE]
        pinned = []
        for victim in victims:
            victim.pin(gs)
            actions_.mutations.append(Mutation('pin', victim,
                                               source='效果:压制前线所有单位'))
            pinned.append(victim.inst)
        damaged = []
        if amount is not None:
            for victim in victims:
                if victim.zone != FRONTLINE:
                    continue
                dealt = damage_unit(actions_, victim, amount, source='效果伤害')
                damaged.append({'target': victim.inst, 'card': victim.card_id, 'dealt': dealt})
        gs.log.append(('suppress_frontline_all', side_, sorted(pinned), amount))
        return {'ok': True, 'pinned': pinned, 'damaged': damaged, 'count': len(pinned),
                'amount': amount, 'assumption': ASSUMPTION_FRONTLINE,
                'basis': FRONTLINE_RULING, 'dispatch_ref': FRONTLINE_DISPATCH_REF}

    return {'name': 'suppress_frontline_all', 'amount': amount, 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION_FRONTLINE,
            'basis': FRONTLINE_RULING, 'dispatch_ref': FRONTLINE_DISPATCH_REF}


@pattern('inhibit_all_typed')
def _inhibit_all_typed(actions, side, text, card_id):
    """「抑制所有<敌方|友方><兵种|单位>。」——`suppress_all_typed` 的抑制侧补缺。"""
    match = INHIBIT_ALL_RE.search(text or '')
    if match is None:
        return None
    if not match.group('side'):
        # 与 `suppress_all_typed` 同纪律：牌文没写阵营时不猜（真实牌池也没有裸形式）
        return None
    spec = {'side': SIDE_WORDS[match.group('side')],
            'types': TYPE_WORDS[match.group('type')]}

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        affected = side_ if spec['side'] == 'self' else ('opp' if side_ == 'self' else 'self')
        hits, refused = [], []
        for inst in list(gs.players[affected].units_on_board()):
            if inst.zone not in (SUPPORT, FRONTLINE):
                continue
            if spec['types'] and gs.facts.get(inst.card_id)['type'] not in spec['types']:
                continue
            result = _apply(actions_, inst, '抑制')
            if result.get('ok'):
                hits.append({'target': inst.inst, 'card': inst.card_id})
            else:
                # 「无法被抑制」等被挡下的目标如实收集，不吞、也不当成成功
                refused.append({'target': inst.inst, 'card': inst.card_id,
                                'reason': result.get('reason')})
        gs.log.append(('inhibit_all_typed', side_, spec['side'], spec['types'],
                       sorted(item['target'] for item in hits)))
        return {'ok': True, 'inhibited': hits, 'refused': refused, 'count': len(hits),
                'assumption': ASSUMPTION_INHIBIT_ALL}

    return {'name': 'inhibit_all_typed', 'side_filter': match.group('side'),
            'type_word': match.group('type'), 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION_INHIBIT_ALL}


@pattern('inhibit_adjacent_of_target')
def _inhibit_adjacent_of_target(actions, side, text, card_id):
    """「抑制其相邻单位。」——宾语是代词「其」，目标由调用方透传。"""
    if INHIBIT_ADJACENT_RE.search(text or '') is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标（其＝前一句的目标）'}
        if target.zone not in (SUPPORT, FRONTLINE):
            return {'ok': False, 'reason': '目标不在场上'}
        hits, refused = [], []
        for neighbor in _neighbors(actions_.gs, target):
            if neighbor is None or neighbor.zone not in (SUPPORT, FRONTLINE):
                continue
            result = _apply(actions_, neighbor, '抑制')
            if result.get('ok'):
                hits.append({'target': neighbor.inst, 'card': neighbor.card_id})
            else:
                refused.append({'target': neighbor.inst, 'card': neighbor.card_id,
                                'reason': result.get('reason')})
        actions_.gs.log.append(('inhibit_adjacent_of_target', side_, target.inst,
                                sorted(item['target'] for item in hits)))
        return {'ok': True, 'inhibited': hits, 'refused': refused, 'count': len(hits),
                'target': target.inst, 'assumption': ASSUMPTION_ADJACENT}

    return {'name': 'inhibit_adjacent_of_target', 'run': run,
            'requires_target': True, 'assumption': ASSUMPTION_ADJACENT}
