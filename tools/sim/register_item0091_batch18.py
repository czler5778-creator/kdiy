"""第十八批（亡计子句分发层）的缺口承接登记。

跑：python -X utf8 tools/sim/register_item0091_batch18.py

沿用第六批的 `followups.upsert`：同 id 会**自动保留 history**，因此这里是"更新"
而不是覆盖历史；已解决的缺口不在这里假改状态。
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'collab-system/platform'))

import core  # noqa: E402
import followups  # noqa: E402

NOW = '2026-10-07T02:40:00+08:00'
SESSION = 'dsh-item0091-batch18-20261007'

ROWS = [
    dict(
        id='ITEM-0091-BATCH-PROGRESS', item_id='ITEM-0091', points=[1, 2, 3, 4],
        status='open', route='same_item', target_item='ITEM-0091', owner='Codex',
        gap='第十八批后：牌文可编译 complete 825→826、partial 208→205、未命中 520→522、'
            '编译缺口 728→727（模板 60→62）。两个新模板（draw_named／grant_cp_slot）'
            '本可把 complete 提到 832，但同批修掉"抽 N 张牌的主体不是施放者却被当成本方抽牌"'
            '的既有缺陷后 11 张牌（步兵第 125 团／独立步兵第三百八十八大队／近卫步兵第 4 团／'
            'BT-7 1937／KV-1 1941／Bf 109 G FI／光荣死亡／殖民梦／钢铁条约／池鱼笼鸟／'
            '阴云密布）退回未命中——**指标变严，不是退回**。'
            '真正的增量在可执行面：自身亡计可执行卡数 5→31（+26），'
            '仍 37 张自身亡计被拒绝、17 张属授予/观察者型。'
            '另按独立审查闭环两处 P2：洗入卡组改为真洗切（此前等于放牌库底）、'
            '抽牌主体守卫扩到"其所有者/玩家/双方"。整项与官方对照未完成。',
        solution='继续按整类能力批次推进：亡计这一批留下的是授予层（引号授予的亡计）、'
                 '观察者层（"亡计触发时"）、条件/延迟型亡计、数值缩放型亡计与其它主体抽牌；'
                 '下一批优先做**引号授予亡计 + 观察者范围**（同一层能覆盖 10 张以上真实牌），'
                 '再做延迟效果层（承接 ITEM-0091-REMOVE-LAYER，同时解掉 4 张延迟亡计）。',
        next_action='Codex 下一批先补"敌方抽 N 张牌/双方抽牌/从敌方卡组抽牌"的**正确**模板'
                    '（抽牌方必须写对），把本批因变严退回的 11 张如实接回；'
                    '然后按 artifacts/sim/death-clause.json 的 self_death_refused_rows 逐类推进。',
        verification='python -X utf8 tools/sim/receipt_effect_coverage.py --write（current/delta/'
                     'draw_subject_guard 字段）；python -X utf8 tools/sim/receipt_death_clause.py --write；'
                     'python -X utf8 artifacts/sim/verify_batch18.py（23 套全量零跳过）；'
                     'artifacts/sim/batch18-review.json（独立审查）',
        reason='RULE-KARDS-0002/0003：验收口径是"剩余 728 张降到 0"，未达标不得只报状态；'
               '本条属原项范围内继续执行',
    ),
    dict(
        id='ITEM-0091-INHIBIT-PARTIAL', item_id='ITEM-0091', points=[2],
        status='open', route='same_item', target_item='ITEM-0091', owner='Codex',
        gap='亡计（death／deathrattle）方向的本批进展与剩余：自身亡计子句可执行 31/85；'
            '37 张被拒（条件/延迟 8、无模板 18、模板不适用于亡计 8、外部先行词 3）；'
            '17 张没有自身亡计子句（引号授予或观察者型），一张都还没执行；'
            '"友方亡计触发两次"（步兵第百十四联队）已实现且可叠加，但**额外触发的顺序、'
            '与观察者的先后无任何客户端轨迹**；duty_is_a_mountain 的"亡计额外触发一次"'
            '需要逐单位标记层，未接入。',
        solution='按 artifacts/sim/death-clause.json 的 refusal_reasons 分四类推进：'
                 '①授予层（greater_purpose／ijn_yamato／victory_garden／special_attack／'
                 'duty_is_a_mountain／retribution_j／persian_corridor）需要"给单位挂亡计条款"的'
                 '能力表；②观察者层（ita_regiment／matsumoto_regiment）需要先取得触发范围的依据；'
                 '③条件/延迟型（641st／7th_recon／aichi／442nd／55th／106th）需要条件层与延迟层；'
                 '④数值缩放型（tsuruga 攻击力／144th 失去槽数）需要按牌写明缩放依据。',
        next_action='Codex 先做①授予层（同一层覆盖 7 张真实牌，且与既有 granted_keywords 同源），'
                    '再做③延迟层；②观察者层在拿到客户端轨迹或官方条文前保持拒绝，'
                    '不得凭"亡计触发时"字面猜范围。',
        verification='artifacts/sim/death-clause.json 的 self_death_executable_cards 上升且'
                     'self_death_refused_cards 下降；新增授予/观察者/延迟的正反测试；'
                     'python -X utf8 tools/sim/test_sim_death_clause.py',
        reason='RULE-KARDS-0002：可执行子句不等于整卡实现，剩余部分必须有责任方与下一步',
    ),
    dict(
        id='ITEM-0091-CLIENT-TRACE', item_id='ITEM-0091', points=[3],
        status='open', route='dependency', target_item='ITEM-0030', owner='Codex',
        gap='验收口径要求的 ITEM-0030 官方客户端对照仍未完成：现无客户端可重跑轨迹'
            '（ITEM-0042 采集清单 recorded_traces_present=0）。本批新增三类待对照项：'
            '①"友方亡计触发两次"的额外触发结算顺序，以及**同时致死**时乘数来源算不算'
            '"未离场"（本实现按结算时仍在场计数，与该归档口径尚未对齐，已作为已知偏差'
            '写进 death_rules 模块文档与 death-clause.json 的 unverified）；'
            '②"抽 1 张“X”"/"洗入卡组"的取牌与洗切细节；③观察者型亡计的触发范围。'
            '三者都没有官方条文，模拟器只能给出口径并保持 officially_verified=false。',
        solution='按 ITEM-0042 的场景清单在官方客户端 1.60.27292 上采集轨迹'
                 '（需要所有者操作或授权），把实测事件序列转成机器可比较预期，'
                 '再与引擎逐条对照关闭差异；证据不足时不编造预期。',
        next_action='把本批的两类待对照项写成可判定条目（初始状态＋动作＋观察项＋判定口径）'
                    '接入 artifacts/mechanics/trace-scenarios.json；'
                    '需要所有者出手的仍只有"在客户端按清单打一场并留下回执"这一步。',
        verification='artifacts/mechanics/trace-scenarios.json、timing-contracts.json 中 '
                     'recorded_traces_present 由 0 变为非 0，且额外触发顺序与定向检索的差异逐条关闭',
        reason='RULE-KARDS-0002：这是真实阻塞（缺客户端证据），但没有阻挡其余批次推进',
    ),
    dict(
        id='ITEM-0091-DEATH-CLAUSE-GAPS', item_id='ITEM-0091', points=[1, 2],
        status='open', route='same_item', target_item='ITEM-0091', owner='Codex',
        gap='本批新建的亡计子句分发层只覆盖"自身亡计正文能逐句编译"的 31 张；'
            '另有 54 张提及亡计但未接入：17 张是引号授予/观察者型（没有自身亡计子句），'
            '37 张被显式拒绝。拒绝原因已分类落盘（death-clause.json），'
            '但每一类都还没有实现路径上的批次安排。',
        solution='按 death-clause.json 的 refusal_reasons 建四批：'
                 '条件/延迟从句（8）→ 先补延迟效果队列；无模板（18）→ 该子句的句式多为'
                 '"随机将 1 张限定卡加入手牌""消灭所有友方“X”""结束回合""洗切卡组"等，'
                 '按频次补模板并复用第十八批的亡计白名单；模板不适用（8）→ 需要带目标/'
                 '数值缩放的亡计入口；外部先行词（3）→ 需要"部署时指定"的持久指针层。',
        next_action='Codex 先量化"无模板 18 张"里各句式的卡池频次（跨亡计与普通效果），'
                    '挑频次最高且语义自洽的两类补模板，并同步扩 death_clause 白名单与守门函数。',
        verification='artifacts/sim/death-clause.json 的 self_death_executable_cards 单调上升、'
                     'self_death_refused_cards 单调下降，且拒绝原因仍然逐条可核对；'
                     '新增模板必须同时给"不得误命中"的反例测试',
        reason='RULE-KARDS-0002：拒绝是如实状态，但必须给出实现路径与下一步',
    ),
    dict(
        id='ITEM-0091-DRAW-SUBJECT-GUARD', item_id='ITEM-0091', points=[1],
        status='open', route='same_item', target_item='ITEM-0091', owner='Codex',
        gap='本批修掉"抽 N 张牌的主体不是施放者、却被 draw 按本方抽牌执行"的既有缺陷后，'
            '11 张真实牌退回未命中：6 张主体是"敌方/对方"（步兵第 125 团／独立步兵第三百八十八'
            '大队／近卫步兵第 4 团／BT-7 1937／KV-1 1941／Bf 109 G FI），'
            '5 张是独立审查 P2-2 补出的同类（光荣死亡"其所有者抽 1 张牌"、'
            '殖民梦"手牌中单位数最多的玩家抽 2 张牌"、钢铁条约"双方玩家抽 1 张牌"、'
            '池鱼笼鸟"双方将所有手牌洗入卡组，抽 4 张牌"、阴云密布同句内"双方…抽 1 张牌"）。'
            '其中 5 张属**触发型**（"敌方每抽 N 张牌时…"）需要对手抽牌事件，'
            '4 张属**效果型**（敌方/双方/所有者抽牌）需要正确抽牌方的模板，'
            '1 张（阴云密布）属同句主语歧义。',
        solution='分两类实现：效果型→新增 enemy_draw／both_draw 模板（明确抽牌方，'
                 '手牌上限与疲劳按各自牌库结算）；"其所有者"需要效果目标的所有者，'
                 '"单位数最多的玩家"需要动态判定，先保持拒绝；'
                 '触发型→接入"对手抽牌"事件与触发分类，不再用 draw 顶替。'
                 '实现前先确认"对手抽牌是否触发其疲劳、是否触发抽牌类效果"的官方依据。',
        next_action='Codex 先做效果型 enemy_draw（语义清楚，用现有 Deck.draw 换边）'
                    '并补正反测试（对手手牌增加、自己不变）；触发型与"所有者/动态玩家"'
                    '随事件层那一批做，在此之前保持拒绝。',
        verification='artifacts/sim/effect-coverage.json 的 draw_subject_guard.affected_cards 中'
                     '对应牌的 draw_with_guard 由 false 变 true，且 self_draw_positive_control '
                     '保持 true（守卫不得过宽）；新增执行测试（对方手牌增加、自己不变）',
        reason='RULE-KARDS-0002：把缺陷改严之后，被影响的具体牌必须有承接，不能只报净变化',
    ),
    dict(
        id='ITEM-0091-DRAW-NAMED-UNSTATED', item_id='ITEM-0091', points=[1],
        status='open', route='dependency', target_item='ITEM-0043', owner='Codex',
        gap='具名检索／生成／洗入的取牌细节都没有依据：'
            '①"抽 N 张“X”"（draw_named）同名多张时取牌库哪一张、取牌后是否洗切；'
            '②"将 N 张“X”洗入卡组"的洗切方式（整副重洗还是只随机插入）——'
            '本实现按"加入后用本局 seed 洗切整副牌库"（独立审查 P2-1：此前只是 append 到'
            '牌库末尾，而 Deck.draw 从表头取牌，等于放到牌库底且不洗切）；'
            '③"将 N 张“X”加入手牌/支援阵线"遇**同名不同卡**（如"T-34 1942"＝t34_1942 与'
            't34_1942_b）时取哪一张，本实现取卡池迭代第一张（P3-2）。'
            '三项都写进了返回值 assumption，但仍是未核实口径。',
        solution='并入 ITEM-0043 的时序/口径核实清单：向官方帮助或客户端实测取证；'
                 '在拿到依据前保持当前口径并持续标 officially_verified=false，'
                 '不把它写成"已核实规则"。',
        next_action='Codex 把三条写进 artifacts/mechanics/timing-contracts.json 的可判定条目'
                    '（初始牌库顺序＋动作＋观察项），等客户端轨迹到位即比对；'
                    '同时把限定型检索（yak_9 的"抽 1 张苏联牌"）列入下一批模板候选。',
        verification='timing-contracts.json 中出现这些条目且被客户端轨迹关闭；'
                     '在此之前 artifacts/sim/effect-coverage.json 的 batch18_execution_fixes 与'
                     '各模板返回值的 assumption 文本保留',
        reason='RULE-KARDS-0002：有未说明项的实现必须可追踪，且不得被当成已核实规则',
    ),
]


def main():
    items = core.registry()
    for row in ROWS:
        followups.upsert(str(ROOT), dict(row, updated_at=NOW, origin_session=SESSION), items)
        print('upserted', row['id'])
    data = followups.load(str(ROOT))
    mine = [r for r in data['records'] if r['item_id'] == 'ITEM-0091']
    print('ITEM-0091 承接记录：%d 条' % len(mine))
    for row in mine:
        print('  %-36s %-8s %s' % (row['id'], row['status'], row['gap'][:44]))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
