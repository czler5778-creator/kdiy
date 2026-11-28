"""Re-run full-pool feature inventory and independent semantic boundary assertions."""
import hashlib
import json
from engine import Catalog, ROOT, load_release
from axis_features import AXES, VERSION, index_features, links


def run():
    c=Catalog();release=load_release(ROOT/'data/provenance/releases',c.release_id)
    index=index_features(c.cards,{i:r['json'] for i,r in release['cards'].items()})
    def has(i,axis,role):return any(x['role']==role for x in index[i][axis])
    assert has('mi5','denial','enemy_top') and has('169_grenadiers','denial','enemy_discard')
    assert not index['175th_infantry_regiment']['denial'] and not index['7th_brigade']['denial']
    assert all(not index[i]['denial'] for i in ['blockade','gunboat_run','m36_jackson','m4a1','rm_roma','surprise_engagement'])
    assert has('case_blue','attack4','friendly_threshold') and has('lion_for_a_day','attack4','threshold_counter')
    assert not has('type_1_chihe','attack4','base_attack4') and has('type_1_chihe','attack4','conditional_attack')
    assert not has('rally','removal','battlefield_remove')
    assert has('35th_mountain_rifles','removal','deck_remove_payoff') and has('iosef_stalin_ii','removal','bounce_payoff')
    assert has('102_grenadier','veteran','promoted_form') and has('12th_guards_mechanised_vet','veteran','promotion_trigger')
    assert not has('49th_karachev','veteran','friendly_payoff')
    assert has('victory_banners','transform','conversion_source') and has('312th_novgorod','transform','conversion_payoff')
    assert not index['partisans']['transform']
    assert has('3_panzergrenadier','operation','friendly_action_payoff') and has('blue_legion','operation','friendly_action_payoff')
    assert not has('35th_infantry_regiment','operation','frontline_payoff')
    assert has('lotta_svrd','operation','operation_discount')
    subset={i:c.cards[i] for i in ['12th_guards_mechanised','110_panzergrenadier','102_grenadier','panzer_ivh']}
    pairs=links('attack4',subset,index)
    assert not any(a=='110_panzergrenadier' and b=='12th_guards_mechanised' for a,b,_ in pairs)
    assert any(a=='panzer_ivh' and b=='12th_guards_mechanised' for a,b,_ in pairs)
    assert not links('transform',{'victory_banners':c.cards['victory_banners']},index)
    axes={}
    for axis,(name,condition) in AXES.items():
        rows=[]
        for i,values in index.items():
            fs=values[axis]
            # Deployment is a reusable support feature, not itself a removal card.
            if not fs or (axis=='removal' and all(x['role']=='deployment_reuse' for x in fs)) or (axis=='operation' and all(x['role']=='operating_unit' for x in fs)):continue
            card=c.cards[i];raw=release['cards'][i]['json']
            rows.append({'card_id':i,'name':card['name'],'collectible':card['collectible'],
                         'reserved':card['reserved'],'type':card['type'],'attack':raw.get('attack'),
                         'effect':card['effect'],'features':fs})
        axes[axis]={'name':name,'condition':condition,'total':len(rows),
                    'collectible':sum(bool(x['collectible']) for x in rows),
                    'roles':{role:sum(any(f['role']==role for f in x['features']) for x in rows)
                             for role in sorted({f['role'] for x in rows for f in x['features']})},'cards':rows}
    receipt={'result':'PASS','assertion_groups':8,'pool_size':len(c.cards),'game_version':c.profile['game_version'],
             'release':c.release_id,'feature_version':VERSION,'axes':axes,
             'source_sha256':hashlib.sha256((ROOT/'tools/mvp/axis_features.py').read_bytes()).hexdigest(),
             'limitations':['全部绑定官方快照，含不可构筑派生牌及预备牌；不等于当前标准可用数量',
                            '特征扫描及边界断言；不是全牌人工评价、胜率或完整语义验证',
                            '条件增攻只列候选特征，未自动推定结算时达到4攻；转化目标范围依原文复核']}
    path=ROOT/'artifacts/understanding/full-pool-axis-features.json';path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({**{k:v for k,v in receipt.items() if k!='axes'},'axes':{k:{p:v for p,v in x.items() if p!='cards'} for k,x in axes.items()}},ensure_ascii=False))
    return receipt

if __name__=='__main__':run()
