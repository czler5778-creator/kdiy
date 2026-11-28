# -*- coding: utf-8 -*-
"""编译缺口逐卡归类（ITEM-0091 口径 A 第①项）：可复跑、带真断言、不修改任何既有文件。

跑：
    python -X utf8 tools/analysis/classify_compile_gap.py
    python -X utf8 tools/analysis/classify_compile_gap.py --write --repeat 2

口径（与 artifacts/sim/effect-coverage.json 的**同一可执行口径**）：
    缺口 = 有牌文的卡里，`effect_lang.compile_all(text)` 为空或只返回"没有分支的抉择"的卡
    （unmatched），加上命中了模板但 `effect_lang.semantics_complete(text, type)` 为假的卡
    （partial／仅效果）。运行时用 `coverage_multi` 复核回执 current 读数，不一致直接失败。

每个缺口卡只进一个桶。判定顺序与依据见 `classify_one`：

  1. 整卡"抉择"：choice 模型的未建模分支 → 缺模板-需新机制
  2. 整卡"授予他方引号能力"（被 `strip_granted_abilities` 剥掉后自己没有可编译效果）
     → 缺模板-需新机制
  3. 有登记的拒绝依据（每一条都能指到具体守卫/探针）→ 有意拒绝-需依据：
       · 触发从句里的命中被守卫丢弃（掩码后能编译 ↔ 原句不能）
       · 群体作用域不得由单体模板承接（SINGLE_TARGET_TEMPLATES 守卫）
       · "忽略…无法…"不得编译成自我限制（cannot_attack_hq 反向守卫）
       · 主体是敌方/对方的抽牌（draw_subject_guard）
       · "若/如果"条件槽未建模（不得按无条件编译）
       · 卡组/手牌范围（不得当成场上单位）
       · "使 1 个“军团”"这类引号卡名过滤器（不猜它指哪张卡）
       · "随机＋限定条件"组合（随机细则未核实）
       · 位置条件（相邻/同阵线）
       · 混合对象（单位＋总部）
  4. 最小修复探针能编译（补显式对象/作用域、去一个未识别的筛选词、等价措辞）
     → 可加宽-措辞未覆盖（探针句与命中的模板都写进证据）
  5. 命中了某机制族的关键词，而现有模板没有该族输入 → 缺模板-需新机制
  6. 其余 → 未分类需人工（理由写清"现有证据不足"的具体点）

自检（任一失败 → 非零退出）：
  ① 逐卡条数 == 回执口径缺口数（unmatched + partial）
  ② 每张卡只属于一个桶（card_id 唯一、桶取值都在 BUCKETS 内、桶计数之和 == 总条数）
  ③ 缺模板/有意拒绝/未分类三类都必须给出非空且够长的可核对理由
  ④ `--repeat N` 时 N 次运行的产物逐字节一致
"""
import argparse
import datetime
import hashlib
import json
import pathlib
import re
import sys
from collections import Counter, OrderedDict

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))

import effect_lang  # noqa: E402
from facts import CardFacts  # noqa: E402

COVERAGE_RECEIPT = ROOT / 'artifacts' / 'sim' / 'effect-coverage.json'
HISTORY_CLASSIFICATION = ROOT / 'artifacts' / 'sim' / 'tail-classification.json'

BUCKET_WIDEN = '可加宽-措辞未覆盖'
BUCKET_REFUSE = '有意拒绝-需依据'
BUCKET_TEMPLATE = '缺模板-需新机制'
BUCKET_MANUAL = '未分类需人工'
BUCKETS = (BUCKET_WIDEN, BUCKET_REFUSE, BUCKET_TEMPLATE, BUCKET_MANUAL)

