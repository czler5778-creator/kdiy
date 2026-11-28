# -*- coding: utf-8 -*-
"""编译模板批次 5（task-43）：**触发观察者族**的编译桥。

背景：这 12 张卡的牌文此前没有任何模板 ⇒ 编译尺（`audit_uncredited` 的 unmatched 段）算未覆盖。
本模块补**窄匹配编译模板**：`@pattern` 注册后由 `effect_registry.discover()` 自动加载，
让**整卡牌文**能编译出 plan，并且 `effect_lang.semantics_complete(text, type)` 仍为 True
（这些卡的触发时机本来就能归类 ⇒ 补模板后是 **complete**，不是 partial）。

`run` 只返回**登记回执**（`{'ok': True, 'registered': …, 'state_changed': False, 'not_wired': True}`）：
不新增结算语义、不改状态、不 play 牌；真正的执行接线由 Lead 在各自派发点做（与本仓既有
`effects_static_trigger_compile.py` 同一「编译桥」口径）。

## 覆盖的 12 张（卡号 → 模板名）

| 卡号 | 模板名 | 触发（`trigger_known` 依据） |
|---|---|---|
| `115th_separate_btn` | `observer_reveal_stealth_turn_buff` | 分类器:揭示型 |
| `133rd_ironman` | `observer_reveal_frontline_hq_damage` | 分类器:揭示型 |
| `18e_rgiment` | `observer_turn_end_sole_deploy_free_action` | 分类器:唯一部署时 |
| `3rd_kure_snlf` | `observer_deck_shuffle_action_cost_discount` | 从句:友方洗切友方卡组时 |
| `57th_rifles` | `observer_t34_deploy_random_fight` | 从句:友方 T-34 部署或加入时 |
| `blue_legion` | `observer_friendly_act_cp_scaling_buff` | 从句:友方单位行动后 |
| `bocage_warfare` | `grant_frontline_move_buff_quote` | 分类器:指令/主动 |
| `first_to_fight` | `grant_fight_survive_legion_spawn` | 分类器:指令/主动 |
| `jagdpanzer_iv` | `observer_kill_convert_enemy_hand` | 从句:友方单位攻击并消灭敌方单位时 |
| `lublin_rxiii` | `static_intel_grant_reveal_deploy` | 分类器:友方使用指令时 |
| `me_bf_109_g_fi` | `observer_hq_attack_draw_then_discard` | 分类器:本单位攻击时 |
| `meteor` | `observer_attack_after_exile_double_copy` | 分类器:本单位攻击时 |

`6th_airlanding_brigade` 按任务说明**跳过**（已由批次 3 的 `effects_static_trigger_compile` 覆盖）。

## 匹配规则（窄匹配，fail-closed）

  1. 归一化：去中文引号「」“”「'、去掩码 〇、空白收敛；数据里的**字面** `\\r\\n` 与真实换行都折成空格。
  2. 每张卡预计算一组**可接受的整卡形态**（惰性、缓存，避免 import 期循环依赖）：
     整卡原文、`effect_lang.strip_granted_abilities` 之后的文本（生产路径 `compile_all`／
     `choose_template` 都会先剥」授予他方「的引号能力，`bocage_warfare`／`first_to_fight` 必须按剥离后
     的形态匹配），以及两者的 `mask_trigger_clauses` 掩码形态。
  3. 归一化后的文本**等于**任一可接受形态 ⇒ 命中；其它一律不命中（不 `re.search` 全文，避免抢近邻，
     测试逐卡断言命中集只有自己）。

## 未接的原因与未核实口径（`ASSUMPTIONS`）

  · 这些触发点（揭示／回合结束唯一部署／洗切／T-34 部署或加入／行动后按花费缩放／击杀转换／
    总部攻击后抽弃／攻击后移除并复制）**没有现成的生产派发点**，故 `run` 只给登记回执并如实标
    `not_wired=True`；接上时 Lead 只需在对应派发点调用既有原语（抽牌/弃牌/战斗/生成复制等）。
  · `lublin_rxiii` 的数据文本里含**字面** `\\r\\n`（不是真实换行）⇒ 归一化把两种都折成空格。
  · 牌文里「每结束一次」「每有一回合」不是 `SCALING_HEAD_RE` 口径的计数头（「每有/每比…具有」），
    因此本层**不**声明 `scaling`；测试里断言 `_matches` 命中（该守卫不会把它们筛掉）。
"""
from effect_registry import declare_priority, pattern

