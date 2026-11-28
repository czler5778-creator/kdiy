"""Record the owner's actual chat feedback once, preserving source and sample hashes."""
import feedback as f


def run():
    case_id = 'item0009-owner_confirmed'
    source = f.ROOT/'data/quality/owner-feedback-2026-10-02.md'
    context = {'source': source.relative_to(f.ROOT).as_posix(), 'source_sha256': f.file_hash(source),
               'origin': 'Owner message in current project chat, 2026-10-02',
               'scope': 'Human strategy opinion, not official rules or battle evidence',
               'archetype_guidance': {'aggro': ['22_infantry_regiment', '36_kradschtzen'],
                                      'tempo_or_control': ['27_fsiliers']},
               'one_cost_alternatives': ['102_grenadier', '18_infantry_regiment', '30_infantry_regiment'],
               'one_cost_scope': 'Owner preference when retaining 1-cost curve; these three already have four copies in this sample',
               'limitation': 'Accept substitution direction; exact copy weights require whole-deck strategy'}
    payloads = [
        {'kind': 'human_evaluation', 'reviewer': '项目所有者', 'reviewer_type': 'human',
         'context': context, 'ratings': {
             'legality': {'result': 'not_evaluated', 'reason': '所有者未评价构筑规则合法性；程序结果独立保存'},
             'goal_satisfaction': {'result': 'pass', 'reason': '所有者认为第1步兵团弱，接受这些2费牌替换；具体三张的权重仍需结合整个卡组思路'},
             'explanation_accuracy': {'result': 'uncertain', 'reason': '所有者指出前线抽牌/增益适配快攻，德国单位减费适配变速/控制；未全面审核模型理由，不能据此认定全组解释通过'},
             'usability': {'result': 'not_evaluated', 'reason': '所有者未评价界面、导入或操作可用性'}}},
        {'kind': 'user_decision', 'decision': 'accepted', 'user': '项目所有者', 'context': context,
         'reason': '第1步兵团模板弱，接受用所提2费单位替换；三个加入牌在快攻与变速/控制中的权重不同，具体配比仍需结合整个卡组思路'}]
    existing = f.compare([case_id])['cases'][0]
    events = existing['human_evaluations'] + existing['user_decisions']
    for payload in payloads:
        matching = [e for e in events if e.get('kind') == payload['kind'] and
                    e.get('context', {}).get('source') == context['source']]
        if matching:
            assert len(matching) == 1 and all(matching[0].get(k) == v for k, v in payload.items()), 'Existing feedback differs; append an explicit correction'
        else:
            f.append_event(case_id, payload)
    print('Owner evaluation and accepted decision saved; idempotent replay preserves history')


if __name__ == '__main__':
    run()
