# -*- coding: utf-8 -*-
"""编译缺口 top 族的**机制缺口清单**：把 task-6 的 21 族读数变成可排期的机制表。

## 这份产物回答什么

口径 A 第①项要求"编译缺口逐张归类且拒绝带依据"。task-6 已把 248 张「缺模板-需新机制」
分成 21 族（`artifacts/sim/missing-template-clusters-2026-10-08/`），task-12／task-14 又把
其中的 **S1（缩放 24 张）**与 **C1（抉择 25 张）**做成了逐卡规划器清单。本脚本**只复用这些
既有读数**（不重新分族、不重新编译牌文），把它们投影成三件事：

  1. **逐族**：族名／张数／代表卡与牌文／缺的机制清单／能否只靠措辞放宽／拒绝理由与恢复条件；
  2. **逐卡三分类**：`wording`（只差措辞/锚定放宽，原语已在）／`mechanism`（需机制）／
     `basis`（需依据，不得猜），并允许 `mechanism+basis` 同时成立；
  3. **按张数排序的 top 清单**（便于排期）。

## 分类怎么来的（可核对，不猜）

  · **S1 / C1** 直接用两位规划器的**实测结论**（`scaling_program.audit()` 与
    `choice_program.audit()` 落下的 inventory.json）：S1 的 `verdict==servable` → wording、
    `missing_ledger` → mechanism、`missing_rng_range` → basis；C1 的
    `anchor_only`/`splitter_only` → wording、`basis` → basis、其余（primitive/nested/
    cross_ref/ir_mode/mixed）→ mechanism（mixed 里若含 needs_basis 则记 mechanism+basis）。
  · **其它族**：族本身（task-6 的 `landing`／`minimal_implementation`)＝需机制；
    再按下面 `BASIS_RULES` **逐卡扫**是否另有"依据缺口"（随机细则／卡名族／卡池无字段的
    筛选词／位置／隐藏信息／花费奇偶／混合对象／无账本量／分配口径）。
    每条规则命中都写进逐卡记录（命中片段＋说明），可逐张复核。
  · 措辞放宽的余地也逐族写明：`EM` 的 `EMb`（已接线头只缺 `BODY_SHAPES` 条目）与
    `G1a`（作用域同义写法）与 `T1`（压制类只差声明形状）按变体判成 wording。

## 自检（任一失败 → 非零退出）

  ① 21 族、族张数之和 == 248；② 每张卡只出现一次；③ 三分类之和 == 248；
  ④ 需机制/需依据两个口径给出（含交集说明）；⑤ 每族非空：缺的机制／拒绝理由／恢复条件；
  ⑥ 四个输入文件的 SHA-256 记录在案；⑦ `--repeat N` 逐卡序列化一致。

跑：
    python -X utf8 tools/analysis/compile_gap_mechanisms.py \\
        --json artifacts/sim/compile-gap-mechanisms-20261008/mechanisms.json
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
CLUSTER_DIR = ROOT / 'artifacts' / 'sim' / 'missing-template-clusters-2026-10-08'
DEFAULT_CLUSTERS = CLUSTER_DIR / 'clusters.json'
DEFAULT_CLUSTER_CARDS = CLUSTER_DIR / 'cards.json'
DEFAULT_SCALING = ROOT / 'artifacts' / 'sim' / 'scaling-family-20261008' / 'inventory.json'
DEFAULT_CHOICE = ROOT / 'artifacts' / 'sim' / 'choice-family-20261008' / 'inventory.json'
DEFAULT_OUT_DIR = ROOT / 'artifacts' / 'sim' / 'compile-gap-mechanisms-20261008'

EXPECTED_TOTAL = 248
CLASSES = ('wording', 'mechanism', 'basis', 'mechanism+basis')
CLASS_LABELS = {
    'wording': '只差措辞/锚定放宽（原语已在）',
    'mechanism': '需机制',
    'basis': '需依据（不得猜）',
    'mechanism+basis': '需机制＋需依据',
}

# ── 逐族：缺的机制／措辞余地／拒绝理由与恢复条件（＝task-6 读数的归纳，来源逐条标注）──
# source: 'task-6 clusters.landing/minimal_implementation' / 'task-12 scaling planner' /
#         'task-14 choice planner' / '本轮归纳（基于 task-3/6 的实测读数）'
FAMILY_MECHANISMS = {
    'C1': {
        'items': ['限定词/宾语位「或」的拆分规则（共享尾部展开）',
                  '分支锚定表条目（按名字调用既有模板）',
                  '缺失原语：预报、揭示、移至前线、双方进行两次、失去词条、群体重甲、群体临时攻防、'
                  '卡组顶按兵种抽取',
                  '抉择 IR 新模式："两项都触发"',
                  '跨支指代（"其"指上一支的对象）'],
        'wording_capable': '部分可（6 张：2 张只差拆分规则，4 张只差锚定/形状/词表条目）',
        'refusal_reason': '19 张缺机制或缺依据：预报/揭示/移至前线/双方两次/失去词条/群体重甲/'
                          '群体临时攻防/卡组顶按兵种抽取（无原语）；卡名族抽牌、奇数偶数花费、'
                          '混合对象、伤害目标未写明（缺依据）；跨支指代与"两项都触发"（IR 缺口）；'
                          '嵌套「或」需要拆分口径',
        'recovery_condition': '先加拆分规则（120mm_m1_gun／escort_group 的展开已实测 verified）'
                              '与锚定条目（5th_rangers／air_power／sortie／supply_priorities）；'
                              '其余按"缺原语/缺依据"逐项立依据后再排期',
        'source': 'task-14 choice planner（逐卡实测）',
    },
    'C2': {
        'items': ['被授予能力的挂载载体（实例／手牌／卡组／总部）',
                  '授予触发的事件消费者（亡计／回合开始／使用时…）',
                  '限制式 flags 消费者（已有无法撤退／无法被抑制／无法攻击敌方总部 3 个）'],
        'wording_capable': '部分可（少数限制式已有 flags 消费者，如 firewall／no_retreat）',
        'refusal_reason': '挂载目标可能是手牌/卡组/总部（非场上实例，现无载体）；'
                          '被授予能力的触发时点无官方条文（officially_verified=false）',
        'recovery_condition': '先登记"能力挂载载体＋触发时点"口径（RULE-KARDS-0002），再实现',
        'source': 'task-6 clusters.landing/minimal_implementation',
    },
    'C3': {
        'items': ['整卡守卫/择优放宽（effect_lang._matches）', '临时时域（"下个回合"）解析'],
        'wording_capable': '不能（改 effect_lang 整卡守卫会影响全池 1553 张的择优结果）',
        'refusal_reason': '"下个回合"的持续时点无官方条文；改共享择优必须用 effect_snapshot 守卫',
        'recovery_condition': '先定时域口径，再用快照守卫守住逐卡不变，才动 effect_lang',
        'source': 'task-6 clusters.risks',
    },
    'D1': {
        'items': ['replacement 规格（触发事件／被替换的结果／替代结算）',
                  'damage.py 扣血前钩子', '离场/弃牌写点前的钩子'],
        'wording_capable': '不能（替换语义必须在结果发生前拦截）',
        'refusal_reason': '多个替换同时存在时的结算顺序无官方条文',
        'recovery_condition': '先定"先倍率/再减伤/最后上限"之外的替换优先级口径',
        'source': 'task-6 clusters.minimal_implementation',
    },
    'I1': {
        'items': ['实例身份改写／复制／同名', 'owner 切换与随之的状态口径（召唤失调/光环/胜负）'],
        'wording_capable': '不能',
        'refusal_reason': '"转换后是否触发部署/亡计""复制体是否带原状态"无依据'
                          '（trigger_families 把 converted 判 unclear）',
        'recovery_condition': '先立转换/复制的语义口径（含是否触发部署）',
        'source': 'task-6 clusters.minimal_implementation',
    },
    'B1': {
        'items': ['主动对战动作（选目标＋双向伤害）', '溢出伤害转移到总部',
                  '群体对战伤害上限/倍率（passives 现只读本单位牌文）',
                  '「对战词条数」计数依据'],
        'wording_capable': '部分可（162nd_regiment／71st_zhytomyr 只差把 passives 的读取扩到群体）',
        'refusal_reason': '「对战词条数」的词条口径无依据（哪些词条算对战词条、是否含授予）',
        'recovery_condition': '先定"对战词条"定义（卡池字段或词表）',
        'source': 'task-6 clusters + task-12 的近失读数',
    },
    'T1': {
        'items': ['指向/指定声明形状', '"只有声明、没有后续效果"的运行时结算口径'],
        'wording_capable': '部分可（bl_4_5_medium_gun「压制 1 个敌方单位」只差声明形状；'
                           'suppress_target 原语已在）',
        'refusal_reason': '单句声明没有后续效果时该做什么没有口径；筛选词依赖 '
                          '_parse_unit_filter 的同一份词表',
        'recovery_condition': '先定"只声明目标"的运行时行为（是否只绑靶、不结算）',
        'source': 'task-6 clusters + 本轮归纳',
    },
    'E1': {
        'items': ['moved 事件 ＋ move_front 文本头（movement.py:70，trigger_families 估 3 行）',
                  '观察者正文形状（复用 BODY_SHAPES）'],
        'wording_capable': '不能（需要新排队点）',
        'refusal_reason': '换区写点要收敛成单一入口，否则漏发/重发；与"部署"必须分开（换区不改身份）',
        'recovery_condition': '先收敛 movement 的换区写点，再发 moved',
        'source': 'task-6 clusters.landing',
    },
    'E2': {
        'items': ['attacked / targeted 事件（combat.py:48 判定完目标、扣血前）',
                  '＋N 花费依赖 R1 的费用写入'],
        'wording_capable': '不能',
        'refusal_reason': '"指向"与"攻击"是两件事（指令不产生对战伤害），必须分开发事件',
        'recovery_condition': '先收敛选靶/攻击写点（含指令选靶处）',
        'source': 'task-6 clusters.landing',
    },
    'E3': {
        'items': ['attacked_by_self 事件（combat.py:78 前，与 dealt_damage 并列）',
                  '正文依赖 R1（加价）/ S1（缩放）/ I1（身份）'],
        'wording_capable': '不能',
        'refusal_reason': '"攻击了但伤害为 0/被免疫"时是否算"攻击时"必须明确',
        'recovery_condition': '先定该时点口径（与 dealt_damage 的分工）',
        'source': 'task-6 clusters.landing',
    },
    'E4': {
        'items': ['「攻击并消灭 N 个单位后」的复合判定（事件＋本次是否消灭的结果标记）'],
        'wording_capable': '不能',
        'refusal_reason': '是否消灭/计数的口径未定（trigger_families 判该族 unclear，'
                          '无既有落点可复用）',
        'recovery_condition': '先登记口径决策（RULE-KARDS-0002），再在 combat 结算后回填结果',
        'source': 'task-6 clusters.risks',
    },
    'EM': {
        'items': ['弃掉／修复／洗切／区变更／晋升／使用 的排队点',
                  '对应写点收敛（deck.py／_repair／区变更写点／promotion.py／play_order）',
                  'BODY_SHAPES 正文形状条目（已接线头）'],
        'wording_capable': '部分可（EMb 的子类只差 BODY_SHAPES 条目：目前已接线头、原语已在）',
        'refusal_reason': '"被完全修复""加入手牌"等写点分散，收敛前接线会漏发；'
                          '"对敌方总部造成同等伤害"需要事件负载字段（damaged.amount）',
        'recovery_condition': '先收敛各写点到单一入口（弃牌/修复/洗切/区变更）',
        'source': 'task-6 clusters.landing（trigger_families 同注）',
    },
    'R1': {
        'items': ['加价（+N 花费／行动花费）', '交换攻击力↔行动花费', '临时费用时域（本回合/直到下个回合）',
                  '衍生量（花费之和／最低／最高／本回合已花费指挥点）'],
        'wording_capable': '不能（要写费用字段与消费点；set_cost_zero 等既有模板只覆盖一部分）',
        'refusal_reason': '费用是面板真源，必须复用既有模板与字段（另立一套＝第二套真相）；'
                          '临时费用的恢复时点需要口径',
        'recovery_condition': '先定费用字段写点与临时费用恢复时点',
        'source': 'task-6 clusters.minimal_implementation',
    },
    'S1': {
        'items': ['过滤计数依据（每有 1 个<筛选>）', '统计量依据（单位类型数／攻击力和／单位数）',
                  '区间与阈值（0-2 点伤害／攻击力不小于 N）'],
        'wording_capable': '部分可（21 张形状可判定 → 只差接线；其中 18 张需新增消费点/扩契约）',
        'refusal_reason': '133rd_ironman／seagull 需要逐回合账本（位置账本／总部掉血累加器）；'
                          'convoy_attack 需要随机整数区间 API 与分布依据（Rng 无区间 API）',
        'recovery_condition': '先建逐回合账本与 Rng 区间 API，并核定区间分布口径',
        'source': 'task-12 scaling planner（逐卡实测）',
    },
    'L1': {
        'items': ['限制规格 ＋ 四个消费者（combat/actions/movement/turn_flow）',
                  '「至多 N 个单位／至多 1 张指令」的每回合重置口径'],
        'wording_capable': '不能（消费者分散在共享热点，不能并行）',
        'refusal_reason': '计数上限的重置时点；「无视重甲」需要重甲在伤害结算里的同一份口径',
        'recovery_condition': '先收敛限制规格与重置时点，再逐消费者接线',
        'source': 'task-6 clusters.risks',
    },
    'K1': {
        'items': ['失去词条的写点收敛', '群体授予词条（光环提供词条，不只数值）', '钳击配对状态'],
        'wording_capable': '部分可（获得类词条只差锚定/词表条目，如 动员／冲击 已在 '
                           'keywords.KEYWORD_NAMES 但不在 grant_keyword 词表）',
        'refusal_reason': '失去词条会影响 CardFacts.effective_text()，写点分散前接线会漏改；'
                          '「钳击」的配对口径（是否同一阵线、同伴离场）无依据',
        'recovery_condition': '先收敛词条状态写点，并登记钳击配对口径',
        'source': 'task-6 clusters.risks + task-14 实测（动员/冲击 词表缺口）',
    },
    'P1': {
        'items': ['筛选词表（德国中型或重型坦克／海军牌／主国空军／特种单位／卡名前缀；'
                  '反制已有 countermeasure 类型，只缺词表条目）',
                  '花费最低/最高排序依据', '区变更统一写点'],
        'wording_capable': '部分可（"完全修复所有单位"等只差锚定条目；「反制」只差词表条目）',
        'refusal_reason': '「海军牌」「主国」「特种」等卡池**没有对应字段**，无依据不得猜；'
                          '「抽取等同于敌方单位数」依赖 S1；区变更写点分散',
        'recovery_condition': '先补卡池字段或取得官方依据（逐词登记），否则保持拒绝',
        'source': 'task-6 clusters.risks + 本轮卡池字段实测（type=countermeasure 已有）',
    },
    'G1': {
        'items': ['作用域同义写法（对所有目标／所有单位＝双方）', '"受到本单位伤害的单位"事件账本'],
        'wording_capable': '部分可（G1a 1 张只差作用域措辞：aoe_damage_all 已在）',
        'refusal_reason': '「本回合对哪些单位造成过伤害」需要 dealt_damage 事件账本与回合重置口径，'
                          '判不出来必须整条拒绝',
        'recovery_condition': '先建事件账本（damage.py 的 dealt_damage）并定重置时点',
        'source': 'task-12 的近失读数 + task-6 clusters.landing',
    },
    'W1': {
        'items': ['天气状态机（晴天／降雨／风暴）', '揭示／隐蔽动作'],
        'wording_capable': '不能',
        'refusal_reason': '预报既无触发点、也无效果含义的官方条文（trigger_families 判 unclear）；'
                          '天气对结算的影响未核实',
        'recovery_condition': '先取官方依据（或所有者裁定），否则保持拒绝',
        'source': 'task-6 clusters.risks',
    },
    'N1': {
        'items': ['可判定的条件谓词表（事件量／场面量／状态量）'],
        'wording_capable': '不能',
        'refusal_reason': '「本回合是否被消灭／敌方是否部署过」需要事件累计量；判不出来必须整条拒绝',
        'recovery_condition': '先建事件累计量（与 E 族共用）',
        'source': 'task-6 clusters.minimal_implementation',
    },
    'E11': {
        'items': ['触发次数倍增（触发两次／额外触发一次）', '主动触发已有事件', '相位推进（结束回合）'],
        'wording_capable': '不能',
        'refusal_reason': '倍增若做在观察者层会与"多个观察者"叠加产生双倍结算；'
                          '「非指向部署」需要部署事件加标记',
        'recovery_condition': '先定倍增落点与显式分工（如 turn_end 那样写成测试钉住）',
        'source': 'task-6 clusters.risks',
    },
    'X1': {
        'items': ['待人工（本批实测为空）'],
        'wording_capable': '不适用',
        'refusal_reason': '本批实测残留 0 张（规则表覆盖全部 248）',
        'recovery_condition': '不适用',
        'source': 'task-6 自检',
    },
}

# ── 逐卡"依据缺口"规则（命中即记 basis；每条都写进逐卡记录，可复核）──────────
# `scope='sentence'` 的规则**只在失败句上**扫（失败句为空＝整卡级证据，如授予他方能力/
# 抉择，此时引号里是"被授予的能力正文"，其缺什么属另一族的范围，不能算本卡的依据缺口）；
# `scope='any'` 的规则在失败句（没有则整卡牌文）上扫。
BASIS_RULES = (
    ('随机细则未核实', re.compile(r'随机|分别'), 'any',
     '随机落点/分配的细则未核实（randomness.Rng 只有 shuffle/pick/choose）'),
    ('卡名(族)过滤器', re.compile(r'[“"][^”"：。，]{1,12}[”"]|喷火'), 'sentence',
     '按卡名/卡名族过滤未建模：不猜指哪一张（实测"喷火"命中卡池 6 个卡号）'),
    ('卡池无字段的筛选词', re.compile(r'海军|主国|特种|精英|流亡'), 'sentence',
     '卡池无对应字段（海军/主国/特种/精英/流亡…），无依据不得猜；'
     '反制**不**在此列（卡池有 countermeasure 类型，只是 TYPE_WORDS 缺词 → 属措辞/词表）'),
    ('位置/阵线口径', re.compile(r'相邻|最左|最右|同一阵线'), 'any',
     '真正的"位置"关系（相邻/最左最右/同一阵线）口径未建模；'
     '「前线所有单位」不在本列（阵线作用域有 ZONE_WORDS，属形状/阵营口径）'),
    ('隐藏信息', re.compile(r'明牌'), 'any',
     '隐藏信息口径未建模（对手手牌默认不可见；明牌状态无字段）'),
    ('花费奇偶', re.compile(r'奇数花费|偶数花费'), 'any',
     '花费奇偶筛选依据未建模'),
    ('混合对象', re.compile(r'(单位|陆军|空军|坦克|步兵)[^。]{0,4}(和|与|及)[^。]{0,4}(总部|手牌|卡组)'),
     'any', '混合对象（单位＋总部/手牌/卡组）：只结算一半会漏'),
    ('无账本/事件量', re.compile(r'对战词条数|修复数值|本局|此前每有|累计|行动次数'), 'any',
     '需要事件量/逐回合账本（当前无该账本）'),
    ('多次施加的分配口径', re.compile(r'每有 ?1 ?个[^。]{0,20}使 ?1 ?个[^。]{0,12}获得一次'), 'any',
     '"N 次施加到同一目标 vs 分配给 N 个目标"未写明'),
)

# 变体级：这些子类只差形状表条目/措辞（原语已在）
WORDING_VARIANTS = {
    'EMb-已接线头缺正文形状': '事件头已接线，只差 event_program.BODY_SHAPES 条目',
    'G1a-作用域措辞': '作用域同义写法（aoe_damage_all 已在，只吃"所有敌方单位"）',
}


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def canonical_json(data):
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=False) + '\n'


def read_json(path):
    raw = pathlib.Path(path).read_bytes()
    return json.loads(raw.decode('utf-8')), sha256_bytes(raw), len(raw)


def _basis_gap(card):
    """逐卡依据缺口扫描：见 BASIS_RULES 的 `scope` 约定；返回值带命中文本与出处。"""
    failing = (card.get('first_failing_sentence') or '').strip()
    primary = failing or card['text']
    for name, pattern, scope, why in BASIS_RULES:
        if scope == 'sentence' and not failing:
            continue
        # 授予他方能力：句里的引号是"被授予的能力正文"，不是本卡的过滤器；
        # 其正文缺什么属另一族的范围（本例的主缺口是挂载载体）
        if name == '卡名(族)过滤器' and card.get('evidence_kind') == 'granted_ability_stripped':
            continue
        match = pattern.search(primary)
        if match:
            return {'rule': name, 'hit': match.group(0), 'why': why,
                    'scanned': 'failing_sentence' if failing else 'card_text'}
    return None


def classify_card(card, scaling_by_id, choice_by_id):
    """逐卡三分类：复用 S1/C1 规划器的实测结论，其余族按族类别＋依据规则投影。"""
    card_id = card['card_id']
    family = card['family']
    text = card.get('first_failing_sentence') or card['text']
    basis = _basis_gap(card)
    source = 'task-6 分族投影'
    if family == 'S1' and card_id in scaling_by_id:
        row = scaling_by_id[card_id]
        source = 'task-12 scaling planner'
        if row['verdict'] == 'servable':
            return ('wording', {'rule': 'all_branches_mapped',
                                'why': '形状可判定（plan 产出）→ 只差接线；needs_new_step=%s'
                                       % row.get('needs_new_step')}, source)
        kind = (row.get('refusal') or {}).get('kind')
        if kind == 'missing_rng_range':
            return ('basis', {'rule': kind, 'why': (row['refusal'] or {}).get('reason')}, source)
        if kind == 'missing_ledger':
            return ('mechanism', {'rule': kind, 'why': (row['refusal'] or {}).get('reason')}, source)
        return ('mechanism', {'rule': str(kind), 'why': (row.get('refusal') or {}).get('reason')},
                source)
    if family == 'C1' and card_id in choice_by_id:
        row = choice_by_id[card_id]
        source = 'task-14 choice planner'
        label = row['gap_label']
        if label in ('anchor_only', 'splitter_only'):
            return ('wording', {'rule': label, 'why': row['gap_label_text']}, source)
        if label == 'basis':
            return ('basis', {'rule': label, 'why': row['gap_label_text']}, source)
        if label == 'mixed':
            kinds = {item['gap_kind'] for item in (row.get('refusal') or {}).get('branch_failures', [])}
            if 'needs_basis' in kinds:
                return ('mechanism+basis', {'rule': label,
                                            'why': '分支级缺口同时含 needs_basis 与机制缺口'}, source)
            return ('mechanism', {'rule': label, 'why': row['gap_label_text']}, source)
        return ('mechanism', {'rule': label, 'why': row['gap_label_text']}, source)
    variant = card.get('variant') or ''
    if variant in WORDING_VARIANTS:
        return ('wording', {'rule': 'variant:%s' % variant,
                            'why': WORDING_VARIANTS[variant]}, 'task-6 变体读数')
    if family == 'T1' and re.search(r'压制|抑制', text):
        return ('wording', {'rule': 'suppress_declaration',
                            'why': 'suppress_target 原语已在，只差声明形状'}, '本轮归纳（近失读数）')
    if family == 'T1' and re.match(r'^(?:部署：)?(?:指向|指定) ?1 ?个[^，。]*$',
                                   card['text'].strip()):
        return ('basis', {'rule': 'bare_declaration',
                          'why': '只有声明、没有后续效果：运行时结算口径未定'}, '本轮归纳')
    if basis:
        return ('mechanism+basis', basis, 'BASIS_RULES 逐卡扫描')
    return ('mechanism', {'rule': 'family:%s' % family,
                          'why': '族本身＝需机制（见 FAMILY_MECHANISMS）'}, source)


def audit(clusters_path, cards_path, scaling_path, choice_path):
    clusters, clusters_sha, clusters_size = read_json(clusters_path)
    cluster_cards, cards_sha, cards_size = read_json(cards_path)
    scaling, scaling_sha, scaling_size = read_json(scaling_path)
    choice, choice_sha, choice_size = read_json(choice_path)
    scaling_by_id = {row['card_id']: row for row in scaling['cards']}
    choice_by_id = {row['card_id']: row for row in choice['cards']}

    family_cards = {}
    for card in cluster_cards['cards']:
        family_cards.setdefault(card['family'], []).append(card)

    records = []
    for card in cluster_cards['cards']:
        gap_class, evidence, source = classify_card(card, scaling_by_id, choice_by_id)
        records.append(OrderedDict((
            ('card_id', card['card_id']),
            ('name', card.get('name')),
            ('family', card['family']),
            ('variant', card.get('variant')),
            ('evidence_kind', card.get('evidence_kind')),
            ('text', card['text']),
            ('first_failing_sentence', card.get('first_failing_sentence')),
            ('gap_class', gap_class),
            ('class_source', source),
            ('class_evidence', evidence),
        )))
    records.sort(key=lambda row: (row['family'], row['card_id']))

    by_family = {}
    for record in records:
        by_family.setdefault(record['family'], []).append(record)

    family_rows = []
    for family in clusters['families']:
        key = family['key']
        members = by_family.get(key, [])
        classes = Counter(row['gap_class'] for row in members)
        meta = FAMILY_MECHANISMS.get(key, {})
        mechanism_count = classes['mechanism'] + classes['mechanism+basis']
        basis_count = classes['basis'] + classes['mechanism+basis']
        wiring = []
        for row in members:
            if row['gap_class'] == 'wording':
                wiring.append(row['card_id'])
        family_rows.append(OrderedDict((
            ('key', key),
            ('title', family['title']),
            ('cards', family['cards']),
            ('class_counts', OrderedDict((name, classes.get(name, 0)) for name in CLASSES)),
            ('needs_mechanism', mechanism_count),
            ('needs_basis', basis_count),
            ('wording_only', classes.get('wording', 0)),
            ('mechanisms', list(meta.get('items', []))),
            ('wording_capable', meta.get('wording_capable')),
            ('refusal_reason', meta.get('refusal_reason')),
            ('recovery_condition', meta.get('recovery_condition')),
            ('mechanism_source', meta.get('source')),
            ('parallel', family.get('parallel')),
            ('landing', family.get('landing')),
            ('cross_needs', family.get('cross_needs')),
            ('representatives', [
                OrderedDict((('card_id', rep['card_id']), ('name', rep['name']),
                             ('quote', rep['quote']))) for rep in family.get('representatives', [])[:3]]),
            ('wording_cards', [row['card_id'] for row in members if row['gap_class'] == 'wording']),
            ('basis_cards', [row['card_id'] for row in members
                             if row['gap_class'] in ('basis', 'mechanism+basis')]),
            ('mechanism_cards', [row['card_id'] for row in members
                                 if row['gap_class'] in ('mechanism', 'mechanism+basis')]),
        )))
    family_rows.sort(key=lambda row: (-row['cards'], row['key']))
    top = [OrderedDict((('key', row['key']), ('title', row['title']), ('cards', row['cards']),
                        ('needs_mechanism', row['needs_mechanism']),
                        ('needs_basis', row['needs_basis']),
                        ('wording_only', row['wording_only']),
                        ('parallel', row['parallel']),
                        ('mechanisms', row['mechanisms'][:2]),
                        ('refusal_reason', row['refusal_reason'])))
           for row in family_rows if row['cards'] > 0]

    class_totals = Counter(row['gap_class'] for row in records)
    mechanism_total = class_totals['mechanism'] + class_totals['mechanism+basis']
    basis_total = class_totals['basis'] + class_totals['mechanism+basis']
    summary = OrderedDict((
        ('families', len([row for row in family_rows if row['cards'] > 0])),
        ('cards', len(records)),
        ('family_count_sum', sum(row['cards'] for row in family_rows)),
        ('class_counts', OrderedDict((name, class_totals.get(name, 0)) for name in CLASSES)),
        ('class_sum', sum(class_totals.get(name, 0) for name in CLASSES)),
        ('needs_mechanism', mechanism_total),
        ('needs_basis', basis_total),
        ('overlap_mechanism_basis', class_totals.get('mechanism+basis', 0)),
        ('wording_only', class_totals.get('wording', 0)),
        ('mechanism_total_note', '需机制＝mechanism ＋ mechanism+basis；'
                                 '需依据＝basis ＋ mechanism+basis（两口径有重叠，'
                                 '重叠张数＝overlap_mechanism_basis）'),
        ('inputs', OrderedDict((
            ('clusters', str(pathlib.Path(clusters_path).relative_to(ROOT)).replace('\\', '/')),
            ('clusters_sha256', clusters_sha), ('clusters_bytes', clusters_size),
            ('cluster_cards', str(pathlib.Path(cards_path).relative_to(ROOT)).replace('\\', '/')),
            ('cluster_cards_sha256', cards_sha), ('cluster_cards_bytes', cards_size),
            ('scaling_inventory',
             str(pathlib.Path(scaling_path).relative_to(ROOT)).replace('\\', '/')),
            ('scaling_inventory_sha256', scaling_sha), ('scaling_inventory_bytes', scaling_size),
            ('choice_inventory', str(pathlib.Path(choice_path).relative_to(ROOT)).replace('\\', '/')),
            ('choice_inventory_sha256', choice_sha), ('choice_inventory_bytes', choice_size),
        ))),
    ))
    return records, family_rows, top, summary, clusters


def self_check(records, family_rows, summary, clusters):
    checks = OrderedDict()
    checks['families_21'] = {
        'ok': summary['families'] == 21,
        'detail': '非空族 %d vs 期望 21' % summary['families'],
    }
    checks['family_count_sum_248'] = {
        'ok': summary['family_count_sum'] == EXPECTED_TOTAL,
        'detail': '族张数之和 %d vs 期望 %d' % (summary['family_count_sum'], EXPECTED_TOTAL),
    }
    ids = [row['card_id'] for row in records]
    checks['one_row_per_card'] = {
        'ok': len(set(ids)) == len(ids) == EXPECTED_TOTAL,
        'detail': '逐卡 %d，唯一 card_id %d' % (len(ids), len(set(ids))),
    }
    checks['class_sum_248'] = {
        'ok': summary['class_sum'] == EXPECTED_TOTAL,
        'detail': '三分类之和 %d vs 期望 %d（%s）'
                  % (summary['class_sum'], EXPECTED_TOTAL, dict(summary['class_counts'])),
    }
    checks['needs_split_reported'] = {
        'ok': (summary['needs_mechanism'] + summary['needs_basis']
               - summary['overlap_mechanism_basis'] + summary['wording_only'] == EXPECTED_TOTAL),
        'detail': '需机制 %d ＋ 需依据 %d − 交集 %d ＋ 只差措辞 %d == %d'
                  % (summary['needs_mechanism'], summary['needs_basis'],
                     summary['overlap_mechanism_basis'], summary['wording_only'],
                     summary['needs_mechanism'] + summary['needs_basis']
                     - summary['overlap_mechanism_basis'] + summary['wording_only']),
    }
    missing = [row['key'] for row in family_rows
               if row['cards'] > 0 and not (row['mechanisms'] and row['refusal_reason']
                                            and row['recovery_condition'])]
    checks['every_family_explained'] = {
        'ok': not missing,
        'detail': '缺机制/拒绝理由/恢复条件的族：%s' % (missing or '无'),
    }
    planner_cards = {row['card_id'] for row in records
                     if row['class_source'].startswith('task-1')}
    checks['planner_readings_reused'] = {
        'ok': len(planner_cards) >= 49,
        'detail': '复用 task-12/14 规划器实测结论的卡数 %d（S1+C1 共 49）' % len(planner_cards),
    }
    checks['input_hashes_recorded'] = {
        'ok': all(len(summary['inputs'][key]) == 64 for key in summary['inputs']
                  if key.endswith('sha256')),
        'detail': '记录了 %d 个输入文件的 SHA-256'
                  % len([key for key in summary['inputs'] if key.endswith('sha256')]),
    }
    checks['all_green'] = {'ok': None, 'detail': '以上全部真断言'}
    return checks


def render_readme(summary, top, family_rows, checks):
    lines = []
    add = lines.append
    add('# 编译缺口 top 族的机制缺口清单（248 张「缺模板」→ 21 族）')
    add('')
    add('由 `tools/analysis/compile_gap_mechanisms.py` 生成；**只复用既有分族读数**'
        '（task-6 的 21 族 ＋ task-12 的 S1 规划器 ＋ task-14 的 C1 规划器），不重新分族、'
        '不重新编译牌文，也不修改任何既有文件。')
    add('')
    add('## 复跑')
    add('')
    add('```')
    add('python -X utf8 tools/analysis/compile_gap_mechanisms.py \\')
    add('    --json artifacts/sim/compile-gap-mechanisms-20261008/mechanisms.json')
    add('```')
    add('')
    add('## 读数')
    add('')
    add('- 非空族 **%d**，逐卡 **%d**（族张数之和 %d）'
        % (summary['families'], summary['cards'], summary['family_count_sum']))
    add('- 三分类：**只差措辞/锚定 %d**｜**需机制 %d**｜**需依据（不得猜）%d**｜'
        '需机制＋需依据 %d（合计 %d）'
        % (summary['class_counts']['wording'], summary['class_counts']['mechanism'],
           summary['class_counts']['basis'], summary['class_counts']['mechanism+basis'],
           summary['class_sum']))
    add('- 两个口径：**需机制合计 %d**（mechanism＋交集）／**需依据合计 %d**'
        '（basis＋交集，交集 %d 张同时成立）'
        % (summary['needs_mechanism'], summary['needs_basis'], summary['overlap_mechanism_basis']))
    add('')
    add('## top 清单（按张数排序）')
    add('')
    add('| # | 族 | 张数 | 需机制 | 需依据 | 只差措辞 | 并行 | 缺的机制（前 2 项） | 拒绝理由（摘要） |')
    add('|---:|---|---:|---:|---:|---:|---|---|---|')
    for index, row in enumerate(top, 1):
        add('| %d | `%s` %s | %d | %d | %d | %d | %s | %s | %s |'
            % (index, row['key'], row['title'], row['cards'], row['needs_mechanism'],
               row['needs_basis'], row['wording_only'], row['parallel'],
               '；'.join(row['mechanisms']) or '—',
               (row['refusal_reason'] or '—').replace('|', '／')))
    add('')
    add('## 逐族明细')
    for row in family_rows:
        if row['cards'] == 0:
            continue
        add('### `%s` %s（%d 张）' % (row['key'], row['title'], row['cards']))
        add('- 分类：只差措辞 %d｜需机制 %d｜需依据 %d｜需机制＋需依据 %d'
            % (row['class_counts']['wording'], row['class_counts']['mechanism'],
               row['class_counts']['basis'], row['class_counts']['mechanism+basis']))
        add('- **缺的机制**：%s' % '；'.join(row['mechanisms']) or '—')
        add('- **能否只靠措辞放宽**：%s' % row['wording_capable'])
        add('- **拒绝理由**：%s' % row['refusal_reason'])
        add('- **恢复条件**：%s' % row['recovery_condition'])
        add('- 读数来源：%s｜并行：%s' % (row['mechanism_source'], row['parallel']))
        add('- 落点：%s' % row['landing'])
        if row['representatives']:
            add('- 代表卡：' + '；'.join('`%s`「%s」%s'
                                        % (rep['card_id'], rep['name'], rep['quote'][:40])
                                        for rep in row['representatives']))
        if row['wording_cards']:
            add('- 只差措辞/锚定（可先接）：%s' % '、'.join(row['wording_cards']))
        if row['basis_cards']:
            add('- **缺依据（必须保持拒绝）**：%s' % '、'.join(row['basis_cards']))
        add('')
    add('## 自检（真断言）')
    add('')
    for name, value in checks.items():
        if value['ok'] is None:
            continue
        add('- [%s] `%s` — %s' % ('PASS' if value['ok'] else 'FAIL', name, value['detail']))
    add('')
    add('## 限制（未宣称）')
    add('')
    add('- 清单是**排期输入**，不是完成证据：每族的"缺的机制"要在实现并接线后用执行测试验收。')
    add('- 逐卡分类是**既有读数的规则投影**：S1/C1 用规划器实测结论，其余族按"族＝需机制"＋'
        '`BASIS_RULES` 扫描记依据缺口；每条命中都写进 `mechanisms.json` 的逐卡记录，可复核。')
    add('- `需机制` 与 `需依据` 两个口径有 %d 张交集（同一张既缺机制又缺依据）；'
        '两者相加减去交集 = 248（自检⑤）。' % summary['overlap_mechanism_basis'])
    add('- `officially_verified=false`：本产物不含客户端行为依据。')
    add('')
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description='编译缺口 21 族的机制缺口清单（复用既有分族读数）')
    parser.add_argument('--json', default=str(DEFAULT_OUT_DIR / 'mechanisms.json'))
    parser.add_argument('--readme', default='')
    parser.add_argument('--clusters', default=str(DEFAULT_CLUSTERS))
    parser.add_argument('--cluster-cards', default=str(DEFAULT_CLUSTER_CARDS))
    parser.add_argument('--scaling', default=str(DEFAULT_SCALING))
    parser.add_argument('--choice', default=str(DEFAULT_CHOICE))
    parser.add_argument('--repeat', type=int, default=1)
    parser.add_argument('--no-readme', action='store_true')
    args = parser.parse_args()
    if args.repeat < 1:
        raise SystemExit('--repeat 必须 >= 1')

    runs = []
    for _ in range(args.repeat):
        records, family_rows, top, summary, clusters = audit(
            args.clusters, args.cluster_cards, args.scaling, args.choice)
        runs.append(canonical_json(records))
    hashes = [sha256_bytes(run.encode('utf-8')) for run in runs]

    checks = self_check(records, family_rows, summary, clusters)
    checks['repeat_runs_identical'] = {
        'ok': len(set(hashes)) == 1,
        'detail': '%d 次运行的逐卡 JSON SHA-256：%s' % (args.repeat, json.dumps(hashes)),
    }
    checks['all_green'] = {
        'ok': all(value['ok'] for value in checks.values() if value['ok'] is not None),
        'detail': '以上全部真断言',
    }

    payload = OrderedDict((
        ('item', 'ITEM-0091'),
        ('scope', '口径 A 第①项：248 张「缺模板」21 族 → 机制缺口清单（需机制／需依据）'),
        ('generated_by', 'tools/analysis/compile_gap_mechanisms.py'),
        ('criteria', OrderedDict((
            ('reuse', '只复用 task-6 的 21 族读数（clusters.json／cards.json）与 task-12／task-14 '
                      '的 S1／C1 规划器实测结论；不重新分族、不重新编译牌文'),
            ('classes', CLASS_LABELS),
            ('basis_rules', [{'rule': name, 'pattern': pattern.pattern, 'scope': scope,
                              'why': why} for name, pattern, scope, why in BASIS_RULES]),
            ('wording_variants', WORDING_VARIANTS),
            ('mechanism_split', summary['mechanism_total_note']),
        ))),
        ('summary', summary),
        ('self_check', checks),
        ('repeat_runs', OrderedDict((('runs', args.repeat), ('per_cards_sha256', hashes),
                                     ('identical', len(set(hashes)) == 1)))),
        ('top_by_cards', top),
        ('families', family_rows),
        ('cards', records),
    ))
    text = canonical_json(payload)

    print('非空族 %d｜逐卡 %d（族张数之和 %d）'
          % (summary['families'], summary['cards'], summary['family_count_sum']))
    print('三分类：只差措辞 %d｜需机制 %d｜需依据 %d｜需机制+需依据 %d（合计 %d）'
          % (summary['class_counts']['wording'], summary['class_counts']['mechanism'],
             summary['class_counts']['basis'], summary['class_counts']['mechanism+basis'],
             summary['class_sum']))
    print('两口径：需机制合计 %d｜需依据合计 %d（交集 %d）'
          % (summary['needs_mechanism'], summary['needs_basis'],
             summary['overlap_mechanism_basis']))
    print('top 清单（按张数）：')
    for index, row in enumerate(top, 1):
        print('  %2d. %-3s %-34s %3d 张（需机制 %d／需依据 %d／只差措辞 %d）'
              % (index, row['key'], row['title'][:34], row['cards'], row['needs_mechanism'],
                 row['needs_basis'], row['wording_only']))
    print('自检：')
    for name, value in checks.items():
        if value['ok'] is None:
            continue
        print('  [%s] %s — %s' % ('PASS' if value['ok'] else 'FAIL', name, value['detail']))

    if args.json:
        json_path = pathlib.Path(args.json)
        if not json_path.is_absolute():
            json_path = ROOT / json_path
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(text, encoding='utf-8', newline='\n')
        print('已写 %s（%d 字节）' % (json_path, len(text.encode('utf-8'))))
        if not args.no_readme:
            readme_path = (pathlib.Path(args.readme) if args.readme
                           else json_path.parent / 'README.md')
            if not readme_path.is_absolute():
                readme_path = ROOT / readme_path
            readme_path.write_text(render_readme(summary, top, family_rows, checks),
                                   encoding='utf-8', newline='\n')
            print('已写 %s' % readme_path)
    return 0 if checks['all_green']['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
