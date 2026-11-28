"""效果覆盖回执（ITEM-0091 第六/七/十八批）：把"牌文可编译"的数字与逐模板命中**落成可重跑证据**。

跑：python -X utf8 tools/sim/receipt_effect_coverage.py --write

回执里同时记录：
  · 上一批的诚实基线（硬编码常量，便于对照，不随代码漂移）；
  · 本批新增模板的逐条命中（卡名＋牌文），供人工复核有没有误命中；
  · **明确拒绝**的牌文（说不清的限定词、延迟机制、授予他方的能力），拒绝也要可核对；
  · 第七批起还记录**统一触发从句守卫**的读数（守卫本身让指标变严，必须留痕）；
  · 第十八批记录**抽牌主体守卫**的读数：`敌方抽 N 张牌` 曾被 draw 命中并按本方抽牌
    执行（从亡计子句守卫里发现的既有缺陷），修好后指标变严，必须留痕而不是只报净变化。
"""
import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts  # noqa: E402
import effect_lang  # noqa: E402
import effect_registry  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]

# 上一批（第二十批做完后的诚实读数）——硬编码以便对照；**不得随代码漂移而改**。
PREVIOUS = {'templates': 80, 'cards_with_text': 1553, 'complete': 1006, 'partial': 71,
            'unmatched': 476, 'covered': 1077, 'complete_rate': 0.6478}

# **指标变严的记账**：本批有些改动会让 complete **下降**，那是修对了而不是退回。
# 每一条都必须写明原因、数量与可重跑证据；对不上的下降视为未解释的回归（自检会失败）。
STRICTNESS_RECORDS = (
    {'cause': 'attack_delta 群/光环范围守卫（第二十一批）',
     'complete_delta': -21,
     'detail': '44 张不再被该模板误编译：16 张由正确模板接手（temporary_buff 等），'
               '28 张如实退回未命中——"所有友方X具有 +N 攻击力"原被编译成"给一个目标 +N"，语义是错的',
     'evidence': 'tools/sim/test_sim_effects_aura.py::'
                 'test_group_attack_aura_is_not_claimed_by_single_target_template'},
    {'cause': 'cannot_attack_hq「忽略/取消限制」反向守卫（第二十二批）',
     'complete_delta': -2,
     'detail': 'nara_regiment「所有友方单位忽略“无法攻击敌方总部”。」与 new_doctrine'
               '「使 1 个单位忽略“无法攻击敌方总部”。」不再被编译成"自己不能打总部"，'
               '如实退回未命中（unmatched +2）；真正的自我限制（4 张 + fw_200_condor）不受影响',
     'evidence': 'tools/sim/test_sim_effect_lang.py::test_ignore_restriction_is_not_cannot_attack_hq'},
    {'cause': '随机友方增益执行器接通（轮 141，W-02）',
     'complete_delta': 1,
     'detail': 'island_hopping 的恢复条件已达成：effects_random_friendly_buff.plan_inner 识别'
               '「随机使 1 个友方单位获得 +2+2」，plan_hq_grant 对阈值内层返回 body_plan，'
               'damage.damage_hq 触发时由执行器从持有方场上随机选靶并给 +2/+2'
               '（空场零改动、同种子可复现）。该卡从如实拒绝恢复为已接线（complete +1）。',
     'evidence': 'tools/sim/test_sim_hq_random_buff.py'},
    {'cause': '授予通道运行时核对（轮 121，W-02）',
     'complete_delta': -1,
     'detail': '`island_hopping`「使敌方总部获得：每回合累计伤害≥3 时，随机使 1 个友方单位获得 +2+2」'
               '被 `plan_hq_grant` 认账为"已接线（授予）"，但内层「随机使 1 个友方单位获得 +2+2」'
               '被 `self_buff` 半编译且**需要选靶**，阈值触发路径没有目标槽 ⇒ 运行时零效果（空头）。'
               '轮 121 收紧 `plan_hq_grant`：内层 requires_target／属 SINGLE_TARGET_TEMPLATES 一律拒绝，'
               '该卡如实退回未命中（complete −1、unmatched +1）；恢复条件＝"随机友方增益执行器"接好。',
     'evidence': 'tools/sim/test_sim_grant_channel_19.py::'
                 'test_hq_grant_refuses_target_requiring_inner'},
    {'cause': '整组增益筛选词扩展＋self_buff 窄守卫（第二十三批）',
     'complete_delta': -8,
     'detail': '`aoe_buff_friendly` 支持"（所有|其他|全体）友方<阵营/兵种>获得 +A+B"后，'
               '28 张整组加成由**单体** self_buff 改走正确的群组模板；但筛选词解析不了的'
               '（引号卡名"轻步兵"、非法国、受伤、苏联空军、隐蔽/钳击/老兵等能力词）'
               '被窄守卫拒绝，8 张如实退回未命中——原先它们被编译成"给一个目标 +A+B"',
     'evidence': 'tools/sim/test_sim_effect_lang.py::test_group_buff_filter_is_owned_by_group_template'},
    {'cause': '群体作用域单点守卫（第五十六批＋第五十八批扩展，主线"先接线"前置修正）',
     'complete_delta': -8,
     'detail': '`effect_lang` 择优入口加单点守卫：文本形如"使（所有|其他|全体|每个）…"或'
               '"使[友敌]方…"（无"1 个"限定）时，**单体模板**（attack_delta／self_buff／'
               'temporary_buff／defense_delta）不再承接。6 张因此由"编译命中但**结算对象错**"'
               '退回未命中：4th_alabama／burning_sun／echelon（群体增益被 temporary_buff/self_buff 接走）、'
               'rally（群体增益部分被移除，其余 draw 保留）、101st_bezhitsa（群体攻击力部分被移除，'
               '其余 lose_cp 保留）；另有 out_of_the_sun／infantry_regiment_56 的**错误部分**被移除但'
               '其余句仍编译，故不计入 complete 下降。'
               '第五十八批扩展：`grant_keyword`（requires_target=True）与 `action_cost_delta`（**行为上单体**：'
               '无目标即拒「该效果需要自身实例」，与其 requires_target=False 的声明不一致）纳入名单——'
               '`yak_9_pl`「使友方流亡单位具有闪击」退回未命中，`panzer_iiif` 的群体关键词授予被移除、'
               '其正确部分（使其他友方坦克获得 +1+1）由 `aoe_buff_friendly` 接手；'
               '`out_of_the_sun`「使所有友方空军获得 -1 行动花费」不再被 self 型模板错接，退回未命中。'
               '这是修对了，不是退回。',
     'evidence': 'tools/sim/test_sim_effects_turn_end_modifier.py::'
                 'test_group_form_is_not_taken_by_a_single_target_template'},
)

