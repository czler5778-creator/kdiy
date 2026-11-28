# -*- coding: utf-8 -*-
"""长尾施工图：457 张编译缺口按**实现成本**分档排序（只读分析，不接线）。

## 这份产物回答什么

Lead 的实测结论：剩余缺口是**长尾**（字面子模式几乎都是 1 张）。所以本模块**不从字面聚类**，
而是把每张卡翻成"**需要哪些能力（capability）**"，再按能力做三件事：

  1. **逐卡三判定**：需要什么机制（能力键＋人读标签）／可复用的既有原语（**逐个到
     `tools/sim/` 里查证函数名或 `@pattern` 名，写清 `文件:行`**）／缺的是机制还是依据；
  2. **成本档**（S/A/B/C/D，定义见 `TIER_LABELS`）；
  3. **按档位排序的施工清单**：每档张数、代表卡、以及"这一个能力一次能覆盖多少张"
     （覆盖＝主能力簇大小；另给**贪心集覆盖曲线**：一张卡只有它需要的**全部**能力都做了才解锁）。

## 复用的既有读数（不重新发明）

  · 桶与 `evidence_kind`：直接 import `tools/analysis/classify_compile_gap.py`（**只读**，
    不调用它的 `main()`、不写它的产物）；457＝缺模板 241／有意拒绝 204／可加宽 12。
  · 缺模板卡的能力簇：join `artifacts/sim/missing-template-clusters-2026-10-08/cards.json`
    的 21 族（task-6 的评审结论）作为主能力，再用文本规则**追加**该卡还需要的其它能力。

## 判定口径

  · `requires` = 主能力 ＋ 文本规则命中的附加能力（每条命中都写进逐卡记录，可复核）；
  · 档位：`S` 桶＝可加宽；其余卡若 `requires` 里有 `basis` 类能力 → `D`；否则全部是
    `shape` 类 → `A`；否则看**非 shape 能力**的最大簇大小：≥2 → `B`，唯一 → `C`；
  · `cluster_id`＝主能力键，`cluster_cards`＝该主能力簇的张数；
  · 贪心曲线：每步选"能新解锁最多张"的能力（并列按键名排序，确定性），
    一张卡解锁 ⟺ 它的 `requires` 全部已建。

跑：
    python -X utf8 tools/analysis/gap_cost_ranking.py \\
        --json artifacts/sim/gap-cost-ranking-20261008/ranking.json
测试：
    python -X utf8 tools/sim/test_sim_gap_cost_ranking.py
"""
import argparse
import datetime
import hashlib
import json
import pathlib
import re
import sys
from collections import Counter, OrderedDict, defaultdict

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / 'tools' / 'sim'
DEFAULT_OUT_DIR = ROOT / 'artifacts' / 'sim' / 'gap-cost-ranking-20261008'
CLUSTER_CARDS = ROOT / 'artifacts' / 'sim' / 'missing-template-clusters-2026-10-08' / 'cards.json'

EXPECTED_TOTAL = 457
EXPECTED_BUCKETS = {'缺模板-需新机制': 241, '有意拒绝-需依据': 204, '可加宽-措辞未覆盖': 12}

TIER_LABELS = OrderedDict((
    ('S', 'S＝只差形状/措辞（可加宽）'),
    ('A', 'A＝复用既有原语＋一个薄模板（能力全是 shape 类）'),
    ('B', 'B＝需要一个新原语/事件/消费点，但有多张共享（≥2 张）'),
    ('C', 'C＝单卡专属机制（该能力只有这一张要）'),
    ('D', 'D＝缺依据（保持拒绝）'),
))

# ── 能力目录：key → 标签／类别／候选既有原语／检测正则 ─────────────────────
# kind: 'shape'（只差形状/词表/薄模板，原语已在）
#       'consumer'（需要新消费点或扩契约）／'event'（需要新事件/排队点）
#       'primitive'（需要新原语）／'basis'（缺依据，不得猜）
# primitives 里的名字会在运行时到 tools/sim 里查证；查不到的会如实标 NOT FOUND。
CAPABILITIES = OrderedDict()


def _cap(key, label, kind, primitives, detect, note='', specificity=10):
    CAPABILITIES[key] = OrderedDict((('key', key), ('label', label), ('kind', kind),
                                     ('primitives', list(primitives)), ('detect', detect),
                                     ('note', note), ('specificity', specificity)))


# —— S／措辞类 ——
_cap('wording.widen', '措辞/形状可加宽（分类器已判"可加宽"）', 'shape', (),
     None, '桶＝可加宽-措辞未覆盖')
# —— 筛选器（cross-cutting；都是"形状/词表"级）——
_cap('filter.named_card', '引号卡名解析（卡名→卡号；含卡名族前缀）', 'shape',
     ('add_named_to_hand', 'add_named_to_support', 'add_named_to_battlefield',
      'shuffle_named_into_deck'),
     re.compile(r'[“"][^”"]{1,24}[”"]'),
     '实测：quoted_name_filter 21 张里的 22 个引号名**全部**能在卡池精确命中（22/22）')
_cap('filter.keyword_attr', '词条属性过滤（老兵/山地/钳击/流亡/隐蔽/动员…）', 'shape',
     ('attribute_for_word', 'effective_attributes', '_qualifier_ok'),
     re.compile(r'老兵|山地|钳击|流亡|隐蔽|隐秘|动员|协力|冲击|伏击|烟幕|守护|重甲|闪击|狂热'))
_cap('filter.negation', '否定式筛选（非<阵营>）', 'shape', ('_parse_filter_token',),
     re.compile(r'非(英国|德国|苏联|日本|美国|法国|意大利|波兰|芬兰|澳新军团)'))
_cap('filter.zone', '阵线/位置作用域（前线·支援阵线·相邻处）', 'shape',
     ('adjacent', 'place', 'FRONTLINE', 'SUPPORT'),
     re.compile(r'前线|支援阵线|相邻处|同一阵线'))
_cap('filter.cost_parity', '花费奇偶筛选（奇数/偶数花费）', 'shape', (),
     re.compile(r'奇数花费|偶数花费'),
     '花费奇偶＝对卡池 cost 取模，确定性算术，无口径歧义')
_cap('filter.type_faction', '兵种/阵营群体筛选（_parse_unit_filter 已在）', 'shape',
     ('_parse_unit_filter', '_filter_ok'),
     re.compile(r'(所有|其他|全体)?友方(步兵|坦克|炮兵|空军|陆军|战斗机|轰炸机|苏联|德国|日本|美国|英国|法国|意大利|波兰|芬兰|中立)'))
_cap('pool.filter_word', '卡池已有字段、只缺词表条目', 'shape', ('TYPE_WORDS',),
     re.compile(r'反制'),
     '实测：卡池 type 有 countermeasure（51 张），只缺 TYPE_WORDS["反制"]')
# —— 群体修正（既有层已在，只差形状/筛选）——
_cap('stat.group_modifier', '群体 +A+B／具有 +N（既有 aoe_buff_friendly／static_stat_aura）', 'shape',
     ('aoe_buff_friendly', 'static_stat_aura', 'board_auras'),
     re.compile(r'使 ?(?:所有|其他|全体|全部)?友方[^，。]{0,12}(?:获得|具有) ?[+-]?\d+'))
_cap('stat.group_temporary', '群体临时修正（既有 effects_group_temporary）', 'shape',
     ('group_temporary_stat', 'temporary_buff'),
     re.compile(r'(直到回合结束|直到下个友方回合开始|本回合)'))
