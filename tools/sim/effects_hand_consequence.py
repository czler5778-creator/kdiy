"""选择通道的**后果层**：把玩家选中的那张牌真正用掉（T11 / T12）。

`effects_hand.py` 交付了 3 条"选择输入通道"（31 张真实牌），其中只有 7 张的后果已建模；
其余 24 张拿到合法 `choice` 也只回执（`consequence_modeled=False`）。本层**按后果类型**
逐类接入，其余**逐卡保持拒绝**并写明原因（不为了数量把未建模的后果标成已建模）：

  · `select_hand_into_play`（T11）：后果整句**恰为**「将其加入战场」，选择池限定为单位
      伊尔-2「部署：选择手中的 1 张花费不大于 3 的单位。将其加入战场。」
      特别任务「选择手中的 1 张单位，将其加入战场。」
  · `select_hand_copy_into_support`（T12）：后果整句**恰为**「将 1 个复制加入支援阵线」
      近卫海军步兵第 336 旅「部署：选择手中的 1 张花费不大于 3 的单位。将 1 个复制加入支援阵线。」

两条都取"后果是**整串**"的牌：没有"并使其获得闪击"这类附加子句，池由牌文限定为单位。
同形但带附加子句的 `eagle_day`（"…将其加入战场**并使其获得闪击**。回合结束时，将其返回手牌。"）
**整条不命中**：做了"加入战场"、没做"获得闪击/返回手牌"就是错状态，不做半编译。

## 为什么这一轮选「复制」而不是「弃掉」

"弃掉"类在卡池里**没有一张是闭环的**——每一张都在弃牌之外还有第二个后果：
code_of_bushido（＋消灭）、experimental_flight（＋随机生成）、grand_plans（＋过滤抽牌）、
lesser_of_two_evils（＋抽 2 张）、matsue_regiment（＋获得等同于花费的攻击力）、
overwhelming_force（＋授予攻防）、propaganda（＋3 点总部伤害）、sabotage（＋复制，且是敌方
隐藏手牌，且限定词"单位以"解析不了）。只执行"弃"而不执行第二个后果就是半编译，因此
**整类拒绝**（逐卡见测试）。336th 的"将 1 个复制加入支援阵线"则是**整串后果**、池限定为
单位、落点在牌文里写明，闭环。

## 执行口径（未说明项一律写进返回值，不当作已核实）

  · **入场区＝支援阵线**。`select_hand_into_play` 依据同池对照：air_cover／uss_yorktown／
    line_of_engagement 写"将 N 个'X'加入战场，**若可能，加入前线**"——若默认落点已是前线，
    这句限定没有意义。**复制**那一条牌文本身已写明"加入支援阵线"，无歧义。
  · **不支付部署费**：牌文没有花费字样；同池对照 ki61ii_tony"**花费**友方剩余的 7 个
    指挥点加入战场"显式写出花费。故两条都不扣指挥点。
  · **记录 `deployed_turn`＝当前回合**（按召唤失调口径：无闪击当回合不能移动，见 movement.py）。
    "加入战场"／"加入复制"是否等同"部署"未核实。
  · **不发 `deploy` 事件**：牌文用"加入战场"／"复制"而非"部署"；与
    `effect_lang.add_named_to_support` 及 `effects_generate` 的"加入支援阵线"同口径（直接
    `place`）。是否触发"部署"能力未核实。
  · **复制＝同卡号的全新实例**（基础面板与费用，**不继承**原件的临时修正）；原件留在手牌，
    本层不动它。官方是否继承修正未核实。
  · **支援阵线已满 → 拒绝**：官方未写满员处理，本层不挤掉既有单位、也不改放前线。
  · **非单位 → 拒绝**：两条后果都要"上场"，指令/反制无法执行；运行时逐张判，不改状态。
  · 不入前线、不触发部署、不加成——牌文只写了那一个后果。

## 铁律：没有玩家输入就拒绝

`run` 未拿到 `choice`（或 `chosen`）时返回 `{'ok': False, 'reason': '需要玩家先选择…'}`，
且**一个区都不动**；选择的解析沿用通道层（`build('select_from_hand', …)`），不在本层重写一份
限定词过滤，避免两处口径漂移。

## 择优顺序：本层必须排在通道模板**之前**

本层是**上位形态**（选择＋后果一起做），`effects_hand` 的 3 条通道模板只是下位通道——
所以"后果层排在通道之前"是正确的排序。但 `effect_registry.discover()` 按文件名序 import，
`effects_hand` 排在 `effects_hand_consequence` 之前，`declare_priority()` 只能把本层模板排在
`select_from_hand` **之后**，而通道模板一旦命中就赢，后果层永远轮不到。

两个冻结守卫决定了处置方式：

  · `test_sim_effects_hand.test_no_existing_card_changes_its_chosen_template`：只要本层模板
    命中一张"通道胜出"的牌，该牌的 `without_layer` 就会返回本层模板，判定"抢走既有模板"
    （实测注册一个命中 ilyushin_il2／special_assignment 的模板 → STOLE 非空，测试红）；
    所以本层必须真的赢下这些牌，不能只陪着命中。
  · `test_sim_effect_split` 的等价证明比的是"拆分前规则 vs 注册表规则"，而 legacy 规则里
    **没有**"层与层之间的优先级"这个概念。第二十三批由 Lead 裁定：这类差异是**新增上位层**
    造成的、不是拆分造成的，因此在 Lead 的文件里列为**显式例外并冻结名单**
    （`HEAD_DECLARED_EXCEPTIONS`，且要求胜者确实被 `declare_priority_head` 声明过——
    不是白名单式放行）。本层两条模板各贡献一张（ilyushin_il2／special_assignment、
    336th_guards_naval）；名单每多一张都必须由 Lead 显式确认，本层不自行放宽。

本层因此只用公开入口 `declare_priority_head()`（把名字插到各层声明的最前面、**不动**历史头），
两条模板的相对顺序写在**同一次调用**里；不碰注册表任何私有表。净影响由本层测试逐卡锁住：
**只有这 3 张改用上位模板、其余 1550 张一张不变**；另有"未经头部声明的抢序仍然判红"的负例，
防止例外机制退化成白名单。
"""
import re