# 第二十批：把**卡类型**接进触发判定——指令（order）打出即结算，句内无时序标记时
# 触发本来就是已知的。此前拿不到卡类型，把这类句子的第二句一律判成"触发未知"，
# 于是 partial 里有 146 张其实是指令。这不是放宽口径，是把一直存在的事实接进来。
ORDER_TIMING_MARKERS = ('回合开始时', '回合结束时', '下个', '直到', '每回合')

# 第六批模板（保留，便于对照上一轮的命中量）
BATCH6_TEMPLATES = ('destroy_by_filter', 'destroy_self', 'destroy_all_filtered',
                    'bounce_to_hand', 'put_on_deck_top', 'suppress_all_typed',
                    'suppress_with_adjacent', 'inhibit_unit', 'hand_cost_delta',
                    'set_cost_zero', 'immunity', 'adjacent_damage', 'damage_own_hq',
                    'damage_any_hq', 'reset_attack_power', 'set_attack_equal_defense',
                    'damage_multiplier_vs', 'damage_bonus_vs')

# 第七批模板
BATCH7_TEMPLATES = ('suppress_target', 'retreat_target', 'defense_delta',
                    'aoe_defense_friendly', 'damage_scaled_unit', 'aoe_damage_zone',
                    'aoe_both_hq')

# 第十八批模板（由真实亡计牌文驱动，也被 death_clause 的亡计白名单使用）
BATCH18_TEMPLATES = ('draw_named', 'grant_cp_slot')