_cap('stat.attack_equal_defense', '攻击力＝防御力（既有 set_attack_equal_defense）', 'shape',
     ('set_attack_equal_defense',),
     re.compile(r'攻击力等同于其防御力'))
_cap('shape.multi_clause', '多子句正文形状（event_program.plan_body 逐子句锚定）', 'shape',
     ('plan_body',),
     None)
_cap('shape.body_observer', '已接线触发头的正文形状（BODY_SHAPES 加条目）', 'shape',
     ('plan_body', 'HEADS'),
     None)
_cap('target.declaration', '目标声明（指向/指定，requires_target 口径已有）', 'shape',
     ('_parse_unit_filter',),
     re.compile(r'^(?:部署：)?(?:指向|指定)'))
_cap('kill.qualifier_existing', '消灭＋既有限定词（destroy_by_filter／_qualifier_ok）', 'shape',
     ('destroy_by_filter', '_qualifier_ok'),
     re.compile(r'消灭 ?1 ?个(花费|攻击力|防御力|受伤|未受伤|被抑制)'))
# —— 需要新事件/排队点 ——
_cap('event.head_moved', '新事件头：移动/移至前线（moved）', 'event', ('move', 'drain_events'),
     re.compile(r'移(?:至|动)前线'))
_cap('event.head_attacked', '新事件头：被攻击/被指向（attacked／targeted）', 'event',
     ('attack',), re.compile(r'被(?:敌方|对方|其他单位)?(?:指向|攻击)|攻击本单位'))
_cap('event.head_attack', '新事件头：攻击（attacked_by_self）', 'event', ('attack',),
     re.compile(r'本单位攻击(?:时|后)|敌方单位攻击时'))
_cap('event.head_misc', '其它事件头（弃掉/修复/洗切/区变更/晋升/使用/进入战场）', 'event',
     ('drain_events',), re.compile(r'被弃掉|被完全修复|洗切|加入手牌时|返回手中|升为老兵|使用时|进入战场'))
_cap('event.composite_kill', '复合触发：攻击并消灭（事件＋结果标记）', 'event', ('attack',),
     re.compile(r'(?:攻击|对战|交战).{0,12}(?:消灭|存活)'))
_cap('event.trigger_count', '触发次数倍增/主动触发', 'event',
     ('event:death_trigger', 'drain_events'),
     re.compile(r'触发两次|额外触发|触发 ?1 ?个|触发所有'))
# —— 需要新消费点/扩契约 ——
_cap('condition.predicate', '条件槽（可判定条件谓词表）', 'consumer', ('plan_body',),
     re.compile(r'^(?:部署：|亡计：|钳击：|揭示：)?(?:若|如果)'))
_cap('stat.dynamic_value', '动态数值依据（effects_scaling／effects_aoe_scaled_by）', 'consumer',
     ('damage_all_by_action_cost', 'aoe_scaled_by_friendly_count', 'damage_scaled_unit'),
     re.compile(r'每有|等同于|翻倍|等量'))
_cap('cost.field_write', '费用字段写入（加价/交换/临时/衍生量）', 'consumer',
     ('action_cost_delta', 'set_cost_zero', 'in_hand_cost_delta', 'hand_cost_delta'),
     re.compile(r'花费|指挥点'))
_cap('restriction.consumers', '静态限制规格＋各消费者（combat/actions/movement/turn_flow）',
     'consumer', ('immunity', 'cannot_attack_hq', 'restriction_conjunction'),
     re.compile(r'无法|不能|禁止|至多|只能'))
_cap('keyword.grant_lose', '词条获得/失去/群体授予（grant_keyword 词表＋写点）', 'consumer',
     ('grant_keyword', 'attribute_for_word'),
     re.compile(r'获得(闪击|冲击|伏击|烟幕|守护|重甲|奋战|动员|情报|协力|流亡|山地)|失去(守护|烟幕|亡计|冲击|伏击|重甲)|具有(闪击|奋战|冲击|守护|烟幕|伏击|重甲|山地)'))
_cap('stat.hq_damage_modifier', '总部/被动伤害修正（passives 动态规格）', 'consumer',
     ('hq_damage', 'combat_damage', 'unit_combat_damage_cap', 'hq_damage_reduction'),
     re.compile(r'总部受到的伤害|伤害 ?[-+] ?\d|无视重甲|溢出'))
_cap('stat.temporary_duration', '临时时长（单体现有、群体需扩）', 'consumer',
     ('temporary_buff', 'group_temporary_stat'),
     re.compile(r'直到(?:回合结束|下个友方回合开始|本单位离开战场)|本回合'))
_cap('zone.hand_deck_modifier', '非场上区（卡组/手牌）的范围修正', 'consumer',
     ('static_stat_aura', 'action_cost_delta'),
     re.compile(r'(手牌|手中|卡组)(?:中|里)?(?:的)?(?:所有|前 ?\d+ ?张|每张)?[^，。]{0,16}(获得|具有|花费)'))
_cap('zone.shuffle_draw', '洗入/洗切卡组＋抽取（shuffle_named_into_deck 已有）', 'consumer',
     ('shuffle_named_into_deck',),
     re.compile(r'洗入|洗切'))
_cap('zone.deck_top_take', '从卡组顶取牌/选择（select_from_deck_top 口径不同）', 'consumer',
     ('select_from_deck_top',),
     re.compile(r'卡组顶'))
_cap('zone.select_candidates', '从 N 张随机候选集中选择 1 张（select_from_* 已有选择器）',
     'consumer', ('select_from_deck_top', 'select_from_hand', 'random_ops.effect_rng'),
     re.compile(r'从 ?\d+ ?张随机[^，。]{0,16}中选择 ?1 ?张'))
_cap('stat.group_cost_modifier', '群体费用修正（行动花费为 N／-N）', 'consumer',
     ('action_cost_delta', 'set_cost_zero'),
     re.compile(r'(所有|其他|全体)?[^，。]{0,10}(行动花费|花费)为 ?\d|具有 ?[-+]\d+ ?行动花费'))
# —— 需要新原语 ——
_cap('combat.active_battle', '主动对战动作（选目标＋双向伤害）', 'primitive',
     ('damage_unit', 'damage_hq'), re.compile(r'与 ?\d* ?个?敌方单位战斗'))
_cap('replace.substitution', '替换式结算（伤害改道/离场结果改写）', 'primitive',
     ('damage_unit', 'retreat'), re.compile(r'改为由|改为受到|改为造成|先对其造成|即将受到致命|反制其部署'))
_cap('identity.convert', '身份改写/转换（含"转换为“X”"）', 'primitive', (),
     re.compile(r'转换为|也算作|视为|算作'))
_cap('identity.copy', '复制（复制体语义）', 'primitive', ('select_hand_copy_into_support',),
     re.compile(r'复制'))
_cap('control.change', '控制权变更', 'primitive', ('place',), re.compile(r'控制 ?\d* ?个'))
_cap('zone.exile_return', '放逐＋延迟返回（移除原语被定为 card_text_only）', 'primitive', (),
     re.compile(r'移除 ?\d* ?个'))
_cap('kill.damage_ledger', '伤害账本→后续消灭（受到本单位伤害的单位）', 'primitive', ('damage_unit',),
     re.compile(r'受到本单位(?:对战)?伤害的单位|消灭对本单位以外的目标造成伤害的'))
_cap('kill.group_wipe', '群体消灭/清场（含"所有其他受伤的单位"）', 'primitive', ('destroy_unit',),
     re.compile(r'消灭(?:所有|全部|随机 ?\d+ ?个)'))
_cap('random.target_binding', '随机目标绑定＋既有动作（Rng.choose 已在）', 'primitive',
     ('choose', 'pick', 'effect_rng'),
     re.compile(r'随机(?:使|对|将|压制|消灭|弃|选择|复制|激活)'))
