"""Record the owner's T1 answer (deployment resolution priority) as a player report.

The answer is archived verbatim and never paraphrased upward: the owner wrote `部署` (the deployment
itself), NOT `部署效果` (the deployment ability). An earlier revision of this record silently widened the
middle slot to `部署效果`, which is exactly the kind of over-specification this file must not contain --
so the statement keeps the owner's own word and `unstated` lists what the answer does not cover.

Evidence level stays owner_reported / officially_verified=false: the owner described what they observed,
not an official rule.
"""
import json, pathlib

ROOT = pathlib.Path('.')
REPORTS = ROOT / 'data/mechanics/player-reports.json'

RECORD = dict(
 id='PLAYER-031', date='2026-10-04', source='owner_reply_in_current_chat', game_version='1.60.27292',
 mechanisms=['countermeasure', 'deployment', 'order'],
 condition='部署发生时“反制部署的反制”“部署”“其他反制”三者的结算顺序',
 statement=('部署发生时的结算链为：反制部署的反制 → 部署 → 其他反制。'
            '即针对部署的那一类反制最先，随后是部署本身，最后是其他反制。'),
 original_question='T1：反制与“部署效果”谁先结算？',
 original_answer='反制部署的反制》部署》其他反制',
 status='owner_reported', reproducible_match_evidence=None, officially_verified=False,
 ordering_basis='按反制的类别分先后，不是按激活顺序分先后',
 relation_to_prior=[dict(report='PLAYER-027', note=(
     'PLAYER-027 说同一事件满足的多个反制按激活顺序触发；本条给部署事件内的反制分了类别先后。'
     '两者叠加读法是“类别优先于激活顺序，激活顺序只在同一类别内部起作用”，但所有者没有明说这一点，'
     '因此该叠加读法列为待观察项，不写死。'))],
 unstated=['所有者写的是“部署”而不是“部署效果”：部署效果（单位被部署时触发的能力）落在哪一节未说明',
           '“其他反制”内部是否仍按激活顺序（PLAYER-027）未说明',
           '被“反制部署的反制”处理之后，部署或部署效果是否被取消/改变未说明'],
 parsing_note=('「反制部署的反制」这一表述本身有歧义，因为官方帮助 360026404872 把 deployment 也用于**激活反制**'
               '（“You activate a Countermeasure by deployment to the battlefield”）。因此至少两种读法：'
               '(a) 针对“单位部署”的那一类反制——由 27447562351385「EVASIVE ACTION 与 CLOSE CALL 可影响部署效果」支持；'
               '(b) 与“反制的部署/激活”相关的读法。本条按 (a) 暂记，**未获所有者确认**；'
               '若为 (b)，则本条的机制归属与对应场景都要改写。'),
 scope_note=('仅覆盖“部署”这一类触发，且中间一节只按原话记作“部署”。'
             '所有者未覆盖反制与“摧毁/亡计”触发的先后，该部分保持未知，不得据本条外推（TB-03 仍待客户端轨迹）；'
             '也不得把中间的“部署”读作“部署效果”。'),
)


def main():
    data = json.loads(REPORTS.read_text(encoding='utf-8'))
    for i, r in enumerate(data['reports']):
        if r['id'] == RECORD['id']:
            data['reports'][i] = RECORD
            verb = 'updated'
            break
    else:
        data['reports'].append(RECORD)
        verb = 'added'
    REPORTS.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(verb, RECORD['id'], '| total reports:', len(data['reports']))


if __name__ == '__main__':
    main()
