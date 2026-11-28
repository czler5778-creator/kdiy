"""触发时机／阶段族（ITEM-0091 族批）：**触发面已存在**的那些时机形状。

写域：本文件 ＋ `test_sim_trigger_timing_batch.py`；**不改**任何既有文件
（`event_hooks.py`／`turn_flow.py`／`card_rules.py`／`event_program.py`／`condition_slot.py`／
`death_clause.py`／`effect_lang.py`／既有测试／任何 pin）。

## 判定方法（先枚举触发面，再看牌文）

`card_rules.rules_for_variant()` 已注册的 kind：`deploy`／`act`／`action_completed`／
`turn_end`／`repaired`／`returned_to_hand`／`convert`／`cp_slot_gained`／`promoted`／
`leave_board`／`order_played`／`damaged`／`drawn`／`dealt_damage`／`hq_defense_gained`／
`smokescreen_lost`；另有四个**头部正则驱动的通用执行器**（不查模板名、直接
`compile_effect(整张牌文)` 后执行）写在 `event_hooks`／`turn_flow`／`deploy_effects`：

  | 触发面 | 头部（原文） | 执行器 | 传参约定 |
  |---|---|---|---|
  | 被部署 | `部署：` | `deploy_effects.DeployEffectRule` | `player_target` ⇒ 传玩家选的目标；含「若/如果/否则」⇒ fail-closed |
  | 攻击时 | `本单位攻击时，` | `event_hooks.on_unit_attacks` | 自指形状传 `target=attacker` |
  | 攻击后 | `本单位攻击（并存活）后，` | `event_hooks.on_unit_attacked` | 同上 |
  | 攻击并消灭 | `本单位（攻击并）消灭…单位时/后，` | `event_hooks.on_unit_killed` | 默认传 `target=attacker`；声明 `requires_victim` 才传被消灭者 |
  | 移至前线（自指） | `（被）移至前线时，` | `event_hooks.on_unit_moved` | 自指形状传 `target=被移动者` |
  | 移至前线（观察者） | `其他友方单位／敌方单位移至前线时，` | `on_unit_moved_observers` | 仅「将其／使其」传被移动者 |
  | 使用指令（观察者） | `友方／敌方使用（一张）（指令/命令）时/后，` | `on_order_played` | 自指形状传 `target=观察者` |
  | 回合开始（自指/群体） | `（友方/敌方）回合开始时，` | `turn_flow.begin` ⑤ | 自指形状传 `target=本单位` |
  | 回合结束 | `（友方/敌方）回合结束时，` | `turn_flow.end` ⑤→`event_program.plan_turn_end` | `event_program.BODY_SHAPES` 白名单 |
  | 回合结束（模板声明式） | 任意 | `turn_flow.end` ④ | 模板声明 `needs_turn_end_hook`＋`trigger_side` |

⇒ **本层只做"头部已存在、且不受 `若/如果/否则` fail-closed 守卫挡住、效果形状可用既有写点表达"
的形状**。触发面缺失的逐卡清单写在文件末尾「交接」段（交 Lead，本层不改共享文件）。

## 本层模板（4 个，接通 5 张真实牌，改前全部 unmatched）

  · `damage_enemy_hq_on_enemy_order` ← `shibata_regiment`（1 点）／`utsunomiya_regiment`（2 点）
    「敌方使用指令时，对其总部造成 N 点伤害。」走 `order_played` → `on_order_played`
    （`ENEMY_ORDER_RE`），无自指、无目标 ⇒ `run(actions, 观察者方)`；
    「其」＝**打出指令的那一方**（观察者的敌方）⇒ 打对方总部，不是观察者总部。
  · `buff_frontline_all_on_move` ← `342_fsiliers`「移至前线时，使前线所有单位获得 +2 攻击力。」
    走 `on_unit_moved`（非自指 ⇒ 不传目标）。「所有」无阵营词 ⇒ 按 R3 作用于**双方前线**上的单位
    （既有的 `aoe_buff_friendly` 只管友方，形状不同）。
  · `reset_action_quota_on_kill` ← `windhund_division`「本单位攻击并消灭单位后，能再次行动。」
    走 `on_unit_killed`（`KILL_CLAUSE_RE`，`target=attacker`）。「能再次行动」按
    **重置本回合行动额度**（`action_used`／`move_used`／`attack_used`＝0）实现。
  · `damage_unit_and_own_hq_on_deploy` ← `95th_rifle_regiment`
    「部署：对 1 个单位和友方总部造成 1 点伤害。」走 `DeployEffectRule`（`player_target`），
    牌文无「若」⇒ 不触发 fail-closed 守卫。

## 与既有模板的分工（不抢形状）

  · 「敌方指向或攻击本单位时，+N 花费」继续由 `effects_targeting_surcharge` 承担（它的正则要求
    `+N 花费` 结尾，与本层「对其总部造成 N 点伤害」不重叠）。
  · 「本单位对（敌方）总部造成伤害时/后」继续由 `event_hooks._dispatch_hq_damage_clause` 承担。
  · 「敌方每抽 N 张牌」继续由 `event_hooks.TRIGGERS_ON_DRAW` 的具名白名单承担。
  · 亡计（`亡计：`）一律**不碰**：`death_clause.DEATH_TEMPLATE_GUARDS` 是共享白名单，
    新模板不在里面 ⇒ 一律整条拒绝（不在本层写域）。

## 未核实项（逐模板写进返回值的 `assumption`）

  · 触发时点沿用各执行器自己写明的时点（攻击时在伤害结算前、攻击后在伤害与反击之后…），本层不另立时点。
  · `buff_frontline_all_on_move`：R3「所有＝含双方」（`aoe_damage_by_type` 同一口径）；
    实际对局里前线**独占**，所以通常只作用于一方的前线。
  · `reset_action_quota_on_kill`：只重置三个行动额度字段；「每回合一次」类账本（`gs.action_counts`
    等）与其它"本回合已用"标记**未**回滚（官方口径未核实）。
  · `damage_unit_and_own_hq_on_deploy`：「1 个单位」无阵营词 ⇒ 按 R19 任意（玩家选，含友方）；
    「友方总部」＝施放者本方总部（自伤代价）。

## 交接（触发面缺失；本层不改共享文件，逐卡列给 Lead）

**A. 头部/派发点缺一个分支（改动一行到几行，效果形状已可表达）**

  · `pzl_p_7`「敌方单位移至前线时，本单位撤退。」——`on_unit_moved_observers` 的目标绑定只在
    正文以「将其／使其」开头时传 `target=moved`；「本单位撤退」是**自指观察者**，需要把
    `本单位` 也纳入该绑定（`event_hooks.py` 第 585-586 行）。正例断言：敌方单位移至前线 ⇒
    观察者离开战场（回手牌）；无移动 ⇒ 原地不动。
  · `type_95_hago`「双方使用指令时，对其总部造成 1 点伤害。」——`on_order_played` 只有
    `友方/敌方` 两个头；需要「双方使用指令时」分支（并裁定「其」指打出方还是双方总部）。
  · `lightning_strike`「敌方额外抽 1 张牌时，对其总部造成 4 点伤害」——`on_cards_drawn` 是
    **模板名＋牌文子串**白名单（`TRIGGERS_ON_DRAW = {'damage_enemy_hq_on_draw': '敌方每抽'}`）；
    需要 `敌方额外抽` 这一支（`notify_draw(extra=)` 已经带该信号）。
  · `whirlwind`「敌方指向或攻击本单位时，对其总部造成 3 点伤害。」——该头目前**只**被
    `targeting_surcharge`（+N 花费）消费；需要一个新的派发点（`actions.play_order` 的指向分支 ＋
    `combat.attack` 的攻击分支），本层模板可当即承接。
  · `bm13n_us6`「本单位被攻击时，在伤害造成前撤退。」——只有「友方单位被攻击时」观察者头
    （`FRIENDLY_ATTACKED_RE`），没有「本单位被攻击时」自指头。
  · `sniped`「敌方单位攻击时，将其变为 2/2。」——没有"敌方单位攻击"这一侧的头。
  · `kingfisher`「本单位攻击敌方总部后，预报。」——`ATTACK_AFTER_RE` 不收「攻击敌方总部后」；
    且「预报」机制本身未建模。
  · `114th_infantry_regiment`「友方亡计触发两次。」——`dispatch_marker` 已认形状，
    但缺"亡计触发次数翻倍"的消费点。

**B. 效果需要**写入点**（不在触发面，而在结算层）**

  · `panther_d`「本单位攻击时，造成的伤害也会施加到敌方总部。」——攻击时头已存在，但该时点
    拿不到本次伤害量与目标；需要在 `combat` 伤害落定处按标记追加一笔总部伤害。
  · `hudson_mk_iii`「本单位消灭 1 个单位后，具有奋战，直到回合结束。」——缺两件：
    ①「奋战」→ `fury` 的**译名依据**（`keywords.KEYWORD_NAMES` 只有「狂热」）；
    ②「直到回合结束」的词条**到期账本**（`granted_keywords` 目前只由 `inhibit` 清空，永不过期）。
  · `type_89_chiro`「总部获得防御力时，改为受到等量伤害。」——`on_hq_defense_gained` 是**获得之后**
    的观察者且按 `compiled['kind']` 白名单；"改为"要求**回退那次获得**并改为伤害 ⇒ 需要在
    总部加防的唯一写入点做替换钩子。
  · `retaliation`／`royal_ulster_rifles`／`sisu`／`hms_talbot`——友方总部受伤**没有事件**
    （`damage.damage_hq` 只写 log／mutation）；需要派发 `Event('hq_damaged', …)`（带 amount）。
  · `6th_airlanding_brigade`「友方单位造成 1 点对战伤害时，改为造成 3 点。」——"改为"是伤害**替换**，
    需要战斗伤害写入点的前置钩子（`dealt_damage` 是事后派发）。
  · `22nd_marines_vet`「若卡组顶是海军牌，造成双倍伤害。」——需要「卡组顶类别」判定 ＋ 伤害倍率写入点。
  · `35th_rifle_regiment`「若有友方单位被消灭，部署花费为 0，直到回合结束。」——需要**本回合友方被消灭**
    的账本（`gs.dead_by_turn` 已有）＋ 费用光环的回合内开关。
  · `3rd_kure_snlf`「友方洗切友方卡组时，具有 -1 行动花费，直到回合结束。」——没有"洗切"事件。
  · `13e_dragons`「若本回合部署过单位，无法被部署。」／`152e_rgiment`「若友方指挥点槽数小于 6，无法部署。」
    ——是**部署许可**（负向权限），需要部署路径的前置门 ＋「本回合部署过」账本。
  · `raf_mitchell`「若被守护，具有收缴。」——「收缴」在 `keywords.UNRESOLVED`（未核实），且是条件化常驻授予。
  · `mobilization`「抽 2 张单位。回合结束时弃掉。」——「抽 N 张**单位**」筛选抽牌 ＋ 延迟自我弃牌。
  · `repel_the_attack`「使所有敌方单位撤退。若不是最右侧手牌，结束回合。」——群体撤退 ＋
    「结束回合」写入点 ＋ 手牌位置条件（`若` 亦会触发 fail-closed）。

**C. 条件槽（`若/如果/否则` fail-closed 挡住，四张一组的同一类）**

  已实测：`condition_slot.plan_deploy_conditional` 对下列 5 张**全部返回 None** ⇒ 部署执行器 fail-closed：
  `hummel`（若有友方坦克 → 使 1 个敌方单位撤退）、`list_regiment`（若占领前线 → 同上）、
  `4th_brigade_nz`（若手牌<3 → 抽牌直至手牌数为 3）、`14th_brigade_nz`（若从最左侧部署 → 额外指挥点槽）、
  `qf_40mm_mk_iii`（若本回合对敌方总部造成过伤害 → 复制本单位）。
  需要：给 `condition_slot` 补这几个条件（或按 `actions._CONDITION_AWARE_TEMPLATES` 的先例，
  允许**自带条件求值**的模板通过 fail-closed 守卫）。
  同类还有 3 张**回合结束＋条件**：`24th_uan`／`macchi_c_202`／`fw_190_f9`——`turn_flow.end` 的
  ④（模板声明式）与⑤（文本头）**都**先查 `_UNMODELED_COND_RE`，需要同一条"条件感知模板"豁免；
  「本回合没有单位被消灭」可读 `gs.kills_by_turn`、「总部防御力比较」可直接判、
  「敌方没有部署单位」需要本回合部署账本。
  另加 `73rd_infantry_regiment`（部署：触发上个友方回合开始后被消灭的友方亡计）——需要
  "自上个友方回合开始"的死亡账本 ＋ 亡计重放，且 `death_clause` 白名单不放行。

**D. 亡计（`亡计：` 前缀）5 张**：`bryansk_irregulars`／`ilyushin_il10`／`kokuras_sword`／
  `kurume_regiment`／`t3476d`＋`442nd_infantry_regiment`（已接线）。除了效果形状，都必须先过
  `death_clause.DEATH_TEMPLATE_GUARDS`（共享白名单）：分别需要「本回合对本单位造成过伤害的单位」
  反向账本（`gs.damaged_by_turn` 是 source→victims，可反转）、「上一个被消灭的友方陆军」账本、
  「结束回合」写入点、具名抽取＋减费组合。
"""
import re

