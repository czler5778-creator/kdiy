"""Save continuation followups before recording partial acceptance; preserve prior evidence."""
import sys
import domain
from library import ROOT, ART, write
from named_patches import verify

SESSION = 'codex-item0017-patch-audit'

def run():
    verify()
    sys.path.insert(0, str(ROOT/'collab-system/platform'))
    import core
    item = next(r for r in core.registry() if r['id'] == 'ITEM-0017')
    audit = core.followup_audit()
    records = [r for r in audit['records'] if r['id'].startswith('ITEM-0017-U')]
    assert len(records) == 9
    write(ART/'named-patches-before.json', dict(item=item, followups=records))
    for record in records:
        if record['id'] in ['ITEM-0017-U001', 'ITEM-0017-U005']:
            update = dict(record)
            update['next_action'] = ('以P001/P004' if record['id'].endswith('U001') else '以P002/P003/P005') + '官方具名补丁为边界，采集明确客户端版本、初始状态、操作与逐事件轨迹；通用排序和完整继承仍未知'
            update['verification'] = 'named_patches.py verify核对来源/8查询/2漂移拒绝；关闭整类缺口仍须ITEM-0020版本化对局轨迹及原项复验'
            core.save_followup(dict(origin_session=SESSION, record=update))
    extra = '；10-04具名补丁补核：tools/mechanics/named_patches.py verify；artifacts/mechanics/named-patches-verification.json；5局部陈述/8查询/2漂移拒绝通过，9核心缺口仍开放；任务文首含依据与回滚'
    core.update_item(dict(id='ITEM-0017', origin_session=SESSION, owner_role='Codex', evidence=item['evidence']+extra))
    core.record_verdict(dict(id='ITEM-0017', status='待验证', origin_session=SESSION, results=[
        dict(index=1, result='fail', note='5条具名官方补丁仅补局部边界；9类完整机制/时序/逐卡语义仍未核实，承接0020/0022'),
        dict(index=2, result='pass', note='1646卡/6860绑定/391关系既有全量重建比对通过；新增具名陈述独立索引，不升格218语义'),
        dict(index=3, result='pass', note='既有11库组及关系/百科复验通过；新增8查询/2漂移拒绝；来源原始字节/文本/锚点绑定、未知返回、回滚已记录')],
        note='2/3待验证；客户端执行与版本同步未验证；'+domain.gate_summary()))
    audit = core.followup_audit()
    assert audit['passed'], audit['issues']
    write(ART/'named-patches-closure.json', dict(result='PASS', item='ITEM-0017', passed=2, total=3,
        open_gaps=[r['id'] for r in records], followup_audit_passed=True))

if __name__ == '__main__': run()
