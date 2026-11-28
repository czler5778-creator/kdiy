"""Preview/register strategy work, then audit each responsibility. No AI calls."""
import argparse
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'collab-system/platform'))
import core

OUT=ROOT/'artifacts/build-strategy-workitems'
DOC='docs/tasks/2026-10-03-构筑方案工作项与逐项核查.md'
SESSION='codex-build-breakdown'
DRAFTS=[
    {'title':'建立构筑策略独立预期与错误因果回归集','module':'quality','type':'validation',
     'parent':'ITEM-0012','direction':'DIR-0002','owner_role':'Codex','status':'待评估',
     'clause':DOC+'；前置：已有11套来源样例；交付：bot可验证',
     'acceptance':'① 将11套样例的核心配合、资源条件、执行顺序、时段与起手预期独立保存，来源与不确定项可追溯；② 覆盖错误牌效、缺触发条件、费用不足、检索并列、生成减费与区域变化等正反及边界案例，不能仅复述实现输出；③ 回归给出逐例通过失败未知和覆盖分母，错误解释拒绝与正确路径通过均有可重跑断言，不称作胜率验证'},
    {'title':'验证真实AI从零构筑与策略修正端到端流程','module':'qa','type':'validation',
     'parent':'ITEM-0012','direction':'DIR-0002','owner_role':'Codex','status':'待评估',
     'clause':DOC+'；前置：ITEM-0034及独立策略回归集；真实发送需具体授权；交付：bot可验证',
     'acceptance':'① 明确外部目的地发送内容与次数并获授权，真实模型响应绑定配置标识和规则版本且不保存密钥；② 真实从零方案经过路线审查、必要修正、完整规则核心收藏预算校验和代码往返，保存逐次输入输出与拒绝原因；③ 起手替代与冲突读数绑定最终方案，真实结果与受控异常分级，重跑脚本及证据支持ITEM-0012第三条复验，未检查语义保持未知'}]


def preview():
    OUT.mkdir(parents=True,exist_ok=True)
    p=core.preview_items({'items':DRAFTS})
    (OUT/'preview.json').write_text(json.dumps(p,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'ids':[r['id'] for r in p['rows']],'rows_before':p['rows_before'],
                      'titles':[r['cells']['title'] for r in p['rows']]},ensure_ascii=False))