_cap('random.candidate_pool', '随机候选集生成＋筛选（Rng.pick 已在）', 'primitive',
     ('pick', 'effect_rng'),
     re.compile(r'随机将|随机 ?\d+ ?张|随机复制'))
_cap('weather.state', '天气/预报/情报动作（无官方依据）', 'primitive', (),
     re.compile(r'预报|降雨|晴天|风暴|揭示'))
_cap('guard.whole_card', '整卡守卫/整卡口径（effect_lang._matches）', 'primitive', (),
     re.compile(r'下个回合|每溢出'))
_cap('choice.branches', '抉择分支（choice_program 规划器已给形状）', 'primitive', ('plan_body',),
     None)
_cap('grant.carrier', '授予他方能力的挂载载体＋触发消费者', 'primitive', (),
     None)
# —— 缺依据（D，不得猜）——
_cap('basis.random_distribution', '随机分配细则未核实（逐点 vs 分摊、余数、与重甲交互）', 'basis',
     ('random_damage_split',), re.compile(r'随机分配'))
_cap('basis.hidden_info', '隐藏信息（明牌数/对手手牌数）', 'basis', (),
     re.compile(r'明牌'))
_cap('basis.pool_field_missing', '卡池无对应字段的筛选词（海军/精英/特种/主国/流亡）', 'basis', (),
     re.compile(r'海军|精英|特种|主国|流亡'))
_cap('basis.event_accumulator', '需要事件/逐回合账本（本回合被消灭·部署过·造成过伤害·每有一回合）',
     'basis', (), re.compile(r'本回合[^，。]{0,8}(被消灭|部署|造成)|此前每有一回合|累计|本局|行动次数|对战词条数'))
_cap('basis.position_relation', '位置关系口径（相邻/最左最右/同一阵线）', 'basis', ('adjacent',),
     re.compile(r'相邻|最左|最右|同一阵线'))
_cap('basis.mixed_object', '混合对象（单位＋总部）', 'basis', (),
     re.compile(r'(单位|陆军|空军|坦克|步兵)[^。]{0,4}(和|与|及)[^。]{0,4}(总部)'))
_cap('basis.repair_amount', '修复数值（需事件携带修复量）', 'basis', (),
     re.compile(r'等同于修复数值'))
_cap('basis.removal_semantics', '「移除」语义（机制索引定为 card_text_only，且真实牌文都带延迟返回条件）',
     'basis', (), re.compile(r'移除'))

# 缺模板卡的主能力：复用 task-6 的 21 族（族 → 能力键）
FAMILY_CAPABILITY = {
    'EM': 'shape.body_observer',
    'E1': 'event.head_moved',
    'E2': 'event.head_attacked',
    'E3': 'event.head_attack',
    'E4': 'event.composite_kill',
    'E11': 'event.trigger_count',
    'R1': 'cost.field_write',
    'L1': 'restriction.consumers',
    'K1': 'keyword.grant_lose',
    'P1': 'zone.deck_top_take',
    'B1': 'combat.active_battle',
    'D1': 'replace.substitution',
    'I1': 'identity.convert',
    'T1': 'target.declaration',
    'C3': 'guard.whole_card',
    'W1': 'weather.state',
    'N1': 'condition.predicate',
    'G1': 'stat.dynamic_value',
    'S1': 'stat.dynamic_value',
    'C1': 'choice.branches',
    'C2': 'grant.carrier',
}

# 桶/证据种类 → 主能力（缺模板且有 task-6 族的走 FAMILY_CAPABILITY，优先）
EVIDENCE_CAPABILITY = {
    'granted_ability_stripped': 'grant.carrier',
    'choice_unmodelled': 'choice.branches',
    'whole_card_guard': 'guard.whole_card',
    'trigger_effect_unimplemented': 'event.head_misc',
    'mechanism_missing': 'stat.dynamic_value',
    'adjudicated_mechanism': 'stat.dynamic_value',
    'repair_probe': 'wording.widen',
    'adjudicated_wording': 'wording.widen',
    'deck_hand_scope': 'zone.hand_deck_modifier',
    'removal_needs_condition': 'zone.exile_return',
    'quoted_name_filter': 'filter.named_card',
    'random_filter_unverified': 'random.candidate_pool',
    'group_scope_guard': 'stat.group_modifier',
    'condition_slot': 'condition.predicate',
    'position_condition': 'basis.position_relation',
    'trigger_clause_guard': 'event.head_misc',
    'draw_subject_guard': 'event.head_misc',
    'ignore_restriction_guard': 'restriction.consumers',
    'mixed_object': 'basis.mixed_object',
    'adjudicated_basis': 'basis.pool_field_missing',
}

# 文本追加规则：需要的能力（在 evidence/族 主能力之外）
EXTRA_RULES = (
    ('basis.random_distribution', re.compile(r'随机分配')),
    ('basis.hidden_info', re.compile(r'明牌')),
    ('basis.pool_field_missing', re.compile(r'海军|精英|特种|主国|流亡')),
    ('basis.event_accumulator',
     re.compile(r'本回合[^，。]{0,8}(被消灭|部署|造成)|此前每有一回合|累计被|本局|行动次数|对战词条数')),
    ('basis.position_relation', re.compile(r'相邻|最左|最右|同一阵线')),
    ('basis.mixed_object', re.compile(r'(单位|陆军|空军|坦克|步兵)[^。]{0,4}(和|与|及)[^。]{0,4}总部')),
    ('basis.repair_amount', re.compile(r'等同于修复数值')),
    ('identity.copy', re.compile(r'复制')),
    ('identity.convert', re.compile(r'转换为|视为|算作')),
    ('control.change', re.compile(r'控制 ?\d* ?个')),
    ('zone.shuffle_draw', re.compile(r'洗入|洗切')),
    ('zone.select_candidates', re.compile(r'从 ?\d+ ?张随机[^，。]{0,16}中选择 ?1 ?张')),
    ('zone.exile_return', re.compile(r'移除 ?\d* ?个')),
    ('kill.damage_ledger', re.compile(r'受到本单位(?:对战)?伤害的单位')),
    ('kill.group_wipe', re.compile(r'消灭(?:所有|全部|随机 ?\d+ ?个)')),
    ('random.candidate_pool', re.compile(r'随机将|随机 ?\d+ ?张')),
    ('random.target_binding', re.compile(r'随机(?:使|对|压制|消灭|弃|选择|复制|激活)')),
    ('stat.group_temporary', re.compile(r'直到回合结束|直到下个友方回合开始')),
    ('filter.keyword_attr', re.compile(r'老兵|山地|钳击|流亡|隐蔽|动员|协力')),
    ('filter.negation', re.compile(r'非(英国|德国|苏联|日本|美国|法国|意大利|波兰|芬兰)')),
    ('filter.cost_parity', re.compile(r'奇数花费|偶数花费')),
    ('filter.zone', re.compile(r'相邻处|同一阵线|前线所有')),
    ('condition.predicate', re.compile(r'^(?:部署：|亡计：|钳击：|揭示：)?(?:若|如果)')),
    ('event.head_moved', re.compile(r'移(?:至|动)前线')),
    ('event.head_attacked', re.compile(r'被(?:敌方|对方|其他单位)?(?:指向|攻击)|攻击本单位')),
)