from actions import Mutation
from effect_registry import build, declare_priority_head, pattern
from facts import SUPPORT

# 本层两条模板的声明顺序（写在同一次 declare_priority_head 调用里，见文件末尾）
PRIORITY = ('select_hand_into_play', 'select_hand_copy_into_support')

# 后果整句：恰为「将其加入战场」（允许前导"并"与结尾标点；额外子句一律不命中）
_INTO_PLAY_RE = re.compile(r'^将其加入战场\s*。?\s*$')

# 后果整句：恰为「将 1 个复制加入支援阵线」（多张复制的写法本层不接，整条不命中）
_COPY_INTO_SUPPORT_RE = re.compile(r'^将 *1 *个复制加入支援阵线\s*。?\s*$')

# 限定词里的兵种必须是"单位"的子集：两条后果都要"上场"，池里若有非单位即说不清
UNIT_TYPES = ('infantry', 'tank', 'artillery', 'fighter', 'bomber')

CHOICE_ASSUMPTION = ('选择由玩家输入提供（choice＝options 下标，或 chosen＝所选牌实例号）；'
                     '本层不替玩家挑牌、也不随机挑，没有 choice 就拒绝')
INTO_PLAY_ASSUMPTION = ('入场＝直接置入**支援阵线**首个空位（不占前线、不发 deploy 事件、'
                        '记 deployed_turn＝当前回合）；不扣指挥点；"加入战场"是否等同"部署"、'
                        '阵线满员时的官方处理均未核实')
COPY_ASSUMPTION = ('复制＝同卡号的全新实例（基础面板与费用，不继承原件的临时修正）；'
                   '原件留在手牌；复制直接置入**支援阵线**首个空位（不占前线、不发 deploy '
                   '事件、记 deployed_turn＝当前回合）；不扣指挥点；'
                   '复制是否继承修正、是否等同"部署"、阵线满员时的官方处理均未核实')


def _strip_lead(raw):
    """后果原文去掉前导标点与一个"并"（与通道层的切法口径一致）。"""
    text = (raw or '').strip().lstrip('，。；')
    if text.startswith('并'):
        text = text[1:].strip()
    return text


def _unit_only(spec):
    """限定词是否把池限定在单位内（未写限定词＝任意手牌，交给运行时逐张判）。"""
    types = (spec or {}).get('types')
    if not types:
        return True
    return set(types) <= set(UNIT_TYPES)