from actions import Mutation
from effect_registry import declare_priority, pattern
from facts import FRONTLINE, SUPPORT

# 本层模板的择优顺序（＝定义顺序）。正例在加入本层前**全部是 unmatched**（逐卡 pin 在测试里），
# 且与既有模板不共现 ⇒ 声明顺序不影响任何既有牌的选中模板（层声明本就在历史 PRIORITY 之后）。
PRIORITY = ('damage_enemy_hq_on_enemy_order',
            'buff_frontline_all_on_move',
            'reset_action_quota_on_kill',
            'damage_unit_and_own_hq_on_deploy')

declare_priority(PRIORITY)

# 触发从句掩码形态（`effect_lang.mask_trigger_clauses` 把句首从句换成等长 〇）：
# `_matches` 的统一守卫要求**原文与掩码形态都命中**，故每个模板头都写成
# 「写死的原文头 ｜ 〇+，」两支。写死原文头的意义＝叙述形状只认这一种时点。
_MASK = r'|〇+[，,]\s*'

# ① 正例 shibata_regiment「敌方使用指令时，对其总部造成 1 点伤害。」／
#    utsunomiya_regiment「敌方使用指令时，对其总部造成 2 点伤害。」
ENEMY_ORDER_HQ_DAMAGE_RE = re.compile(
    r'^(?:敌方使用(?:一张)?(?:指令|命令)时[，,]\s*' + _MASK + r')'
    r'对其总部造成 *(?P<amount>\d+) *点伤害。?$')