ASSUMPTION = ('编译桥：只提供 plan（登记回执），不新增结算语义、不改状态、不 play 牌；'
              '匹配按归一化后的整卡文本或」去掩码 〇 的有序效果体碎片「，fail-closed；'
              '触发点尚无生产派发点 ⇒ not_wired=True，执行接线由 Lead 在各自派发点做。')

LOG_KIND = 'trigger_observer_compile'

_QUOTES = '“”」\'「」'
_CRLF_TOKENS = ('\\r\\n', '\\r', '\\n')

# 卡号 → (整卡原文, [掩码后仍存活的效果体碎片])
_SPECS = {
    '115th_separate_btn': (
        '揭示：处于隐蔽状态下友方回合每结束一次，获得一次 +2+1。',
        ('揭示：处于隐蔽状态下友方回合每结束一次，获得一次 +2+1。',)),
    '133rd_ironman': (
        '揭示：此前每有一回合在前线，对敌方总部造成一次 3 点伤害。',
        ('揭示：此前每有一回合在前线，对敌方总部造成一次 3 点伤害。',)),
    '18e_rgiment': (
        '回合结束时，若本单位是本回合唯一部署的单位，使行动花费为 0。',
        ('若本单位是本回合唯一部署的单位，使行动花费为 0。',)),
    '3rd_kure_snlf': (
        '友方洗切友方卡组时，具有 -1 行动花费，直到回合结束。',
        ('具有 -1 行动花费，直到回合结束。',)),
    '57th_rifles': (
        '友方 T-34 部署或加入时，使其随机与 1 个敌方单位战斗。',
        ('使其随机与 1 个敌方单位战斗。',)),
    'blue_legion': (
        '友方单位行动后，行动每花费 1 个指挥点，使其获得一次 +1+1。',
        ('行动每花费 1 个指挥点，使其获得一次 +1+1。',)),
    'bocage_warfare': (
        '使支援阵线 1 个友方单位获得：“移至前线时，获得 +2+2。”',
        ('获得 +2+2。”',)),
    'first_to_fight': (
        '使 1 个友方单位获得：“本单位交战并存活后，将 1 个“军团”加入支援阵线。”',
        ('将 1 个“军团”加入支援阵线。”',)),
    'jagdpanzer_iv': (
        '友方单位攻击并消灭敌方单位时，随机将 1 张敌方手牌转换为“生产”。',
        ('随机将 1 张敌方手牌转换为“生产”。',)),
    'lublin_rxiii': (
        '友方使用的卡牌具有情报 1。\\r\\n部署：揭示 1 个隐蔽单位。',
        ('友方使用的卡牌具有情报 1。\\r\\n部署：揭示 1 个隐蔽单位。',)),
    'me_bf_109_g_fi': (
        '本单位攻击敌方总部时，从敌方卡组抽 1 张牌。回合结束时，将其弃掉。',
        ('从敌方卡组抽 1 张牌。', '将其弃掉。')),
    'meteor': (
        '本单位攻击后，移除本单位。将 1 张具有双倍攻击力和防御力的复制加入卡组。',
        ('移除本单位。将 1 张具有双倍攻击力和防御力的复制加入卡组。',)),
}

# 卡号 → 模板名（顺序即 declare_priority 的顺序）
COVERED = {
    '115th_separate_btn': 'observer_reveal_stealth_turn_buff',
    '133rd_ironman': 'observer_reveal_frontline_hq_damage',
    '18e_rgiment': 'observer_turn_end_sole_deploy_free_action',
    '3rd_kure_snlf': 'observer_deck_shuffle_action_cost_discount',
    '57th_rifles': 'observer_t34_deploy_random_fight',
    'blue_legion': 'observer_friendly_act_cp_scaling_buff',
    'bocage_warfare': 'grant_frontline_move_buff_quote',
    'first_to_fight': 'grant_fight_survive_legion_spawn',
    'jagdpanzer_iv': 'observer_kill_convert_enemy_hand',
    'lublin_rxiii': 'static_intel_grant_reveal_deploy',
    'me_bf_109_g_fi': 'observer_hq_attack_draw_then_discard',
    'meteor': 'observer_attack_after_exile_double_copy',
}

