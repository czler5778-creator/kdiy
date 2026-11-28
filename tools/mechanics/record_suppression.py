"""Idempotently preserve the owner's exact limited suppression answer, then rebuild."""
import hashlib
import json
import shutil
from library import ROOT, ART, OUT, build, load, write

CURRENT_LIBRARY='v219'

REPORT=dict(id='PLAYER-014',date='2026-10-03',source='owner_reply_in_current_chat',game_version=None,
    mechanisms=['suppress','damage'],
    condition='原始3攻5防、无其他增益的单位受到2点伤害后被抑制',
    statement='该限定场景抑制后为3攻3防，既有2点伤害保留；不推广到增益、光环、费用、复制或晋升。',
    original_question='一个原始3攻5防、没有其他增益的单位受到2点伤害后被“抑制”，其最终数值是3攻5防，还是3攻3防？若你实测过，请附游戏版本；不确定可直接说明。',
    original_answer='3攻3防（既有伤害保留）',
    followup_instruction='注意核查抑制的解释',status='player_reported',
    reproducible_match_evidence=None,officially_verified=False,
    example=dict(before=dict(base_attack=3,base_defense=5,damage_taken=2,buffs=[]),
                 expected=dict(attack=3,remaining_defense=3,damage_taken=2)))

def run():
    actual_version=load()['library_version']
    if actual_version!=CURRENT_LIBRARY:
        raise SystemExit(f'库版本不匹配：当前库版本为 {actual_version}，本脚本仅支持 v219。请先把库切到该版本再运行；已中止，未写入或覆盖任何文件。')
    backup=ART/'item0017-suppression-before'
    for relative in ('data/mechanics/player-reports.json','data/mechanics/library-v218.json',
                     'data/mechanics/library-v218.sqlite3','data/mechanics/机制索引.md',
                     'artifacts/mechanics/item0017-gap-audit.json'):
        target=backup/relative
        if not target.exists():
            target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/relative,target)
    # Recover the pre-edit catalogue only if its bytes match the saved old hash.
    target=backup/'tools/mechanics/catalog.py'
    if not target.exists():
        old=json.loads((backup/'data/mechanics/library-v218.json').read_text(encoding='utf-8'))
        catalog=(ROOT/'tools/mechanics/catalog.py').read_text(encoding='utf-8')
        start=catalog.index("rule('suppress',");end=catalog.index('\n',start)
        catalog=catalog[:start]+"rule('suppress','压制','status','移除关键词和能力并重置攻防；回手后失去压制状态。','salvage','Suppressed units lose all their keywords','现有伤害、持续光环、费用与压制时触发队列未知', 'partial')"+catalog[end:]
        catalog=catalog.replace("('pin','钉住（Pin）','status'","('pin','压制行动/钉住','status'")
        candidates=[catalog.encode('utf-8'),catalog.replace('\n','\r\n').encode('utf-8')]
        raw=next((r for r in candidates if hashlib.sha256(r).hexdigest()==old['catalog_sha256']),None)
        assert raw is not None,'Pre-edit catalogue reconstruction hash mismatch; refuse rollback snapshot'
        target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
    path=OUT/'player-reports.json'; data=json.loads(path.read_text(encoding='utf-8'))
    existing=next((r for r in data['reports'] if r['id']==REPORT['id']),None)
    if existing: assert existing==REPORT,'Do not overwrite a different owner report'
    else: data['reports'].append(REPORT);write(path,data)
    build()
    audit_path=ART/'item0017-gap-audit.json'; audit=json.loads(audit_path.read_text(encoding='utf-8'))
    audit['library_version']=load()['library_version']
    for gap in audit['gaps']:
        if gap['id']=='U005':
            gap.setdefault('player_report_ids',[])
            if REPORT['id'] not in gap['player_report_ids']:gap['player_report_ids'].append(REPORT['id'])
            gap['continuation_note']='PLAYER-014 covers damage retention only in the no-buff 3/5 example. No official/client/version verification; U005 remains unresolved.'
    write(audit_path,audit)
    print(json.dumps(dict(report=REPORT['id'],game_version=None,officially_verified=False,library_version=load()['library_version'])))

if __name__=='__main__':run()
