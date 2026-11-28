"""Apply authorized simulation scope clarification and audit every existing item."""
import argparse
import json
from full_combat_coverage import core, ROOT, PLAN, HEADLESS_SCOPE

OUT=ROOT/'artifacts/headless-simulation-scope'
DOC='docs/tasks/2026-10-03-AI无界面模拟范围核查.md'
SESSION='codex-headless-sim'


def run(apply=False):
    OUT.mkdir(parents=True,exist_ok=True)
    if apply:
        backup=OUT/'before.json'
        if not backup.exists():
            backup.write_text(json.dumps({'items':[i for i in core.registry() if 18<=int(i['id'][5:])<=31],
                'direction':next(d for d in core.directions() if d['id']=='DIR-0004'),
                'followups':json.loads((ROOT/'platform/followups.json').read_text(encoding='utf8'))},ensure_ascii=False,indent=2),encoding='utf8')
        core.update_direction({'id':'DIR-0004','goal':'在明确规则卡池版本与标准经典模式下构建供AI调用的无界面真实规则对局环境，支持测试评价卡组并修改复测，经官方证据校准',
            'focus':'可执行全卡语义、状态结算、AI观察合法动作执行接口、批量对局、评价与修改复测、确定性回放和真实性校准',
            'not_doing':'动画、画面渲染和面向玩家的文字对战展示；模型训练；无证据真实胜率或最优策略承诺；未授权游戏账号与客户端修改；DIY卡牌支持及同目录DIY资料改动',
            'origin_session':SESSION,'reason':'用户明确模拟仅供AI在类真实环境测试评价修改，展示不需要'})
        for n,title,module,kind,deps,acceptance in PLAN:
            ident=f'ITEM-{n:04}'
            old=next(i for i in core.registry() if i['id']==ident)
            core.update_item({'id':ident,'acceptance':acceptance,'owner_role':'Codex','origin_session':SESSION,
                'evidence':old['evidence']+'；'+DOC+'；无界面范围逐项核查，不是模拟功能完成证据'})
            core.save_followup({'origin_session':SESSION,'record':{
                'id':ident+'-HEADLESS-SCOPE','item_id':ident,'target_item':ident,'points':[1,2,3],
                'status':'open','route':'same_item','owner':'Codex',
                'gap':title+'尚未按AI无界面环境逐条验收',
                'solution':'按本项规则语义/执行/验证职责实现结构化数据产物；无需动画或文字对战展示，不削减真实规则范围',
                'next_action':'依原项前置推进；优先0019范围分母和0020规则闭环，接口由0023/0026/0029、批量评价与修改复测由0029/0031承接',
                'verification':'本项各条可重跑机器断言、版本输入输出；AI观察无泄漏、合法执行、终局回放和评价闭环按对应项核验',
                'reason':'用户明确修改模拟交付范围；原项继续不重复建项，规划不计完成功能'}})
    by={i['id']:i for i in core.registry()}
    checks=[]
    for n,title,module,kind,deps,acceptance in PLAN:
        i=by[f'ITEM-{n:04}']
        assert i['acceptance']==acceptance and HEADLESS_SCOPE in i['acceptance']
        assert i['status']!='完成'
        checks.append({'id':i['id'],'task':title,'status':i['status'],'scope_check':'PASS',
            'deviation':'明确AI接口/评价闭环或真实性校准边界' if n in [18,23,26,29,30,31] else '规则执行职责保留，补无展示边界',
            'function_verified':False})
    audit=core.followup_audit()
    ids={r['id'] for r in checks}
    issues=[e for e in audit['issues'] if e.get('item_id') in ids]
    assert not issues,issues
    result={'result':'PASS','scope':'14项需求与承接核查，不是模拟器实现验收','items':checks,
        'required_interfaces':['reset','observe','legal_actions','step','terminal/truncated'],
        'evaluation_requirements':['版本','双方策略','种子','样本量','资源与终局','同条件前后比较','合法修改后复测'],
        'animation_required':False,'player_text_required':False,'structured_data_required':True,
        'formal_gates':'not configured/not run','followup_issues':issues}
    (OUT/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'result':'PASS','checked_items':len(checks),'scope':result['scope']},ensure_ascii=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--apply',action='store_true');run(p.parse_args().apply)
