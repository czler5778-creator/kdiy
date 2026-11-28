"""Persist supplied references and compose ten open mechanism plans."""
import json
import feedback as f
from audit_owner_decks import run as audit, SOURCE
from store import register


def run():
    report = audit(); edges = f.read(f.ROOT/'data/quality/owner-strategy-edges.json')
    ids = []
    for row in report['decks']:
        if row['parse_status'] != 'pass': continue
        source_path = f.ROOT/row['source_path']; source = f.read(source_path)
        # Original version/mode/date remain unknown; a local standard check does not fill them.
        reference_id = register({'deck':row['deck'],'date':None,'game_version':None,'release':None,'mode':None,
                                 'source':source['source']+'；'+row['name']+'；原文SHA256='+f.file_hash(source_path),
                                 'sample':{'count':1,'kind':'construction','description':row['description']+
                                           '；单份玩家构筑，无实战样本或原始版本/日期'}})
        defensive = 'area_removal' in row['needs']
        weights = {'roles':{role:3.0 for role in row['needs']}}
        if row['id'] == 'us-au-empty-hand': weights['roles'].update(draw=2.5,frontline_draw=2.5)
        plan = {'schema_version':1,'id':row['id'],'name':row['name'],'win_condition':row['description'],
                'base':'control' if defensive else 'tempo','weights':weights,'role_rules':[],
                'mechanism_needs':row['needs'],'resource_plan':row['resource_plan'],
                'avoid':row['avoid'],'synergies':edges[row['id']],
                'reference_id':reference_id,'source':{'path':source_path.relative_to(f.ROOT).as_posix(),
                                                    'sha256':f.file_hash(source_path)},
                'scope':'Owner strategy calibration, not verified strength; evaluated under local v218 snapshot'}
        path = f.ROOT/'data/quality/plans'/('owner-'+row['id']+'.json')
        if path.exists():
            if f.read(path) != plan: raise ValueError('Plan changed; preserve old plan and use a new versioned ID')
        else: f.write_new(path,plan)
        ids.append({'name':row['name'],'plan':path.relative_to(f.ROOT).as_posix(),'reference':reference_id})
    art = f.ROOT/'artifacts/item-0015'
    (art/'owner-plans.json').write_text(json.dumps(ids,ensure_ascii=False,indent=2),encoding='utf-8')
    return ids


if __name__=='__main__': print(json.dumps(run(),ensure_ascii=False,indent=2))