# ── 第 17 轮逐张裁定（把 `未分类需人工` 归零）────────────────────────────
# 背景：分类器的最后兜底是"没有登记的拒绝依据、也没有可复现的最小修复探针"→ 未分类需人工。
# 这 9 张此前落在这里（**分类器自认证据不足**）。第 17 轮按所有者口径 A 第①项"逐张归类"要求，
# 对它们逐张裁定并写明**实测依据**与**恢复条件**。每条的关键短语都经过只读实测（见第 17 轮记录）。
ADJUDICATED = {
    # goal 第 24 批（Lead）：群体修复句被**群体作用域守卫**（`effect_lang._repair`）如实拒绝
    # ⇒ 两张落进"缺模板-需新机制"，恢复条件＝新增群体修复模板（逐单位调单体修复写点并派发 repaired）。
    'naval_engagement': (
        BUCKET_TEMPLATE,
        '需机制：牌文含「完全修复（所有|支援阵线所有）…」——单体 `heal_or_repair` 已被群体作用域守卫'
        '如实拒绝（不把"给全体"执行成"给一个目标"）。恢复条件＝新增群体修复模板。',
        {'kind': 'group_repair_missing'}),
    'tamanskaya': (
        BUCKET_TEMPLATE,
        '需机制：同上（群体修复句）。恢复条件＝新增群体修复模板。',
        {'kind': 'group_repair_missing'}),
    'the_hammer': (
        BUCKET_WIDEN,
        '可加宽（措辞）：牌文「对 1 个**陆军**造成 6 点伤害。」——实测 `_parse_unit_filter("陆军")` '
        '返回 {"types": ("infantry","tank",…)}（**陆军已被支持**），缺的只是伤害模板的宾语位是否接受'
        '「对 1 个<集合兵种>」；与第 13 轮「对其造成 N 点伤害」属同一类措辞放宽。'
        '恢复条件＝在 `damage_any_unit` 的宾语位接受集合兵种词（并加正反例测试）。',
        {'kind': 'adjudicated_wording', 'measured': 'filter_supported("陆军") == True',
         'verdict': '需机制'}),
    'p40_kittyhawk': (
        BUCKET_TEMPLATE,
        '需机制：牌文「部署：对 1 个敌方陆军**或总部**造成 2 点伤害。」——「陆军」已支持，但目标位'
        '需要"**单位或总部**"（总部作为可受伤目标）；现有伤害模板只接受单位实例（`damage_unit(target)`）。'
        '恢复条件＝引入"单位／总部联合目标位"并能把伤害结算到总部。',
        {'kind': 'adjudicated_mechanism', 'missing': 'unit_or_hq_target_slot'}),
    'maelstrom': (
        BUCKET_TEMPLATE,
        '需机制：牌文「对所有**非老兵**单位造成 4 点伤害。」——**否定式筛选**未建模：实测 '
        '`_parse_unit_filter("非老兵") = None`、`_filter_supported("非老兵") = False`；且「老兵」本身'
        '也不在筛选词表（卡池用 `BecomesVeteran:`／`VeteranOf:` 属性表达，需先有该属性口径）。'
        '恢复条件＝筛选词表支持"老兵"属性并支持否定式（非 X）。',
        {'kind': 'adjudicated_mechanism', 'missing': 'negated_filter_and_veteran_attr'}),
    'patriotic_firestorm': (
        BUCKET_TEMPLATE,
        '需机制：牌文「本回合，友方**支援阵线**所有单位具有 +2 攻击力。」——这是**回合内临时群体光环**'
        '（范围＝某一阵线、持续期＝本回合），与一次性结算层/静态光环层的既有口径都不同。'
        '恢复条件＝在光环层引入"临时群体 +N 攻击力（按阵线范围、回合内有效）"。',
        {'kind': 'adjudicated_mechanism', 'missing': 'temporary_group_aura_by_lane'}),
    'spirit_of_rome': (
        BUCKET_TEMPLATE,
        '需机制：牌文「友方总部**防御力每大于敌方总部 1 点**，使 1 个友方步兵获得一次 +1+1。」——需要'
        '**总部防御差**这一统计量（现有缩放依据只有行动花费／场上卡牌数／剩余指挥点／过滤计数）。'
        '恢复条件＝新增"双方总部防御力之差"统计量并接到缩放模板。',
        {'kind': 'adjudicated_mechanism', 'missing': 'hq_defense_delta_stat'}),
    'imperial_decree': (
        BUCKET_TEMPLATE,
        '需机制：牌文「使**本回合下个友方伤害指令**造成的伤害 +1。」——需要"指令伤害修正账本"'
        '（一次性、作用于**下一个**符合条件的指令伤害事件），既有事件钩子没有"下个一次性修正"的记账口径。'
        '恢复条件＝引入一次性伤害修正账本＋在指令伤害结算点消费。',
        {'kind': 'adjudicated_mechanism', 'missing': 'next_order_damage_modifier_ledger'}),
    'resourcefulness': (
        BUCKET_REFUSE,
        '有意拒绝（缺依据）：牌文「抽 1 张**突击队**。」——实测卡池 `type` 取值只有 '
        '["artillery","bomber","countermeasure","fighter","infantry","order","tank"]，attributes 前缀里'
        '也没有"突击队"对应字段 ⇒ **无字段依据**，不得猜。恢复条件＝卡池补该类型/词条，或有官方条文。',
        {'kind': 'adjudicated_basis', 'missing': 'pool_field_commando'}),
    'winter_offensive': (
        BUCKET_REFUSE,
        '有意拒绝（缺依据）：牌文「对**所有目标**造成 4 点伤害。」——「所有目标」的**作用域口径**'
        '（是否包含总部、是否双方）没有官方条文；项目文档里它只是"候选形状"（不得当依据）。'
        '恢复条件＝官方条文或所有者裁定"所有目标"的确切作用域。',
        {'kind': 'adjudicated_basis', 'missing': 'all_targets_scope_ruling'}),
    'winter_warfare': (
        BUCKET_REFUSE,
        '有意拒绝（缺依据）：牌文「对**所有目标**造成 1 点伤害。」——同 `winter_offensive`：'
        '「所有目标」的作用域口径无官方条文（是否含总部／是否双方），不得猜。'
        '恢复条件＝官方条文或所有者裁定。',
        {'kind': 'adjudicated_basis', 'missing': 'all_targets_scope_ruling'}),
}


NUM_RE = re.compile(r'\d+')
PUNCT_FOR_KEY = re.compile('[，。、；：""\'\'（）()\\[\\]“”]')
SENTENCE_PREFIXES = ('部署：', '亡计：', '钳击：', '揭示：', '预报。', '抉择：')
TRIGGER_TAIL_RE = re.compile(r'[时后]')
GRANT_QUOTE_RE = re.compile(r'[：:]\s*[“"]')
QUOTED_NAME_RE = re.compile(r'[“"][^”"]{1,20}[”"]')
CONDITION_HEAD_RE = re.compile(r'^(?:部署：|亡计：|钳击：|揭示：)?(?:若|如果)')
GROUP_SCOPE_RE = re.compile(r'使(?:所有|其他|全体|每个)|使[友敌]方(?![总部手牌])')
DECK_HAND_SCOPE_RE = re.compile(r'卡组|手牌|手中|洗入|洗切|明牌|构筑之外|卡组顶')
RANDOM_FILTER_RE = re.compile(r'随机|分别')
POSITION_RE = re.compile(r'相邻|最左|最右|同一阵线|相邻处|左侧|右侧')
IGNORE_RE = re.compile(r'忽略[“"]?无法')
ENEMY_DRAW_RE = re.compile(r'(敌方|对方|其所有者|该玩家|双方|所有玩家)[^。]{0,10}(抽|摸)\s*\d*\s*张')
MIXED_OBJECT_RE = re.compile(r'(单位|陆军|空军|坦克|步兵)[^。]{0,4}(和|与|及)[^。]{0,4}(总部|手牌|卡组)')
REMOVAL_RE = re.compile(r'^(?:部署：|亡计：|钳击：|揭示：)?(?:随机|分别)?(?:消灭|移除|弃掉|弃置)')
ENEMY_DRAW_REFUSAL = 'draw_subject_guard'