# 第十八批的抽牌主体守卫：这些牌此前被 draw 按**施放者自己**抽牌错编译，现在退回未命中
# （前 6 张主体是"敌方/对方"；后 5 张是独立审查 P2-2 补出的同类：其所有者／玩家／同句"双方"）
DRAW_SUBJECT_GUARD_CARDS = ('125th_rifle_regiment', '388th_independent', '4th_guards_rifles',
                            'bt7_1937_vet', 'kv1_1941', 'me_bf_109_g_fi',
                            'honorable_death', 'colonial_dreams', 'pact_of_steel',
                            'take_liberty', 'overcast')

# 正向对照：这些合法本方抽牌**必须仍然编译**（守卫不得过宽）
DRAW_SELF_CONTROL_TEXTS = ('抽 1 张牌。', '友方抽 1 张牌。', '消灭 1 个敌方单位，抽 1 张牌。',
                           '部署：抽 2 张牌。')

# 本批**故意不编译**的句式（连同理由与期望结果），拒绝清单本身也要能被核对
REFUSED = (
    # 第 25 轮：原样本是「消灭 1 个精英单位。」（理由＝卡池无"精英"字段）。所有者 2026-10-08 裁定
    # R21「精英就是卡牌稀有度的精英」后，卡池 `rarity == 'Elite'` 即可判定 ⇒ 该句**合法地可编译**
    # （已从拒绝清单移出，行为由 `test_sim_field_filter_words` 正向覆盖）。这里换成**仍拒绝**的同类样本。
    # 第 26 轮：所有者给出「特种」名单后该句已可编译 ⇒ 反例换成仍是**构筑级属性**的「主国」
    ('消灭 1 个主国单位。', '「主国」是构筑级属性而非卡牌字段，卡级筛选词无法判定', None),
    # 第 28 轮：移除族已按所有者裁定 R27／R28 接线（单目标、永久或延迟返回），
    # 原样本「移除 1 个敌方单位。」**合法地可编译** ⇒ 换成仍未建模的群体移除。
    ('移除所有单位。', '群体移除（多目标）尚未建模，只实现了单目标移除', None),
    # goal 第 25 批：`随机消灭 1 个<筛选>单位` 已由 `destroy_random_filtered` 接线（goal 第 12 批）
    # ⇒ 换成仍未被建模的**随机多目标**句（实测 None）。
    ('随机消灭 2 个防御力不小于 5 的敌方单位。', '随机多目标＋限定条件组合未建模', None),
    # goal 第 25 批：位置条件句已由相邻族批接线（`effects_adjacent_batch.destroy_adjacent_to_units`，
    # 含「相邻数为 2 才消灭／线端与隔空位拒绝」的正反用例）⇒ 从「如实拒绝」清单移出。
    ('消灭 1 个与 3 个单位相邻的敌方单位。', '相邻数判据只有 2 的实测用例', None),
    ('本单位消灭 1 个敌方单位时，使友方总部获得 +2 防御力。',
     '触发从句不是效果（只应编译出这张牌自己的效果）', 'hq_defense'),
    ('使所有友方单位获得：“亡计：抽 1 张牌。”', '授予他方的能力不是这张牌的效果', None),
    # goal 第 26 批：卡组范围修饰已由 `zone_modifier_batch` 接线（族批，含真实状态变化与
    # 同种子回放测试）⇒ 换成仍未建模的**卡组顶单张**修饰句（实测 None）。
    ('使卡组顶 3 张牌的花费 -1。', '卡组顶单张修饰未建模', None),
    ('使 1 个“军团”获得 +6 防御力。', '引号卡名过滤器未建模（不猜它指哪张卡）', None),
    ('使手中所有单位获得 +2 防御力。', '手牌范围未建模', None),
    ('敌方额外抽 1 张牌时，对其总部造成 4 点伤害。',
     '触发从句守卫：该牌只有触发从句命中，应回到"未命中"', None),
    ('使所有友方步兵和总部获得 +3 防御力。',
     '混合对象（单位＋总部）：单位部分不编译，总部那半由 hq_defense 承担', 'hq_defense'),
    # ITEM-0004：此句已由 draw_opponent 独立承接；draw 模板仍不得抢接。
    ('从敌方卡组抽 1 张牌。', '从敌方卡组抽牌未建模，不得按本方抽牌编译', None),
    ('若从手中最左侧部署，额外获得 1 个指挥点槽。', '条件句不得按无条件授予编译', None),
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--audit-limit', type=int, default=200)
    args = parser.parse_args()

    facts = CardFacts()
    coverage = effect_lang.coverage_multi(facts)
    rows = []
    for name in BATCH6_TEMPLATES + BATCH7_TEMPLATES + BATCH18_TEMPLATES:
        matched = []
        for cid in facts.catalog.cards:
            text = facts.get(cid).get('effect') or ''
            if not text.strip():
                continue
            if any(item['name'] == name for item in effect_lang.compile_all(text)):
                matched.append({'card': facts.get(cid)['name'], 'text': text})
        rows.append({'template': name, 'cards': len(matched),
                     'matched': matched[:args.audit_limit]})

    refusal_rows = []
    for text, why, expected in REFUSED:
        compiled = effect_lang.compile_effect(text)
        got = compiled['name'] if compiled else None
        refusal_rows.append({'text': text, 'reason': why, 'expected': expected,
                             'compiled': got, 'ok': got == expected})

    choices = []
    for cid in facts.catalog.cards:
        text = facts.get(cid).get('effect') or ''
        if '抉择' not in text:
            continue
        compiled = effect_lang.compile_effect(text)
        choices.append({'card_id': cid, 'card': facts.get(cid)['name'], 'text': text,
                        'supported': bool(compiled['branches']),
                        'branches': compiled['branches'],
                        'refusal': compiled.get('partial_reason'),
                        'requires_choice': compiled['requires_choice']})

    # 统一守卫的读数：多少张牌**因为命中的是触发从句**而被剔除
    builders = {name: builder for name, builder in effect_lang.PATTERNS}
    guard_dropped = []
    for cid in facts.catalog.cards:
        text = effect_lang.strip_granted_abilities(facts.get(cid).get('effect') or '')
        if not text.strip():
            continue
        masked = effect_lang.mask_trigger_clauses(text)
        if masked == text:
            continue
        for name, builder in builders.items():
            if builder(None, None, text, None) and builder(None, None, masked, None) is None:
                guard_dropped.append({'card': facts.get(cid)['name'], 'template': name,
                                      'text': text})

    # 抽牌主体守卫的读数：把守卫临时关掉再算一遍，量化"指标因此变严了多少"
    draw_texts = {cid: (facts.get(cid).get('effect') or '') for cid in DRAW_SUBJECT_GUARD_CARDS}
    with_guard = {cid: 'draw' in [item['name'] for item in effect_lang.compile_all(text)]
                  for cid, text in draw_texts.items()}
    real_subject_check = effect_lang._draw_subject_is_other
    try:
        effect_lang._draw_subject_is_other = lambda *a, **k: False
        without_guard = effect_lang.coverage_multi(facts)
        without_guard_draw = {cid: effect_lang._draw(None, None, text, None) is not None
                              for cid, text in draw_texts.items()}
    finally:
        effect_lang._draw_subject_is_other = real_subject_check
    draw_guard_cards = [
        {'card_id': cid, 'card': facts.get(cid)['name'], 'text': text,
         'draw_with_guard': with_guard[cid], 'draw_without_guard': without_guard_draw[cid],
         'other_templates_now': [n['name'] for n in effect_lang.compile_all(text)
                                 if n['name'] != 'draw']}
        for cid, text in draw_texts.items()]
    draw_self_control = {text: (effect_lang._draw(None, None, text, None) is not None)
                         for text in DRAW_SELF_CONTROL_TEXTS}

    # 触发标签目录 vs 白名单：**分类器可能返回的每一个标签**都必须被裁定过（可失败的自检）
    from effects_catalog import CONTENT_TRIGGERS, TRIGGERS
    catalogue_labels = {label for table in (TRIGGERS, CONTENT_TRIGGERS)
                        for _, label in table}
    uncovered_labels = sorted(catalogue_labels - set(effect_lang.CLASSIFIED_TRIGGERS))
    trigger_catalogue_covered = not uncovered_labels

    # 指令触发口径的自检读数：句内**有时序标记**的指令必须仍然判"触发未知"，
    # 否则就是把"打出即结算"放宽到了延迟效果上。
    from effects_catalog import classify_trigger
    timing_marked_orders = []
    for cid in facts.catalog.cards:
        row = facts.get(cid)
        text = row.get('effect') or ''
        if row.get('type') != 'order' or not text.strip():
            continue
        marked = []
        for sentence in effect_lang._sentences(text):
            label = classify_trigger(sentence)
            if label in effect_lang.CLASSIFIED_TRIGGERS and label not in ('其它（长句条件）', '其它'):
                continue
            if effect_lang.extract_trigger_clause(sentence):
                continue
            if effect_lang._starts_with_timing_marker(sentence):
                marked.append(sentence)
        if marked:
            timing_marked_orders.append({
                'card_id': cid, 'card': row['name'], 'marked_sentences': marked,
                'semantics_complete_with_order': effect_lang.semantics_complete(text, 'order')})

    receipt = {
        'item': 'ITEM-0091',
        'batch': 21,
        'scope': '第二十一批：牌文编译读数与逐牌动作实现分开；**不等于"全卡已实现"**；'
                 '执行仍需逐牌补触发与结算规则',
        'previous': PREVIOUS,
        'strictness_records': [dict(row) for row in STRICTNESS_RECORDS],
        'current': {k: v for k, v in coverage.items() if k != 'by_template'},
        'delta': {'complete': coverage['complete'] - PREVIOUS['complete'],
                  'partial': coverage['partial'] - PREVIOUS['partial'],
                  'unmatched': coverage['unmatched'] - PREVIOUS['unmatched'],
                  'templates': len(effect_lang.PATTERNS) - PREVIOUS['templates'],
                  'gap': ((coverage['unmatched'] + coverage['partial'])
                          - (PREVIOUS['unmatched'] + PREVIOUS['partial']))},
        'templates_total': len(effect_lang.PATTERNS),
        'by_template': coverage['by_template'],
        'batch6_templates': rows[:len(BATCH6_TEMPLATES)],
        'batch7_templates': rows[len(BATCH6_TEMPLATES):len(BATCH6_TEMPLATES) + len(BATCH7_TEMPLATES)],
        'batch18_templates': rows[len(BATCH6_TEMPLATES) + len(BATCH7_TEMPLATES):],
        'refusals': refusal_rows,
        'choice_semantics': {
            'supported': sum(row['supported'] for row in choices),
            'refused': sum(not row['supported'] for row in choices),
            'cards': choices,
            'execution_receipt': 'artifacts/sim/session-choices.json',
            'registered_scope': '18张指令已接入无单位场景的机器会话；36条分支轨迹与重放',
            'not_wired': ['场上单位的指令使用连锁触发',
                      # 轮 344/345（W-19/W-20）：合法 39 张卡组初始化（deckbuilder）与起手换牌（Deck.mulligan / from_deck）已实现，移出。

                          '29张剩余抉择完整分支', '完整模式适用性及官方客户端对照'],
            'coverage_change_reason': '未实现抉择禁止单模板执行并移回 unmatched；不以覆盖单调增长代替正确性',
        },
        'trigger_clause_guard': {
            'note': '统一守卫：句首触发／条件从句掩码后，模板仍须命中才算"效果命中"',
            'dropped_matches': guard_dropped,
            'dropped_count': len(guard_dropped),
        },
        'draw_subject_guard': {
            'note': '第十八批：`敌方抽 N 张牌` 曾被 draw 按**施放者自己**抽牌执行（抽错人）；'
                    '主体写成敌方/对方/双方/其所有者/玩家，或同一句里"双方"作主语时，'
                    '一律拒绝编译，指标因此变严（独立审查 P2-2 补出后 5 张同类）',
            'without_guard': {k: without_guard[k] for k in ('complete', 'partial', 'unmatched')},
            'with_guard': {k: coverage[k] for k in ('complete', 'partial', 'unmatched')},
            'strictness': {'complete': without_guard['complete'] - coverage['complete'],
                           'unmatched': coverage['unmatched'] - without_guard['unmatched']},
            'affected_cards': draw_guard_cards,
            'self_draw_positive_control': draw_self_control,
        },
        'batch18_execution_fixes': {
            'shuffle_into_deck_actually_shuffles': '独立审查 P2-1：此前 append 到牌库末尾'
                '（Deck.draw 从表头取牌）＝放到牌库底且不洗切，紧随其后的抽牌永远碰不到；'
                '现改为加入后用本局 seed 洗切整副牌库，并在返回值写 assumption',
            'named_card_ambiguity_assumption': '独立审查 P3-2：卡池存在同名不同卡'
                '（如"T-34 1942"＝t34_1942 与 t34_1942_b），具名生成／洗入取卡池迭代第一张，'
                '现写进返回值 assumption',
            'choice_branch_none_guard': '独立审查 P3-4：抉择分支构造器返回 None 时'
                '不再对 None 调 .items()（整条抉择退回未建模），避免回执以 traceback 结束',
        },
        'template_registry': {
            'note': '拆分后新增模板写在各自的 effects_*.py，注册表按文件名自动发现；'
                    '择优顺序＝历史 PRIORITY(头) ＋ 各层 declare_priority ＋ 注册顺序。'
                    '拆分未改变任何一张牌选中的模板，由 tools/sim/test_sim_effect_split.py '
                    '对全池 1553 张逐卡做"旧规则 vs 注册表规则"等价证明。',
            'discovered_modules': effect_registry.state()['discovered_modules'],
            'priority_extra': effect_registry.state()['priority_extra'],
            'templates_in_registry': len(effect_registry.PATTERNS),
        },
        'trigger_catalogue': {
            'note': '第二十一批：触发标签目录（effects_catalog.CONTENT_TRIGGERS）与白名单'
                    '（effect_lang.CLASSIFIED_TRIGGERS）对齐。此前目录里有 10 个标签存在却'
                    '不被接受（纯疏漏），逐标签实测合计只影响 5 张（伤害修正型 +4、'
                    '攻击力条件型 +1，其余 8 个当前 0 影响），故按目录统一补齐；'
                    '并由本回执的 trigger_catalogue_is_covered 守住"目录新增标签必须显式裁定"。',
            'catalogue_labels': sorted(catalogue_labels),
            'uncovered_labels': uncovered_labels,
        },
        'order_trigger_basis': {
            'note': '指令（order）的触发就是"被打出"：**句首**无时序标记时触发本来就是已知的。'
                    '此前 trigger_known 拿不到卡类型，把这类句子一律判成"触发未知"，'
                    '于是 partial 里有 146 张其实是指令。现在由调用方传入卡类型。'
                    '第三十三批把判定**收紧到句首**：原来只要句内出现标记就判未知，'
                    '误伤了"…加入支援阵线，**直到已满**，使其获得闪击"（填充条件）与'
                    '"将其压制，**直到回合结束**"（效果持续时间）这类句子——标记修饰的是**效果**，'
                    '不是触发。真延迟仍看句首（"**下个回合**，敌方失去 2 个指挥点。" 保持未知）。'
                    '实测：4 张句中标记的指令转 complete、4 张句首标记的仍 partial。'
                    '逐卡证据：artifacts/sim/batch20-order-trigger-delta.json（卡类型接入）'
                    '＋ artifacts/sim/batch33-delta.json（句首收紧）。',
            'timing_markers': list(ORDER_TIMING_MARKERS),
            'leading_marker_rule': '只看句首（effect_lang._starts_with_timing_marker）',
            'trigger_by_order_play': coverage.get('trigger_by_order_play', 0),
            'timing_marked_orders_still_partial': timing_marked_orders,
        },
        'verification': {
            'suites': 'python -X utf8 tools/sim/test_sim_effect_lang.py',
            'gates': 'python -X utf8 tools/mechanics/gates.py',
        },
    }
    receipt['checks'] = {
        'population_conserved': coverage['complete'] + coverage['partial'] + coverage['unmatched'] == coverage['cards_with_text'],
        'choices_explicit_and_honest': all(row['requires_choice'] and
            (effect_lang.semantics_complete(row['text']) == row['supported']) for row in choices),
        'refusals_all_honest': all(row['ok'] for row in refusal_rows),
        'guard_only_drops_trigger_hits': all(
            row['template'] in ('promote', 'heal_or_repair', 'destroy_target', 'draw',
                                'lose_cp', 'grant_keyword', 'allow_any', 'grant_cp_slot')
            for row in guard_dropped),
        'draw_guard_only_drops_other_subject': all(
            row['draw_without_guard'] and not row['draw_with_guard']
            for row in draw_guard_cards),
        'draw_guard_keeps_legal_self_draw': all(draw_self_control.values()),
        # 第二十一批起本条改为"变严必须有账"：本批修了语义错位，complete 是**故意下降**的，
        # 旧断言"complete 不得低于上一批"在本批已不适用（会在有账的情况下误报失败）。
        'any_drop_is_explained_by_strictness_records': (
            PREVIOUS['complete'] - coverage['complete']
            <= sum(-row['complete_delta'] for row in STRICTNESS_RECORDS)),
        'strictness_records_have_evidence': all(
            row.get('cause') and row.get('detail') and row.get('evidence')
            and row['complete_delta'] <= 0 for row in STRICTNESS_RECORDS),
        # 第二十一批：目录里存在的触发标签必须都被白名单裁定过，
        # 否则"分类器认得出、指标不认"的疏漏会再次发生（这次就是这么发现的）。
        'trigger_catalogue_is_covered': trigger_catalogue_covered,
        'timing_marked_orders_stay_trigger_unknown': all(
            row['semantics_complete_with_order'] is False for row in timing_marked_orders),
        'order_play_basis_is_counted': coverage.get('trigger_by_order_play', 0) > 0,
        'complete_decomposes_by_source': (
            coverage['trigger_by_classifier'] + coverage['trigger_by_clause']
            + coverage.get('trigger_by_order_play', 0) == coverage['complete']),
    }
    print('上一批：complete=%d partial=%d unmatched=%d 模板=%d'
          % (PREVIOUS['complete'], PREVIOUS['partial'], PREVIOUS['unmatched'],
             PREVIOUS['templates']))
    print('本  批：complete=%d partial=%d unmatched=%d 模板=%d（complete_rate=%.4f）'
          % (coverage['complete'], coverage['partial'], coverage['unmatched'],
             len(effect_lang.PATTERNS), coverage['complete_rate']))
    print('缺口（未命中＋仅效果）：%d → %d' % (
        PREVIOUS['unmatched'] + PREVIOUS['partial'],
        coverage['unmatched'] + coverage['partial']))
    for row in rows:
        print('  %-28s 命中 %d 张' % (row['template'], row['cards']))
    print('守卫剔除的"触发从句命中"：%d 处' % len(guard_dropped))
    for row in guard_dropped:
        print('    %-20s %s' % (row['card'], row['template']))
    guard = receipt['draw_subject_guard']
    print('抽牌主体守卫（指标变严）：complete %d→%d，unmatched %d→%d'
          % (guard['without_guard']['complete'], guard['with_guard']['complete'],
             guard['without_guard']['unmatched'], guard['with_guard']['unmatched']))
    for row in guard['affected_cards']:
        print('    %-20s %s' % (row['card'], row['text'].replace('\r', '').replace('\n', ' / ')))
    print('自检：', json.dumps(receipt['checks'], ensure_ascii=False))
    if not all(receipt['checks'].values()):
        print('自检失败：分母不守恒，或拒绝清单/触发守卫/抽牌主体守卫不符合预期')
        return 1
    if args.write:
        target = ROOT / 'artifacts/sim/effect-coverage.json'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
        print('已写', target)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