def publish():
    if (OUT/'checklist.json').exists():
        raise ValueError('本批已发布；使用verify核查，不重复建项')
    p=json.loads((OUT/'preview.json').read_text(encoding='utf8'))
    if [r['cells']['title'] for r in p['rows']]!=[r['title'] for r in DRAFTS]:
        raise ValueError('预览与草稿不一致')
    for f in ['docs/工作项登记册.md','platform/followups.json']:
        target=OUT/('before-registry.md' if f.endswith('.md') else 'before-followups.json')
        if not target.exists():target.write_bytes((ROOT/f).read_bytes())
    created=core.create_items({'items':DRAFTS,'confirm':True,'rows_before':p['rows_before'],'origin_session':SESSION})
    ids=created['created']; benchmark,live=ids
    matrix=[
        ('ITEM-0012','结构化取胜路线与第三条总复验',[3],
         '已有五层契约及事实绑定，缺完整条件/资源/顺序的因果审查',
         '继续原项完善路线契约并汇总各独立交付证据，不把结构合法等同策略正确',
         '冻结路线步骤字段及未知边界；待0034和新回归/真实联调完成后逐条复验',
         '最终卡组ID绑定、错牌效/缺条件拒绝及原③各输出的可重跑矩阵'),
        ('ITEM-0034','资源轨迹、坏上手与实际回退',[1,2,3],
         '现有条件提示未证明具体资源轨迹与实际前层调整',
         '按部署行动费用、手牌、场位、检索与触发时段计算；失败回退前层重构再校验',
         '先实现费用不足/检索并列正反轨迹，再覆盖五种坏上手实际调整',
         '11例独立预期、错误因果拒绝、修改前后轨迹及约束保全断言'),
        ('ITEM-0033','自动盟国比较',[1,2,3],
         '指定盟国可用，自动比较和选择尚未实现',
         '比较纯主国及合法盟国的组件资源防守时段卡位，指定盟国保持硬约束',
         '构建两个盟国条件变化的具名反例并实现比较结果记录',
         '条件变化时选择和理由变化、指定盟国不变、完整约束及拒绝断言'),
        (benchmark,'独立策略回归集',[1,2,3],
         '现有11例受控绑定不能证明路线因果，缺独立冻结预期',
         '建立与实现分离的来源预期及错误因果变异案例，不使用模型自行给分作为预期',
         '逐例登记官方事实/所有者思路/未知机制，并冻结正反例数据',
         '逐例与逐条件覆盖分母、错解释被拒及正确路径通过、未知明示'),
        (live,'真实AI端到端联调',[1,2,3],
         '真实本轮发送此前审批拒绝，尚无从零策略真实联调证据',
         '本地先完成审查与夹具；具体发送授权到达并前置通过后运行外部探针',
         '准备授权范围和本地探针断言；未获得具体授权时不发送',
         '真实响应/修正次数/独立审查/规则校验/代码往返；密钥不落证据')]
    for ident,title,points,gap,solution,next_action,verification in matrix:
        core.save_followup({'origin_session':SESSION,'record':{
            'id':ident+'-STRATEGY-CHECKLIST','item_id':ident,'target_item':ident,
            'points':points,'status':'open','route':'same_item','owner':'Codex',
            'gap':gap,'solution':solution,'next_action':next_action,'verification':verification,
            'reason':'用户要求多工作项逐一核查；复用已有项，新增独立回归资产和真实联调交付'}})
        core.update_item({'id':ident,'origin_session':SESSION,'owner_role':'Codex',
            'evidence':next(i['evidence'] for i in core.registry() if i['id']==ident)+'；'+DOC+'；逐项核查artifacts/build-strategy-workitems/checklist.json（规划与缺口核对，不是功能完成）'})
    for target in ids:
        core.save_followup({'origin_session':SESSION,'record':{
            'id':'ITEM-0012-'+target+'-strategy-dependency','item_id':'ITEM-0012','target_item':target,
            'points':[3],'status':'open','route':'dependency','owner':'Codex',
            'gap':'第三条复验需要'+target+'的独立交付证据','solution':'执行承接项并回写原③，不转移或关闭原验收',
            'next_action':'按承接项明确下一步逐例实现与验证','verification':'承接项逐条通过证据和0012复验矩阵',
            'reason':'独立回归资产与真实端到端验证，原③保持未通过'}})
    report={'scope':'工作项拆解与现状逐项核对，计划不是完成证据','created':ids,
            'items':[{'id':i,'title':t,'points':p,'gap':g,'solution':s,'next_action':n,'verification':v,
                      'owner':'Codex','business_verified':False} for i,t,p,g,s,n,v in matrix]}
    (OUT/'checklist.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'created':ids,'checked_items':len(matrix)},ensure_ascii=False))


def verify():
    data=json.loads((OUT/'checklist.json').read_text(encoding='utf8'))
    by={i['id']:i for i in core.registry()}
    audit=core.followup_audit()
    relevant={i['id'] for i in data['items']}
    errors=[e for e in audit['issues'] if e.get('item_id') in relevant]
    assert not errors,errors
    for row in data['items']:
        assert row['id'] in by and by[row['id']]['owner_role']=='Codex'
        assert all(row[k] for k in ['gap','solution','next_action','verification'])
        assert by[row['id']]['status']!='完成'
    result={'result':'PASS','checked_items':len(data['items']),'checks':'五项归属/责任/验收/缺口/方案/下一步/证据目标及承接完整；原项未冒充完成',
            'scope':'登记与计划完整性，不证明功能通过','relevant_audit_issues':errors}
    (OUT/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['preview','publish','verify'])
    {'preview':preview,'publish':publish,'verify':verify}[p.parse_args().mode]()
