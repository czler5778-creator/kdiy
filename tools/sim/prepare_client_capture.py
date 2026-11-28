"""Build an honest capture backlog: plans are not recorded traces or verified mechanisms."""
import argparse
import json
from pathlib import Path

from client_compare import ROOT, digest


def build():
    plan_file = ROOT / 'artifacts/mechanics/trace-scenarios.json'
    library_file = ROOT / 'data/mechanics/library-v218.json'
    plan = json.loads(plan_file.read_text(encoding='utf-8'))
    library = json.loads(library_file.read_text(encoding='utf-8'))
    cases = [dict(row, evidence_status='not_captured', executor='Codex',
                  acquisition='approved observation or supplied unmodified replay; no assumed log API')
             for row in plan['scenarios']]
    cases += [
        {'id': 'HQ-threshold', 'cards': ['island_hopping', 'ats'],
         'initial': 'ISLAND HOPPING由self使用，能力授予opp总部；双方各有可区分友军；记录全部已生效防止/减伤。ATS作抽牌受益方对照。',
         'actions': ['同回合对被授予总部造成2、1伤害，逐步记录',
                     '对照组请求3但防止至少1点，记录实际HQ下降与是否触发',
                     '跨回合组先2点，再下一回合1点；重复在两方回合，记录重置与受益方'],
         'observe': ['requested_damage', 'actual_hq_delta', 'ability_holder', 'beneficiary_side', 'turn', 'trigger_count', 'before_after_unit_stats', 'hand_counts'],
         'decision': '请求3/实伤2区分计量；同回合2+1与跨回合2/1区分重置；受益方区分施法方与能力持有方。只按观测裁决，不预填模拟器答案。'},
        {'id': 'random-point-retarget', 'cards': ['thunderstorm', 'calliope'],
         'initial': '由真实卡牌给一个敌方单位制造1点剩余防御，另一单位有足够剩余防御；记录保护/免疫与卡文所允许的目标集。',
         'actions': ['用THUNDERSTORM或CALLIOPE实际随机效果，保留连续录像',
                     '多次独立复现，逐点标注伤害、消灭和亡计出现时点'],
         'observe': ['card_text_and_version', 'target_instance', 'damage_points', 'remaining_defense', 'legal_target_set', 'death_time', 'trigger_order'],
         'decision': '观察致死后的目标集合和触发时点，辨别逐点重判与预分配；单次随机结果不作普遍结论。'},
        {'id': 'death-batch-order', 'cards': ['mito_regiment', '61st_infantry_regiment', '114th_infantry_regiment', 'carpet_bombing'],
         'initial': 'opp日本阵营：支援线0=MITO、1=61ST、2=114TH；三者实际剩余防御均不大于3。self英国阵营手牌CARPET BOMBING且费用充足；opp手牌/牌库有空间。前期合法伤害动作及其改变须一并录制，不用编辑客户端造状态。',
         'actions': ['self使用CARPET BOMBING（对所有敌方单位造成3伤害），拍摄操作前到全部亡计结束',
                     '保持其他条件，交换部署位置/先后；另做无倍增来源对照'],
         'observe': ['destruction_order', 'death_trigger_order', 'hq', 'hand', 'deck_count', 'observer_order', 'countermeasure_order', 'source_membership'],
         'decision': '逐事件状态辨别离场/亡计/观察者顺序和同批来源；不从最终HQ或手牌数推出顺序。'},
    ]
    for row in cases:
        row.update(evidence_status='not_captured', executor='Codex', modes=['standard', 'classic'],
                   raw_capture_directory='artifacts/mechanics/item0030-captures/<client-build>/<case-id>/',
                   mode_limit='具体卡在指定版本模式合法时才组局；不强行要求经典牌进入标准',
                   save=['client_version', 'pool_version', 'mode', 'initial', 'ordered_actions',
                         'checkpoint_observations', 'raw_capture_path', 'raw_capture_sha256', 'capture_method'])
    return {'item': 'ITEM-0030', 'schema': 1, 'pool_version': str(library['game_version']),
        'client_version': None, 'historical_client_version': plan['client_version'],
        'client_version_note': '历史版本不是当前客户端读数；采集时绑定实际版本，不重复询问历史已答版本。',
        'archived_mechanism_denominator': len(library['mechanisms']),
        'mechanisms': [{'id': key, 'client_behavior_verified': False} for key in sorted(library['mechanisms'])],
        'client_traces_this_batch': 0, 'officially_verified': False,
        'coverage_limit': '19个重点/历史场景不是全机制交互矩阵；未声称全部基础规则、每类机制和关键时序已覆盖。',
        'inputs': [{'path': p.relative_to(ROOT).as_posix(), 'sha256': digest(p)} for p in (plan_file, library_file)],
        'cases': cases,
        'recovery': '可操作且获授权的官方客户端或含版本模式初态动作的真实回放到位后，Codex采集/转录并运行client_compare；仅可目视的采集先登记需所有者目视。'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    policy = json.loads((ROOT / 'platform/verification-scope.json').read_text(encoding='utf-8'))
    if not policy['official_client_acceptance']['enabled']:
        parser.error('官方客户端验收已由用户彻底撤销；禁止生成新的采集计划。见 ' + policy['decision_source'])
    target = Path(args.output).resolve()
    if not target.is_relative_to((ROOT / 'artifacts/sim').resolve()):
        parser.error('output must be under artifacts/sim')
    report = build()
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print({'scenarios': len(report['cases']), 'mechanisms': report['archived_mechanism_denominator'],
           'client_traces': 0, 'officially_verified': False})


if __name__ == '__main__':
    raise SystemExit(main())