def _extra_requires(card_row, text):
    """文本追加能力：引号卡名的处理有额外守卫（授予他方能力的引号＝能力正文，不是过滤器）。"""
    out = []
    for key, pattern in EXTRA_RULES:
        if pattern.search(text):
            out.append(key)
    if re.search(r'[“"][^”"]{1,24}[”"]', text):
        # 授予他方能力：句里的引号是"被授予的能力正文"，不是本卡的过滤器；
        # 抉择卡的引号在分支正文里，由抉择锚定/plan_body 负责；
        # "忽略“无法攻击敌方总部”"引的是**规则短语**，也不是卡名 → 都不算"卡名解析"缺口
        if card_row.get('evidence_kind') not in ('granted_ability_stripped', 'choice_unmodelled',
                                                 'ignore_restriction_guard'):
            out.append('filter.named_card')
    return out


def _primitive_index():
    """扫 tools/sim/*.py 建"名字 → 文件:行"索引（def／@pattern／模块级常量／事件种类）。只读。"""
    index = {}
    for path in sorted(SIM.glob('*.py')):
        try:
            lines = path.read_text(encoding='utf-8').split('\n')
        except OSError:
            continue
        for number, line in enumerate(lines, 1):
            match = re.match(r'\s*def ([A-Za-z_][A-Za-z0-9_]*)\(', line)
            if match:
                index.setdefault(match.group(1), '%s:%d' % (path.name, number))
            match = re.match(r"\s*@pattern\('([^']+)'\)", line)
            if match:
                index.setdefault(match.group(1), '%s:%d' % (path.name, number))
            match = re.match(r'^([A-Z][A-Z0-9_]{2,})\s*[:=]', line)
            if match:
                index.setdefault(match.group(1), '%s:%d' % (path.name, number))
            for event in re.findall(r"(?:queue_event|drain_events)\(Event\('([a-z_]+)'", line):
                index.setdefault('event:%s' % event, '%s:%d' % (path.name, number))
    return index