def _delegate(channel, consequence, actions_, side_, choice, chosen):
    """跑通道层拿到玩家选择，并整理公共返回字段。

    返回 `(base, selected, refuse_reason)`：
      · 拿到合法选择 → `(base, selected, None)`；
      · 没拿到（缺 choice／没有候选／非法选择／缺对局上下文）→ `(base, None, 通道的理由)`；
      · 通道自己执行了后果（不该出现，编译期已排除）→ `(base, None, 说明)`。
    拒绝路径**一个区都不动**，理由原样转述通道层，便于 UI 显示"需要玩家先选择…"。
    """
    result = channel['run'](actions_, side_, choice=choice, chosen=chosen)
    base = {key: value for key, value in result.items() if key not in ('ok', 'reason')}
    base.update({'consequence': consequence, 'consequence_modeled': True,
                 'destination': SUPPORT, 'assumption': CHOICE_ASSUMPTION})
    if result.get('ok'):
        return base, None, '通道模板已自行执行该后果，本层不重复执行（不该出现的状态）'
    if 'selected' not in result:
        return base, None, result.get('reason')
    return base, result['selected'], None


def _pick_unit(actions_, side_, selected, what):
    """按玩家选中的实例号取回手牌里的那张牌；不合格时返回 (None, 拒绝原因)。

    两道检查（都不改状态）：牌必须**还在手牌里**（选择可能已过期），且必须是**单位**
    （两条后果都要"上场"，指令/反制无法执行）。
    """
    gs = actions_.gs
    player = gs.players[side_]
    inst = next((item for item in player.hand if item.inst == selected['inst']), None)
    if inst is None:
        return None, ('所选牌（实例 %r）已离开手牌，无法%s' % (selected['inst'], what))
    if not gs.facts.is_unit(inst.card_id):
        return None, ('牌文要求的是单位，而所选牌“%s”不是单位：拒绝执行' % selected['name'])
    return inst, None


@pattern('select_hand_into_play')
def _select_hand_into_play(actions, side, text, card_id):
    """「选择手中的 1 张单位。将其加入战场。」：拿到玩家选择后**真的置入战场**。

    整条判据都建立在通道层的编译结果上（`build('select_from_hand', …)`）：
      · 通道不命中 → 本层不命中；
      · 通道的后果**已建模**（返回卡组顶／洗入）→ 本层不命中，不抢通道已建模的牌；
      · 后果整句必须是「将其加入战场」→ 带附加子句（"并使其获得闪击"）整条不命中；
      · 池必须被限定为单位（或压根没写限定词，运行时逐张判）→ 否则整条不命中。
    """
    channel = build('select_from_hand', actions, side, text, card_id)
    if channel is None:
        return None
    if channel.get('consequence_modeled'):
        return None                      # 通道已建模（返回卡组顶／洗入）：不归本层
    if channel.get('count') != 1 or not channel.get('requires_choice'):
        return None
    consequence = _strip_lead(channel.get('consequence'))
    if not _INTO_PLAY_RE.match(consequence):
        return None
    spec = channel.get('qualifier_spec') or {}
    if not _unit_only(spec):
        return None

    def run(actions_, side_, target=None, *, choice=None, chosen=None):
        base, selected, refuse = _delegate(channel, consequence, actions_, side_,
                                           choice, chosen)
        if refuse is not None:
            return dict(base, ok=False, reason=refuse)
        gs = actions_.gs
        player = gs.players[side_]
        inst, refuse = _pick_unit(actions_, side_, selected, '加入战场')
        if refuse is not None:
            return dict(base, ok=False, selected=selected, reason=refuse)
        if player.free_slots(SUPPORT) <= 0:
            return dict(base, ok=True, selected=selected, placed=None,
                        not_added=1, reason='支援阵线已满，按 PLAYER-043 不加入')
        player.hand.remove(inst)
        slot = player.place(inst, SUPPORT)
        if slot is None:                 # 理论上不可达（上面刚查过 free_slots）
            player.hand.append(inst)
            return dict(base, ok=False, selected=selected,
                        reason='支援阵线在置入时已满，置入失败')
        inst.deployed_turn = gs.turn     # 召唤失调口径（见模块 docstring）
        actions_.mutations.append(Mutation('select_hand_into_play', inst,
                                           by=side_, zone=SUPPORT, slot=slot))
        gs.log.append(('select_hand_into_play', side_, inst.inst, inst.card_id, slot))
        return dict(base, ok=True, selected=selected, placed=inst.inst, slot=slot,
                    hand_size=len(player.hand),
                    support_units=len(player.units_on_board()),
                    assumption=INTO_PLAY_ASSUMPTION + '；' + CHOICE_ASSUMPTION)

    return {'name': 'select_hand_into_play', 'consequence': consequence,
            'consequence_modeled': True, 'count': 1,
            'qualifier': channel.get('qualifier'),
            'qualifier_spec': dict(spec),
            'run': run, 'requires_target': False, 'requires_choice': True,
            'assumption': CHOICE_ASSUMPTION}


