"""Configure and verify complete combat work coverage. Does not implement a simulator."""
import argparse,hashlib,json,re,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'artifacts/full-combat-planning'
DOC='docs/tasks/2026-10-02-完整对战模拟工作项覆盖.md'
SESSION='codex-full-coverage'
sys.path.insert(0,str(ROOT/'collab-system/platform'))
import core
def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def ident(n):return f'ITEM-{n:04}'
# Parent is decomposition; deps are execution prerequisites, checked separately.
PLAN=[
 (18,'交付完整规则与全卡对局模拟','simulation','epic',list(range(19,32)),
  '① 标准与经典、明确规则及卡池版本的全部官方卡和衍生卡均有可执行语义、机制关系及案例，核心未决与不支持数为0；② 从合法卡组与动作选择运行到终局，处理费用、位置、战斗、触发、状态、隐藏信息与随机，确定性回放一致；③ 子项全部逐条有可重跑证据并通过对应官方客户端对照及完整性验收，索引、局部条件或单局跑通不得冒充完整模拟'),
 (19,'冻结规则版本模式与全卡覆盖清单','simulation','planning',[3,5,17],
  '① 固定规则版本、卡池版本与标准经典模式，初始218全1646卡及衍生关系逐项有覆盖行，缺字段显式缺失；② 每卡每效果子句、属性、关键词、生成老兵关系及通用规则有语义实现与案例责任项，记录完整性分母；③ 当前未决问题及新增缺口全部分派，模式版本变化可重建清单与差异，不混用版本证据'),
 (20,'核实完整规则并关闭时序交互缺口','mechanics','feature',[19,17],
  '① 官方规则覆盖兵种矩阵、区域、资源、起手换牌、行动、士气、终局与全部关键词，先查官方再逐条询问用户，记录版本来源及冲突；② 核实反制、部署、揭示、受伤、摧毁、回合开始结束、同时致死与嵌套触发优先级，以及首次和每回合一次计数；③ U001至U009与后续核心未决逐条有关闭依据及输入预期案例，用户报告分级保存，无法确认时保持未知，不标完整'),
 (21,'定义可执行卡牌效果与事件语义模型','effects','feature',[19,20],
  '① 定义类型化条件、目标、量词、指代、数值、动作、复合顺序、持续时间、事件、选择与随机语义，支持否定和嵌套条件；② schema校验拒绝未知操作、缺失参数、非法目标和版本不兼容，原卡原文子句到语义节点可追溯；③ 定义状态读写、身份、控制者、快照、计数和优先级契约，正常与拒绝实例及序列化往返可重跑'),
 (22,'建立全卡效果语义与机制关系映射','effects','feature',[21,3],
  '① 覆盖基线全1646官方卡及衍生卡，每项属性、效果子句和空文本卡均有可执行定义或经证实的无额外效果声明；② 逐卡映射条件目标数值顺序持续时间及全部机制依赖，生成老兵关系可定位，无词法命中冒充语义；③ 每项定义有原文版本依据、正反及边界预期案例，审核统计未知与未实现均为0才通过全卡语义验收'),
 (23,'实现完整对局状态与回合流程','engine','feature',[20,21,5],
  '① 初始化合法标准经典对局，完成先后手起手换牌、牌库手牌支援前线区域、总部、资源槽与费用结算；② 执行回合阶段、抽牌溢出空牌库士气、移动攻击额度、锁定选择、行动合法性、历史计数及终局判定；③ 合法与违规动作、空满区域、资源不足、双总部归零及阶段边界可重跑，不非法改变状态，状态守恒不变量有证据'),
 (24,'实现兵种战斗与状态继承规则','engine','feature',[20,21,23],
  '① 实现全部五兵种目标与反击矩阵、阵线位置、相邻、守护烟幕伏击冲击重甲奋战闪击，例外按卡语义处理；② 实现伤害修复压制钉住光环控制权、回手复制转化老兵及钳击关系生命周期，继承清除和重置符合核实规则；③ 普通战斗与特殊交互、同时致死、免疫减免顺序、移位解绑等边界有可重跑对照预期，未知状态拒绝确定结算'),
 (25,'实现触发队列与效果结算引擎','engine','feature',[20,21,23,24],
  '① 实现部署揭示摧毁攻击移动受伤抽牌弃牌修复操作控制与回合事件，反制激活失活费用及触发按规则结算；② 处理同时和嵌套事件、事件前后快照、能力来源离场、目标失效、首次与每回合一次、延迟和持续效果顺序；③ 给出逐事件执行轨迹、连锁及多触发案例，合法取消与中止无副作用，无悄悄丢事件或用安全上限伪造胜负'),
 (26,'实现选择随机与隐藏信息规则','engine','feature',[20,21,23],
  '① 实现目标与多选分支、研发研究天气候选、延迟入手、空满池手牌区域及选择挂起恢复；② 随机种子和抽样规则可追溯复现，提供玩家视图，隐蔽情报反制未知手牌与牌库不泄漏；③ 测试相同种子选择日志相同结果、不同可见性及非法选择拒绝，不把随机均匀或可重复候选当无证据默认'),
 (27,'接入全卡可执行效果与扩展机制','effects','feature',[22,23,24,25,26],
  '① 全卡语义接入引擎并执行全部效果节点，涵盖全部官方关键词与扩展机制、类型规则、生成卡和老兵形态；② 条件目标数量费用数值延迟复制转化控制与绑定关系落实到状态变更，卡牌ID与原文可追溯；③ 全卡节点均有执行覆盖，unsupported未知操作及无证据跳过为0，禁止把异常卡当无效果或静默近似'),
 (28,'建立全卡与跨机制交互回归矩阵','qa','validation',[22,27],
  '① 每卡每效果子句及属性均关联可重跑正反与边界案例，覆盖率按冻结分母读数，不仅按卡数或代码行计算；② 基于共享状态事件目标与规则生成跨机制组合矩阵，包括多能力及三方以上连锁，说明组合空间和穷举边界；③ 校验区域身份费用伤害计数信息可见性与回放不变量，缺例未测失败未决为0才通过，失败能定位卡及事件'),
 (29,'实现整局运行动作接口与确定性回放','simulation','feature',[27,28],
  '① 接受合法卡组版本种子及动作选择序列，运行初始起手到胜负终局，支持全部合法动作和中途选择，自动策略仅用于跑局；② 保存完整动作选择随机及事件日志，序列化断点恢复和回放状态终局哈希一致，可定位首次分歧；③ 标准经典代表性整局含衍生变换反制天气士气和连锁，非法动作无副作用，运行上限报未完成而非伪造终局，不承诺胜率或最优策略'),
 (30,'建立官方客户端对照与差异验证','qa','validation',[20,28,29],
  '① 为基础规则每类机制特殊交互及关键时序合法采集对应官方客户端版本证据，记录采集方式版本动作及可见状态，不假设未确认日志接口；② 将实测证据转为机器可比较预期，逐步状态事件资源伤害关系及终局与引擎对照，差异逐条定位并关闭；③ 人工玩家报告与客户端可重跑证据分级，缺证据保持待验证；若实际须人工目视先修改交付记录为需所有者目视再收尾，不用自编预期代替实测'),
 (31,'完成全卡模拟验收与版本升级回归','qa','validation',list(range(19,31)),
  '① 全卡语义及执行覆盖清单、机制矩阵、整局回放和官方客户端对照按相同版本通过，未知未实现缺例失败及核心未决为0；② 卡牌和规则升级保留历史版本，自动给出子句机制实现及案例差异并重跑受影响回归，旧新规则不能混用；③ 提供运行数据输入输出证据索引实际覆盖边界限制与回滚，复跑结果可核对，完整能力声明绑定通过的版本模式且不推导无证据胜率')]