# ② 正例 342_fsiliers「移至前线时，使前线所有单位获得 +2 攻击力。」
FRONTLINE_BUFF_ON_MOVE_RE = re.compile(
    r'^(?:(?:被)?移至前线时[，,]\s*' + _MASK + r')'
    r'使前线所有单位获得 *\+(?P<attack>\d+) *攻击力。?$')
# ③ 正例 windhund_division「本单位攻击并消灭单位后，能再次行动。」
# 只认**单次击杀**读法（「消灭单位」或「消灭 1 个单位」）：`on_unit_killed` 每次攻击只派发一次，
# 写成 N>1 的击杀条件无法验证 ⇒ 拒绝（不假装能验证）。
REACT_ON_KILL_RE = re.compile(
    r'^(?:本单位(?:攻击并)?消灭(?: *1 *个)?(?:敌方)?单位后[，,]\s*' + _MASK + r')'
    r'能再次行动。?$')
# ④ 正例 95th_rifle_regiment「部署：对 1 个单位和友方总部造成 1 点伤害。」
DEPLOY_UNIT_AND_HQ_DAMAGE_RE = re.compile(
    r'^(?:部署：\s*' + _MASK + r')'
    r'对 *(?P<count>\d+) *个单位和(?P<hq>友方|敌方)总部造成 *(?P<amount>\d+) *点伤害。?$')