@pattern('select_hand_copy_into_support')
def _select_hand_copy_into_support(actions, side, text, card_id):
    """「选择手中的 1 张花费不大于 3 的单位。将 1 个复制加入支援阵线。」→ 真的造出复制。

    判据与上一条同构（都建在通道层编译结果上），只有"后果整句"不同：
      · 通道不命中／后果已建模／一次选多张 → 不命中；
      · 后果整句必须是「将 1 个复制加入支援阵线」→ 带附加子句、或"将 N 个复制"整条不命中；
      · 池必须被限定为单位（或没写限定词，运行时逐张判）→ 否则整条不命中。

    执行：**原件留在手牌**，另建一个同卡号的全新实例放进支援阵线首个空位。
    """
    channel = build('select_from_hand', actions, side, text, card_id)
    if channel is None:
        return None
    if channel.get('consequence_modeled'):
        return None
    if channel.get('count') != 1 or not channel.get('requires_choice'):
        return None
    consequence = _strip_lead(channel.get('consequence'))
    if not _COPY_INTO_SUPPORT_RE.match(consequence):
        return None
    spec = channel.get('qualifier_spec') or {}
    if not _unit_only(spec):
        return None

    def run(actions_, side_, target=None, *, choice=None, chosen=None):
        base, selected, refuse = _delegate(channel, consequence, actions_, side_,
                                           choice, chosen)
        if refuse is not None:
            return dict(base, ok=False, reason=refuse)
        gs = actions_.gs
        player = gs.players[side_]
        source, refuse = _pick_unit(actions_, side_, selected, '复制')
        if refuse is not None:
            return dict(base, ok=False, selected=selected, reason=refuse)
        if player.free_slots(SUPPORT) <= 0:
            return dict(base, ok=True, selected=selected, copy=None,
                        not_added=1, reason='支援阵线已满，按 PLAYER-043 不加入')
        copy = gs.new_instance(source.card_id, side_, SUPPORT)
        slot = player.place(copy, SUPPORT)
        if slot is None:                 # 理论上不可达（上面刚查过 free_slots）
            return dict(base, ok=False, selected=selected,
                        reason='支援阵线在置入时已满，复制失败')
        copy.deployed_turn = gs.turn     # 召唤失调口径（见模块 docstring）
        actions_.mutations.append(Mutation('select_hand_copy_into_support', copy,
                                           by=side_, source=source.inst,
                                           zone=SUPPORT, slot=slot))
        gs.log.append(('select_hand_copy_into_support', side_, copy.inst,
                       copy.card_id, source.inst, slot))
        return dict(base, ok=True, selected=selected, copy=copy.inst,
                    copy_card_id=copy.card_id, source=source.inst, slot=slot,
                    hand_size=len(player.hand),
                    support_units=len(player.units_on_board()),
                    assumption=COPY_ASSUMPTION + '；' + CHOICE_ASSUMPTION)

    return {'name': 'select_hand_copy_into_support', 'consequence': consequence,
            'consequence_modeled': True, 'count': 1,
            'qualifier': channel.get('qualifier'),
            'qualifier_spec': dict(spec),
            'run': run, 'requires_target': False, 'requires_choice': True,
            'assumption': CHOICE_ASSUMPTION}


def _rank_before_channel(names):
    """把本层的**完整处理器**排到通道模板之前（理由见模块 docstring）。

    只用 Lead 提供的公开入口 `declare_priority_head`：它把名字插到各层声明的最前面
    （历史头之后、`select_from_hand` 之前），幂等，且不碰注册表的任何私有表。
    """
    declare_priority_head(names)


_rank_before_channel(PRIORITY)