HEADLESS_SCOPE='；模拟器采用无界面机器接口，不要求动画、画面渲染或面向玩家的文字对战展示，结构化状态与事件数据必须保留'
HEADLESS_EXTRA={
 18:'；AI能经机器接口运行对局、批量测试评价并提出卡组修改，修改后重新校验和复测；模拟结果注明策略对手样本和版本，不当真实实战胜率',
 23:'；状态与动作由结构化数据接口读写，观察和执行不依赖界面，非法动作无副作用',
 26:'；区分引擎完整内部状态与各AI玩家可见观察，合法动作和选择不得泄漏敌方手牌牌序及随机种子等隐藏信息',
 29:'；提供reset、observe、legal_actions、step及终局/未完成结果等价机器接口，支持AI动作策略、固定种子批量对局与断点回放；评价记录样本量、对手策略、资源及终局读数，前后卡组在相同测试条件下比较并经合法性校验后复测，不要求训练模型',
 30:'；官方客户端仅作为规则真实性校准来源，不作为模拟器运行依赖，不要求复制客户端动画或画面',
 31:'；提供AI无界面对局和批量卡组测试评价修改复测的可重跑端到端证据，观察无隐藏信息泄漏，样本/策略/种子/版本可追溯；结构化数据是交付，文字报告可选'}