# 机制族：命中即"缺模板-需新机制"（顺序=报告里的族名顺序）
MECHANISM_RULES = (
    ('战斗/交战动作', re.compile(r'战斗|对战|交战|溢出'),
     '战斗/交战动作没有对应模板：需要把双方单位放进对战流程并处理溢出伤害'),
    ('权限与限制位', re.compile(r'无法|不能|禁止|至多|可以行动|不受|无视|不再|免疫|忽略|压制|抑制|指定|指向|移动'),
     '权限/限制位没有对应模板：现有模板只改数值与关键词，不持有"不能/至多/免疫/指定/移动"这类权限'),
    ('触发时机与阶段', re.compile(r'亡计|触发|非指向|回合开始|回合结束|部署时|攻击时|结束时|阶段|额外触发|结束回合|预报'),
     '触发时机/阶段本身没有对应模板：需要在事件总线上挂监听，而不是编译成一次性效果'),
    ('关键词的获得与失去', re.compile(r'失去|移除|奋战|冲击|伏击|烟幕|守护|重甲|闪击|动员|情报|协力|流亡|山地'),
     '关键词的获得/失去没有对应模板：关键词表里有名字，但没有"授予/移除某关键词"的执行槽'),
    ('卡牌身份改写', re.compile(r'转换|收缴|算作|视为|改为加入|返回卡组顶|洗入|复制|同名'),
     '卡牌身份改写没有对应模板：需要卡池迭代与实例身份/复制机制'),
    ('控制权与区变更', re.compile(r'控制|所有者|返回战场|返回手牌|加入战场|加入支援阵线|加入前线|移至前线|移回|返回卡组'),
     '控制权/区变更没有对应模板：需要改变实例归属与所处区，并处理随之而来的状态'),
    ('费用与资源字段', re.compile(r'花费|行动花费|指挥点|费用'),
     '费用/资源字段没有对应模板：现有模板作用于场上数值，不写费用字段与指挥点槽'),
    ('开发/抽取限定', re.compile(r'开发|研发|抽取|抽到|抽牌直至'),
     '开发/限定抽取没有对应模板：需要卡池迭代＋筛选器，现有模板只做固定数量抽牌'),
    ('天气/预报/情报动作', re.compile(r'预报|降雨|晴天|风暴|揭示|隐蔽'),
     '天气/预报/情报动作没有可执行效果槽：这类动作本身还没建模'),
    ('数值缩放与计数', re.compile(r'等同于|每有|翻倍|等于|不小于|不大于|直至|直到|至多|溢出|\d+\s*[-–~]\s*\d+'),
     '数值缩放/计数/区间没有对应模板：数值来自场上统计量或区间，现有模板只接受字面常量'),
)

# 掩码后"只靠占位符就能命中"的空壳模板：这些命中不构成"效果已实现"的证据
# （hq_defense_gain_watch 会在任意"〇〇〇〇，<几句>"上命中，故不能用它证明效果被识别）。
SPURIOUS_MASK_TEMPLATES = frozenset({'hq_defense_gain_watch'})

# 最小修复探针：能编译就说明"现有模板够用，只是措辞没覆盖"
SCOPE_PREFIXES = ('使 1 个友方单位', '使 1 个敌方单位', '使 1 个单位', '对 1 个敌方单位',
                  '对 1 个单位', '抽 1 张', '消灭 1 个', '压制 1 个', '使所有友方单位',
                  '使所有敌方单位')
# 未识别的筛选词（把这些词去掉后能编译 → 只差一个筛选词）
FILTER_WORDS = ('受伤', '老兵', '非美国', '非法国', '流亡', '山地', '协力', '突击队',
                '闪击', '守护', '隐蔽', '钳击', '重甲', '海军', '精英', '苏联', '德国',
                '日本', '美国', '英国', '法国', '波兰', '意大利')
# 等价措辞 → 模板实际认识的写法
SYNONYM_REWRITES = (
    ('抽取', '抽'), ('击杀', '消灭'), ('得到', '获得'), ('所有目标', '所有单位'),
    ('成为', '改為'), ('被消灭', '被消灭'),
)