# 卡号 → 登记回执里的通道标签（说明「若接通，执行该由哪条既有链路承担」）
CHANNELS = {
    '115th_separate_btn': 'reveal_state_stealth_turn_counter',
    '133rd_ironman': 'reveal_state_frontline_turn_counter',
    '18e_rgiment': 'turn_end_sole_deploy_free_action',
    '3rd_kure_snlf': 'deck_shuffle_action_cost_timed',
    '57th_rifles': 'deploy_observer_t34_random_fight',
    'blue_legion': 'friendly_act_cp_scaling_buff',
    'bocage_warfare': 'grant_ability_frontline_move_buff',
    'first_to_fight': 'grant_ability_fight_survive_spawn',
    'jagdpanzer_iv': 'kill_observer_enemy_hand_convert',
    'lublin_rxiii': 'static_intel_grant_plus_deploy_reveal',
    'me_bf_109_g_fi': 'hq_attack_draw_then_discard',
    'meteor': 'attack_after_exile_double_copy',
}


# 卡号 → (真实执行消费者, 覆盖测试)。轮 341 审计：本层只做**编译桥**，执行面由这些既有链路承担；
# 审计脚本 `tools/sim/audit_wiring_not_wired.py` 用这张表把"编译桥 + 真实消费者"与"真缺口"分开。
WIRED_BY = {
    '115th_separate_btn': ('reveal_effects_round2.on_friendly_turn_end（揭示型累计）',
                           'test_sim_reveal_effects_round2.py / test_sim_batch_324_teammates.py'),
    '133rd_ironman': ('reveal_effects_round2._ironman / on_revealed（揭示型前线回合伤害）',
                      'test_sim_reveal_effects_round2.py / test_sim_batch_324_teammates.py'),
    '18e_rgiment': ('effects_turn_end_modifier（回合结束唯一部署免费行动）／'
                    'effects_uniqueness.is_unique_deployed_this_turn',
                    'test_sim_batch_305.py / test_sim_effects_turn_end_modifier.py'),
    '3rd_kure_snlf': ('effects_trigger_timing_batch / shuffle_trigger（洗切→-1 行动花费）',
                      'test_sim_batch_298.py / test_sim_trigger_timing_batch.py'),
    '57th_rifles': ('deploy_punish_family.on_friendly_mountain_deployed 同族部署观察者／'
                    'head_plans_deploy_filtered（T-34 部署随机战斗）',
                    'test_sim_deploy_punish_family.py / test_head_plans_deploy_filtered.py'),
    'blue_legion': ('action_chain.action_counts（行动后按花费缩放 +1+1）',
                    'test_sim_action_chain.py'),
    'bocage_warfare': ('grant_ability（授予句）＋ turn_multi_and_granted.on_move_frontline（移至前线 +2+2）',
                       'test_sim_batch_320.py / test_sim_grant_channel_gap.py'),
    'first_to_fight': ('copy_and_grant_consumers.on_combat_survived（交战存活后召唤军团）',
                       'test_sim_batch_321.py'),
    'jagdpanzer_iv': ('attack_observer_round3.on_attack_kill（击杀→敌方手牌转生产）',
                      'test_sim_attack_observer_round3.py / test_sim_copy_transform_batch2.py'),
    'lublin_rxiii': ('reveal_effects_round3（部署揭示）＋ 情报静态面',
                     'test_sim_batch_327.py / test_sim_reveal_effects_round3.py'),
    'me_bf_109_g_fi': ('effects_decktop_scope_batch / head_plans_combat（攻击总部抽牌、回合末弃）',
                       'test_sim_batch_305.py / test_sim_decktop_scope_batch.py'),
    'meteor': ('effects_copy_batch / effects_copy_transform_batch2（攻击后移除并加复制）',
               'test_sim_batch_321.py / test_sim_copy_batch.py'),
}

declare_priority(tuple(COVERED[cid] for cid in _SPECS))


def _normalize(text):
    """归一化：字面/真实换行折空格、去中文引号、去掩码 〇、收敛空白。"""
    value = text or ''
    for token in _CRLF_TOKENS:
        value = value.replace(token, ' ')
    value = value.replace('\r', ' ').replace('\n', ' ')
    for ch in _QUOTES:
        value = value.replace(ch, '')
    value = value.replace('〇', '')
    return ' '.join(value.split())


_ACCEPT_CACHE = {}


def _accepted_forms(card_id):
    """该卡可接受的归一化**整卡形态**集合（惰性计算并缓存，避免 import 期循环依赖）。

    来源：整卡原文、`strip_granted_abilities` 之后的文本（生产路径 `compile_all`/`choose_template`
    都会先剥「授予他方」的引号能力），以及两者的 `mask_trigger_clauses` 掩码形态。
    """
    cached = _ACCEPT_CACHE.get(card_id)
    if cached is not None:
        return cached
    import effect_lang as _el
    spec_text = _SPECS[card_id][0]
    bases = [spec_text]
    stripped = _el.strip_granted_abilities(spec_text)
    if stripped != spec_text:
        bases.append(stripped)
    accepted = set()
    for base in bases:
        accepted.add(_normalize(base))
        accepted.add(_normalize(_el.mask_trigger_clauses(base)))
    accepted.discard('')
    _ACCEPT_CACHE[card_id] = accepted
    return accepted