PLAN=[(n,t,m,k,d,a.replace('自动策略仅用于跑局','AI策略用于测试与评价，标明策略版本和局限')+HEADLESS_EXTRA.get(n,'')+HEADLESS_SCOPE) for n,t,m,k,d,a in PLAN]
GAPS={
 'U001':[20,21,25,28,30],'U002':[20,24,28,30],'U003':[20,23,25,28,30],
 'U004':[20,22,24,27,28,30],'U005':[20,24,27,28,30],'U006':[20,26,27,28,30],
 'U007':[19,20,23,24,28,30],'U008':[21,22,27,28,30],'U009':[20,24,28,30]}
REQUIREMENTS={
 '版本与模式及覆盖分母':[19,31],'完整规则来源与缺口闭环':[20,30],
 '每卡每子句的可执行语义':[21,22,27,28],'卡牌机制关系及衍生卡':[19,22,24,27],
 '开局换牌区域资源与终局':[23],'完整兵种战斗与状态继承':[24],
 '事件队列反制延迟及触发顺序':[25],'选择随机隐藏信息':[26],
 '全卡与多机制交互验证':[28],'整局运行及回放':[29],
 '官方客户端差异对照':[30],'完整性总验收及版本维护':[18,31]}
def drafts():
    return [dict(title=title,module=module,type=kind,status='待评估',blocks_acceptance='是',
        parent='—' if n==18 else ident(18),owner_role='未指派',direction='DIR-0004',
        clause=DOC+'；前置：'+','.join(ident(x) for x in deps)+'；交付：bot可验证（客户端采集例外见记录）',
        acceptance=acceptance) for n,title,module,kind,deps,acceptance in PLAN]
def apply():
    OUT.mkdir(parents=True,exist_ok=True)
    before=OUT/'before';before.mkdir(exist_ok=True)
    for name in ('docs/项目方向.md','docs/工作项登记册.md','docs/STATE.md','docs/INDEX.md','docs/tasks/2026-10-01-KARDS开发路线配置.md'):
        backup=before/Path(name).name
        if not backup.exists():backup.write_bytes((ROOT/name).read_bytes())
    if not (before/'items.json').exists():save(before/'items.json',core.registry())
    existing={i['id'] for i in core.registry()}
    wanted={ident(row[0]) for row in PLAN}
    if wanted&existing:
        if not wanted<=existing:raise ValueError('Partial publication; inspect before retrying')
        print('Already configured; use --verify');return
    assert core.next_item_number(core.registry())==18,'Unexpected next item ID'
    if not any(d['id']=='DIR-0004' for d in core.directions()):
        core.create_direction(dict(id='DIR-0004',title='完整规则与全卡对局模拟',
            goal='在明确版本标准经典模式中实现全部官方卡效果与规则，能完整运行对局并经客户端对照验证',
            focus='规则来源闭环、逐卡语义、状态机、战斗、触发时序、随机隐藏信息、整局回放与全量验收',
            not_doing='模型训练；无证据胜率或最优策略承诺；未授权游戏账号与客户端修改；DIY卡牌支持及同目录DIY资料改动',
            priority='P1',effective='用户2026-10-02扩展范围；独立于首版换卡MVP推进',status='active',
            origin_session=SESSION,reason='用户要求工作项完全覆盖规则理解、每卡机制关系及完整游戏模拟'))
    current=next(d for d in core.directions() if d['id']=='DIR-0001')
    if '完整对战模拟器' in current['not_doing']:
        core.update_direction(dict(id='DIR-0001',not_doing=current['not_doing'].replace('完整对战模拟器、',''),
            origin_session=SESSION,reason='用户已授权将完整模拟纳入独立DIR-0004专项，取消项目级排除，MVP验收独立'))
    preview=core.preview_items({'items':drafts()})
    assert [r['id'] for r in preview['rows']]==[ident(p[0]) for p in PLAN]
    save(OUT/'preview.json',preview)
    core.create_items(dict(items=drafts(),confirm=True,rows_before=preview['rows_before'],origin_session=SESSION))
    core.update_item(dict(id='ITEM-0018',evidence=DOC+'；配置证据：artifacts/full-combat-planning/verification.json、coverage.json；重跑：tools/planning/full_combat_coverage.py --verify；仅配置证据，全部功能子项待实施，不表示模拟完成',origin_session=SESSION))
    print('Configured DIR-0004 and ITEM-0018..0031')