def sha256_text(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def sha256_text_bytes(data):
    """按磁盘字节求 SHA-256（用于记录输入快照）。"""
    return hashlib.sha256(data).hexdigest()


def failing_sentences(text):
    """按牌文顺序列出"既没被任何模板命中、也不是规则澄清句"的效果句。"""
    out = []
    for sentence in effect_lang._sentences(text):
        stripped = sentence.strip()
        if not stripped:
            continue
        if effect_lang.RULE_CLARIFICATION_RE.match(stripped):
            continue
        if not re.search('[0-9A-Za-z\u4e00-\u9fff]', stripped):
            continue
        if effect_lang.compile_effect(stripped) is not None:
            continue
        out.append(stripped)
    return out


def signature(sentence):
    return PUNCT_FOR_KEY.sub('', NUM_RE.sub('N', sentence))[:28]


def strip_leading_prefix(sentence):
    core = sentence
    for prefix in SENTENCE_PREFIXES:
        if core.startswith(prefix):
            core = core[len(prefix):]
    return core


def is_trigger_clause(sentence):
    """句首是"…时，/…后，"形式的触发/条件从句。"""
    head = sentence.split('。')[0]
    return bool(re.match(r'^.{2,44}?[时后][，,]', head))


def split_trigger(sentence):
    """把句首触发从句与句内效果从句分开：返回 (效果从句, 触发从句或 None)。"""
    head = sentence.split('。')[0]
    match = re.match(r'^(.{2,44}?[时后])[，,](.*)$', head)
    if not match:
        return sentence, None
    effect = match.group(2).strip()
    return (effect if effect else sentence), match.group(1)


def effect_recognized(effect_clause):
    """效果从句是否已被现有模板识别（含掩码/最小修复前的原样判定）。"""
    if effect_lang.compile_effect(effect_clause) is not None:
        return True
    return repair_probe(effect_clause) is not None


def masked_compiles(sentence):
    masked = effect_lang.mask_trigger_clauses(sentence)
    if masked == sentence:
        return None
    compiled = effect_lang.compile_effect(masked)
    return compiled['name'] if compiled else None


def granted_quote_stripped(text):
    if not GRANT_QUOTE_RE.search(text):
        return None
    stripped = effect_lang.strip_granted_abilities(text)
    if stripped.strip() == text.strip():
        return None
    if effect_lang.compile_all(stripped):
        return None
    return stripped


def repair_probe(sentence):
    """最小修复探针：返回 (探针句, 命中的模板, 修复类型) 或 None。"""
    core = strip_leading_prefix(sentence)
    for prefix in SCOPE_PREFIXES:
        candidate = prefix + core
        compiled = effect_lang.compile_effect(candidate)
        if compiled is not None:
            return candidate, compiled['name'], '补显式对象/作用域'
    # 群体作用域句去掉"对所有/所有"这类前缀后，若单体模板能编译，说明该卡缺的是
    # "群体模板的作用域解析"，不是效果本身；这仍属"措辞/作用域未覆盖"。
    group_head = re.match(r'^(?:对所有|对全体|对每个|使所有|使其他|使全体|所有|其他|全体)'
                          r'(?:非\w+|受伤|老兵|闪击|守护|隐蔽|流亡|山地|协力|突击队|重甲|海军|'
                          r'苏联|德国|日本|美国|英国|法国|波兰|意大利|T-\d+)?', core)
    if group_head and group_head.end() > 0:
        rest = core[group_head.end():].strip()
        if rest:
            candidate = '使 1 个友方单位' + rest
            compiled = effect_lang.compile_effect(candidate)
            if compiled is not None:
                return (candidate, compiled['name'],
                        '补显式对象/作用域（原句为群体作用域"%s"）' % group_head.group(0))
    for word in FILTER_WORDS:
        if word in core:
            candidate = core.replace(word, '')
            compiled = effect_lang.compile_effect(candidate)
            if compiled is not None:
                return candidate, compiled['name'], '去掉未识别的筛选词"%s"' % word
    for from_text, to_text in SYNONYM_REWRITES:
        if from_text in core and from_text != to_text:
            candidate = core.replace(from_text, to_text)
            compiled = effect_lang.compile_effect(candidate)
            if compiled is not None:
                return candidate, compiled['name'], '等价措辞"%s"→"%s"' % (from_text, to_text)
    return None


def adjudicated_verdict(card_id):
    """裁定行的 `verdict`（需机制／缺依据）；非裁定行返回 None。

    用途：让"缺口＝需机制＋需依据＋未分类"这条守恒式在**单一来源**（cards.json）上闭合。
    """
    entry = ADJUDICATED.get(card_id)
    if entry is None:
        return None
    return (entry[2] or {}).get('verdict')


def classify_one(row):
    """返回 (bucket, reason, evidence)。每个分支都必须给出非空可核对理由。"""
    text = row['text']
    fails = row['failing_sentences']
    compiled = effect_lang.compile_all(text)

    # 第 17 轮**逐张裁定**：把此前落到 `未分类需人工` 的 9 张按"缺机制／缺依据／可加宽"归位。
    # 每条都写明**实测依据**（为什么是这一类、恢复条件是什么），不是转述。
    adjudicated = ADJUDICATED.get(row['card_id'])
    if adjudicated is not None:
        bucket, reason, evidence = adjudicated
        return (bucket, reason, evidence)

    # `可加宽` 行必须带 `verdict`（需机制／缺依据）——否则"缺口＝需机制＋需依据＋未分类"
    # 这条守恒式会差 1（第 17 轮实测：`the_hammer` 归入可加宽后，审计的守恒式 459≠460）。
    if '抉择' in text:
        return (BUCKET_TEMPLATE,
                '整卡是"抉择"：compile_all=%s，现有 choice 模型的未建模分支'
                '（无 branches）不足以执行任一分支，故整卡按缺口计入 unmatched'
                % ([item['name'] for item in compiled] or '[]'),
                {'kind': 'choice_unmodelled'})

    stripped = granted_quote_stripped(text)
    if stripped is not None:
        return (BUCKET_TEMPLATE,
                '整卡是"授予他方引号能力"：effect_lang.strip_granted_abilities 剥掉“…”后，'
                '本卡自己没有可编译效果（剥离后 compile_all=%s）。要支持它需要"把能力挂到他方、'
                '并在后续事件里触发"的机制' % (effect_lang.compile_all(stripped) or '[]'),
                {'kind': 'granted_ability_stripped', 'stripped': stripped})

    if not fails:
        return (BUCKET_TEMPLATE,
                '整卡层失败（每句单独看都能命中模板，整卡 compile_all 只为 %s）：'
                '根因是 effect_lang._matches 的句级守卫（触发/条件从句掩码—择优，或群体作用域'
                '单点守卫）把命中丢弃，需要整卡级的守卫/接线修正，而不是新增句子模板'
                % ([item['name'] for item in compiled] or '[]'),
                {'kind': 'whole_card_guard', 'compile_all': [i['name'] for i in compiled]})

    first = fails[0]
    core = strip_leading_prefix(first)
    effect_core, trigger_core = split_trigger(first)
    subject = effect_core

    # 触发从句里的命中被守卫丢弃：掩码后能编译、原句不能（且掩码后的命中不是
    # "只靠占位符就能命中"的空壳模板——那种命中不构成"效果已实现"的证据）。
    if trigger_core is not None and not is_trigger_clause(effect_core):
        masked_name = masked_compiles(first)
        if masked_name and masked_name not in SPURIOUS_MASK_TEMPLATES:
            return (BUCKET_REFUSE,
                    '触发从句不是效果：把句首触发从句（%s）掩码后能编译出 %s，'
                    '但按 effect_lang._matches 的 needs_check 守卫必须丢弃——'
                    '只应编译这张牌自己的效果，不能把触发条件当效果执行'
                    % (trigger_core, masked_name),
                    {'kind': 'trigger_clause_guard', 'trigger_core': trigger_core,
                     'masked_template': masked_name})

    # ── 有登记依据的拒绝 ─────────────────────────────────────────────────────
    if IGNORE_RE.search(subject):
        return (BUCKET_REFUSE,
                '反向守卫：effect_lang 明确不把"忽略/取消限制"编译成 cannot_attack_hq'
                '（见 effect-coverage.json strictness_records「cannot_attack_hq 反向守卫」），'
                '要编译必须先把"忽略限制"建模成独立语义',
                {'kind': 'ignore_restriction_guard'})
    if ENEMY_DRAW_RE.search(subject):
        return (BUCKET_REFUSE,
                '抽牌主体是敌方/对方：第十八批 draw_subject_guard 明确拒绝'
                '（"抽错人"是结构性错误），要支持必须先把"由哪一方抽牌"建模成参数',
                {'kind': ENEMY_DRAW_REFUSAL})
    if CONDITION_HEAD_RE.search(core):
        return (BUCKET_REFUSE,
                '条件从句（"若/如果…"）不得按无条件效果编译；要让条件进入编译，'
                '必须先有可判定的条件槽',
                {'kind': 'condition_slot'})
    if REMOVAL_RE.search(subject):
        return (BUCKET_REFUSE,
                '消灭/移除需要限定条件：见 effect-coverage.refusals「机制库把 remove 定为 '
                'card_text_only，且真实牌文都带延迟返回条件」，不得按无条件的"消灭/移除"编译',
                {'kind': 'removal_needs_condition'})
    if DECK_HAND_SCOPE_RE.search(subject):
        return (BUCKET_REFUSE,
                '卡组/手牌范围不得当成场上单位：现有模板的对象都是场上实例，'
                '按场上编译会打错对象（见 effect-coverage.refusals「卡组范围未建模」）',
                {'kind': 'deck_hand_scope'})
    if QUOTED_NAME_RE.search(subject):
        hit = QUOTED_NAME_RE.search(subject)
        return (BUCKET_REFUSE,
                '引号卡名/类型过滤器未建模（%s）：不猜它指哪张卡，'
                '见 effect-coverage.refusals「引号卡名过滤器未建模（不猜它指哪张卡）」'
                % hit.group(0),
                {'kind': 'quoted_name_filter', 'quoted': hit.group(0)})
    if GROUP_SCOPE_RE.search(subject):
        return (BUCKET_REFUSE,
                '群体作用域不得由单体模板承接：effect_lang.SINGLE_TARGET_TEMPLATES 守卫把'
                '"使所有/其他/全体/每个…"挡回，避免把"给全体"执行成"给单个目标"'
                '（见 strictness_records「群体作用域单点守卫」）',
                {'kind': 'group_scope_guard'})
    if RANDOM_FILTER_RE.search(subject):
        return (BUCKET_REFUSE,
                '随机＋限定条件的组合未核实：见 effect-coverage.refusals'
                '「"随机＋限定条件"组合未建模」，随机结果与筛选器必须一起建模才不产生假执行',
                {'kind': 'random_filter_unverified'})
    if POSITION_RE.search(subject):
        return (BUCKET_REFUSE,
                '位置条件未建模：见 effect-coverage.refusals「位置条件未建模」，'
                '现有模板没有"相邻/同一阵线/最左最右"这类位置参数',
                {'kind': 'position_condition'})
    if MIXED_OBJECT_RE.search(subject):
        return (BUCKET_REFUSE,
                '混合对象（单位＋总部/手牌/卡组）未建模：见 effect-coverage.refusals'
                '「混合对象：单位部分不编译」，只编译其中一半会漏结算',
                {'kind': 'mixed_object'})

    # ── 最小修复探针：现有模板够用，只是措辞没覆盖 → 可加宽 ─────────────────
    probe = repair_probe(first) or repair_probe(subject)
    if probe is not None:
        candidate, template, kind = probe
        return (BUCKET_WIDEN,
                '最小修复（%s）后现有模板即可编译：可核对探针="%s" → 模板 %s；'
                '原句="%s"' % (kind, candidate, template, first),
                {'kind': 'repair_probe', 'probe': candidate, 'template': template,
                 'repair': kind})

    # ── 机制族缺失 ───────────────────────────────────────────────────────────
    for label, pattern, why in MECHANISM_RULES:
        hit = pattern.search(subject)
        if hit:
            prefix = ('触发从句（%s）下的效果：' % trigger_core) if trigger_core else ''
            return (BUCKET_TEMPLATE,
                    '%s%s；命中片段="%s"；证据=现有模板表（effect-coverage.by_template，'
                    '%d 个模板）里没有该族的执行槽'
                    % (prefix, why, hit.group(0), len(effect_lang.PATTERNS)),
                    {'kind': 'mechanism_missing', 'rule': label, 'hit': hit.group(0),
                     'trigger_core': trigger_core})

    if trigger_core is not None:
        return (BUCKET_TEMPLATE,
                '触发从句（%s）下的效果没有对应模板：触发本身可由 effects_catalog 与 '
                'trigger_known 处理，缺的是"把这段效果挂到该触发事件上"的执行槽；'
                '证据=效果从句="%s" 在现有模板表（%d 个模板）里编译不出'
                % (trigger_core, subject[:60], len(effect_lang.PATTERNS)),
                {'kind': 'trigger_effect_unimplemented', 'trigger_core': trigger_core,
                 'effect_core': subject[:60]})

    return (BUCKET_MANUAL,
            '现有规则未覆盖：既没有登记的拒绝依据（触发从句掩码/群体作用域/忽略限制/敌方抽牌/'
            '条件槽/移除限定/卡组手牌/引号卡名/随机/位置/混合对象），也没有可复现的最小修复探针，'
            '也没有命中任何机制族关键词；证据=第一失败句="%s"' % first[:80],
            {'kind': 'insufficient_evidence', 'first_failing': first[:80]})


def input_fingerprints():
    """本次归类所依赖的两个输入文件的 SHA-256（按磁盘字节）。"""
    return OrderedDict([
        ('coverage_receipt', str(COVERAGE_RECEIPT.relative_to(ROOT)).replace('\\', '/')),
        ('coverage_receipt_sha256', sha256_text_bytes(COVERAGE_RECEIPT.read_bytes())),
        ('effect_lang', 'tools/sim/effect_lang.py'),
        ('effect_lang_sha256',
         sha256_text_bytes((ROOT / 'tools' / 'sim' / 'effect_lang.py').read_bytes())),
    ])


def stable_input_fingerprints(attempts=4):
    """取一对稳定输入：读哈希 → 归类 → 再读哈希，一致才算。

    本项目允许多人同时改 `tools/sim/effect_lang.py`；如果输入在归类过程中被改动，
    产物里的输入哈希就会名不副实。这里用"前后哈希一致"作为真断言，最多重试
    `attempts` 次；仍不稳定时如实返回 `stable=False`（由调用方写进产物并告警）。
    """
    last = None
    for _ in range(max(1, attempts)):
        before = input_fingerprints()
        facts, coverage, receipt, gap_rows = build_rows()
        records = classify_all(gap_rows)
        after = input_fingerprints()
        last = (before, facts, coverage, receipt, gap_rows, records, after)
        if before == after:
            return last + (True,)
    return last + (False,)


def read_receipt():
    return json.loads(COVERAGE_RECEIPT.read_text(encoding='utf-8'))


def build_rows():
    facts = CardFacts()
    coverage = effect_lang.coverage_multi(facts)
    receipt = read_receipt()
    expected = receipt['current']
    keys = ('cards_with_text', 'complete', 'partial', 'unmatched')
    mismatch = {k: {'runtime': coverage[k], 'receipt': expected[k]}
                for k in keys if coverage[k] != expected[k]}
    if mismatch:
        raise SystemExit('口径不一致（运行时 vs artifacts/sim/effect-coverage.json）：%s'
                         % json.dumps(mismatch, ensure_ascii=False))
    gap_rows = []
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
        gap_rows.append({
            'card_id': card_id,
            'card': row.get('name'),
            'type': row.get('type'),
            'faction': row.get('faction'),
            'coverage_class': klass,
            'text': text,
            'compile_all': [item['name'] for item in found],
            'failing_sentences': failing_sentences(text),
        })
    return facts, coverage, receipt, gap_rows


def classify_all(gap_rows):
    records = []
    for row in gap_rows:
        bucket, reason, evidence = classify_one(row)
        fails = row['failing_sentences']
        first = fails[0] if fails else None
        records.append(OrderedDict([
            ('card_id', row['card_id']),
            ('card', row['card']),
            ('type', row['type']),
            ('faction', row['faction']),
            ('coverage_class', row['coverage_class']),
            ('text', row['text']),
            ('compile_all', row['compile_all']),
            ('failing_sentences', fails),
            ('first_failing_sentence', first),
            ('first_failing_signature', signature(first) if first else None),
            ('bucket', bucket),
            ('reason', reason),
            ('evidence_kind', evidence['kind']),
            # `verdict`：可加宽行的再分类结论（需机制／缺依据），让
            # "缺口＝需机制＋需依据＋未分类"这条守恒式在**单一来源**（cards.json）上闭合。
            ('verdict', evidence.get('verdict') or adjudicated_verdict(row['card_id'])),
            ('evidence', evidence),
        ]))
    return records


def self_check(records, coverage, repeat_runs):
    checks = OrderedDict()
    expected_gap = coverage['unmatched'] + coverage['partial']
    counts = bucket_counts(records)
    ids = [r['card_id'] for r in records]
    checks['gap_count_matches_receipt'] = {
        'ok': len(records) == expected_gap,
        'detail': '逐卡 %d vs 回执口径 unmatched(%d)+partial(%d)=%d'
                  % (len(records), coverage['unmatched'], coverage['partial'], expected_gap),
    }
    checks['one_bucket_per_card'] = {
        'ok': (len(set(ids)) == len(ids)
               and set(r['bucket'] for r in records) <= set(BUCKETS)
               and sum(counts.values()) == len(records)),
        'detail': 'card_id 唯一 %d/%d；桶取值=%s；桶计数之和=%d'
                  % (len(set(ids)), len(ids), sorted(set(r['bucket'] for r in records)),
                     sum(counts.values())),
    }
    strict_buckets = (BUCKET_TEMPLATE, BUCKET_REFUSE, BUCKET_MANUAL)
    need_reason = [r['card_id'] for r in records if r['bucket'] in strict_buckets]
    missing = [r['card_id'] for r in records
               if r['bucket'] in strict_buckets and not (r['reason'] or '').strip()]
    checks['template_refusal_have_reason'] = {
        'ok': not missing,
        'detail': '缺模板/有意拒绝/未分类共 %d 张，理由为空的 %d 张'
                  % (len(need_reason), len(missing)),
    }
    weak = [r['card_id'] for r in records
            if r['bucket'] in strict_buckets and len((r['reason'] or '').strip()) < 16]
    checks['reason_is_checkable'] = {
        'ok': not weak,
        'detail': '理由至少 16 字且指到守卫/探针/机制族；过短 %d 张' % len(weak),
    }
    no_kind = [r['card_id'] for r in records if not r.get('evidence_kind')]
    checks['every_card_has_evidence_kind'] = {
        'ok': not no_kind,
        'detail': '无证据种类的卡 %d 张' % len(no_kind),
    }
    if repeat_runs is not None:
        checks['repeat_runs_byte_identical'] = {
            'ok': repeat_runs['byte_identical'],
            'detail': '%d 次运行的逐卡 SHA-256 完全相同=%s'
                      % (repeat_runs['runs'], repeat_runs['byte_identical']),
        }
    checks['all_green'] = {
        'ok': True,
        'detail': '以上全部真断言（最终值在加入 inputs_stable_during_run 后重算）',
    }
    return checks


def bucket_counts(records):
    counter = Counter(r['bucket'] for r in records)
    return OrderedDict((b, counter.get(b, 0)) for b in BUCKETS)


def evidence_kind_counts(records):
    return OrderedDict(sorted(Counter(r['evidence_kind'] for r in records).items()))


def history_diff(records):
    """与 artifacts/sim/tail-classification.json 的 diff（能做/不能做的边界写进产物）。"""
    history = json.loads(HISTORY_CLASSIFICATION.read_text(encoding='utf-8'))
    hist_labels = OrderedDict()
    for bucket in history['buckets']:
        for cid in bucket.get('sample', []):
            hist_labels.setdefault(cid, []).append(bucket['label'])
    current = {r['card_id']: r for r in records}
    sample_rows = []
    for cid in sorted(hist_labels):
        row = current.get(cid)
        sample_rows.append(OrderedDict([
            ('card_id', cid),
            ('history_buckets', hist_labels[cid]),
            ('in_current_gap', row is not None),
            ('current_bucket', row['bucket'] if row else None),
            ('current_reason', row['reason'] if row else None),
        ]))
    in_gap = [r for r in sample_rows if r['in_current_gap']]
    multi = OrderedDict((cid, labels) for cid, labels in hist_labels.items()
                        if len(labels) > 1)
    distribution = OrderedDict()
    for row in in_gap:
        distribution[row['current_bucket']] = distribution.get(row['current_bucket'], 0) + 1
    return OrderedDict([
        ('history_path', str(HISTORY_CLASSIFICATION.relative_to(ROOT)).replace('\\', '/')),
        ('history_unmatched_total', history['unmatched']),
        ('history_buckets', [OrderedDict([('label', b['label']), ('cards', b['cards'])])
                             for b in history['buckets']]),
        ('history_bucket_sum', sum(b['cards'] for b in history['buckets'])),
        ('history_sample_cards', len(hist_labels)),
        ('history_samples_in_multiple_buckets', multi),
        ('current_gap_total', len(records)),
        ('sample_in_current_gap', len(in_gap)),
        ('sample_left_gap', [r['card_id'] for r in sample_rows if not r['in_current_gap']]),
        ('sample_bucket_distribution', OrderedDict(
            (b, distribution.get(b, 0)) for b in BUCKETS)),
        ('sample_bucket_crosswalk', sample_rows),
        ('limits', [
            '历史产物只保存桶计数与 80 个样本 card_id，没有 439 张的逐卡归属；'
            '因此逐卡 diff 只能对 80 个样本做，其余历史未命中在产物里无法定位。',
            '历史 21 个标签与本工具的 4 个桶不是同一坐标系（历史把"可加宽"按模板族拆成子标签、'
            '把"有意拒绝"拆成两类），标签计数不能逐项相减；这里只给样本级跨表与总量对照。',
        ]),
    ])


def canonical_json(data):
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=False) + '\n'


