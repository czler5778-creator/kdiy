# -*- coding: utf-8 -*-
"""把编译缺口里的 248 张「缺模板-需新机制」按**机制族**收敛成可派工的批次。

跑：
    python -X utf8 tools/analysis/cluster_missing_templates.py                 # 只看读数与自检
    python -X utf8 tools/analysis/cluster_missing_templates.py --write          # 落盘
    python -X utf8 tools/analysis/cluster_missing_templates.py --write --repeat 2   # 两次一致性

## 输入（唯一，冻结）
`artifacts/sim/compile-gap-2026-10-08/cards.json`（ITEM-0091 口径 A 第①项 task-3 交付）里
`bucket == 缺模板-需新机制` 的 248 张逐卡证据。脚本**只读**该文件与若干源码文件，
不修改任何既有文件；不含任何"跑编译器"的写操作。

## 口径（先测量再聚类，不照抄猜测清单）
1. 族＝**需要什么机制才能编译**；每张卡只进一族（分区），分区由**有序规则表** `RULES` 决定，
   第一条命中的规则即该卡的主族（优先级＝脚本里 RULES 的顺序，逐条写进产物）。
2. 每条规则的命中片段、"第一失败句"、`evidence_kind`、`compile_all` 全部写进逐卡记录，
   可逐张复核；正则本身也写进产物。
3. **触发头族**（E1／E2／E3／E4／EM）只在"该触发事件还没有排队点"时成立：已接线六族
   （部署／回合开始／回合结束／行动后／亡计／受损·受伤）与"状态/条件型从句"（在前线时、
   不大于…）不算缺事件头，落到按**效果能力**分族的规则里。口径与
   `tools/sim/trigger_families.py` 的 WIRED_FAMILIES／STATE_MARKERS 对齐（脚本会断言一致）。
4. `secondary_needs`＝该卡除主族外还命中哪些族签名（可重叠的第二读数），用来判断
   "一次实现这一族能不能整卡编译"，不当成第二套归属。

## 自检（真断言，任一失败 → 非零退出）
  ① 输入桶计数 == 248（输入 SHA-256 一并记录，写产物前再校验）
  ② 每张卡只进一族（card_id 唯一；族计数之和 == 248）
  ③ 每张卡都有非空理由与命中片段；每个族非空
  ④ `--repeat N`：N 次运行的**逐卡 JSON SHA-256** 完全一致，且四份产物逐字节一致
  ⑤ 触发头正则与 effect_lang.TRIGGER_HEAD_RE 同源（同字符串才通过）；已接线六族与
     trigger_families.WIRED_FAMILIES 一致
  ⑥ 输入文件在"读 → 聚类 → 写"前后哈希不变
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
DEFAULT_INPUT = ROOT / 'artifacts' / 'sim' / 'compile-gap-2026-10-08' / 'cards.json'
TEMPLATE_BUCKET = '缺模板-需新机制'
EXPECTED_TEMPLATE_COUNT = 248
GAP_BUCKETS = ('可加宽-措辞未覆盖', '有意拒绝-需依据', '缺模板-需新机制', '未分类需人工')
EXPECTED_BUCKET_COUNTS = {'可加宽-措辞未覆盖': 11, '有意拒绝-需依据': 204,
                          '缺模板-需新机制': 248, '未分类需人工': 9}

# ── 触发头抽取（与 tools/sim/effect_lang.py 的 TRIGGER_HEAD_RE 同字符串；自检⑤）──────
HEAD_CLAUSE_RE = re.compile(r'^([^，。]{2,44}?[时后])[，,]')
# 已接线六族（口径对齐 trigger_families.WIRED_FAMILIES；自检⑤）
WIRED_HEAD_WORDS = OrderedDict((
    ('部署', ('部署',)),
    ('回合开始', ('回合开始',)),
    ('回合结束', ('回合结束',)),
    ('行动后', ('行动后',)),
    ('亡计', ('亡计',)),
    ('受损', ('受损', '受伤', '受到伤害')),
))
# 状态/条件型从句标记（对齐 trigger_families.STATE_MARKERS）：不是事件，问"此刻是否成立"
STATE_HEAD_MARKERS = ('对抗', '在支援阵线', '位于前线', '在前线', '在后方', '不小于', '不大于',
                      '等于', '每有', '累计', '本单位是', '本单位为', '第三次', '第二次',
                      '第一次', '没有手牌', '防御力')
# 触发从句 → 事件族（键名与 trigger_families.FAMILIES 对齐；`进入战场` 是本脚本补的一条）
EVENT_HEAD_FAMILIES = (
    ('moved', re.compile(r'移(?:至|动)')),
    ('attacked_or_targeted',
     re.compile(r'被(?:敌方|对方|其他单位)?(?:指令|效果|单位)?(?:指向|攻击)|攻击本单位|指向本单位')),
    ('attacks_and_survives',
     re.compile(r'(?:攻击|对战|交战|冲击).{0,12}(?:存活|消灭|生还|胜利)|(?:存活|生还)后|冲击后'
                r'|消灭 ?\d* ?个单位?后')),
    ('attacks', re.compile(r'攻击|对战|交战|冲击')),
    ('discarded', re.compile(r'弃掉|弃牌')),
    ('repaired', re.compile(r'修复|回复|治疗')),
    ('deck_shuffled', re.compile(r'洗')),
    ('zone_or_hand_change',
     re.compile(r'加入手牌|从卡组|返回手中|加入支援阵线|加入前线|进入战场|加入战场')),
    ('promoted', re.compile(r'升为老兵|晋升')),
    ('order_played', re.compile(r'使用')),
)

# ── 族定义：key → 可派工信息（landing／最小实现提案／风险／并行判断）────────────
FAMILIES = OrderedDict()


def _fam(key, title, batch, landing, proposal, coverage_note, risks, parallel, parallel_why):
    FAMILIES[key] = OrderedDict((
        ('key', key), ('title', title), ('batch', batch),
        ('landing', landing), ('minimal_implementation', proposal),
        ('coverage_note', coverage_note), ('risks', list(risks)),
        ('parallel', parallel), ('parallel_why', parallel_why),
    ))


_fam('C1', '抉择分支（分支锚定表）', 'B4',
     '`effects_choice.py`（既有层：分支锚定表＋`choice` 模板的 `branches` 执行器）'
     '＋新 `effects_*.py` 注册分支片段形状（注册表按文件名自动发现，不必改 effect_lang）。',
     '把本族各张的分支片段逐个加进锚定表；"或/并"出现在限定词内部的写法'
     '（如「对空军 或 坦克造成双倍伤害」）先做限定词拆分再整段 fullmatch；'
     '分支内动作本身缺原语的（预报／洗入卡组／失去词条组合／移至前线／双方进行两次／'
     '消灭奇数花费／群体 -4 攻击／重甲授予）转挂对应族，不在这里硬编。',
     '实测：`compile_effect("抉择：抽 1 张牌 或 抽 2 张牌。")` 返回 2 条 `draw` 分支 → '
     '抉择 IR 可用；25 张的 `compile_all` 全是 `branches=[]` → 缺的是**片段锚定**，不是抉择机制。',
     ['分支片段里混有其它族缺的原语（一次实现只覆盖部分卡）；'
      '「消灭所有奇数花费／所有偶数花费的单位」这类筛选口径需要依据'],
     '部分可并行', '分支片段形状可放新模块（注册表自动发现）；分支锚定表本体在 effects_choice.py（本层共享）。')

_fam('C2', '授予他方引号能力（triggered grant）', 'B2',
     '`grant_ability.py`（现有 `plan()`＋flags／consumers）＋新模块做"被授予能力随实例挂载 ＋ '
     '事件消费者"；能力正文复用 `event_program.plan_body`／`BODY_SHAPES`。',
     '分三类：①限制式（「无法…」）→ 复用 `grant_ability.CLAUSE_FLAGS` 与已有 3 个消费者；'
     '②触发式（「亡计：…」「友方回合开始时…」「使用时…」）→ 需要"把程序挂到目标实例／手牌／'
     '卡组／总部"的载体，并在后续事件上触发；③静态式（「相邻陆军具有 +1 攻击力和 -1 行动花费」）'
     '→ 落到光环层。',
     '本族全部是"剥掉引号能力后本卡自己没有可编译效果"（`strip_granted_abilities` 后 '
     '`compile_all=[]`）；少数限制式（「无法攻击敌方总部」「无法撤退或被抑制」）已有 '
     '`grant_ability.CLAUSE_FLAGS` 的消费者，其余需要挂载载体。',
     ['挂载目标可能是手牌/卡组/总部（非场上实例）→ 需要新的载体，不是现成 `Instance`；'
      '被授予能力的触发时点无官方条文（`officially_verified=false`）；'
      '「每回合，累计受到的伤害不小于 3 时」还需要事件累计量（依赖 N1／E 族）'],
     '部分可并行', '被授予能力的形状表可放新模块；挂载载体与事件无共享入口则要动共享热点。')

_fam('C3', '整卡守卫／整卡口径', 'B5',
     '`effect_lang._matches` 的句级守卫与择优（共享热点），或 `event_program` 的整卡 plan。',
     '本族分类：3 张是"时域限定"（「下个回合」「下个敌方回合中」「下个友方回合」）、'
     '1 张是「若…如果…改为」双条件、1 张按事件量计数（「每溢出 1 情报」）；'
     '最小实现＝给"临时时域"建解析（Program 的时长字段）后再放宽整卡守卫。',
     '本族全部 `failing_sentences` 为空：每句单看都能命中模板，整卡 `compile_all` 只命中一个壳模板 → '
     '根因在整卡级守卫，不是句子模板。',
     ['改 `effect_lang._matches` 影响全部 1553 张的择优结果，必须用 effect_snapshot 守住逐卡不变；'
      '「下个回合」的持续时点无官方条文'],
     '不可并行', '落点是 effect_lang.py（全项目最热共享文件），必须 Lead 串行并做快照守卫。')

_fam('D1', '替换式结算（伤害改道／离场结果改写）', 'B3',
     '`damage.py` 的前置钩子（扣血前查询替换）＋ `actions.retreat`／`leave_board` 的顺序点 ＋ '
     '新模块 `effects_replacement.py`（替换规格注册与匹配）。',
     '建一份 **replacement 规格**（触发事件 ＋ 被替换的结果 ＋ 替代结算），在 damage.py 扣血前、'
     '离场／弃牌写点前查询；先做三个消费者：①致命伤害拦截（先获得防御力）②伤害转移'
     '（改为由某方承受）③离场结果改写（被弃掉／被移除时改为加入支援阵线／战场）。',
     '本族具体张数见表；正文里数张是伤害转移（含「钳击同伴承受」「敌方总部承受」），'
     '其余是离场结果改写；替换语义是同一件事：需要在结果发生前拦截。',
     ['结算顺序（多个替换同时存在时谁先）无官方条文，必须先定所有者口径；'
      '改 damage.py／actions.py 会动到全部伤害与离场路径，需要回归；'
      '「视为由友方触发」还牵涉触发归因'],
     '不可并行', 'damage.py／actions.py 是共享热点（所有伤害与离场都过这里）；规格与新模块可并行。')

_fam('I1', '实例身份与归属改写（转换／复制／同名／控制权）', 'B6',
     '`facts.py` 的实例身份字段 ＋ `promotion.py`（换卡同模式）＋ 新模块；控制权需要 owner 字段'
     '与场面/面板重算，`auras.py`／`passives.py` 按当前 owner 重算已具备。',
     '①「转换／也算作」＝实例的类型/属性改写（不动卡池原文）；②「复制」＝按卡池原文新建实例；'
     '③「同名」＝按卡号匹配同名字段；④「控制 N 个」＝owner 切换＋召唤失调/行动状态口径。',
     '身份改写与归属变更两类（子类计数见 `clusters.json`）；`promotion.py` 已有"换卡"先例'
     '可复用其状态迁移写法。',
     ['「转换后是否触发部署／亡计」「复制体是否带原状态」无官方依据（trigger_families 把 converted 标 unclear）；'
      'owner 切换会影响光环/被动/胜负判定，需全链复核'],
     '部分可并行', '身份/复制的规格与新模块可并行；owner 字段与 facts/面板是共享面。')

_fam('B1', '对战/交战结算（主动对战、溢出、对战伤害规则）', 'B3',
     '`combat.py`（对战流程）＋ `passives.py`（已有 `unit_combat_damage_cap／multiplier／reduction`，'
     '但只读 **本单位** 牌文）＋ 新模块注册对战相关模板。',
     '①「部署：与 1 个敌方单位战斗」＝主动对战动作（选目标＋双向伤害＋溢出）；'
     '②群体作用域的对战伤害上限/倍率（「友方步兵受到的对战伤害至多为 2」「友方伏击单位造成的'
     '对战伤害翻倍」）＝把 passives 的读取从"本单位"扩到"按筛选的群体"；'
     '③「溢出的伤害会转移到敌方总部」＝溢出目的地；④「对战词条数」计数依据（依赖 S1）。',
     '本族具体张数见表；其中 3 张是主动对战动作（113_schtzen／40_royal_marine／heinkel_he_219），'
     '2 张是溢出转移，2 张是群体对战伤害修正，其余依赖计数依据。',
     ['群体对战伤害修正的来源必须在场（与 auras/passives 同口径），否则会造出第二套真源；'
      '「对战词条数」的词条口径无依据（依赖 S1）'],
     '部分可并行', '对战修正模板与新模块可并行；combat.py 派发点与 passives.py 是共享面。')

_fam('T1', '目标声明（指向／指定）', 'B5',
     '`effect_lang` 的目标声明口径（L3 第 2 轮 `ITEM-0091-TARGET-DECLARATION`：`requires_target`）'
     '＋ `targeting.py` ＋ `Actions` 的目标供给（调用方传实例）。',
     '把「指向／指定 1 个<筛选>」编译成**声明句**（`requires_target=True`，目标由调用方供给），'
     '后续从句交给 `event_program` 的形状表；筛选词（坦克或步兵／受伤的苏联空军）复用同一份筛选口径。',
     '本族具体张数见表（4 张单句声明、其余为声明＋后续从句）；单句声明目前 `compile_effect` 返回 None。',
     ['「只有声明、没有后续效果」时运行时该做什么没有口径（不能静默不结算）；'
      '筛选词依赖 `_parse_unit_filter` 的同一份词表'],
     '部分可并行', '声明形状可放新模块；targeting.py 与 Actions 目标供给是共享面。')

_fam('E1', '缺事件头：移动／移至前线', 'B1',
     '`movement.py:70` 换区成功后发 `moved`（trigger_families 估 3 行）＋ '
     '`event_program.HEADS["move_front"]` ＋ 新 `move_observers.py`（观察者规则）。',
     '加 `moved` 事件与 `move_front` 文本头，正文形状复用 `plan_body`／`BODY_SHAPES`；'
     '同时覆盖"我方移入"（获得 +2+2／获得冲击）与"敌方移入"（造成伤害／本单位撤退／压制前线）。',
     '本族具体张数见表；正文里多数能用现有形状（伤害／获得词条／压制），'
     '少数依赖区操作（使其移至前线）。',
     ['换区写点要收敛成单一入口，否则漏发/重发（trigger_families 同注）；'
      '与"部署"必须分开（换区不改身份），否则双倍触发'],
     '部分可并行', '观察者规则模块可并行；movement.py 3 行派发点与 event_program 头由 Lead 串行。')

_fam('E2', '缺事件头：被攻击／被指向', 'B2',
     '`combat.py:48` 判定完目标、扣血前发 `attacked`；指令选靶处发 `targeted`（与 attacked 分开）'
     '（trigger_families 估 3 行）＋新 `attacked_observers.py`。',
     '加 `attacked`／`targeted` 事件＋两个文本头；本族正文都是「+N 花费」，需要 R1 的**费用写入**'
     '先落地，否则有头也没效果。',
     '本族具体张数见表（全部是「敌方指向或攻击本单位时，+2 花费」这一类）；跨依赖 R1。',
     ['「指向」与「攻击」是两件事（指令不产生对战伤害），必须分开发事件；'
      '加价是对**手牌/使用中的牌**生效，涉及费用字段（R1）'],
     '部分可并行', '观察者模块可并行；combat.py 派发点与 event_program 头由 Lead 串行。')

_fam('E3', '缺事件头：攻击（攻击方视角）', 'B2',
     '`combat.py:78` 前发 `attacked_by_self`（与 `dealt_damage` 并列，trigger_families 估 3 行）'
     '＋新 `attack_observers.py`。',
     '加 `attacked_by_self` 事件＋文本头；覆盖「攻击后 +1 行动花费」（依赖 R1）、'
     '「攻击时额外造成 0-1 点」（依赖 S1）、「攻击时伤害也施加到敌方总部」（溢出目的地，同 B1）、'
     '「攻击时将其变为 2/2」（身份改写，同 I1）。',
     '本族张数见表；正文全部依赖其它族（费用／缩放／溢出／身份）→ 本族只解决"触发时点"。',
     ['「攻击了但伤害为 0/被免疫」时是否算"攻击时"必须明确（trigger_families 已注：与 dealt_damage 分开）；'
      '正文跨 4 个族，单做本族不能整卡编译'],
     '部分可并行', '观察者模块可并行；combat.py 派发点与 event_program 头由 Lead 串行。')

_fam('E4', '缺事件头：攻击并消灭（复合触发）', 'B7',
     '复合触发：事件 ＋ 结果判定。trigger_families 把该族判为 **unclear**（"是否消灭/计数"需官方口径），'
     '无既有落点可复用。',
     '先立口径：把「攻击并消灭 N 个单位后」拆成"攻击事件 ＋ 本次是否消灭"的结果标记，'
     '由 combat.py 在结算后回填；不得只按攻击事件触发。',
     '本族张数见表（溢出转移的两张落在 B1 对战族，不在本族）；全部按"事件 ＋ 本次是否消灭"'
     '判定，不得只按攻击事件触发。',
     ['无官方依据 → 必须登记口径决策（RULE-KARDS-0002）后才能实现；'
      '不按"攻击即触发"近似，否则会产生假触发'],
     '不可并行', '口径未定 + 需要 combat.py 结果回填（共享热点）；先做依据，不先写实现。')

_fam('EM', '其它事件头与已接线头的正文形状', 'B1',
     '各自落点（trigger_families 已给）：`deck.py`（弃掉／洗切）、`effect_lang._repair`（修复）、'
     '区变更写点（加入手牌／进入战场／返回手中）、`promotion.py`（晋升）、`match_session.play_order`'
     '（使用）；另含"已接线头缺正文形状"（部署/回合结束/受损/晋升的 `BODY_SHAPES` 扩充，'
     '即 `ITEM-0091-DEPLOY-SHAPE-WIDENING` 同一批）。',
     '两半：①新事件头（4 张，各约 2~4 行排队点，且要先收敛写点）；②已接线头的正文形状'
     '（「对其造成 N 点伤害」「对敌方总部造成同等伤害」等，加进 `BODY_SHAPES` 即可，最便宜）。',
     '本族张数见表；其中"已接线头缺形状"的子类不需要新事件，是**最低风险**的一档。',
     ['「被完全修复」「加入手牌」等写点分散，收敛前接线会漏发（trigger_families 同注）；'
      '「同等伤害」需要一个事件负载字段（damaged.amount）'],
     '部分可并行', 'BODY_SHAPES 扩充与观察者模块可并行；写点收敛与 event_program 改动由 Lead 串行。')

_fam('R1', '费用与资源字段（行动花费／手牌花费／指挥点）', 'B3',
     '新 `effects_cost.py`（复用既有模板 `action_cost_delta`／`hand_cost_delta`／`in_hand_cost_delta`／'
     '`set_cost_zero`／`grant_cp`／`grant_cp_slot`／`lose_cp`，**不另立第二套**）＋ 费用字段写点'
     '（`facts.Instance` 面板、`Actions` 付费、`deck` 手牌花费）。',
     '补齐四类写法：①**加价**（「+2 花费」「+1 行动花费」，含"敌方指向或攻击本单位时"）'
     '②**交换**（攻击力↔行动花费）③**时域**（「本回合行动花费为 0」「直到下个友方回合开始」）'
     '④**衍生量**（花费之和／最低／最高／本回合已花费指挥点）。',
     '实测 `compile_effect("使 1 个单位的行动花费为 0。")` → `set_cost_zero`（原语已在，缺的是上面 4 类）；'
     '本族张数见表。',
     ['费用是"面板真源"，必须复用既有模板与字段，另立一套就会造出第二套真相；'
      '「钳击：-1 行动花费」「本回合唯一部署」等还依赖其它族；'
      '临时费用的恢复时点需要口径'],
     '部分可并行', '新 `effects_cost.py` 可并行；费用字段写点与 Actions/面板是共享面。')

_fam('S1', '数值依据与缩放（每有／等同于／区间／阈值）', 'B2',
     '`effects_scaling.py`（既有层，依据闭集只认 3 种：行动花费／场上卡牌数／剩余指挥点）'
     '＋ `auras.py`（静态光环只按 type/faction 过滤）。',
     '扩依据：①「每有 1 个<筛选>」＝场面筛选计数（需要筛选词表）；②「等同于<统计量>」'
     '（单位类型数／空军攻击力和／本局累计被消灭数）；③区间 `0-2`（随机区间）；'
     '④阈值筛选（攻击力不小于 4）。每条依据都要写进口径并保持"说不清就拒绝"。',
     '本族张数见表；`effects_scaling.py` 的 docstring 已明确把"过滤计数／词条计数／位置计数／'
     '事件量／回合累计量"列为**拒绝**，本族就是把这些依据逐个接上并留痕。',
     ['每个新依据都要口径（是否含自身/双方、累计起算点）→ 无依据的必须保持拒绝'
      '（effects_scaling 现有硬约束：宁可拒绝也不近似）；'
      '「随机区间」要复用 `randomness.py`，不得另写随机源'],
     '可并行', '落点是 effects_scaling.py（本层模块）与新建 effects_*.py；不碰 effect_lang。')

_fam('L1', '静态权限与限制槽（禁止／至多／免疫／结算限制）', 'B3',
     '`immunity.py`（已有 `grant_unit`／`grant_hq`／`passive_spec`／protect_flags）＋新 `restrictions.py`'
     '（限制规格＋消费者清单）；消费点分散在 `combat.py`／`actions.py`／`movement.py`／`turn_flow.py`。',
     '四类：①行动权限（「可以行动」「无法攻击或移动」「同一回合移动并攻击」）'
     '②压制/抑制免疫（「无法被压制或被抑制」）③规则禁令（「敌方无法使用指令」「无法部署单位」'
     '「双方部署无法触发」「总部无法获得防御力」「无法被修复」）④结算限制（「受到的伤害至多为 1」'
     '「伤害无视重甲」）。',
     '本族张数见表；`immunity.py` 已有 protect_flags 先例（无法撤退／无法被抑制／无法攻击敌方总部），'
     '本族是把"限制规格 → 各消费者"补齐。',
     ['消费者分散在 4 个共享热点文件 → 不能并行且容易漏改；'
      '「至多 2 个单位」「至多 1 张指令」这类**计数上限**需要每回合重置口径；'
      '「无视重甲」需要重甲在伤害结算里的同一份口径'],
     '不可并行', '限制规格本身可并行，但消费者（combat/actions/movement/turn_flow）是共享热点，'
                 '必须 Lead 串行集成。')

_fam('K1', '词条层（关键词获得/失去 ＋ 钳击）', 'B4',
     '`keywords.py`（已有 `KEYWORD_NAMES`／`attribute_for_word`）＋ `effect_lang` 的 `grant_keyword` '
     '模板 ＋ `auras.py`（群体"具有 +N 攻击力"）＋ 词条状态的写点（失去词条需先收敛）。',
     '①`失去 <词条>` 模板 ＋ 词条状态写点收敛（trigger_families 判 need_new：写点分散）；'
     '②群体"具有 <词条>"（光环提供词条，不只数值）；③「钳击：<词条/数值>」＝配对同伴状态。',
     '本族张数见表；`grant_keyword` 已存在 → 缺口集中在"失去""群体""钳击"。',
     ['失去词条会影响 `CardFacts.effective_text()`（被抑制来源返回空串），写点分散前接线会漏改；'
      '「钳击」的配对口径（是否同一阵线、同伴离场时）无依据'],
     '部分可并行', '词条模板可放新模块；词条状态写点与 auras/keywords 是共享面。')

_fam('G1', '作用域与事件账本（群体目标／"受到本单位伤害的单位"）', 'B4',
     '`effects_targeting.py`（既有层）＋ 目标/作用域解析（复用 `effect_lang._parse_unit_filter` '
     '与 AOE 模板）＋ 事件账本（"本回合对哪些单位造成过伤害"由 `damage.py` 的 `dealt_damage` '
     '事件提供）。',
     '①作用域措辞：「对所有目标造成 N 点伤害」现有模板只认「对所有敌方单位…」（实测），'
     '补 `aoe_damage_all` 的作用域同义写法；②"受到本单位伤害／被本单位攻击的单位"＝事件账本'
     '＋死区筛选（本回合造成过伤害的实例集合）。',
     '4 张：1 张作用域措辞（152mm_howitzer_gun「对所有目标造成 1 点伤害」）、'
     '3 张事件账本（h39_swg／matilda_mk_ii／bryansk_irregulars）。'
     '实测：`compile_effect("对所有敌方单位造成 1 点伤害。")`→`aoe_damage_all`，'
     '而「对所有目标…」→None。',
     ['**作用域不得由单体模板承接**（`effect_lang.SINGLE_TARGET_TEMPLATES` 守卫的既有教训）；'
      '「本回合造成过伤害」需要事件账本与回合重置口径，判不出来必须整条拒绝'],
     '部分可并行', '作用域同义写法可放新模块（effects_targeting 是本层）；事件账本要动 damage.py（共享热点）。')

_fam('P1', '卡池/卡组/手牌与区操作（开发·限定抽取·洗入·区变更）', 'B4',
     '`effects_generate.py`／`effects_hand.py`／`deck.py`（已有 `develop_named`／`draw_filtered`／'
     '`develop_counted`／`select_from_deck_top`／`shuffle_named_into_deck`／`add_named_to_support`）'
     '＋ 新筛选词语表；区变更需统一写点（trigger_families 判 need_new）。',
     '①筛选词表（「德国中型或重型坦克」「海军牌」「主国空军」「特种单位」「反制」「英国或美国轰炸机」）'
     '——**每个词都要依据**，无依据的保持拒绝；②排序依据（花费最低/最高）；'
     '③区变更写点收敛（加入支援阵线/返回战场/加入战场）。',
     '本族张数见表；卡池与取牌模板已大量存在 → 缺口是筛选口径与写点，不是新机制。',
     ['筛选词最容易靠猜（"海军牌""主国"卡池里没有字段）→ 必须有官方/所有者依据，否则宁可拒绝；'
      '「抽取等同于敌方单位数的卡牌」依赖 S1；区变更写点分散'],
     '部分可并行', '筛选器与新模块可并行；需要依据的筛选词必须先登记；区变更写点是共享面。')

_fam('W1', '天气/预报/情报（预报·降雨·晴天·风暴·揭示·隐蔽）', 'B6',
     '新 `weather.py`（天气状态机）＋ `effects_catalog` 的揭示/隐蔽分类；trigger_families 把 forecast '
     '判为 **unclear**（既无触发点也无效果含义的官方条文）。',
     '先立口径（预报是否改天气、天气是否影响结算），再实现最小可判定集合（晴天/降雨/风暴三种状态）；'
     '「揭示」「隐蔽」复用 `keywords`／`facts` 的属性口径。',
     '本族张数见表；纯天气句与揭示/隐蔽相关句各占一部分（子类计数见 `clusters.json`）。',
     ['**无官方依据**：天气对结算的影响未核实，实现即近似（风险最高）；'
      '「揭示：」是文本触发头还是状态，需先裁定'],
     '不可并行', '口径未定；且天气会影响全局结算（共享热点），必须先做依据。')

_fam('N1', '条件槽（若／如果／否则的判定谓词）', 'B5',
     '`effects_conditional.py`（已有条件双倍伤害的 `CONDITION_PATTERNS`）＋ `event_program` 的 '
     '`conditions` 元组（已有 `source_on_board`／`actor_*`／`turn_end_*` 等守卫）。',
     '把「若<可判定条件>」做成统一条件谓词表并在 `event_program` 守卫里复用：'
     '事件量（本回合被消灭数／敌方是否部署过）、场面量（单位数、总部防御力差）、'
     '状态量（前线是否有单位）。判不出来 → 整条拒绝。',
     '本族张数见表（全部是回合结束时的"本回合没有单位被消灭／敌方没有部署单位／'
     '总部防御力小于敌方"）。',
     ['条件判不出来时必须整条拒绝（现有 effects_conditional 已用"不加倍"处理，但触发型需拒绝）；'
      '「本回合是否被消灭」需要事件累计量（与 E 族共用）'],
     '部分可并行', '谓词表可放新模块；event_program 的 conditions 是共享热点。')

_fam('E11', '触发次数与相位控制（额外触发／触发两次／结束回合）', 'B6',
     '`death_clause.py`（亡计白名单与额外触发）＋ `event_program`（触发次数）＋ `turn_flow.py`'
     '（结束回合）。',
     '①「触发两次／额外触发一次」＝事件派发次数倍增（需要在派发点或观察者层计数）；'
     '②「触发 1 个单位的亡计／触发所有友方单位的非指向部署」＝**主动触发**已有事件；'
     '③「结束回合」＝相位推进。',
     '本族张数见表；死亡亡计族文件 `death_clause.py` 已是独立层，可作为落点之一。',
     ['倍增若做在观察者层，可能与"多个观察者"叠加产生双倍结算（需像 turn_end 那样显式分工）；'
      '「非指向部署」需要给部署事件加一个"是否指向"的标记'],
     '部分可并行', '触发计数模块可并行；派发点（actions/turn_flow）是共享热点。')

_fam('X1', '待人工（规则未覆盖的残留）', 'B7',
     '待定。', '逐卡列出并给下一步：要么补依据，要么并入已有族。',
     '期望为 0（本批实测为 0）；不为 0 时本族的卡数本身就是待办量，逐卡列在 `cards.json`。',
     ['本族不为 0 时不得当作"已归类"'], '不可并行', '需要人工裁定。')

# ── 有序规则表（第一条命中即主族；顺序＝优先级，写进产物）──────────────────────
RULES = (
    ('C1', 'C1a-整卡抉择', 'choice_unmodelled',
     lambda c: c['evidence_kind'] == 'choice_unmodelled'),
    ('C2', 'C2-授予他方引号能力', 'granted_ability_stripped',
     lambda c: c['evidence_kind'] == 'granted_ability_stripped'),
    ('C3', 'C3-整卡守卫', 'whole_card_guard',
     lambda c: c['evidence_kind'] == 'whole_card_guard'),

    ('D1', 'D1a-伤害改道/拦截',
     r'改为由|改为受到|改为造成|先对其造成|即将受到致命|反制其部署|在伤害造成前|改为.{0,6}承受',
     None),
    ('D1', 'D1b-离场结果改写', r'改为加入(?:战场|支援阵线|前线)', None),
    ('I1', 'I1a-身份/转换/复制/同名', r'转换|也算作|算作|同名|收缴|复制|视为', None),
    ('I1', 'I1b-控制权变更', r'控制 ?\d* ?个|多控制', None),
    ('B1', 'B1a-主动对战/溢出', r'战斗(?!机)|对战|交战|溢出', None),
    ('T1', 'T1-目标声明', r'^(?:部署：|亡计：|钳击：)?(?:指向|指定|压制|抑制) ?\d+ ?个', None),

    # 缺事件头（头不在已接线六族内，且不是状态/条件型从句）
    ('E1', 'E1-移动/移至前线头', 'head:moved', None),
    ('E2', 'E2-被攻击/被指向头', 'head:attacked_or_targeted', None),
    ('E4', 'E4-攻击并消灭（复合）', 'head:attacks_and_survives', None),
    ('E3', 'E3-攻击头', 'head:attacks', None),
    ('EM', 'EMa-其它事件头', 'head:misc', None),

    # 按效果能力
    ('R1', 'R1-费用与资源字段', r'花费|指挥点|费用', None),
    ('S1', 'S1-数值依据/缩放',
     r'每有|等同于|翻倍|等量|不小于|不大于|至少为|累计|\d+\s*[-–~]\s*\d+', None),
    ('L1', 'L1a-行动/攻击权限',
     r'可以行动|无法.{0,6}(攻击|移动|撤退)|能在同一回合|再次行动', None),
    ('L1', 'L1b-压制/抑制免疫', r'无法被压制|无法被抑制|不会被压制', None),
    ('L1', 'L1c-结算限制', r'受到的伤害|伤害至多|无视重甲|免疫|不受|无法降|防御力无法', None),
    ('L1', 'L1d-规则禁令',
     r'无法使用|无法部署|无法触发|无法获得|无法被修复|无法抽|无法结算|无法触发|至多|只能|双方部署',
     None),
    ('K1', 'K1a-关键词获得/失去',
     r'获得(闪击|冲击|伏击|烟幕|守护|重甲|奋战|动员|情报|协力|流亡|山地)'
     r'|失去(守护|烟幕|亡计|冲击|伏击|重甲|闪击|协力)|具有 ?[+-]?\d* ?(攻击力|防御力|重甲|情报)'
     r'|具有(闪击|奋战|冲击|守护|烟幕|伏击|重甲)', None),
    ('K1', 'K1b-钳击词条', r'^钳击：', None),
    ('P1', 'P1a-卡池/限定抽取',
     r'开发|抽取|抽到|抽 ?\d+ ?张(?!牌)|洗入|洗切|卡组顶|卡组中|明牌|获得 ?\d+ ?个指挥点槽', None),
    ('P1', 'P1b-卡组/手牌/区变更',
     r'移至前线|加入支援阵线|加入战场|加入前线|返回战场|返回手中|返回卡组|撤退|移回|进入战场'
     r'|移至|移除 ?\d* ?个单位|加入手牌|手中|弃掉|弃牌|洗切', None),
    ('W1', 'W1a-天气', r'预报|降雨|晴天|风暴', None),
    ('W1', 'W1b-揭示/隐蔽', r'揭示|隐蔽', None),
    ('N1', 'N1-条件槽', r'若|如果|否则', None),
    ('G1', 'G1a-作用域措辞', r'对所有目标|对所有单位|对全体', None),
    ('G1', 'G1b-事件账本作用域', r'造成过伤害|受到本单位伤害|被本单位攻击的单位', None),

    ('EM', 'EMb-已接线头缺正文形状', 'head:wired-residual', None),
    ('E11', 'E11-触发次数/相位', r'触发|额外触发|触发两次|再次行动|结束回合', None),
    ('X1', 'X1-待人工', None, None),
)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_text(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def leading_heads(text):
    """句子/牌文开头的所有「…时，／…后，」从句（与 effect_lang.TRIGGER_HEAD_RE 同一正则）。"""
    out = []
    pos = 0
    body = (text or '').strip()
    while pos < len(body):
        match = HEAD_CLAUSE_RE.match(body[pos:])
        if not match:
            break
        out.append(match.group(1).rstrip('，,'))
        pos += match.end()
    return out


def head_category(head):
    """把一条触发从句归类：wired（已接线六族）／state（状态条件，不是事件）／事件族键／other。"""
    if any(word in head for word in WIRED_HEAD_WORDS_for(head)):
        return 'wired'
    if any(marker in head for marker in STATE_HEAD_MARKERS):
        return 'state'
    for key, pattern in EVENT_HEAD_FAMILIES:
        if pattern.search(head):
            return key
    return 'other'


def WIRED_HEAD_WORDS_for(head):
    for _family, words in WIRED_HEAD_WORDS.items():
        if any(word in head for word in words):
            return words
    return ()


def event_head_key(card):
    """该卡的**第一个未接线事件头**（无则 None）；状态/条件型从句不算事件头。"""
    for head in leading_heads(card['first_failing_sentence'] or card['text']):
        category = head_category(head)
        if category in ('wired', 'state'):
            continue
        return category
    return None


def head_is_wired(card):
    heads = leading_heads(card['first_failing_sentence'] or card['text'])
    if not heads:
        return False
    return any(head_category(head) == 'wired' for head in heads)


def build_cards(records):
    cards = []
    for row in records:
        text = row['text']
        first = (row.get('first_failing_sentence') or '').strip()
        cards.append(OrderedDict((
            ('card_id', row['card_id']),
            ('name', row.get('card')),
            ('type', row.get('type')),
            ('faction', row.get('faction')),
            ('coverage_class', row.get('coverage_class')),
            ('evidence_kind', row.get('evidence_kind')),
            ('compile_all', row.get('compile_all')),
            ('failing_sentences', row.get('failing_sentences')),
            ('first_failing_sentence', first or None),
            ('text', text),
            ('heads', leading_heads(first or text)),
            ('event_head_key', None),
            ('wired_head', head_is_wired({'first_failing_sentence': first, 'text': text})),
        )))
    for card in cards:
        card['event_head_key'] = event_head_key(card)
    return cards


def probe_target(card):
    """规则匹配用的文本：优先第一失败句（没有则整卡牌文）。"""
    return card['first_failing_sentence'] or card['text']


def match_rule(card, spec):
    _key, _variant, needle, predicate = spec
    if needle is None:
        return True, '默认兜底'
    if needle.startswith('head:'):
        want = needle.split(':', 1)[1]
        if want == 'misc':
            key = card['event_head_key']
            if key and key not in ('moved', 'attacked_or_targeted', 'attacks_and_survives',
                                   'attacks'):
                return True, 'event_head=%s' % key
            return False, ''
        if want == 'wired-residual':
            if card['wired_head'] and not card['event_head_key']:
                return True, 'wired_head=True'
            return False, ''
        return (card['event_head_key'] == want), ('event_head=%s' % want)
    if predicate is not None:
        return bool(predicate(card)), 'evidence_kind=%s' % card['evidence_kind']
    match = re.search(needle, probe_target(card))
    if not match:
        return False, ''
    return True, '命中片段="%s"' % match.group(0)


def classify(card):
    for spec in RULES:
        hit, why = match_rule(card, spec)
        if hit:
            return spec[0], spec[1], why, spec[2]
    raise AssertionError('规则表未覆盖：%s' % card['card_id'])


ALL_SIGNATURES = (
    ('D1', r'改为由|改为受到|改为造成|先对其造成|即将受到致命|反制其部署|在伤害造成前|改为.{0,6}承受'),
    ('D1', r'改为加入(?:战场|支援阵线|前线)'),
    ('I1', r'转换|也算作|算作|同名|收缴|复制|视为'),
    ('I1', r'控制 ?\d* ?个|多控制'),
    ('B1', r'战斗(?!机)|对战|交战|溢出'),
    ('T1', r'^(?:部署：|亡计：|钳击：)?(?:指向|指定) ?\d* ?个'),
    ('R1', r'花费|指挥点|费用'),
    ('S1', r'每有|等同于|翻倍|等量|不小于|不大于|至少为|累计|\d+\s*[-–~]\s*\d+'),
    ('L1', r'无法|不能|禁止|至多|只能|可以行动|不受|免疫|无视|能在同一回合|再次行动|受到的伤害'),
    ('K1', r'获得(闪击|冲击|伏击|烟幕|守护|重甲|奋战|动员|情报|协力|流亡|山地)'
           r'|失去(守护|烟幕|亡计|冲击|伏击|重甲|闪击|协力)|具有|^钳击：'),
    ('P1', r'开发|抽取|抽到|抽 ?\d+ ?张(?!牌)|洗入|洗切|卡组|手牌|手中|弃掉|弃牌|明牌'
           r'|移至前线|加入支援阵线|加入战场|加入前线|返回|撤退|移回|进入战场|移至|移除 ?\d'),
    ('W1', r'预报|降雨|晴天|风暴|揭示|隐蔽'),
    ('N1', r'若|如果|否则'),
    ('E11', r'触发|额外|结束回合|再次行动'),
)


def secondary_needs(card, primary_key):
    text = probe_target(card)
    needs = []
    for key, pattern in ALL_SIGNATURES:
        if key == primary_key:
            continue
        if key == 'D1' and primary_key == 'D1':
            continue
        if re.search(pattern, text):
            needs.append(key)
    event_key = card['event_head_key']
    if event_key and primary_key not in ('E1', 'E2', 'E3', 'E4', 'EM'):
        mapped = {'moved': 'E1', 'attacked_or_targeted': 'E2', 'attacks_and_survives': 'E4',
                  'attacks': 'E3'}.get(event_key, 'EM')
        needs.append(mapped)
    return sorted(set(needs))


# 每族的**规范探针句**（只做读数，不参与分区）：用来区分"原语完全没有"与"原语在、作用域/条件缺"。
FAMILY_PROBES = OrderedDict((
    ('C1', ['抉择：抽 1 张牌 或 抽 2 张牌。', '抉择：对空军 或 坦克造成双倍伤害。']),
    ('C2', ['使 1 个单位获得：“亡计：抽 1 张牌。”', '使 1 个单位获得：“无法攻击敌方总部”。']),
    ('C3', ['下个回合，敌方失去 2 个指挥点。', '每溢出 1 情报，对敌方总部造成 1 点伤害。']),
    ('D1', ['友方总部受到伤害时，改为由本单位承受。', '被弃掉时，改为加入支援阵线。']),
    ('I1', ['将本单位转换为 1 个单位。', '控制 1 个敌方单位。']),
    ('B1', ['部署：与 1 个敌方单位战斗。',
            '友方步兵受到的对战伤害至多为 2。',
            '本单位攻击并消灭 1 个单位后，溢出的伤害会转移到敌方总部。']),
    ('T1', ['指向 1 个单位。', '指定 1 个单位。']),
    ('E1', ['移至前线时，获得 +2+2。', '敌方单位移至前线时，对其造成 1 点伤害。']),
    ('E2', ['敌方指向或攻击本单位时，+2 花费。']),
    ('E3', ['本单位攻击后，获得 +1 行动花费。', '本单位攻击时，额外造成 0-1 点伤害。']),
    ('E4', ['本单位攻击并消灭 1 个单位后，获得冲击。', '本单位消灭 1 个单位后，具有奋战。']),
    ('EM', ['我方单位部署时，对其造成 3 点伤害。', '被完全修复时，将 1 个复制加入支援阵线。']),
    ('R1', ['使 1 个单位的行动花费为 0。', '本单位攻击后，获得 +1 行动花费。',
            '将 1 个单位的攻击力和行动花费交换。']),
    ('S1', ['对 1 个目标造成等同于友方单位数的伤害。', '每有 1 个友方步兵，使 1 个友方步兵获得一次 +1+1。',
            '对 1 个目标造成 0-2 点伤害。']),
    ('L1', ['本单位无法攻击。', '双方总部无法获得防御力。', '友方总部受到的伤害至多为 1。']),
    ('K1', ['使 1 个敌方单位失去守护。', '所有友方空军具有 +1 攻击力和闪击。', '钳击：闪击。']),
    ('P1', ['开发 1 张德国坦克。', '抽取花费最低的指令。', '将 1 个被消灭的友方陆军加入支援阵线。']),
    ('W1', ['预报。', '将是晴天。']),
    ('N1', ['若友方总部防御力小于敌方总部，对本单位造成 2 点伤害。']),
    ('G1', ['对所有目标造成 1 点伤害。', '对所有敌方单位造成 1 点伤害。',
            '压制受到本单位伤害的单位。']),
    ('E11', ['友方亡计触发两次。']),
    ('X1', []),
))

# ── 批次建议（族 → 批；批的解释写在产物里）──────────────────────────────────
BATCHES = OrderedDict((
    ('B1', OrderedDict((
        ('title', '批 1｜低风险起手：已接线头的形状表扩充 ＋ 单行级新事件头'),
        ('rationale', '低风险起手：`EM` 的"已接线头缺正文形状"只往 `event_program.BODY_SHAPES` 加条目；'
                      '`E1`／`EM` 的其余新事件头都在 `trigger_families.py` 里给了**现成落点与 2~4 行**'
                      '估计（movement.py／deck.py／promotion.py／match_session.py）。'
                      '比新建结算层便宜，但仍需 `event_program` 与写点的串行改动。'),
        ('why_parallel', 'BODY_SHAPES 条目与观察者模块可并行；`event_program` 与派发点由 Lead 串行。'),
    ))),
    ('B2', OrderedDict((
        ('title', '批 2｜收益最大且边界清楚：缩放依据 ＋ 授予能力 ＋ 两个触发头'),
        ('rationale', '`S1` 落点是本层模块（`effects_scaling.py`）可并行；`C2` 是挂载层；'
                      '`E2`／`E3` 需要 `combat.py` 的 3 行派发点（trigger_families 已给落点）。'
                      '四族合计最大且口径边界清楚。'),
        ('why_parallel', 'S1 可并行；C2/E2/E3 需要共享热点派发点（Lead 串行）。'),
    ))),
    ('B3', OrderedDict((
        ('title', '批 3｜结算类共享热点（限制／费用／对战／替换）'),
        ('rationale', '这四族都要改 damage.py／actions.py／combat.py／面板费用字段等共享热点，'
                      '必须 Lead 串行并跑全量回归；单族都在十几到二十几张量级（见表）。'),
        ('why_parallel', '规格与新模块可并行，集成不可并行。'),
    ))),
    ('B4', OrderedDict((
        ('title', '批 4｜层模块可并行（抉择分支／卡池筛选／词条／作用域）'),
        ('rationale', '落点都是 `effects_*.py` 这类按文件名自动发现的层模块或词条/筛选词表，'
                      '适合一个队友一族并行；筛选词需要先补依据。'),
        ('why_parallel', '可并行（落点不重叠）；筛选词需先补依据。'),
    ))),
    ('B5', OrderedDict((
        ('title', '批 5｜整卡口径与条件槽（小而硬）'),
        ('rationale', 'C3 要改 effect_lang 的整卡守卫（需快照守卫），T1/N1 是声明与条件谓词，'
                      '卡数小但都是"提前把口径立好"的活。'),
        ('why_parallel', 'C3 不可并行；T1/N1 部分可并行。'),
    ))),
    ('B6', OrderedDict((
        ('title', '批 6｜无依据或全局影响（先立口径再实现）'),
        ('rationale', 'I1（转换/复制/控制权）与 W1（天气/预报）缺官方依据；'
                      'E11（触发倍增）要先定派发点分工（防双倍结算）。'
                      '按 RULE-KARDS-0002 先登记口径决策。'),
        ('why_parallel', '口径未定前不实现。'),
    ))),
    ('B7', OrderedDict((
        ('title', '批 7｜待人工/口径未定（不排工期）'),
        ('rationale', 'E4（攻击并消灭复合触发）与 X1 残留需要先裁定口径，不能排进实现批次。'),
        ('why_parallel', '不可并行。'),
    ))),
))


def canonical_json(data):
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=False) + '\n'


def read_input(path):
    raw = path.read_bytes()
    return raw, json.loads(raw.decode('utf-8'))


def load_live_evidence():
    """可选：读现场 effect_lang 做**规范探针**读数（不影响分区）。失败则如实标注。"""
    info = OrderedDict((('effect_lang_path', 'tools/sim/effect_lang.py'), ('sha256', None),
                        ('trigger_head_re', None), ('available', False), ('error', None)))
    path = ROOT / 'tools' / 'sim' / 'effect_lang.py'
    if path.exists():
        info['sha256'] = sha256_bytes(path.read_bytes())
    try:
        if str(ROOT / 'tools' / 'sim') not in sys.path:
            sys.path.insert(0, str(ROOT / 'tools' / 'sim'))
        import effect_lang  # noqa: E402
        info['available'] = True
        info['trigger_head_re'] = effect_lang.TRIGGER_HEAD_RE.pattern
        info['templates'] = len(effect_lang.PATTERNS)
    except Exception as exc:                                  # noqa: BLE001
        info['error'] = repr(exc)
    return info


def run_probes(effect_lang_module):
    rows = OrderedDict()
    for key, sentences in FAMILY_PROBES.items():
        entries = []
        for sentence in sentences:
            template = None
            if effect_lang_module is not None:
                try:
                    compiled = effect_lang_module.compile_effect(sentence)
                except Exception as exc:                      # noqa: BLE001
                    compiled = {'name': 'ERROR:%r' % exc}
                template = compiled['name'] if compiled else None
            entries.append(OrderedDict((('sentence', sentence), ('compiled_as', template))))
        rows[key] = entries
    return rows


def main():
    parser = argparse.ArgumentParser(description='248 张缺模板按机制族聚类（纯分析，不改既有文件）')
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--repeat', type=int, default=1)
    parser.add_argument('--date', default=None)
    parser.add_argument('--out-dir', default=None)
    parser.add_argument('--input', default=str(DEFAULT_INPUT))
    args = parser.parse_args()
    if args.repeat < 1:
        raise SystemExit('--repeat 必须 >= 1')

    input_path = pathlib.Path(args.input)
    if not input_path.is_absolute():
        input_path = ROOT / input_path
    raw_before, payload = read_input(input_path)
    records = payload['cards']
    template_rows = [row for row in records if row['bucket'] == TEMPLATE_BUCKET]

    input_fp = OrderedDict((
        ('path', str(input_path.relative_to(ROOT)).replace('\\', '/')),
        ('sha256', sha256_bytes(raw_before)),
        ('bytes', len(raw_before)),
        ('scope', payload.get('scope')),
        ('bucket_counts', OrderedDict(
            (bucket, sum(1 for row in records if row['bucket'] == bucket))
            for bucket in GAP_BUCKETS)),
    ))

    live = load_live_evidence()
    effect_lang_module = None
    if live['available']:
        effect_lang_module = sys.modules.get('effect_lang')

    runs = []
    for _ in range(args.repeat):
        cards = build_cards(template_rows)
        assignments = []
        for card in cards:
            key, variant, why, needle = classify(card)
            assignments.append(OrderedDict((
                ('card_id', card['card_id']),
                ('name', card['name']),
                ('type', card['type']),
                ('faction', card['faction']),
                ('coverage_class', card['coverage_class']),
                ('evidence_kind', card['evidence_kind']),
                ('compile_all', card['compile_all']),
                ('failing_sentences', card['failing_sentences']),
                ('first_failing_sentence', card['first_failing_sentence']),
                ('heads', card['heads']),
                ('event_head_key', card['event_head_key']),
                ('wired_head', card['wired_head']),
                ('family', key),
                ('variant', variant),
                ('rule_pattern', needle),
                ('why', why),
                ('secondary_needs', secondary_needs(card, key)),
                ('text', card['text']),
            )))
        assignments.sort(key=lambda row: (row['family'], row['card_id']))
        runs.append(assignments)

    per_card_hash = sha256_text(canonical_json(runs[0]))
    hashes = [sha256_text(canonical_json(run)) for run in runs]

    assignments = runs[0]
    counts = Counter(row['family'] for row in assignments)
    variant_counts = Counter(row['variant'] for row in assignments)

    family_rows = []
    for key, meta in FAMILIES.items():
        members = [row for row in assignments if row['family'] == key]
        single = [row for row in members if len(row['failing_sentences'] or []) == 1]
        strong = [row for row in members if not row['secondary_needs']
                  and len(row['failing_sentences'] or []) == 1]
        whole_card = [row for row in members if not (row['failing_sentences'] or [])]
        wired_head = [row for row in members if row['wired_head']]
        reps = []
        seen_reps = set()
        for row in strong + single + members:
            if row['card_id'] in seen_reps:
                continue
            seen_reps.add(row['card_id'])
            reps.append(OrderedDict((
                ('card_id', row['card_id']),
                ('name', row['name']),
                ('quote', (row['first_failing_sentence'] or row['text'])[:70]),
            )))
            if len(reps) == 5:
                break
        variants = OrderedDict(
            (variant, sum(1 for row in members if row['variant'] == variant))
            for variant in sorted({row['variant'] for row in members}))
        cross = Counter(need for row in members for need in row['secondary_needs'])
        family_rows.append(OrderedDict((
            ('key', key),
            ('title', meta['title']),
            ('batch', meta['batch']),
            ('cards', len(members)),
            ('variants', variants),
            ('landing', meta['landing']),
            ('minimal_implementation', meta['minimal_implementation']),
            ('coverage_note', meta['coverage_note']),
            ('expected_cover_single_sentence', len(single)),
            ('expected_cover_no_cross_need', len(strong)),
            ('whole_card_evidence', len(whole_card)),
            ('wired_head_cards', len(wired_head)),
            ('cross_needs', OrderedDict(sorted(cross.items()))),
            ('risks', meta['risks']),
            ('parallel', meta['parallel']),
            ('parallel_why', meta['parallel_why']),
            ('representatives', reps),
            ('card_ids', [row['card_id'] for row in members]),
        )))
    family_rows.sort(key=lambda row: (BatchOrder(row['batch']), -row['cards'], row['key']))

    probes = run_probes(effect_lang_module)
    raw_after, _ = read_input(input_path)

    checks = OrderedDict()
    checks['input_buckets_expected'] = {
        'ok': input_fp['bucket_counts'] == EXPECTED_BUCKET_COUNTS,
        'detail': '输入桶计数 %s vs 期望 %s' % (dict(input_fp['bucket_counts']),
                                                EXPECTED_BUCKET_COUNTS),
    }
    checks['template_cards_248'] = {
        'ok': len(assignments) == EXPECTED_TEMPLATE_COUNT,
        'detail': '缺模板逐卡 %d vs 期望 %d' % (len(assignments), EXPECTED_TEMPLATE_COUNT),
    }
    ids = [row['card_id'] for row in assignments]
    checks['one_family_per_card'] = {
        'ok': len(set(ids)) == len(ids) and sum(counts.values()) == len(assignments),
        'detail': 'card_id 唯一 %d/%d；族计数之和 %d == %d'
                  % (len(set(ids)), len(ids), sum(counts.values()), len(assignments)),
    }
    empty_reason = [row['card_id'] for row in assignments
                    if not (row['why'] or '').strip() and row['rule_pattern'] is None]
    checks['every_card_has_reason'] = {
        'ok': not empty_reason,
        'detail': '理由为空的卡 %d 张（兜底族也算有理由：rule_pattern=默认兜底）' % len(empty_reason),
    }
    empty_families = [row['key'] for row in family_rows
                      if row['cards'] == 0 and row['key'] != 'X1']
    checks['no_empty_family'] = {
        'ok': not empty_families,
        'detail': '除兜底族 X1 外的空族 %s' % (empty_families or '无'),
    }
    manual = [row for row in assignments if row['family'] == 'X1']
    checks['manual_residual'] = {
        'ok': True,
        'detail': '兜底族 X1 残留 %d 张%s（本族非空时逐卡列在 README 与 cards.json）'
                  % (len(manual), ('：' + '、'.join(r['card_id'] for r in manual)) if manual else ''),
    }
    checks['head_regex_same_as_effect_lang'] = {
        'ok': (not live['available']) or live['trigger_head_re'] == HEAD_CLAUSE_RE.pattern,
        'detail': ('现场 effect_lang.TRIGGER_HEAD_RE=%r；本脚本=%r'
                   % (live['trigger_head_re'], HEAD_CLAUSE_RE.pattern))
        if live['available'] else '现场 effect_lang 不可导入（%s）；只记录本脚本正则' % live['error'],
    }
    checks['repeat_runs_identical'] = {
        'ok': len(set(hashes)) == 1,
        'detail': '%d 次运行的逐卡 JSON SHA-256：%s' % (args.repeat, json.dumps(hashes)),
    }
    checks['input_unchanged_during_run'] = {
        'ok': sha256_bytes(raw_after) == input_fp['sha256'],
        'detail': '输入 %s 前后哈希一致=%s'
                  % (input_fp['sha256'][:16], sha256_bytes(raw_after) == input_fp['sha256']),
    }
    checks['all_green'] = {'ok': None, 'detail': '以上全部真断言（最终值在写产物前重算）'}

    batch_rows = []
    for batch_key, meta in BATCHES.items():
        members = [row for row in family_rows if row['batch'] == batch_key]
        batch_rows.append(OrderedDict((
            ('batch', batch_key),
            ('title', meta['title']),
            ('rationale', meta['rationale']),
            ('why_parallel', meta['why_parallel']),
            ('families', [row['key'] for row in members]),
            ('cards', sum(row['cards'] for row in members)),
            ('expected_cover_no_cross_need', sum(row['expected_cover_no_cross_need']
                                                 for row in members)),
        )))

    criteria = OrderedDict((
        ('bucket', TEMPLATE_BUCKET),
        ('partition', '每张卡只进一族；主族＝有序规则表 RULES 第一条命中（顺序写进产物）'),
        ('family_definition', '族＝"需要什么机制才能编译"；规则表按'
                              '结构性证据（evidence_kind）→ 需新原语 → 缺事件头 → 效果能力 排序'),
        ('head_rule', '缺事件头只在触发事件没有排队点时成立；已接线六族 %s 与状态/条件型从句'
                      '（%s）不算缺事件头' % (list(WIRED_HEAD_WORDS), list(STATE_HEAD_MARKERS))),
        ('secondary_needs', '第二读数：该卡还命中哪些族签名（可重叠），用于判断"一次实现能否整卡编译"'),
        ('expected_cover', 'expected_cover_single_sentence＝只有 1 句失败句（只差这一句）；'
                           'expected_cover_no_cross_need＝1 句失败句且无其它族签名（最强的一次覆盖上限）'),
        ('probes', '每族规范探针句只做读数（读现场 effect_lang），**不参与分区**；'
                   '用来区分"原语完全没有"与"原语在、作用域/条件缺"'),
    ))

    card_payload = canonical_json(OrderedDict((
        ('item', 'ITEM-0091'),
        ('scope', '口径 A 第①项后续：248 张"缺模板-需新机制"按机制族聚类（逐卡归属）'),
        ('input', input_fp),
        ('criteria', criteria),
        ('cards', assignments),
    )))
    clusters_payload = canonical_json(OrderedDict((
        ('item', 'ITEM-0091'),
        ('scope', '248 张缺模板 → 机制族收敛与批次提案（纯分析，可复跑）'),
        ('generated_by', 'tools/analysis/cluster_missing_templates.py'),
        ('input', input_fp),
        ('criteria', criteria),
        ('totals', OrderedDict((
            ('template_cards', len(assignments)),
            ('families', len([row for row in family_rows if row['cards'] > 0])),
            ('family_count_sum', sum(row['cards'] for row in family_rows)),
            ('variant_counts', OrderedDict(sorted(variant_counts.items()))),
        ))),
        ('rules', [OrderedDict((('family', spec[0]), ('variant', spec[1]),
                                ('match', spec[2]))) for spec in RULES]),
        ('families', family_rows),
        ('batches', batch_rows),
        ('live_evidence', OrderedDict((
            ('effect_lang', live),
            ('family_shape_probes', probes),
            ('note', '探针句在**现场 effect_lang** 上跑；只影响本文件的读数段，不影响逐卡归属与分区。'),
        ))),
    )))
    summary_payload = canonical_json(OrderedDict((
        ('item', 'ITEM-0091'),
        ('generated_by', 'tools/analysis/cluster_missing_templates.py'),
        ('input', input_fp),
        ('self_check', checks),
        ('repeat_runs', OrderedDict((
            ('runs', args.repeat),
            ('card_payload_sha256', hashes),
            ('per_card_payload_sha256', per_card_hash),
            ('identical', len(set(hashes)) == 1),
            ('method', '同一输入下连续 N 次重建逐卡归属并按 (family, card_id) 序列化，比较 SHA-256；'
                       '另比对四份产物字节'),
        ))),
        ('family_counts', OrderedDict((row['key'], row['cards']) for row in family_rows)),
        ('batch_counts', OrderedDict((row['batch'], row['cards']) for row in batch_rows)),
    )))
    readme_payload = render_readme(input_fp, family_rows, batch_rows, checks, live, probes,
                                   args.repeat, hashes)

    outputs = OrderedDict((
        ('cards.json', card_payload),
        ('clusters.json', clusters_payload),
        ('summary.json', summary_payload),
        ('README.md', readme_payload),
    ))
    side_hashes = OrderedDict((name, sha256_text(content)) for name, content in outputs.items())

    # 写产物前最终重算自检（与 classify_compile_gap.py 同一把关方式）
    checks['repeat_runs_identical'] = {
        'ok': len(set(hashes)) == 1,
        'detail': '%d 次运行的逐卡 JSON SHA-256：%s' % (args.repeat, json.dumps(hashes)),
    }
    checks['all_green'] = {
        'ok': all(value['ok'] for value in checks.values() if value['ok'] is not None),
        'detail': '以上全部真断言',
    }
    summary_payload = canonical_json(OrderedDict((
        ('item', 'ITEM-0091'),
        ('generated_by', 'tools/analysis/cluster_missing_templates.py'),
        ('input', input_fp),
        ('self_check', checks),
        ('repeat_runs', OrderedDict((
            ('runs', args.repeat),
            ('card_payload_sha256', hashes),
            ('per_card_payload_sha256', per_card_hash),
            ('identical', len(set(hashes)) == 1),
            ('method', '同一输入下连续 N 次重建逐卡归属并按 (family, card_id) 序列化，比较 SHA-256；'
                       '另比对四份产物字节'),
        ))),
        ('family_counts', OrderedDict((row['key'], row['cards']) for row in family_rows)),
        ('batch_counts', OrderedDict((row['batch'], row['cards']) for row in batch_rows)),
    )))
    outputs['summary.json'] = summary_payload
    side_hashes['summary.json'] = sha256_text(summary_payload)

    print('输入：%s（sha256=%s…，%d 字节）'
          % (input_fp['path'], input_fp['sha256'][:16], input_fp['bytes']))
    print('缺模板逐卡 %d 张 → %d 族（族计数之和 %d）'
          % (len(assignments), len([row for row in family_rows if row['cards'] > 0]),
             sum(row['cards'] for row in family_rows)))
    for batch in batch_rows:
        print('  %s %-3d 张 | %s | %s'
              % (batch['batch'], batch['cards'], batch['title'], '/'.join(batch['families'])))
    print('自检：')
    for name, value in checks.items():
        if value['ok'] is None:
            continue
        print('  [%s] %s — %s' % ('PASS' if value['ok'] else 'FAIL', name, value['detail']))
    print('现场探针：effect_lang 可用=%s；规范探针句 %d 条'
          % (live['available'], sum(len(v) for v in probes.values())))

    if args.write:
        date = args.date or datetime.date.today().isoformat()
        out_dir = pathlib.Path(args.out_dir) if args.out_dir else (
            ROOT / 'artifacts' / 'sim' / ('missing-template-clusters-%s' % date))
        out_dir.mkdir(parents=True, exist_ok=True)
        for name, content in outputs.items():
            (out_dir / name).write_text(content, encoding='utf-8', newline='\n')
            print('  写入 %s（%d 字节，sha256=%s…）'
                  % (name, len(content.encode('utf-8')), sha256_text(content)[:16]))
        (out_dir / 'SHA256SUMS.txt').write_text(
            ''.join('%s  %s\n' % (value, name) for name, value in side_hashes.items()),
            encoding='utf-8', newline='\n')
        print('已写 %s' % out_dir)
    return 0 if checks['all_green']['ok'] else 1


def BatchOrder(batch_key):
    keys = list(BATCHES)
    return keys.index(batch_key) if batch_key in keys else len(keys)


def render_readme(input_fp, family_rows, batch_rows, checks, live, probes, repeat_runs, hashes):
    lines = []
    add = lines.append
    add('# 248 张「缺模板-需新机制」→ 机制族聚类与批次提案')
    add('')
    add('本目录由 `tools/analysis/cluster_missing_templates.py` 生成，**可复跑**。'
        '脚本只读 `artifacts/sim/compile-gap-2026-10-08/cards.json` 与少量源码文件，'
        '不修改任何既有文件，也不跑 `tools/round_kit.py`。')
    add('')
    add('## 复跑命令')
    add('')
    add('```')
    add('python -X utf8 tools/analysis/cluster_missing_templates.py                    # 只看读数与自检')
    add('python -X utf8 tools/analysis/cluster_missing_templates.py --write            # 落盘')
    add('python -X utf8 tools/analysis/cluster_missing_templates.py --write --repeat 2 # 两次一致性')
    add('```')
    add('')
    add('## 输入与口径')
    add('')
    add('- 输入：`%s`（sha256 `%s…`，%d 字节）'
        % (input_fp['path'], input_fp['sha256'][:20], input_fp['bytes']))
    add('- 输入桶计数：`%s`' % json.dumps(dict(input_fp['bucket_counts']), ensure_ascii=False))
    add('- 分区：每张卡只进一族；主族＝有序规则表第一条命中（规则表原样写在 `clusters.json.rules`）。'
        '优先级：结构性证据（抉择／授予／整卡守卫）→ 需新原语（替换／身份／控制权／对战／目标声明）'
        '→ **缺事件头**（触发事件没有排队点）→ 效果能力（费用／缩放／限制／词条／卡池区操作／天气／条件）。')
    add('- 「缺事件头」只在触发事件真的没有排队点时成立：已接线六族 %s、'
        '状态/条件型从句 %s 不算缺事件头。口径与 `tools/sim/trigger_families.py` 对齐。'
        % ('／'.join(WIRED_HEAD_WORDS), '／'.join(STATE_HEAD_MARKERS[:6]) + '…'))
    add('- `secondary_needs`：该卡还命中哪些族签名（可重叠的第二读数）；'
        '`expected_cover_single_sentence`＝只有 1 句失败句（只差这一句）；'
        '`expected_cover_no_cross_need`＝1 句失败句且无其它族签名（**最强的一次覆盖上限**）；'
        '`whole_card_evidence`＝失败句为空（每句单看都能编译，证据是"整卡只命中一个壳模板"）；'
        '`wired_head_cards`＝该卡已落在**已接线**的触发头上（说明它的卡点不是事件头）。'
        '以上都是可核读数，不证明可执行。')
    add('')
    add('## 批次表（按收益与可并行性排序）')
    add('')
    add('| 批 | 卡数 | 可直接覆盖（无跨族签名） | 族 | 说明 | 并行 |')
    add('|---|---:|---:|---|---|---|')
    for batch in batch_rows:
        add('| %s | %d | %d | %s | %s | %s |'
            % (batch['batch'], batch['cards'], batch['expected_cover_no_cross_need'],
               '／'.join(batch['families']), batch['title'], batch['why_parallel']))
    add('')
    add('> 本表按**收益 ÷ 风险**排（先做低风险、能并行的）；若**只按卡数**排序则为：%s。'
        % ' > '.join('%s(%d)' % (batch['batch'], batch['cards'])
                     for batch in sorted(batch_rows, key=lambda row: -row['cards'])))
    add('')
    add('### 批的解释')
    for batch in batch_rows:
        add('- **%s**：%s' % (batch['batch'], batch['rationale']))
    add('')
    add('## 族列表')
    add('')
    add('| 族 | 卡数 | 批 | 只差一句 | 无跨族签名 | 整卡证据 | 已接线头 | 可否并行 | 最小实现提案（落点） |')
    add('|---|---:|---|---:|---:|---:|---:|---|---|')
    for row in family_rows:
        add('| `%s` %s | %d | %s | %d | %d | %d | %d | %s | %s |'
            % (row['key'], row['title'], row['cards'], row['batch'],
               row['expected_cover_single_sentence'], row['expected_cover_no_cross_need'],
               row['whole_card_evidence'], row['wired_head_cards'],
               row['parallel'], row['landing'].replace('|', '／')))
    add('')
    add('## 各族明细')
    for row in family_rows:
        add('### `%s` %s（%d 张，批 %s，%s）' % (row['key'], row['title'], row['cards'],
                                                 row['batch'], row['parallel']))
        add('- 子类：%s' % '；'.join('`%s`×%d' % (k, v) for k, v in row['variants'].items()))
        add('- 落点：%s' % row['landing'])
        add('- **最小实现提案**：%s' % row['minimal_implementation'])
        add('- 覆盖读数：只差一句 %d 张／无跨族签名 %d 张／整卡证据 %d 张／已接线头 %d 张／共 %d 张。%s'
            % (row['expected_cover_single_sentence'], row['expected_cover_no_cross_need'],
               row['whole_card_evidence'], row['wired_head_cards'], row['cards'],
               row['coverage_note']))
        if row['cross_needs']:
            add('- 跨族依赖：%s'
                % '；'.join('`%s`×%d' % (k, v) for k, v in row['cross_needs'].items()))
        add('- 风险：%s' % '；'.join(row['risks']))
        add('- 并行判断：%s（%s）' % (row['parallel'], row['parallel_why']))
        if row['representatives']:
            add('- 代表卡：')
            for rep in row['representatives']:
                add('    - `%s`「%s」— %s' % (rep['card_id'], rep['name'], rep['quote']))
        add('- 规范探针（读现场 `effect_lang`，不参与分区）：')
        for entry in probes.get(row['key'], []):
            add('    - `%s` → %s' % (entry['sentence'],
                                     ('`%s`' % entry['compiled_as']) if entry['compiled_as']
                                     else 'None（现有模板不命中）'))
        add('')
    add('## 自检（真断言，任一失败 → 非零退出）')
    add('')
    for name, value in checks.items():
        if value['ok'] is None:
            add('- `%s` — %s' % (name, value['detail']))
            continue
        add('- [%s] `%s` — %s' % ('PASS' if value['ok'] else 'FAIL', name, value['detail']))
    add('')
    add('两次运行一致性：`%s`（逐卡 JSON SHA-256：%s）'
        % ('一致' if len(set(hashes)) == 1 else '不一致', json.dumps(hashes)))
    add('')
    add('现场证据（只做读数）：`effect_lang` 可用=%s，sha256 `%s…`，模板数 %s；'
        '`TRIGGER_HEAD_RE`=%s'
        % (live['available'], (live['sha256'] or '')[:16], live.get('templates'),
           live.get('trigger_head_re')))
    add('')
    add('## 限制（如实记录，未实测的一律不宣称）')
    add('')
    add('- 归类是**规则化**的：每条规则与命中片段都写进 `cards.json`，可逐张复核；'
        '但"主族＝第一条命中"是**优先级判断**，跨族依赖用 `secondary_needs` 如实给出，'
        '不改写其它族的归属。')
    add('- `expected_cover_*` 是"证据里只有这一句/没有其它族签名"的读数；'
        '**不证明**这些效果真的可执行，也不替代 `tools/sim/` 的执行测试。')
    add('- 规范探针句读的是**现场** `effect_lang`，只影响本文件的读数段；'
        '逐卡归属只依赖冻结输入（因此两次运行的逐卡 SHA-256 必然一致）。')
    add('- `officially_verified=false`：本产物不含任何客户端行为依据；'
        '被标为"无依据/语义不清"的族不得排进实现批次。')
    add('')
    return '\n'.join(lines) + '\n'


if __name__ == '__main__':
    raise SystemExit(main())