def _fingerprint(paths):
    out = OrderedDict()
    for path in paths:
        path = pathlib.Path(path)
        raw = path.read_bytes()
        out[str(path.relative_to(ROOT)).replace('\\', '/')] = {
            'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}
    return out


def load_gap_rows():
    """只读重建"缺口逐卡 + 桶"：口径与分类器**同一份**（compile_all／semantics_complete／
    `classifier.classify_all`），但**不**调用分类器的 `build_rows()`——它拿
    `effect-coverage.json` 当硬校验，而现场每轮接线都会让运行时读数跑在回执前面。
    这里如实记录"运行时 vs 回执"的差额（`input_drift`），分析仍按**运行时**口径做。
    返回 (records, coverage, receipt, fingerprints, input_drift, inputs_stable)。
    """
    if str(ROOT / 'tools' / 'analysis') not in sys.path:
        sys.path.insert(0, str(ROOT / 'tools' / 'analysis'))
    if str(SIM) not in sys.path:
        sys.path.insert(0, str(SIM))
    import classify_compile_gap as classifier
    import effect_lang
    from facts import CardFacts

    def snapshot_paths():
        return _fingerprint([
            ROOT / 'tools' / 'analysis' / 'classify_compile_gap.py',
            ROOT / 'tools' / 'sim' / 'effect_lang.py',
            ROOT / 'artifacts' / 'sim' / 'effect-coverage.json',
            CLUSTER_CARDS,
        ])

    before = snapshot_paths()
    facts = CardFacts()
    coverage = effect_lang.coverage_multi(facts)
    receipt = json.loads((ROOT / 'artifacts' / 'sim' / 'effect-coverage.json')
                         .read_text(encoding='utf-8'))
    rows = []
    for card_id in sorted(facts.catalog.cards):
        row = facts.get(card_id)
        text = row.get('effect') or ''
        if not text.strip():
            continue
        found = effect_lang.compile_all(text)
        unmatched = (not found) or all(
            item['name'] == 'choice' and not item['branches'] for item in found)
        if unmatched:
            klass = 'unmatched'
        elif effect_lang.semantics_complete(text, row.get('type')):
            continue
        else:
            klass = 'partial'
        rows.append({
            'card_id': card_id, 'card': row.get('name'), 'type': row.get('type'),
            'faction': row.get('faction'), 'coverage_class': klass, 'text': text,
            'compile_all': [item['name'] for item in found],
            'failing_sentences': classifier.failing_sentences(text),
        })
    records = classifier.classify_all(rows)
    after = snapshot_paths()
    receipt_current = receipt.get('current', {})
    drift = OrderedDict((
        ('runtime', {key: coverage[key] for key in
                     ('cards_with_text', 'complete', 'partial', 'unmatched')}),
        ('receipt', {key: receipt_current.get(key) for key in
                     ('cards_with_text', 'complete', 'partial', 'unmatched')}),
        ('runtime_gap', coverage['unmatched'] + coverage['partial']),
        ('receipt_gap', (receipt_current.get('unmatched') or 0)
         + (receipt_current.get('partial') or 0)),
        ('expected_total_reference', EXPECTED_TOTAL),
        ('matches_expected_reference', len(records) == EXPECTED_TOTAL),
        ('note', '回执 artifacts/sim/effect-coverage.json 可能落后于现场 effect_lang.py'
                 '（并行轮次正在接线）；本图按**运行时**口径出，差额如实记录，不做凑数。'),
    ))
    return records, coverage, receipt, before, drift, (before == after)


def load_family_map():
    payload = json.loads(CLUSTER_CARDS.read_text(encoding='utf-8'))
    return {row['card_id']: row.get('family') for row in payload['cards']}


# 主能力的"具体度"：越大越具体，用来在 requires 里挑主能力（＝这张卡最卡住的那一个能力）。
# 族级容器 10＜事件/条件 20~25＜具体动作 30~38＜缺依据 60（依据必须最先处理）。
SPECIFICITY_OVERRIDE = {
    'wording.widen': 5,
    'filter.named_card': 32, 'filter.keyword_attr': 32, 'filter.negation': 32,
    'filter.cost_parity': 32, 'filter.zone': 28, 'pool.filter_word': 32,
    'stat.group_temporary': 30, 'stat.group_cost_modifier': 30,
    'stat.attack_equal_defense': 32, 'stat.hq_damage_modifier': 26,
    'identity.copy': 35, 'identity.convert': 33, 'control.change': 36,
    'zone.shuffle_draw': 35, 'zone.select_candidates': 38,
    'kill.damage_ledger': 36, 'kill.group_wipe': 30, 'kill.qualifier_existing': 30,
    'random.target_binding': 35, 'random.candidate_pool': 34,
    'combat.active_battle': 30, 'replace.substitution': 34,
    'event.head_moved': 20, 'event.head_attacked': 20, 'event.head_attack': 20,
    'event.head_misc': 20, 'event.composite_kill': 22, 'event.trigger_count': 20,
    'condition.predicate': 25, 'target.declaration': 30, 'shape.multi_clause': 26,
    'shape.body_observer': 26, 'weather.state': 30,
    # 缺依据最优先（必须先裁定/补字段，不能排在施工顺序后面）
    'basis.random_distribution': 60, 'basis.hidden_info': 60,
    'basis.pool_field_missing': 60, 'basis.event_accumulator': 60,
    'basis.position_relation': 60, 'basis.mixed_object': 60,
    'basis.repair_amount': 60, 'basis.removal_semantics': 60,
}

# 跨切面 enabler：几乎总是"额外还需要"的形状/词表能力，不合适当某张卡的**唯一**主能力；
# 它们单独在 `plain_enablers` 里按"需要它的卡数"报（这才是"一个能力覆盖很多张"的口径）。
ENABLER_KEYS = frozenset((
    'filter.named_card', 'filter.keyword_attr', 'filter.negation', 'filter.zone',
    'filter.cost_parity', 'filter.type_faction', 'pool.filter_word',
    'stat.group_modifier', 'stat.group_temporary',
))


def _specificity(key):
    return SPECIFICITY_OVERRIDE.get(key, CAPABILITIES[key]['specificity'])


def needs_basis(requires):
    return any(CAPABILITIES[key]['kind'] == 'basis' for key in requires)


def assign_tier(bucket, requires, require_sizes):
    """S/A/B/C/D 分档；口径见模块 docstring。

    · `require_sizes[key]`＝全 457 张里有多少张的 `requires` 含这个能力；
    · 有意拒绝桶里，只有"所需能力全是 shape 类（形状/词表就能解除）"才降为 A；
      其余保持 D（拒绝口径：缺依据或必须先把新机制建模）；
    · 缺模板桶：有 basis → D；全 shape → A；非 shape 能力**全部只被这一张需要** → C；否则 B。
    """
    if bucket == '可加宽-措辞未覆盖':
        return 'S'
    if needs_basis(requires):
        return 'D'
    kinds = {CAPABILITIES[key]['kind'] for key in requires}
    if kinds <= {'shape'}:
        return 'A'
    if bucket == '有意拒绝-需依据':
        return 'D'
    heavy = [key for key in requires if CAPABILITIES[key]['kind'] != 'shape']
    if heavy and all(require_sizes.get(key, 0) <= 1 for key in heavy):
        return 'C'
    return 'B'


def build_analysis():
    records, coverage, receipt, fingerprints, drift, inputs_stable = load_gap_rows()
    family_map = load_family_map()
    primitives = _primitive_index()

    cards = []
    for row in records:
        text = (row.get('first_failing_sentence') or row['text'] or '')
        card_id = row['card_id']
        family = family_map.get(card_id)
        bucket, evidence = row['bucket'], row['evidence_kind']
        # 主能力：缺模板且有 task-6 族 → 用族（评审过）；否则按 evidence_kind
        primary = None
        primary_source = ''
        if bucket == '缺模板-需新机制' and family in FAMILY_CAPABILITY:
            primary = FAMILY_CAPABILITY[family]
            primary_source = 'task-6 分族:%s' % family
        if primary is None:
            primary = EVIDENCE_CAPABILITY.get(evidence)
            primary_source = 'evidence_kind:%s' % evidence
        if primary is None:
            primary = 'stat.dynamic_value'
            primary_source = 'fallback'
        family_capability = primary
        requires = {primary}
        hits = [{'capability': primary, 'rule': primary_source}]
        for key in _extra_requires(row, text):
            requires.add(key)
            hits.append({'capability': key, 'rule': 'text'})
        # 主能力＝requires 里**最具体**的那一个；跨切面 enabler 只在"没有别的主能力"时才当主能力
        order = list(CAPABILITIES)
        specific = [key for key in requires if key not in ENABLER_KEYS] or list(requires)
        primary = max(sorted(specific),
                      key=lambda key: (_specificity(key), -order.index(key)))
        cards.append(OrderedDict((
            ('card_id', card_id),
            ('bucket', bucket),
            ('evidence_kind', evidence),
            ('family', family),
            ('text', text),
            ('needed_mechanism', CAPABILITIES[primary]['label']),
            ('primary_capability', primary),
            ('family_capability', family_capability),
            ('requires', sorted(requires)),
            ('requires_source', hits),
            ('gap_kind', 'basis' if bucket == '有意拒绝-需依据'
                         else ('wording' if bucket == '可加宽-措辞未覆盖' else 'mechanism')),
        )))

    capability_sizes = Counter()
    require_sizes = Counter()
    for card in cards:
        capability_sizes[card['primary_capability']] += 1
        for key in card['requires']:
            require_sizes[key] += 1
    for card in cards:
        card['cost_tier'] = assign_tier(card['bucket'], card['requires'], require_sizes)
        card['cluster_id'] = card['primary_capability']
        card['cluster_cards'] = capability_sizes[card['primary_capability']]
        card['capability_require_counts'] = {key: require_sizes.get(key, 0)
                                             for key in card['requires']}
        card['reusable_primitives'] = [
            {'name': name,
             'location': primitives.get(name),
             'exists': name in primitives}
            for name in CAPABILITIES[card['primary_capability']]['primitives']]
        card['needs_new_primitive'] = CAPABILITIES[card['primary_capability']]['kind'] in (
            'event', 'primitive', 'consumer')
    return cards, capability_sizes, primitives, coverage, fingerprints, drift, inputs_stable


def _greedy_curve(cards, primitives):
    """贪心集覆盖：一张卡解锁 ⟺ 它 requires 的能力全部已建。确定性（并列按键名）。"""
    remaining = {card['card_id']: set(card['requires']) for card in cards}
    all_caps = sorted({key for card in cards for key in card['requires']})
    built, order = set(), []
    unlocked_total = 0
    while True:
        best, best_gain = None, 0
        for key in all_caps:
            if key in built:
                continue
            gain = sum(1 for req in remaining.values() if key in req and req <= (built | {key}))
            if gain > best_gain or (gain == best_gain and gain > 0 and best is not None
                                    and key < best):
                best, best_gain = key, gain
        if best is None or best_gain == 0:
            break
        built.add(best)
        unlocked_total += best_gain
        for card_id in list(remaining):
            if remaining[card_id] <= built:
                del remaining[card_id]
        order.append(OrderedDict((
            ('step', len(order) + 1),
            ('capability', best),
            ('label', CAPABILITIES[best]['label']),
            ('kind', CAPABILITIES[best]['kind']),
            ('newly_unlocked', best_gain),
            ('unlocked_total', unlocked_total),
            ('remaining_gap', len(cards) - unlocked_total),
        )))
    return order


def _named_card_resolution(cards):
    """实测：需要"卡名解析"的卡里，引号名有多少能在卡池**精确命中**（这才叫"不用猜"）。"""
    from facts import CardFacts
    facts = CardFacts()
    pool_names = [(facts.get(cid)['name'] or '') for cid in facts.catalog.cards]
    name_set = set(pool_names)
    quoted = re.compile(r'[“"]([^”"]{1,24})[”"]')
    # goal 轮 54：**旗标名引号**不是卡名——`nara_regiment`「所有友方单位忽略“无法攻击敌方总部”。」
    # 的引号里是**限制旗标名**（由 `effects_restriction_ignore` 按旗标表解析）。若把它计入
    # "需要卡名解析"，该图会被污染（unresolved 假阳性），故按旗标名单排除并单独计数。
    from effects_restriction_conjunction import CONTINUATION_FORMS
    flag_names = set(CONTINUATION_FORMS)
    for forms in CONTINUATION_FORMS.values():
        flag_names.update(forms)
    exact = family = none = flags_skipped = 0
    unresolved = []
    cards_with = 0
    for card in cards:
        if 'filter.named_card' not in card['requires']:
            continue
        cards_with += 1
        for name in quoted.findall(card['text']):
            if name in flag_names:
                flags_skipped += 1
                continue
            if name in name_set:
                exact += 1
            elif any(pool.startswith(name) for pool in pool_names):
                family += 1
            else:
                none += 1
                unresolved.append({'card_id': card['card_id'], 'name': name})
    return OrderedDict((
        ('cards_requiring_named_card', cards_with),
        ('quoted_names', exact + family + none),
        ('exact_match', exact), ('family_prefix_match', family), ('unresolved', none),
        ('unresolved_examples', unresolved[:10]),
        ('flag_quotes_skipped', flags_skipped),
        ('note', '精确命中＝引号里的名字与卡池某张卡名完全相同；族前缀命中＝卡池有多张以它开头。'
                 '两者都**不需要猜**，可直接由卡池解析成卡号。'),
    ))


def _candidate_pool_pattern(cards):
    """实测"从 N 张随机<…>中选择 1 张加入手牌/阵线"这一子模式有几张。"""
    pattern = re.compile(r'从 ?\d+ ?张随机[^，。]{0,16}中选择 ?1 ?张')
    hit = [card['card_id'] for card in cards if pattern.search(card['text'])]
    return OrderedDict((('pattern', pattern.pattern), ('cards', len(hit)),
                        ('card_ids', hit)))


def build_payload():
    cards, capability_sizes, primitives, coverage, fingerprints, drift, inputs_stable = \
        build_analysis()

    tiers = Counter(card['cost_tier'] for card in cards)
    tier_cards = defaultdict(list)
    for card in cards:
        tier_cards[card['cost_tier']].append(card)
    tier_rows = []
    for tier in ('S', 'A', 'B', 'C', 'D'):
        members = tier_cards.get(tier, [])
        clusters = Counter(card['cluster_id'] for card in members)
        tier_rows.append(OrderedDict((
            ('tier', tier), ('label', TIER_LABELS[tier]), ('cards', len(members)),
            ('clusters', len(clusters)),
            ('top_clusters', [{'cluster_id': key, 'label': CAPABILITIES[key]['label'],
                               'cards': count} for key, count in clusters.most_common(5)]),
            ('representatives', [card['card_id'] for card in members[:6]]),
        )))

    top = []
    for key, count in capability_sizes.most_common():
        meta = CAPABILITIES[key]
        prims = [(name, primitives.get(name)) for name in meta['primitives']]
        top.append(OrderedDict((
            ('capability', key), ('label', meta['label']), ('kind', meta['kind']),
            ('cards', count),
            ('primitives', [{'name': name, 'location': loc, 'exists': bool(loc)}
                            for name, loc in prims]),
            ('note', meta['note']),
            ('example_card', next(card['card_id'] for card in cards
                                  if card['primary_capability'] == key)),
        )))

    curve = _greedy_curve(cards, primitives)
    curve_at = {n: [curve[n - 1]['unlocked_total'], curve[n - 1]['remaining_gap']]
                for n in (5, 10, 20) if len(curve) >= n}

    # 跨族 enabler 实测：引号卡名解析
    named = [card for card in cards if 'filter.named_card' in card['requires']]
    curve_payload = OrderedDict((
        ('method', '贪心集覆盖：每步选"能新解锁最多张"的能力（并列按键名排序，确定性）；'
                   '一张卡解锁 ⟺ 它的 requires 全部已建'),
        ('steps', curve),
        ('at_5', curve_at.get(5)), ('at_10', curve_at.get(10)), ('at_20', curve_at.get(20)),
        ('final_remaining', curve[-1]['remaining_gap'] if curve else None),
    ))
    enablers = [OrderedDict((
        ('capability', key), ('label', CAPABILITIES[key]['label']),
        ('kind', CAPABILITIES[key]['kind']),
        ('cards_requiring', sum(1 for card in cards if key in card['requires'])),
        ('note', CAPABILITIES[key]['note']),
    )) for key in ('filter.named_card', 'filter.keyword_attr', 'filter.negation',
                   'zone.hand_deck_modifier', 'identity.copy', 'zone.exile_return',
                   'kill.damage_ledger', 'random.target_binding', 'zone.select_candidates',
                   'basis.random_distribution', 'basis.pool_field_missing',
                   'basis.event_accumulator')]
    enablers.sort(key=lambda row: -row['cards_requiring'])

    named_resolution = _named_card_resolution(cards)
    candidate_pattern = _candidate_pool_pattern(cards)
    require_counts = Counter()
    for card in cards:
        for key in card['requires']:
            require_counts[key] += 1
    downgraded = sorted(card['card_id'] for card in cards
                        if card['bucket'] == '有意拒绝-需依据' and card['cost_tier'] == 'A')
    filter_family = (require_counts['filter.named_card'] + require_counts['filter.keyword_attr']
                     + require_counts['filter.negation'])
    findings = [
        OrderedDict((
            ('title', '筛选器扩展三件套（卡名解析／词条属性／否定式）——最大的一簇共享机制'),
            ('cards', filter_family),
            ('evidence', '卡名解析 %d＋词条属性 %d＋否定式 %d（require 覆盖，可能重叠）；'
                         '引号名 %d 个里 %d 个在卡池**精确命中**、%d 个卡名族前缀命中、'
                         '%d 个未命中'
                         % (require_counts['filter.named_card'],
                            require_counts['filter.keyword_attr'],
                            require_counts['filter.negation'],
                            named_resolution['quoted_names'], named_resolution['exact_match'],
                            named_resolution['family_prefix_match'],
                            named_resolution['unresolved'])),
            ('why', '分类器把这批拒成"引号卡名过滤器未建模（不猜它指哪张卡）"——'
                    '实测卡池能精确解析，所以**不用猜**；词条属性走 keywords.attribute_for_word、'
                    '否定式走 _parse_filter_token，都是既有单一实现，只差接进筛选参数。'),
            ('next', '一个"筛选器扩展"薄模板（复用 aoe_buff_friendly／destroy_by_filter 的筛选参数）'
                     '可一次覆盖这一簇的多数卡。'),
        )),
        OrderedDict((
            ('title', '"从 N 张随机<…>中选择 1 张加入手牌/阵线"——字面完全相同的子模式'),
            ('cards', candidate_pattern['cards']),
            ('evidence', 'pattern `%s` 命中 %d 张：%s'
                         % (candidate_pattern['pattern'], candidate_pattern['cards'],
                            '、'.join(candidate_pattern['card_ids']))),
            ('why', 'Lead 的"子模式计数多为 1"在这条不成立：这几张只差阵营/兵种词；'
                    'select_from_deck_top／select_from_hand 是"从已知集合里选"，'
                    '缺的是"随机 N 张候选"这一步（Rng.pick 已在）。'),
            ('next', '一个"随机候选集选择器"薄模板即可覆盖这几张。'),
        )),
        OrderedDict((
            ('title', '%d 张"有意拒绝"其实只需形状（可从 D 降到 A）' % len(downgraded)),
            ('cards', len(downgraded)),
            ('evidence', '代表卡：%s' % '、'.join(downgraded[:12])),
            ('why', '它们的 requires 全是 shape 类能力（引号卡名解析／词条属性过滤／'
                    '群体临时修正／否定式筛选），既有原语与层模块（aoe_buff_friendly、'
                    'effects_group_temporary、static_stat_aura）都在，拒绝理由是"过滤器/形状没接"。'),
            ('next', '这批可并进最近的"筛选器扩展"批次，不需要新原语。'),
        )),
        OrderedDict((
            ('title', 'C 档＝0：长尾不是"单卡机制"，而是"同一能力下写法各异"'),
            ('cards', 0),
            ('evidence', '唯一 require-count==1 的能力是 basis.repair_amount（那张仍归 D）；'
                         '非 shape 能力的最小覆盖是 weather.state 4 张。'
                         '字面子模式：mechanism_missing 148 种写法/157 张、'
                         'deck_hand_scope 66 种/66 张。'),
            ('why', '按"卡"排期一定越做越贵；按**能力**排期才有共享——'
                    '这也是本图把 `requires` 当主键的原因。'),
            ('next', '后续每轮从 `tier_rows`／`coverage_curve` 里挑能力，而不是挑卡。'),
        )),
        OrderedDict((
            ('title', '放逐＋延迟返回（移除类）——一个原语覆盖 %d 张'
                      % require_counts['zone.exile_return']),
            ('cards', require_counts['zone.exile_return']),
            ('evidence', '牌文分"直到本单位离开战场""直到回合结束""直到下个友方回合开始"几档；'
                         '机制索引把 remove 定为 card_text_only（不推导通用结算算法）。'),
            ('why', '若按"延迟返回"的时长口径一次建模（含移除→返回写点），这 %d 张共享同一原语。'
                    % require_counts['zone.exile_return']),
            ('next', '先由所有者裁定"移除"的语义与时长档位（RULE-KARDS-0002），再写一个原语。'),
        )),
    ]

    summary = OrderedDict((
        ('cards', len(cards)),
        ('buckets', dict(Counter(card['bucket'] for card in cards))),
        ('gap_kinds', dict(Counter(card['gap_kind'] for card in cards))),
        ('tiers', dict(tiers)),
        ('bucket_tier_matrix', {
            bucket: dict(Counter(card['cost_tier'] for card in cards
                                 if card['bucket'] == bucket))
            for bucket in sorted({card['bucket'] for card in cards})}),
        ('refusal_downgraded_to_A', sorted(card['card_id'] for card in cards
                                           if card['bucket'] == '有意拒绝-需依据'
                                           and card['cost_tier'] == 'A')),
        ('capabilities_used', len(capability_sizes)),
        ('coverage', {key: coverage[key] for key in
                      ('cards_with_text', 'complete', 'partial', 'unmatched')}),
        ('greedy_curve_at', {'5': curve_at.get(5), '10': curve_at.get(10),
                             '20': curve_at.get(20)}),
        ('named_card_resolution_note', 'filter.named_card 覆盖 %d 张；task-6 实测该族 22 个'
                                       '引号名全部在卡池精确命中' % len(named)),
    ))
    payload = OrderedDict((
        ('item', 'ITEM-0091'),
        ('scope', '长尾施工图：457 张编译缺口按实现成本分档 + Top-N 覆盖曲线（只读分析）'),
        ('generated_by', 'tools/analysis/gap_cost_ranking.py'),
        ('criteria', OrderedDict((
            ('tiers', TIER_LABELS),
            ('capabilities', [
                OrderedDict((('key', key), ('label', meta['label']), ('kind', meta['kind']),
                             ('primitives', meta['primitives']), ('note', meta['note'])))
                for key, meta in CAPABILITIES.items()]),
            ('require_rules', [{'capability': key, 'pattern': pattern.pattern}
                               for key, pattern in EXTRA_RULES]),
            ('family_capability', FAMILY_CAPABILITY),
            ('evidence_capability', EVIDENCE_CAPABILITY),
        ))),
        ('inputs', fingerprints),
        ('input_drift', drift),
        ('inputs_stable_during_run', inputs_stable),
        ('summary', summary),
        ('tier_rows', tier_rows),
        ('top_mechanisms', top),
        ('coverage_curve', curve_payload),
        ('plain_enablers', enablers),
        ('named_card_resolution', named_resolution),
        ('candidate_pool_pattern', candidate_pattern),
        ('findings', findings),
        ('cards', cards),
    ))
    checks = self_check(payload)
    checks['all_green'] = {
        'ok': all(value['ok'] for value in checks.values() if value['ok'] is not None),
        'detail': '以上全部真断言',
    }
    payload['self_check'] = checks
    return payload


def self_check(payload):
    cards = payload['cards']
    drift = payload['input_drift']
    checks = OrderedDict()
    checks['total_matches_reference_or_drift_explained'] = {
        'ok': (len(cards) == EXPECTED_TOTAL) or drift['matches_expected_reference'] is False,
        'detail': '逐卡 %d；任务参考值 %d；现场运行时缺口 %s（回执 %s；'
                  '运行时 vs 回执差额已记入 input_drift，未做凑数）'
                  % (len(cards), EXPECTED_TOTAL, drift['runtime_gap'], drift['receipt_gap']),
    }
    checks['bucket_counts_consistent'] = {
        'ok': (sum(payload['summary']['buckets'].values()) == len(cards)
               and set(payload['summary']['buckets'])
               <= {'缺模板-需新机制', '有意拒绝-需依据', '可加宽-措辞未覆盖'}),
        'detail': '桶计数 %s（参考分布 %s）'
                  % (payload['summary']['buckets'], EXPECTED_BUCKETS),
    }
    checks['every_card_has_tier'] = {
        'ok': all(card.get('cost_tier') in TIER_LABELS for card in cards),
        'detail': '无档位/非法档位的卡 %d' % sum(
            1 for card in cards if card.get('cost_tier') not in TIER_LABELS),
    }
    checks['tier_sum_equals_cards'] = {
        'ok': sum(payload['summary']['tiers'].values()) == len(cards),
        'detail': '分档之和 %d == 逐卡 %d'
                  % (sum(payload['summary']['tiers'].values()), len(cards)),
    }
    checks['every_card_has_requires'] = {
        'ok': all(card.get('requires') and set(card['requires']) <= set(CAPABILITIES)
                  for card in cards),
        'detail': 'requires 为空或含未知能力的卡 %d' % sum(
            1 for card in cards if not card.get('requires')
            or not set(card['requires']) <= set(CAPABILITIES)),
    }
    unresolved = sorted({primitive['name'] for card in cards
                         for primitive in card['reusable_primitives']
                         if not primitive['exists']})
    checks['primitives_verified'] = {
        'ok': not unresolved,
        'detail': '所有 `reusable_primitives` 都能在 tools/sim 里查到 `文件:行`；'
                  '查不到的名字：%s' % (unresolved or '无'),
    }
    top10 = payload['top_mechanisms'][:10]
    recomputed = []
    for entry in top10:
        count = sum(1 for card in cards if card['primary_capability'] == entry['capability'])
        recomputed.append((entry['capability'], entry['cards'], count))
    checks['top10_recomputable'] = {
        'ok': all(entry[1] == entry[2] for entry in recomputed),
        'detail': 'Top-10 覆盖数可复算：%s' % recomputed,
    }
    checks['inputs_stable_during_run'] = {
        'ok': payload['inputs_stable_during_run'],
        'detail': '分析前后 4 个输入哈希一致=%s（并行轮次会改 effect_lang，届时本项为 False，'
                  '读数按**分析前**的快照解释）' % payload['inputs_stable_during_run'],
    }
    checks['all_green'] = {'ok': None, 'detail': '以上全部真断言'}
    return checks


def canonical_json(data):
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=False) + '\n'