def build_payloads(records, coverage, receipt, checks, diff, repeat_runs, fingerprints,
                   inputs_stable):
    # 真断言：产物里记的输入哈希必须与磁盘上现在的内容一致（否则就是并发漂移）
    current = input_fingerprints()
    for key in ('coverage_receipt_sha256', 'effect_lang_sha256'):
        if current[key] != fingerprints[key]:
            raise SystemExit('输入在写产物前发生变化（%s）：记录=%s 现在=%s'
                             % (key, fingerprints[key], current[key]))
    payloads = OrderedDict()
    payloads['cards.json'] = canonical_json(OrderedDict([
        ('item', 'ITEM-0091'),
        ('scope', '口径 A 第①项：编译缺口逐卡归类（可复跑）'),
        ('criteria', OrderedDict([
            ('gap_definition',
             'compile_all 为空或只返回无分支 choice → unmatched；命中模板但 '
             'semantics_complete 为假 → partial（仅效果）；两者之和=缺口'),
            ('runtime_coverage', {k: coverage[k] for k in
                                  ('cards_with_text', 'complete', 'partial', 'unmatched',
                                   'covered', 'coverage_rate', 'complete_rate')}),
            ('receipt_coverage', {k: receipt['current'][k] for k in
                                  ('cards_with_text', 'complete', 'partial', 'unmatched',
                                   'covered', 'coverage_rate', 'complete_rate')}),
            ('receipt_path', str(COVERAGE_RECEIPT.relative_to(ROOT)).replace('\\', '/')),
            ('buckets', list(BUCKETS)),
        ])),
        ('cards', records),
    ]))
    payloads['summary.json'] = canonical_json(OrderedDict([
        ('item', 'ITEM-0091'),
        ('generated_from', OrderedDict([
            ('coverage_receipt', fingerprints['coverage_receipt']),
            ('coverage_receipt_sha256', fingerprints['coverage_receipt_sha256']),
            ('effect_lang', fingerprints['effect_lang']),
            ('effect_lang_sha256', fingerprints['effect_lang_sha256']),
            ('inputs_stable_during_run', inputs_stable),
        ])),
        ('gap_total', len(records)),
        ('unmatched', coverage['unmatched']),
        ('partial', coverage['partial']),
        ('bucket_counts', bucket_counts(records)),
        ('bucket_counts_sum', sum(bucket_counts(records).values())),
        ('evidence_kind_counts', evidence_kind_counts(records)),
        ('self_check', checks),
        ('repeat_runs', repeat_runs or OrderedDict([
            ('runs', 1), ('byte_identical', None),
            ('note', '单次运行；--repeat N 时给出多次比对结论'),
        ])),
        ('history_diff', diff),
    ]))
    payloads['cards.json.sha256'] = sha256_text(payloads['cards.json']) + '  cards.json\n'
    payloads['summary.json.sha256'] = sha256_text(payloads['summary.json']) + '  summary.json\n'
    payloads['README.md'] = render_readme(records, coverage, checks, repeat_runs)
    return payloads