ASSUMPTION_ORDER_FACE = ('触发面＝`on_order_played`（`order_played` 事件由 `Actions.play_order` 排空）；'
                         '「其」＝**打出指令的那一方**，因此伤害落在观察者的敌方总部，不是观察者总部')
ASSUMPTION_FRONTLINE_ALL = ('「前线所有单位」无阵营词 ⇒ 按 R3「所有＝含友方与敌方」作用于双方前线上的'
                            '单位（与 `aoe_damage_by_type` 同一口径）；实际对局里前线独占，通常只影响一方')
ASSUMPTION_QUOTA = ('「能再次行动」按**重置本回合行动额度**（`action_used`／`move_used`／`attack_used`＝0）'
                    '实现；`gs.action_counts` 等"每回合一次"账本与其它本回合标记**未**回滚（官方口径未核实）')
ASSUMPTION_DEPLOY_TARGET = ('触发面＝`DeployEffectRule`（牌文无「若」⇒ 不触发条件 fail-closed）；'
                            '「1 个单位」无阵营词 ⇒ 按 R19 任意（玩家选，含友方）；'
                            '「友方总部」＝施放者本方总部（自伤代价）')


def _other(side):
    return 'opp' if side == 'self' else 'self'


def _reset_action_quota(inst):
    """把该单位本回合的行动额度清零（`movement.can_act` 读的就是这三个字段）。"""
    inst.action_used = 0
    inst.move_used = 0
    inst.attack_used = 0


