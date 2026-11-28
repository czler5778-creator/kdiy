"""Accepted public construction seam: concrete roles and conditional opening actions."""
from engine import Catalog
from build import construct, construct_ai
import json
from engine import ROOT

def run():
    c=Catalog()
    result=construct(c,{'main':'Germany','ally':'Soviet','mode':'standard','style':'balanced',
                        'goal':'老兵质量中速，提前形成可持续施压，不把部署算作晋升',
                        'core':[{'card_id':'102_grenadier','count':4},{'card_id':'panzer_iic','count':3}],
                        'strategy_review':True})
    assert result['status']=='proposed' and result['validation']['valid']
    report=result['strategy_review']
    axis=next(a for a in report['axes'] if a['id']=='veteran')
    assert '102_grenadier' in axis['sources'] and 'panzer_iic' in axis['payoffs']
    assert axis['source_copies']>=4 and axis['payoff_copies']>=3
    opening=next(o for o in report['opening'] if o['card_id']=='102_grenadier')
    assert opening['deployment_cost']==1 and opening['operation_cost']==1
    assert '部署不等于晋升' in opening['conditions']
    assert report['measured_win_rate'] is None
    assert all(axis['sources'] and axis['payoffs'] for axis in report['axes'])
    counter=construct(c,{'main':'Soviet','ally':'Germany','mode':'classic','strategy_review':True,
                         'core':[{'card_id':'49th_karachev','count':1},{'card_id':'102_grenadier','count':4}]})
    assert all('49th_karachev' not in axis['payoffs'] for axis in counter['strategy_review']['axes'] if axis['id']=='veteran')
    assert {s['name'] for s in report['scenarios']}=={'来源先到','收益先到','关键牌晚到','重复核心','轴被打断'}
    assert all(s['status']=='conditional' and s['action'] for s in report['scenarios'])
    payload={'main':'Germany','ally':'Soviet','mode':'standard','style':'balanced','strategy_review':True}
    def model(context):
        cards=construct(c,{**payload,'style':'aggro','strategy_review':False})['deck']['cards']
        return {'cards':cards,'plan':'受控输出，仅验证最终卡组事实绑定'}
    result=construct_ai(c,payload,model)
    assert result['status']=='proposed'
    assert result['strategy_review']['deck_cards']==result['deck']['cards']
    assert sum(result['strategy_review']['card_counts'].values())==39
    samples=[]
    for path in ['owner-reference-decks-2026-10-02.json','owner-reference-deck-11-2026-10-02.json']:
        samples.extend(json.loads((ROOT/'data/quality'/path).read_text(encoding='utf8'))['decks'])
    for sample in samples:
        deck=c.parse(sample['code'])
        result=construct_ai(c,{'main':deck['main'],'ally':deck['ally'],'mode':'standard','strategy_review':True},
                            lambda context,d=deck:{'cards':d['cards'],'plan':sample['description']})
        assert result['status']=='proposed',sample['name']
        assert result['strategy_review']['deck_cards']==deck['cards']
        if sample['id']=='us-uk-defensive-ramp':
            tutor=result['strategy_review']['retrieval'][0]
            assert {e['card_id'] for e in tutor['candidates']}=={'the_war_machine','usaaf'}
            assert tutor['guaranteed_target'] is None
    print('PASS 11 owner decks through public AI construction with controlled responses')
    print('PASS strategy public slice: concrete veteran roles and conditional opening')

if __name__=='__main__':run()