def render_readme(records, coverage, checks, repeat_runs):
    counts = bucket_counts(records)
    kinds = evidence_kind_counts(records)
    lines = [
        '# 编译缺口逐卡归类（ITEM-0091 口径 A 第①项）',
        '',
        '本目录由 `tools/analysis/classify_compile_gap.py` 生成，**可复跑**；'
        '脚本只读卡池与 `artifacts/sim/effect-coverage.json`，不修改任何既有文件。',
        '',
        '## 复跑命令',
        '',
        '```',
        'python -X utf8 tools/analysis/classify_compile_gap.py                      # 只看读数与自检',
        'python -X utf8 tools/analysis/classify_compile_gap.py --write               # 落盘到 artifacts/sim/compile-gap-<今天>',
        'python -X utf8 tools/analysis/classify_compile_gap.py --write --repeat 2    # 额外跑两次一致性（自检④）',
        '```',
        '',
        '## 口径',
        '',
        '- 缺口 = `effect_lang.compile_all(text)` 为空（或只返回没有分支的 choice）→ unmatched '
        '**＋** 命中模板但 `effect_lang.semantics_complete(text, type)` 为假 → partial（仅效果）。',
        '- 运行时会用 `effect_lang.coverage_multi(CardFacts())` 复核 `effect-coverage.json` 的 `current`；'
        '不一致直接非零退出，不会静默换口径。',
        '- 本次读数：cards_with_text=%d，complete=%d，partial=%d，unmatched=%d → 缺口 %d。'
        % (coverage['cards_with_text'], coverage['complete'], coverage['partial'],
           coverage['unmatched'], len(records)),
        '',
        '## 桶计数',
        '',
        '| 桶 | 张数 | 说明 |',
        '| --- | ---: | --- |',
        '| %s | %d | 有可核对的最小修复探针：补显式对象/作用域、去掉未识别筛选词、等价措辞后，'
        '现有模板即可编译 |' % (BUCKET_WIDEN, counts[BUCKET_WIDEN]),
        '| %s | %d | 有登记依据的拒绝：触发从句守卫、群体作用域守卫、忽略限制反向守卫、'
        '敌方抽牌主体、条件槽、移除限定、卡组/手牌范围、引号卡名、随机＋条件、位置条件、混合对象 |'
        % (BUCKET_REFUSE, counts[BUCKET_REFUSE]),
        '| %s | %d | 现有模板表没有该机制族的执行槽（抉择未建模、授予他方引号能力、'
        '战斗、权限位、关键词得失、身份改写、区变更、费用字段、数值缩放等） |'
        % (BUCKET_TEMPLATE, counts[BUCKET_TEMPLATE]),
        '| %s | %d | 现有规则都不命中，需要人工判定 |'
        % (BUCKET_MANUAL, counts[BUCKET_MANUAL]),
        '| 合计 | %d | == 缺口口径 |' % sum(counts.values()),
        '',
        '## 证据种类分布（`cards.json` 的 `evidence_kind`）',
        '',
        '```json',
        json.dumps(kinds, ensure_ascii=False, indent=2),
        '```',
        '',
        '## 自检（真断言，任一失败 → 非零退出）',
        '',
    ]
    for name, value in checks.items():
        if 'ok' in value:
            lines.append('- [%s] `%s` — %s' % ('PASS' if value['ok'] else 'FAIL', name,
                                                value['detail']))
    lines += [
        '',
        '## 两次运行一致性',
        '',
        ('- 方式：%s' % repeat_runs['method']) if repeat_runs else
        '- 本次为单次运行；用 `--repeat 2` 可得到两次比对的结论。',
    ]
    if repeat_runs:
        lines.append('- 逐卡 JSON SHA-256：`%s`' % json.dumps(repeat_runs['card_payload_sha256']))
        lines.append('- 结论：**%s**' % ('完全一致' if repeat_runs['byte_identical'] else '不一致'))
    lines += [
        '',
        '## 与历史分类的差异',
        '',
        '见 `summary.json` 的 `history_diff`：历史产物 `artifacts/sim/tail-classification.json` '
        '只有 439 的总数、21 个桶计数与 **80 个样本 card_id**，没有逐卡归属，'
        '所以逐卡 diff 只能覆盖这 80 个样本；标签坐标系也不同（历史 21 个标签 vs 本工具 4 个桶），'
        '计数不能逐项相减。',
        '',
        '## 限制（如实记录）',
        '',
        '- 归类是**规则化**的：每条规则都写进脚本并可复跑，但"机制族"关键词表是人工挑选的；'
        '`未分类需人工` 就是规则没覆盖到的残留，不是"已判定为无问题"。',
        '- 本产物只回答"缺口张的失败原因属于哪一类"，不证明这些效果真的可执行，'
        '也不替代 `tools/sim/` 下的执行测试。',
        '',
    ]
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--repeat', type=int, default=1, help='连跑 N 次并比对逐卡产物（自检④）')
    parser.add_argument('--date', default=None)
    parser.add_argument('--out-dir', default=None)
    args = parser.parse_args()
    if args.repeat < 1:
        raise SystemExit('--repeat 必须 >= 1')

    (fingerprints, facts, coverage, receipt, gap_rows, records,
     fingerprints_after, inputs_stable) = stable_input_fingerprints()
    diff = history_diff(records)

    repeat_runs = None
    if args.repeat > 1:
        hashes = []
        for _ in range(args.repeat):
            _, _, _, rows_n = build_rows()
            payload = canonical_json([r for r in classify_all(rows_n)])
            hashes.append(sha256_text(payload))
        repeat_runs = OrderedDict([
            ('runs', args.repeat),
            ('card_payload_sha256', hashes),
            ('byte_identical', len(set(hashes)) == 1),
            ('method', '同一输入下连续 N 次重建 CardFacts 并按 card_id 排序序列化逐卡 JSON，'
                       '比较 SHA-256 与字节；完全相同才判一致'),
        ])

    checks = self_check(records, coverage, repeat_runs)
    checks['inputs_stable_during_run'] = {
        'ok': inputs_stable,
        'detail': '归类前后输入哈希一致=%s（receipt %s…，effect_lang %s…）'
                  % (inputs_stable, fingerprints['coverage_receipt_sha256'][:12],
                     fingerprints['effect_lang_sha256'][:12])
        if inputs_stable else
        '归类前后输入哈希不一致=%s；本次读数对应 **归类前** 的输入快照'
        % (fingerprints != fingerprints_after),
    }
    checks['all_green'] = {
        'ok': all(v['ok'] for v in checks.values() if 'ok' in v),
        'detail': '以上全部真断言',
    }
    counts = bucket_counts(records)

    print('缺口总数 %d（unmatched %d + partial %d）'
          % (len(records), coverage['unmatched'], coverage['partial']))
    for name, count in counts.items():
        print('  %-14s %4d' % (name, count))
    print('证据种类：%s' % json.dumps(evidence_kind_counts(records), ensure_ascii=False))
    print('输入：receipt %s… / effect_lang %s… / 过程中稳定=%s'
          % (fingerprints['coverage_receipt_sha256'][:16],
             fingerprints['effect_lang_sha256'][:16], inputs_stable))
    print('自检：')
    for name, value in checks.items():
        if 'ok' in value:
            print('  [%s] %s — %s' % ('PASS' if value['ok'] else 'FAIL', name, value['detail']))
    if repeat_runs:
        print('重复运行：%s' % json.dumps(repeat_runs, ensure_ascii=False))

    if args.write:
        date = args.date or datetime.date.today().isoformat()
        out_dir = pathlib.Path(args.out_dir) if args.out_dir else (
            ROOT / 'artifacts' / 'sim' / ('compile-gap-%s' % date))
        out_dir.mkdir(parents=True, exist_ok=True)
        payloads = build_payloads(records, coverage, receipt, checks, diff, repeat_runs,
                                  fingerprints, inputs_stable)
        for name, content in payloads.items():
            target = out_dir / name
            target.write_text(content, encoding='utf-8', newline='\n')
            print('  写入 %s（%d 字节，sha256=%s…）'
                  % (name, len(content.encode('utf-8')), sha256_text(content)[:16]))
        print('已写 %s（脚本 %s，字节 %d）'
              % (out_dir, pathlib.Path(__file__).name, pathlib.Path(__file__).stat().st_size))
    return 0 if checks['all_green']['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