# ── ① 敌方使用指令时，对其总部造成 N 点伤害（shibata／utsunomiya）────
@pattern('damage_enemy_hq_on_enemy_order')
def _damage_enemy_hq_on_enemy_order(actions, side, text, card_id):
    """「敌方使用指令时，对其总部造成 N 点伤害。」——观察者形状（无目标）。

    执行器＝`event_hooks.on_order_played`（`ENEMY_ORDER_RE` 已认这个头，且原文/掩码都由
    `_matches` 守卫过），它调 `run(actions, 观察者方)`。「其」＝打出指令的一方。
    """
    match = ENEMY_ORDER_HQ_DAMAGE_RE.match((text or '').strip())
    if match is None:
        return None
    amount = int(match.group('amount'))

    def run(actions_, side_, target=None, **_ignored):
        from damage import damage_hq
        victim = _other(side_)
        actual = damage_hq(actions_, victim, amount, source='敌方使用指令')
        actions_.mutations.append(Mutation('damage_hq', None, side=victim, amount=actual,
                                           requested=amount, trigger='enemy_order_played'))
        return {'ok': True, 'damage': actual, 'damage_requested': amount,
                'hq_side': victim, 'hq_after': actions_.gs.players[victim].hq,
                'assumption': ASSUMPTION_ORDER_FACE,
                'basis': 'order_played 事件（Actions.play_order 广播）'}

    return {'name': 'damage_enemy_hq_on_enemy_order', 'amount': amount, 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION_ORDER_FACE}


# ── ② 移至前线时，使前线所有单位获得 +N 攻击力（342_fsiliers）────────
@pattern('buff_frontline_all_on_move')
def _buff_frontline_all_on_move(actions, side, text, card_id):
    """「（被）移至前线时，使前线所有单位获得 +N 攻击力。」——自指触发、群体效果。

    执行器＝`event_hooks.on_unit_moved`（`MOVE_FRONTLINE_RE`）；该形状**不是**自指
    （正文以「使前线所有单位」开头，不在它的自指白名单里）⇒ 调用时不传目标，故本模板
    不使用 `target`，而是在结算时扫**双方**前线。
    """
    match = FRONTLINE_BUFF_ON_MOVE_RE.match((text or '').strip())
    if match is None:
        return None
    value = int(match.group('attack'))

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        hits = []
        for owner in ('self', 'opp'):
            for inst in list(gs.players[owner].lane(FRONTLINE)):
                if inst is None:
                    continue
                inst.attack_delta += value
                actions_.mutations.append(Mutation('attack_delta', inst, value=value,
                                                   aoe=True, trigger='frontline_move'))
                hits.append(inst.inst)
        gs.log.append(('frontline_buff_on_move', side_, value, sorted(hits)))
        return {'ok': True, 'value': value, 'attack': value, 'hits': sorted(hits),
                'assumption': ASSUMPTION_FRONTLINE_ALL,
                'basis': 'owner_ruling_official（R3：「所有」＝含友方与敌方）'}

    return {'name': 'buff_frontline_all_on_move', 'attack': value, 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION_FRONTLINE_ALL}