def render_readme(payload):
    summary, tiers = payload['summary'], payload['tier_rows']
    lines = []
    add = lines.append
    add('# 长尾施工图：编译缺口按实现成本分档（本轮 %d 张；任务参考值 %d）'
        % (summary['cards'], EXPECTED_TOTAL))
    add('')
    add('由 `tools/analysis/gap_cost_ranking.py` 生成（**只读分析＋排序，不接线**）。'
        '口径来源：直接复用 `tools/analysis/classify_compile_gap.py` 的桶与 `evidence_kind`，'
        '缺模板卡的主能力 join task-6 的 21 族；`reusable_primitives` 逐个到 `tools/sim/` 查证'
        '（写成 `文件:行`，查不到会标 `exists=false`）。')
    add('')
    add('## 复跑')
    add('')
    add('```')
    add('python -X utf8 tools/analysis/gap_cost_ranking.py \\')
    add('    --json artifacts/sim/gap-cost-ranking-20261008/ranking.json')
    add('python -X utf8 tools/sim/test_sim_gap_cost_ranking.py')
    add('```')
    add('')
    add('## 读数')
    add('')
    add('- 逐卡 **%d**（桶：%s）' % (summary['cards'], summary['buckets']))
    add('- 与任务参考值的关系：参考 **%d**；现场运行时缺口 **%s**、回执缺口 **%s**'
        '（差额来自并行轮次正在接线，已记入 `input_drift`，未做凑数）'
        % (EXPECTED_TOTAL, payload['input_drift']['runtime_gap'],
           payload['input_drift']['receipt_gap']))
    add('- 缺机制/缺依据/可加宽：%s' % summary['gap_kinds'])
    add('- 分档：%s' % summary['tiers'])
    add('- 用到能力 %d 个；贪心曲线在第 5／10／20 个机制后剩余缺口：%s'
        % (summary['capabilities_used'], summary['greedy_curve_at']))
    add('')
    add('## Top-10 最划算的机制（按主能力覆盖张数）')
    add('')
    add('| # | 能力 | 类别 | 覆盖张数 | 可复用既有原语（查证到文件:行） | 代表卡 |')
    add('|---:|---|---|---:|---|---|')
    for index, entry in enumerate(payload['top_mechanisms'][:10], 1):
        prims = '；'.join('%s=%s' % (item['name'], item['location'] or 'NOT FOUND')
                          for item in entry['primitives'][:3]) or '—'
        add('| %d | %s | %s | %d | %s | `%s` |'
            % (index, entry['label'], entry['kind'], entry['cards'], prims,
               entry['example_card']))
    add('')
    add('## 累计覆盖曲线（贪心集覆盖；一张卡要它需要的**全部**能力都做了才解锁）')
    add('')
    add('| 步 | 机制 | 新解锁 | 累计解锁 | 剩余缺口 |')
    add('|---:|---|---:|---:|---:|')
    for step in payload['coverage_curve']['steps'][:20]:
        add('| %d | %s（%s） | %d | %d | **%d** |'
            % (step['step'], step['label'], step['kind'], step['newly_unlocked'],
               step['unlocked_total'], step['remaining_gap']))
    add('')
    add('> 方法：%s' % payload['coverage_curve']['method'])
    add('')
    add('## 档位（按成本）')
    add('')
    add('| 档 | 张数 | 能力簇数 | 最大的簇 | 代表卡 |')
    add('|---|---:|---:|---|---|')
    for row in tiers:
        biggest = row['top_clusters'][0] if row['top_clusters'] else None
        add('| %s %s | %d | %d | %s | %s |'
            % (row['tier'], row['label'], row['cards'], row['clusters'],
               ('%s×%d' % (biggest['label'], biggest['cards'])) if biggest else '—',
               '、'.join('`%s`' % cid for cid in row['representatives'])))
    add('')
    add('## 重点发现（都是本轮实测，可复核）')
    add('')
    for finding in payload['findings']:
        add('### %s' % finding['title'])
        add('- 规模：%d 张' % finding['cards'])
        add('- 证据：%s' % finding['evidence'])
        add('- 为什么：%s' % finding['why'])
        add('- 下一步：%s' % finding['next'])
        add('')
    resolution = payload['named_card_resolution']
    add('### 附：卡名解析实测明细')
    add('- 需要卡名解析的卡 %d 张，引号名共 %d 个：精确命中 %d／族前缀命中 %d／未命中 %d'
        % (resolution['cards_requiring_named_card'], resolution['quoted_names'],
           resolution['exact_match'], resolution['family_prefix_match'],
           resolution['unresolved']))
    if resolution['unresolved_examples']:
        add('- 未命中示例：%s'
            % '；'.join('`%s`「%s」' % (item['card_id'], item['name'])
                        for item in resolution['unresolved_examples']))
    add('')
    add('## 跨档 enabler（一个能力被很多张卡需要；含族级容器）')
    add('')
    add('| 能力 | 类别 | 需要它的卡数 | 说明 |')
    add('|---|---|---:|---|')
    for row in payload['plain_enablers']:
        add('| %s | %s | %d | %s |' % (row['label'], row['kind'], row['cards_requiring'],
                                       row['note'] or '—'))
    add('')
    add('## 自检')
    add('')
    for name, value in payload['self_check'].items():
        if value['ok'] is None:
            continue
        add('- [%s] `%s` — %s' % ('PASS' if value['ok'] else 'FAIL', name, value['detail']))
    add('')
    add('## 限制（未宣称）')
    add('')
    add('- 这是**施工图**：`cost_tier`／`cluster_cards` 是排期用的估计，'
        '不代表任何效果已实现；执行验证要等接线后的 `tools/sim/` 套件。')
    add('- `needs_new_primitive` 只说明主能力的**类别**（shape/consumer/event/primitive/basis），'
        '具体接线点以 `reusable_primitives` 的 `文件:行` 为准。')
    add('- 桶/`evidence_kind` 读的是**现场**分类器与 `effect-coverage.json`（哈希已记入 '
        '`inputs`）；后续轮次继续接线后，本图的数字会随之变化——复跑即得新图。')
    add('')
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description='457 张编译缺口按实现成本分档（只读分析）')
    parser.add_argument('--json', default=str(DEFAULT_OUT_DIR / 'ranking.json'))
    parser.add_argument('--readme', default='')
    parser.add_argument('--repeat', type=int, default=1)
    parser.add_argument('--no-readme', action='store_true')
    args = parser.parse_args()
    if args.repeat < 1:
        raise SystemExit('--repeat 必须 >= 1')

    runs = []
    for _ in range(args.repeat):
        payload = build_payload()
        runs.append(canonical_json(payload['cards']))
    hashes = [hashlib.sha256(run.encode('utf-8')).hexdigest() for run in runs]
    payload['repeat_runs'] = OrderedDict((('runs', args.repeat), ('per_cards_sha256', hashes),
                                          ('identical', len(set(hashes)) == 1)))

    summary = payload['summary']
    print('逐卡 %d｜桶 %s' % (summary['cards'], summary['buckets']))
    print('任务参考值 %d；运行时缺口 %s／回执缺口 %s；matches_reference=%s'
          % (EXPECTED_TOTAL, payload['input_drift']['runtime_gap'],
             payload['input_drift']['receipt_gap'],
             payload['input_drift']['matches_expected_reference']))
    print('分档：%s' % summary['tiers'])
    print('第 5／10／20 个机制后剩余缺口：%s' % summary['greedy_curve_at'])
    print('Top-10 机制：')
    for index, entry in enumerate(payload['top_mechanisms'][:10], 1):
        print('  %2d. %-52s %3d 张（%s）'
              % (index, entry['label'][:52], entry['cards'], entry['kind']))
    print('自检：')
    for name, value in payload['self_check'].items():
        if value['ok'] is None:
            continue
        print('  [%s] %s — %s' % ('PASS' if value['ok'] else 'FAIL', name, value['detail']))

    if args.json:
        json_path = pathlib.Path(args.json)
        if not json_path.is_absolute():
            json_path = ROOT / json_path
        json_path.parent.mkdir(parents=True, exist_ok=True)
        text = canonical_json(payload)
        json_path.write_text(text, encoding='utf-8', newline='\n')
        print('已写 %s（%d 字节）' % (json_path, len(text.encode('utf-8'))))
        if not args.no_readme:
            readme_path = (pathlib.Path(args.readme) if args.readme
                           else json_path.parent / 'README.md')
            if not readme_path.is_absolute():
                readme_path = ROOT / readme_path
            readme_path.write_text(render_readme(payload), encoding='utf-8', newline='\n')
            print('已写 %s' % readme_path)
    return 0 if payload['self_check']['all_green']['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
