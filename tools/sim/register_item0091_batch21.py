"""第二十一批（群光环守卫／被动接线／口径统一／触发分类与手牌层）的缺口承接登记。

跑：python -X utf8 tools/sim/register_item0091_batch21.py
沿用 followups.upsert（同 id 自动保留 history）。
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'collab-system/platform'))

import core  # noqa: E402
import followups  # noqa: E402

NOW = '2026-10-07T04:15:00+08:00'
SESSION = 'dsh-item0091-batch21-20261007'

ROWS = [
    dict(
        id='ITEM-0091-BATCH-PROGRESS', item_id='ITEM-0091', points=[1, 2, 3, 4],
        status='open', route='same_item', target_item='ITEM-0091', owner='Codex',
        gap='第二十一批：complete 1006→**1040**、partial 71→**28**、unmatched 476→**485**、'
            '编译缺口 547→**513**（−34）、模板 80→83；32 套 639 项零跳过。'
            '本批同时**故意把指标改严**：attack_delta 群/光环范围守卫让 44 张不再被误编译'
            '（16 张由正确模板接手、28 张退回未命中，complete −21），已在 '
            'effect-coverage.json 的 strictness_records 记账并加自检"任何下降都必须有账"。'
            '增量来自：触发分类目录对齐＋结构规则（39 张分类翻转）、手牌/选择通道层（19 张新命中，'
            '其中仅 7 张后果已建模）。逐卡归因 artifacts/sim/batch21-delta.json：70 处差异全部'
            '可解释，**既有牌换选中模板 0 张**。整项与官方客户端对照仍未完成。',
        solution='继续并行开层，但把"通道层"与"后果层"分开计量；下一步优先：'
                 '①修 nara_regiment 的反向误命中（"忽略限制"被 cannot_attack_hq 命中）；'
                 '②把群体光环真正接进 current_stats（否则 20+ 张群光环仍由单体模板编译）；'
                 '③多句触发继承（9 张，第二句承接前句触发）。',
        next_action='Codex 下一批：先做①②（都在 effect_lang/战斗与面板读取路径，单写者），'
                    '再按实测开新层；收尾继续走 batch_close.py。',
        verification='python -X utf8 tools/sim/batch_close.py --facts artifacts/sim/batch21-facts.json；'
                     'artifacts/sim/batch21-delta.json（逐卡归因）；effect-coverage.json 的 '
                     'strictness_records 与 12 项自检',
        reason='RULE-KARDS-0002/0003：验收口径是"剩余 513 张降到 0"，未达标不得只报状态',
    ),
    dict(
        id='ITEM-0091-HISTORICAL-TEMPLATE-MISMATCH', item_id='ITEM-0091', points=[1],
        status='resolved', route='same_item', target_item='ITEM-0091', owner='Codex',
        resolution_evidence='①attack_delta 已加群/光环范围守卫（效果 44 张不再被误编译：16 张由 '
            'temporary_buff/aoe_buff_friendly 等正确模板接手、28 张如实退回未命中），'
            '正反测试在 test_sim_effects_aura.py::test_group_attack_aura_is_not_claimed_by_'
            'single_target_template，变严 −21 在 effect-coverage.json 的 strictness_records 记账；'
            '②经**读模板实现**核对，damage_bonus_vs 对"友方指令造成的伤害 +N / 敌方卡牌造成的伤害 -N"'
            '是按 actor 建模的**正确**语义（spec={actor: friendly_order/enemy_card}），不是错位——'
            '真正的缺口是这些被动没有来源绑定与战斗层消费，已并入 ITEM-0091-AURA-PASSIVE-NOT-WIRED。',
        gap='（已解决）两处历史模板语义错位：attack_delta 误命中群光环、damage_bonus_vs "错位"。',
        solution='已修：attack_delta 加范围守卫；damage_bonus_vs 经核对后确认语义正确，不改。',
        next_action='群体光环本身仍未实现（需接进 current_stats），由 ITEM-0091-GROUP-AURA 承接。',
        verification='test_sim_effects_aura.py 群光环反例用例 ＋ 全量 32 套 639 项零跳过；'
                     'effect-coverage.json 的 strictness_records（complete −21 有账）',
        reason='RULE-KARDS-0002：修完要写清修了什么、哪一半经核对后**不需要**修。',
    ),
    dict(
        id='ITEM-0091-AURA-PASSIVE-NOT-WIRED', item_id='ITEM-0091', points=[2],
        status='resolved', route='same_item', target_item='ITEM-0091', owner='Codex',
        resolution_evidence='新增 tools/sim/passives.py 作为唯一消费者（unit_specs/board_specs/'
            'combat_damage/hq_damage），接进 combat.attack 的单位伤害与总部伤害入口；'
            'effects_aura 四条模板的 not_wired 由 True 改 False 并把说明指向 passives.py；'
            '新增 tools/sim/test_sim_passives.py 8 项（真实牌 P-39/加州第 2 团/陆战 2 营/593 连、'
            '兵种不匹配反例、抑制后失效、顺序明细、两条 Combat.attack 集成用例）；'
            '全量 32 套 639 项零跳过。结算顺序（倍率→减伤→上限）无官方条文，'
            '写进 passives 模块文档与 passive_steps 明细，officially_verified=false。',
        gap='（已解决）4 条被动伤害修正只登记 spec、没有消费者；not_wired=True。',
        solution='已修：passives.py 消费并接入 combat.py；顺序口径如实标注未核实。',
        next_action='damage_multiplier_vs/damage_bonus_vs 这类**攻击方**被动仍未消费，'
                    '由 ITEM-0091-ATTACKER-PASSIVE 承接。',
        verification='tools/sim/test_sim_passives.py（8 项）＋ test_sim_effects_aura.py 的接线断言',
        reason='RULE-KARDS-0002：登记了 spec 不等于生效；本轮把这条缺口真正关掉。',
    ),
    dict(
        id='ITEM-0091-COVERAGE-DEFINITIONS', item_id='ITEM-0091', points=[1],
        status='resolved', route='same_item', target_item='ITEM-0091', owner='Codex',
        resolution_evidence='effect_snapshot.py 的逐卡判定改为与 coverage_multi 同一口径'
            '（无命中或只命中"无分支抉择"→ unmatched；否则按 semantics_complete 分 complete/partial），'
            '新增逐卡 coverage_class 与 class_counts；effect_snapshot --compare 现在会打印'
            '"口径对账"并在不一致时失败；test_sim_effect_split.py 新增 '
            'test_snapshot_classes_agree_with_coverage_definition 断言两边集合完全一致。'
            '实测两边均为 1040/28/485。',
        gap='（已解决）快照与覆盖率对 partial 的判定不同（被拒抉择归类差异约 25 张）。',
        solution='已修：统一为一处定义并用可失败断言守住。',
        next_action='以后新增回执若再引入第三套口径，必须先改 effect_snapshot 的公共判定。',
        verification='python -X utf8 tools/sim/effect_snapshot.py --compare '
                     'artifacts/sim/effect-lang-baseline.json（输出"口径对账 … 一致"）',
        reason='RULE-KARDS-0002：口径不一致会让后续所有数字对照失去意义。',
    ),
    dict(
        id='ITEM-0091-SELECTION-CONSEQUENCE', item_id='ITEM-0091', points=[1],
        status='open', route='same_item', target_item='ITEM-0091', owner='Codex',
        gap='手牌/选择通道层命中 31 张真实牌，但**只有 7 张的后果已建模**（返回卡组顶／洗入＋抽牌／'
            '卡组顶 3 选 1）；其余 24 张只提供选择通道：拿到合法输入也只回执、不执行，'
            '并标 consequence_modeled=False。按"牌文可编译"口径这 31 张都计入 matched，'
            '按更严的"可执行"口径新增可执行只有约 3 张——两个数字必须分开报，不能合并成"31 张已实现"。',
        solution='把"通道"与"后果"分层计量：给回执加一列按 consequence_modeled 分档的卡数；'
                 '后续按后果类型成批实现（复制／转换／交换／移至最左侧／使其获得…／弃掉／加入战场）。',
        next_action='Codex 下一批先在 effect-coverage.json 里落"通道已建模但后果未建模"的卡数，'
                    '再挑一个后果类型（建议"弃掉"或"返回卡组顶"）批量接入并补正反测试。',
        verification='effect-coverage.json 出现分档计数；对应后果类型的执行测试（正例改状态、'
                     '缺输入时零改动）',
        reason='RULE-KARDS-0002：通道可用不等于效果可执行，必须分开计量以免数字被读高。',
    ),
    dict(
        id='ITEM-0091-GROUP-AURA', item_id='ITEM-0091', points=[1],
        status='open', route='same_item', target_item='ITEM-0091', owner='Codex',
        gap='群体光环仍未实现：触发分类扩展后，43 张牌里有 **23 张**的效果是由**单体**模板'
            '（attack_delta／cost_delta／grant_keyword／self_buff 等）编译的，而牌文是'
            '“所有/其他友方X具有 +N …”这类整组加成——模板需要指定一个目标，语义与群光环不同。'
            '（attack_delta 已在第二十一批加守卫拒绝，其余模板尚未处理。）另外 '
            'nara_regiment 的"所有友方单位忽略‘无法攻击敌方总部’"被 cannot_attack_hq **反向命中**，'
            '把这张牌自己判成不能打总部。',
        solution='在面板读取路径引入"光环"概念（依赖 current_stats 拿到 game state 或由战斗/选靶层'
                 '显式查询），让群光环成为可查询的有效能力；同时给其余单体模板加同类范围守卫，'
                 '并给 cannot_attack_hq 加"忽略/取消限制"的反向守卫。',
        next_action='Codex 下一批先加 cannot_attack_hq 的反向守卫（1 张、明确），'
                    '再评估光环接入 current_stats 的改法与影响面（这会动 facts.Instance.current_stats，'
                    '属共享路径，单写者）。',
        verification='群光环卡在战斗/面板上的实际数值测试；cannot_attack_hq 反例测试；'
                     '全池快照里的"范围守卫"清单',
        reason='RULE-KARDS-0002：把"能编译"当成"编译对了"是反复踩过的坑，必须登记并修。',
    ),
    dict(
        id='ITEM-0091-TRIGGER-INHERITANCE', item_id='ITEM-0091', points=[1],
        status='open', route='same_item', target_item='ITEM-0091', owner='Codex',
        gap='多句触发继承：9 张牌的第二句是**前一句触发**的效果延续（如"部署：X。将 1 张 Y 加入手牌。"），'
            '句内没有自己的触发时机。trigger_known 是逐句判定、句间无继承，所以这些牌只能算 partial。'
            '（分类扩展时按"不得放宽"原则整类拒绝，未强行归类。）',
        solution='在 effect_lang 的逐句判定里引入"同一张牌内前句触发可继承"的规则：'
                 '只有当后句没有自己的触发词、且前句的触发已判定时，才继承前句触发；'
                 '必须补正反测试（例如后句含时序标记时不得继承）。',
        next_action='Codex 下一批先在 effect_lang 里实现继承并量化影响（预计 ≤9 张），'
                    '再重跑全池快照确认没有把"条件句"误当触发继承。',
        verification='继承规则的正反测试；partial 数量变化有账（strictness_records 或 notes）',
        reason='RULE-KARDS-0002：这是触发分类层如实拒绝的一类，必须承接而不是遗忘。',
    ),
]


def main():
    items = core.registry()
    for row in ROWS:
        followups.upsert(str(ROOT), dict(row, updated_at=NOW, origin_session=SESSION), items)
        print('upserted %-38s %s' % (row['id'], row.get('status', 'open')))
    data = followups.load(str(ROOT))
    mine = [r for r in data['records'] if r['item_id'] == 'ITEM-0091']
    print('ITEM-0091 承接记录：%d 条（open %d）'
          % (len(mine), sum(1 for r in mine if r.get('status', 'open') == 'open')))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