# ── ③ 本单位攻击并消灭单位后，能再次行动（windhund_division）────────
@pattern('reset_action_quota_on_kill')
def _reset_action_quota_on_kill(actions, side, text, card_id):
    """「本单位（攻击并）消灭…单位后，能再次行动。」——杀伤触发，重置行动额度。

    执行器＝`event_hooks.on_unit_killed`（`KILL_CLAUSE_RE`）：只在**本次攻击确认目标离场**后调用，
    且默认把**攻击者自己**当 `target` 传入（`requires_victim` 为假）⇒ 本模板需要 `target`。
    """
    match = REACT_ON_KILL_RE.match((text or '').strip())
    if match is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要施放者实例（target=）'}
        if getattr(target, 'zone', None) not in (SUPPORT, FRONTLINE):
            return {'ok': False, 'reason': '施放者不在场上'}
        before = {'action_used': target.action_used, 'move_used': target.move_used,
                  'attack_used': target.attack_used}
        _reset_action_quota(target)
        actions_.mutations.append(Mutation('reset_action_quota', target, before=before))
        actions_.gs.log.append(('reset_action_quota', target.inst, before))
        return {'ok': True, 'target': target.inst, 'before': before,
                'after': {'action_used': target.action_used, 'move_used': target.move_used,
                          'attack_used': target.attack_used},
                'assumption': ASSUMPTION_QUOTA,
                'basis': 'movement.can_act 读 action_used／move_used／attack_used'}

    return {'name': 'reset_action_quota_on_kill', 'run': run, 'requires_target': True,
            # `on_unit_killed` 按 `requires_victim` 决定把**被消灭者**还是**攻击者自己**当 target；
            # 本模板要的是攻击者 ⇒ 显式声明 False（不传被消灭者）。
            'requires_victim': False, 'assumption': ASSUMPTION_QUOTA}


# ── ④ 部署：对 1 个单位和友方总部造成 N 点伤害（95th_rifle_regiment）──
@pattern('damage_unit_and_own_hq_on_deploy')
def _damage_unit_and_own_hq_on_deploy(actions, side, text, card_id):
    """「部署：对 1 个单位和〈友方|敌方〉总部造成 N 点伤害。」

    执行器＝`deploy_effects.DeployEffectRule`（`部署：` 头，牌文无「若」）：声明 `player_target`
    才会把玩家选的目标传进来（与 `match_session` 的部署选靶一致）。
    """
    match = DEPLOY_UNIT_AND_HQ_DAMAGE_RE.match((text or '').strip())
    if match is None:
        return None
    if int(match.group('count')) != 1:
        return None                        # 「对 N 个单位」的复数选靶未建模
    amount = int(match.group('amount'))
    hq_word = match.group('hq')

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        if getattr(target, 'zone', None) not in (SUPPORT, FRONTLINE):
            return {'ok': False, 'reason': '目标不在场上'}
        from damage import damage_hq, damage_unit
        dealt = damage_unit(actions_, target, amount, source='效果伤害')
        hq_side = side_ if hq_word == '友方' else _other(side_)
        hq_dealt = damage_hq(actions_, hq_side, amount, source='效果伤害')
        return {'ok': True, 'target': target.inst, 'damage': dealt,
                'damage_requested': amount, 'hq_side': hq_side, 'hq_damage': hq_dealt,
                'hq_word': hq_word, 'assumption': ASSUMPTION_DEPLOY_TARGET,
                'basis': 'owner_ruling_official R19（无阵营词 ⇒ 任意）'}

    return {'name': 'damage_unit_and_own_hq_on_deploy', 'amount': amount, 'hq_word': hq_word,
            'run': run, 'requires_target': True, 'player_target': True,
            'assumption': ASSUMPTION_DEPLOY_TARGET}