def verify():
    items={i['id']:i for i in core.registry()};directions={d['id']:d for d in core.directions()}
    assertions=[]
    def check(name,condition):
        assertions.append({'name':name,'pass':bool(condition)})
        if not condition:raise AssertionError(name)
    for spec,expected in zip(PLAN,drafts()):
        n,title,module,kind,deps,acceptance=spec;id=ident(n)
        check(id+' exists',id in items)
        item=items[id]
        for field in ('title','module','type','parent','direction','acceptance','clause','blocks_acceptance'):
            value=expected[field]
            if field=='parent' and value=='—':value=''
            if field=='blocks_acceptance':value=(value=='是')
            check(id+' '+field,item[field]==value)
        check(id+' prerequisites exist',all(ident(x) in items for x in deps))
        check(id+' three acceptance points',all(x in item['acceptance'] for x in ('①','②','③')))
    deps={ident(n):{ident(x) for x in ds if 18<=x<=31} for n,_,_,_,ds,_ in PLAN}
    done=set()
    while len(done)<len(deps):
        ready={id for id,ds in deps.items() if id not in done and ds<=done}
        check('dependency DAG layer '+str(len(done)),bool(ready));done|=ready
    check('DIR-0004 exists', 'DIR-0004' in directions)
    check('old project simulator exclusion removed','完整对战模拟器' not in directions['DIR-0001']['not_doing'])
    check('DIY protection retained',all('DIY' in d['not_doing'] for d in directions.values()))
    actual_gaps=json.loads((ROOT/'data/mechanics/library-v218.json').read_text(encoding='utf-8'))['unresolved']
    check('every known unresolved topic assigned',{g['id'] for g in actual_gaps}==set(GAPS))
    for gap,targets in GAPS.items():check(gap+' owners',bool(targets) and all(ident(n) in deps for n in targets))
    for requirement,targets in REQUIREMENTS.items():check(requirement,bool(targets) and all(ident(n) in deps for n in targets))
    before=json.loads((OUT/'before/items.json').read_text(encoding='utf-8'))
    check('old work identities retained',all(i['id'] in items for i in before))
    check('simulation work identities retained',all(ident(p[0]) in items for p in PLAN))
    check('direction and work identities retained', 'DIR-0004' in directions and len(items)>=31)
    check('current route acknowledges scope change','DIR-0004' in (ROOT/'docs/tasks/2026-10-01-KARDS开发路线配置.md').read_text(encoding='utf-8'))
    check('task index updated',DOC in (ROOT/'docs/INDEX.md').read_text(encoding='utf-8'))
    state=(ROOT/'docs/STATE.md').read_text(encoding='utf-8')
    check('state simulation scope present','DIR-0004' in state)
    manifest=dict(requirements={k:[ident(n) for n in v] for k,v in REQUIREMENTS.items()},
        gaps={k:[ident(n) for n in v] for k,v in GAPS.items()},dependencies={k:sorted(v) for k,v in deps.items()},
        initial_card_count=1646,initial_game_version=218,modes=['standard','classic'],delivery_type='bot可验证',
        client_evidence_exception='仅可人工查看时先改为需所有者目视，缺证据不完成')
    save(OUT/'coverage.json',manifest)
    evidence_files=[DOC,'docs/项目方向.md','docs/工作项登记册.md','docs/STATE.md','docs/INDEX.md',
        'docs/tasks/2026-10-01-KARDS开发路线配置.md','tools/planning/full_combat_coverage.py']
    report=dict(result='PASS',scope='仅工作项配置覆盖验证，不是游戏功能验收',date='2026-10-02',
        new_items=[ident(p[0]) for p in PLAN],directions=len(directions),items=len(items),
        assertions=assertions,requirement_groups=len(REQUIREMENTS),unresolved_groups=len(GAPS),
        new_functional_status='待评估',formal_project_gates='not configured/not run',
        sha256={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in evidence_files})
    save(OUT/'verification.json',report)
    print(json.dumps({k:report[k] for k in ('result','scope','new_items','directions','items','requirement_groups','unresolved_groups')},ensure_ascii=False))
if __name__=='__main__':
    parser=argparse.ArgumentParser();g=parser.add_mutually_exclusive_group(required=True);g.add_argument('--apply',action='store_true');g.add_argument('--verify',action='store_true');a=parser.parse_args()
    if a.apply:apply()
    else:verify()