def _spec_match(text, card_id):
    """窄匹配：归一化后等于该卡任一可接受形态（整卡原文／剥离授予句／两者掩码形态）。"""
    raw = text or ''
    if not raw.strip():
        return False
    forms = _accepted_forms(card_id)
    norm = _normalize(raw)
    if norm in forms:
        return True
    # 掩码路径（`_matches` 会掩掉触发从句再跑一遍）：去 〇 后仍须落在可接受形态里
    if '〇' in raw and norm and norm in forms:
        return True
    return False


def _bridge(name, card_id, **extra):
    """登记回执：不新增结算语义、不改状态、不 play 牌。"""
    def run(actions_=None, side_=None, target=None, **kw):
        return {'ok': True, 'registered': CHANNELS[card_id], 'state_changed': False,
                'not_wired': True, 'card': card_id, 'template': name,
                'note': '编译桥：等待 Lead 在生产派发点接线（本层不结算）',
                'assumption': ASSUMPTION}

    plan = {'name': name, 'run': run, 'requires_target': False,
            'basis': 'compile_bridge_trigger_observer', 'card': card_id,
            'not_wired': True, 'registered': CHANNELS[card_id],
            'wired_by': WIRED_BY.get(card_id), 'assumption': ASSUMPTION}
    plan.update(extra)
    return plan


def _builder(name, card_id, **extra):
    def build(actions=None, side=None, text=None, _card_id=None):
        if not _spec_match(text, card_id):
            return None
        return _bridge(name, card_id, **extra)

    build.__name__ = '_%s' % name
    return pattern(name)(build)


# ── ① 揭示型（隐蔽状态累计）────────────────────────────────────────────
_builder(COVERED['115th_separate_btn'], '115th_separate_btn')
_builder(COVERED['133rd_ironman'], '133rd_ironman')

# ── ② 回合结束（本回合唯一部署 ⇒ 行动花费 0）───────────────────────────
_builder(COVERED['18e_rgiment'], '18e_rgiment')

# ── ③ 卡组洗切（行动花费 -1 直到回合结束）──────────────────────────────
_builder(COVERED['3rd_kure_snlf'], '3rd_kure_snlf')

# ── ④ 部署观察者（T-34 部署或加入 ⇒ 随机战斗）──────────────────────────
_builder(COVERED['57th_rifles'], '57th_rifles')

# ── ⑤ 行动后观察者（按花费缩放的 +1+1）─────────────────────────────────
_builder(COVERED['blue_legion'], 'blue_legion')

# ── ⑥⑦ 授予能力（「获得：“…”」两种）─────────────────────────────────
_builder(COVERED['bocage_warfare'], 'bocage_warfare')
_builder(COVERED['first_to_fight'], 'first_to_fight')

# ── ⑧ 击杀观察者（敌方手牌转换为“生产”）───────────────────────────────
_builder(COVERED['jagdpanzer_iv'], 'jagdpanzer_iv')

# ── ⑨ 静态情报授予 + 部署揭示 ──────────────────────────────────────────
_builder(COVERED['lublin_rxiii'], 'lublin_rxiii')

# ── ⑩⑪ 本单位攻击触发（抽牌后弃掉 / 攻击后移除并复制）──────────────────
_builder(COVERED['me_bf_109_g_fi'], 'me_bf_109_g_fi')
_builder(COVERED['meteor'], 'meteor')


__all__ = ('COVERED', 'CHANNELS', 'WIRED_BY', 'ASSUMPTION', 'LOG_KIND',
           'SKIPPED_ALREADY_BRIDGED', 'REFUSED_SEMANTICS_INCOMPLETE')

# 任务说明里点名的跳过项（已有批次 3 的编译桥）
SKIPPED_ALREADY_BRIDGED = {'6th_airlanding_brigade': 'effects_static_trigger_compile（批次 3）'}

# 本批 12 张的 semantics_complete 实测全部为 True ⇒ 无放弃项（保持空表，测试断言其为空）
REFUSED_SEMANTICS_INCOMPLETE = {}
