"""Read-only per-item registry consistency audit; historical business gaps remain explicit."""
import json,re,sys
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'collab-system/platform'))
import core
def run():
    rows=core.registry();ids={r['id'] for r in rows};issues=[];details=[]
    follow=core.followup_audit();records=follow['records']
    declaration=json.loads((ROOT/'platform/l4.json').read_text(encoding='utf8'));deliverables={d['id'] for d in declaration['deliverables']}
    if len(ids)!=len(rows):issues.append({'issue':'重复工作项编号'})
    for row in rows:
        errors=[];points=core.acceptance_points(core.acceptance_of(row))['points'];evidence=row['evidence']
        if not points:errors.append('验收不可解析')
        if row['parent'] not in ids|{'—',''}:errors.append('父项不存在')
        ancestry=set();cursor=row
        while cursor['parent'] in ids:
            if cursor['parent'] in ancestry:errors.append('父项循环');break
            ancestry.add(cursor['parent']);cursor=next(r for r in rows if r['id']==cursor['parent'])
        refs=re.findall(r'@L4:([A-Za-z0-9_-]+)',evidence)
        if any(ref not in deliverables for ref in refs):errors.append('交付物引用不存在')
        if row['status'] in ('完成','关闭'):
            verdicts=re.findall(r'验收清单\s+(\d+)/(\d+)\s+通过',evidence)
            if not evidence.strip() or evidence.strip() in ['—','-']:errors.append('完成无证据')
            if not verdicts or tuple(map(int,verdicts[-1]))!=(len(points),len(points)):errors.append('完成与逐条验收不一致')
        plans=[{k:p.get(k) for k in ['id','points','status','owner','gap','solution','next_action','verification','route','target_item','resolution_evidence']} for p in records if p['item_id']==row['id'] and p['status']=='open']
        details.append({'id':row['id'],'title':row['title'],'status':row['status'],'parent':row['parent'],'owner':row['owner_role'],'acceptance_count':len(points),'evidence':evidence,'deliverable_refs':refs,'open_points':plans,'issues':errors})
        issues.extend({'item_id':row['id'],'issue':e} for e in errors)
    issues.extend(follow['issues'])
    result={'result':'PASS' if not issues else 'FAIL','item_count':len(rows),'states':dict(Counter(r['status'] for r in rows)),'issues':issues,'items':details,
            'scope':'编号/父项/验收状态证据与承接字段一致性；不是重新完成或重验全部历史业务功能'}
    art=ROOT/'artifacts/value-system';art.mkdir(exist_ok=True);(art/'workitems-audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    lines=['# 工作项逐项检查','',result['scope'],'',f"结果：{result['result']}；{len(rows)}项；状态：{result['states']}",'','| 编号 | 状态 | 结构检查 | 未完成承接 |','| --- | --- | --- | --- |']
    for d in details:lines.append(f"| {d['id']} | {d['status']} | {'；'.join(d['issues']) or '通过'} | {'、'.join(p['id'] for p in d['open_points']) or '无开放承接'} |")
    lines.extend(['','以下为未完成点的责任、方案、下一步与证据目标。历史业务缺口保持开放，不以字段通过升级业务结论。'])
    for d in details:
        if not d['open_points']:continue
        lines.extend(['',f"## {d['id']} · {d['title']}"])
        for p in d['open_points']:
            lines.extend(['',f"承接 {p['id']}；验收条目 {p['points']}；责任 {p['owner']}；目标 {p['target_item']}",f"缺口：{p['gap']}",f"方案：{p['solution']}",f"下一步：{p['next_action']}",f"验证与证据：{p['verification']}"])
    (art/'工作项检查.md').write_text('\n'.join(lines)+'\n',encoding='utf8');print(json.dumps({k:result[k] for k in ['result','item_count','states','issues']},ensure_ascii=False));return 0 if not issues else 1
if __name__=='__main__':raise SystemExit(run())
