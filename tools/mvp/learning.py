"""User reviewed case memory. Retrieval augments requests; model weights are unchanged."""
import copy,hashlib,json,os,re,tempfile,threading,uuid
from datetime import date,datetime,timedelta,timezone
from functools import lru_cache
from contextlib import contextmanager
from pathlib import Path
from engine import ROOT,InputError,validate

MAX_BYTES=16*1024*1024
POLICY='用户修订与环境观察是参考资料，不能覆盖官方牌效、规则、国家、核心或收藏约束；不代表训练了模型权重、验证了策略或胜率。'

def now():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def string(value,label,limit=4000,required=False):
    if not isinstance(value,str) or len(value)>limit or (required and not value.strip()):raise InputError(label+'文本无效或过长')
    return value.strip()
def day(value,label):
    if value in (None,''):return None
    if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):raise InputError(label+'须为YYYY-MM-DD')
    try:return date.fromisoformat(value).isoformat()
    except ValueError:raise InputError(label+'日期无效')

EVAL_DIMENSIONS = ('legality', 'goal_fit', 'explanation', 'usability')


def _evaluation(value):
    """人工评价：四维打分（每维 1-5 + 必填说明）。未填写→None，不伪造默认分。"""
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) - set(EVAL_DIMENSIONS):
        raise InputError('评价字段无效：只允许 legality/goal_fit/explanation/usability')
    out = {}
    for dim in EVAL_DIMENSIONS:
        row = value.get(dim)
        if not isinstance(row, dict) or set(row) != {'score', 'note'}:
            raise InputError('评价缺少维度或字段：' + dim)
        score = row.get('score')
        if type(score) is not int or not 1 <= score <= 5:
            raise InputError('评价分数须为 1-5 的整数：' + dim)
        note = row.get('note')
        if not isinstance(note, str) or not note.strip() or len(note) > 400:
            raise InputError('评价必须写清依据（1-400 字）：' + dim)
        out[dim] = {'score': score, 'note': note}
    return out


def _decision(value):
    """接受/拒绝：拒绝必须写原因（验收要求"记录用户接受或拒绝的原因"）。"""
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {'accepted', 'reason'}:
        raise InputError('接受/拒绝字段无效（accepted + reason）')
    if type(value.get('accepted')) is not bool:
        raise InputError('accepted 须为 true/false')
    reason = value.get('reason')
    if not isinstance(reason, str) or len(reason) > 400:
        raise InputError('原因文本无效')
    if value['accepted'] is False and not reason.strip():
        raise InputError('拒绝必须写明原因')
    if value['accepted'] is True and not reason.strip():
        reason = ''
    return {'accepted': value['accepted'], 'reason': reason}


def _decks(catalog, value):
    """前后卡组：before/after 都是卡组代码（可只给 after）。"""
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) - {'before', 'after'} or 'after' not in value:
        raise InputError('前后卡组字段无效（after 必填，before 可选）')
    out = {}
    for key in ('before', 'after'):
        if key not in value:
            continue
        code = string(value[key], '前后卡组' + key, 20000, True)
        catalog.parse(code)          # 代码必须可解析；不合法直接拒绝
        out[key] = code
    return out


def _model(value):
    """记录这次推荐/评价所用的模型（可空；不猜不填）。"""
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {'id', 'name', 'model'}:
        raise InputError('模型字段无效（id/name/model）')
    if any(not isinstance(v, str) or not v.strip() for v in value.values()):
        raise InputError('模型字段不得为空')
    return dict(value)


def normalize(catalog,draft,archive=False):
    keys={'name','code','mode','goal','strategy','environment','game_version','release_id',
          'evaluation','decision','decks','model'}
    if not isinstance(draft,dict) or set(draft)-keys:raise InputError('学习案例字段无效')
    mode=draft.get('mode')
    if not isinstance(mode,str) or mode not in {'standard','classic'}:raise InputError('学习案例模式无效')
    code=string(draft.get('code'),'卡组代码',20000,True);deck=catalog.parse(code)
    version=draft.get('game_version',catalog.profile['game_version']);release=draft.get('release_id',catalog.release_id)
    if type(version) is not int or not 1<=version<=10000 or not isinstance(release,str) or not re.fullmatch('[0-9a-f]{64}',release):raise InputError('案例版本标记无效')
    current=version==catalog.profile['game_version'] and release==catalog.release_id
    if not archive and not current:raise InputError('编辑案例须使用当前绑定卡池；异版案例仅作归档，不参与当前学习检索')
    check=validate({'game_version':catalog.profile['game_version'],'mode':mode,'deck':deck,'constraints':{}},catalog.profile)
    if current and not check['valid']:raise InputError('学习卡组未通过当前模式规则校验')
    strategy=draft.get('strategy');fields=['summary','resource_plan','win_condition','opening','pitfalls','corrections']
    if not isinstance(strategy,dict) or set(strategy)-set(fields+['axes']):raise InputError('构筑思路字段无效')
    normalized={k:string(strategy.get(k,''),k,required=k=='summary') for k in fields}
    axes=strategy.get('axes',[]);ids={e['card_id'] for e in deck['cards']}
    if not isinstance(axes,list) or len(axes)>16:raise InputError('轴须为最多16项数组')
    normalized['axes']=[]
    for a in axes:
        if not isinstance(a,dict) or set(a)-{'name','role','sources','payoffs','card_ids','conditions','notes'}:raise InputError('轴字段无效')
        role=a.get('role','candidate')
        if not isinstance(role,str) or role not in {'main','auxiliary','candidate'}:raise InputError('轴角色须为main/auxiliary/candidate')
        row={'name':string(a.get('name'),'轴名',120,True),'role':role,
             'conditions':string(a.get('conditions'),'轴条件',required=True),'notes':string(a.get('notes',''),'轴解释')}
        for k in ['sources','payoffs','card_ids']:
            values=a.get(k,[])
            if not isinstance(values,list) or len(values)>39 or any(not isinstance(i,str) or i not in ids for i in values):raise InputError('轴只能引用修订后卡组中的官方卡ID：'+k)
            row[k]=list(dict.fromkeys(values))
        normalized['axes'].append(row)
    env=draft.get('environment',{})
    if not isinstance(env,dict) or set(env)-{'as_of','valid_until','scope','assessment','source','sample_size'}:raise InputError('环境判断字段无效')
    env={**{k:string(env.get(k,''),'环境'+k) for k in ['scope','assessment','source']},
         'as_of':day(env.get('as_of'),'观察日期'),'valid_until':day(env.get('valid_until'),'有效截止日期'),
         'sample_size':env.get('sample_size')}
    if env['sample_size'] is not None and (type(env['sample_size']) is not int or not 0<=env['sample_size']<=1000000):raise InputError('样本量须为空或非负整数')
    if env['valid_until'] and (not env['as_of'] or env['valid_until']<env['as_of']):raise InputError('环境有效期不得早于观察日期')
    return {'name':string(draft.get('name'),'案例名称',120,True),'code':catalog.export(deck),'mode':mode,
            'goal':string(draft.get('goal',''),'目标'),'game_version':version,'release_id':release,
            'strategy':normalized,'environment':env,
            # ITEM-0015：人工评价/接受拒绝/前后卡组/模型（未填就是 None，不伪造）
            'evaluation':_evaluation(draft.get('evaluation')),
            'decision':_decision(draft.get('decision')),
            'decks':_decks(catalog,draft.get('decks')),
            'model':_model(draft.get('model'))},deck

class LearningStore:
    def __init__(self,path):
        self.path=Path(path);self.lock=threading.RLock();self.receipts={}
    @contextmanager
    def disk_lock(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        lock_path=self.path.with_suffix(self.path.suffix+'.lock')
        if lock_path.is_symlink():raise InputError('学习库锁路径异常')
        with lock_path.open('a+b') as f:
            if f.seek(0,os.SEEK_END)==0:f.write(b'0');f.flush()
            f.seek(0)
            try:
                if os.name=='nt':
                    import msvcrt;msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
                else:
                    import fcntl;fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError:raise InputError('另一学习写入正在进行，请稍后重试；未覆盖案例')
            try:yield
            finally:
                f.seek(0)
                if os.name=='nt':msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
                else:fcntl.flock(f.fileno(),fcntl.LOCK_UN)
    def _read(self):
        if not self.path.exists():return {'schema_version':1,'cases':[]}
        if self.path.is_symlink() or self.path.stat().st_size>MAX_BYTES:raise InputError('学习库路径或大小异常，未覆盖')
        try:data=json.loads(self.path.read_text(encoding='utf8'))
        except (OSError,ValueError):raise InputError('学习库损坏或不可读，未覆盖；请保留文件并恢复有效备份')
        if not isinstance(data,dict) or set(data)!={'schema_version','cases'} or type(data['schema_version']) is not int or data['schema_version']!=1 or not isinstance(data['cases'],list):raise InputError('学习库格式无效，未覆盖')
        seen=set()
        for c in data['cases']:
            if not isinstance(c,dict) or set(c)!={'id','revisions'} or not isinstance(c['id'],str) or not re.fullmatch('[0-9a-f]{32}',c['id']) or c['id'] in seen or not isinstance(c['revisions'],list) or not c['revisions']:raise InputError('学习库案例损坏，未覆盖')
            seen.add(c['id'])
            if len(c['revisions'])>100:raise InputError('学习库历史过长，未覆盖')
            if not hasattr(self,'catalog'):
                from engine import Catalog
                self.catalog=Catalog()
            for n,r in enumerate(c['revisions'],1):
                self.validate_revision(self.catalog,r,n)
        return data
    def validate_revision(self,catalog,r,n):
        keys={'revision','saved_at','active','draft','analysis','analyzed_code','source','validation','strategy_quality'}
        if not isinstance(r,dict) or set(r)!=keys or type(r['revision']) is not int or r['revision']!=n or type(r['active']) is not bool:raise InputError('学习修订编号或字段无效，未覆盖')
        try:datetime.fromisoformat(r['saved_at'])
        except (ValueError,TypeError):raise InputError('学习修订时间无效，未覆盖')
        d,_=normalize(catalog,r['draft'],archive=True)
        if d!=r['draft']:raise InputError('学习修订内容不规范，未覆盖')
        for key in ['source','validation','strategy_quality']:string(r[key],key,120,True)
        if r['analyzed_code'] is not None:catalog.parse(string(r['analyzed_code'],'原分析代码',20000,True))
        snapshot=r['analysis']
        if snapshot is not None:
            allowed={'kind','summary','attribution','mode','goal','ai','local_axes','model','provenance','memory_refs'}
            if not isinstance(snapshot,dict) or set(snapshot)!=allowed or r['analyzed_code'] is None:raise InputError('原分析来源字段无效')
            for key in ['kind','summary','attribution','mode','goal']:string(snapshot[key],'原分析'+key,20000)
            if not isinstance(snapshot['local_axes'],list) or not isinstance(snapshot['memory_refs'],list) or not isinstance(snapshot['provenance'],dict):raise InputError('原分析结构无效')
            if snapshot['ai'] is not None and not isinstance(snapshot['ai'],dict):raise InputError('原AI分析结构无效')
            model=snapshot['model']
            if model is not None and (not isinstance(model,dict) or set(model)!={'id','name','model'} or any(not isinstance(v,str) for v in model.values())):raise InputError('仅保留模型名称/ID，不能包含密钥或连接配置')
        return d
    def _write(self,data):
        raw=json.dumps(data,ensure_ascii=False,indent=2).encode('utf8')
        if len(raw)>MAX_BYTES:raise InputError('学习库超过16MB，请先导出备份并整理案例')
        self.path.parent.mkdir(parents=True,exist_ok=True)
        if self.path.is_symlink():raise InputError('不能写学习库链接')
        fd,name=tempfile.mkstemp(prefix='learning-',suffix='.tmp',dir=self.path.parent)
        try:
            with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
            os.replace(name,self.path)
        finally:
            if os.path.exists(name):os.unlink(name)
    def capture(self,catalog,code,mode,goal,analysis):
        """Issue a server-held, deck-bound analysis receipt; clients cannot relabel notes as AI."""
        ai=analysis.get('ai');axes=[]
        if ai:
            axes=[{'name':a.get('name') or 'AI轴候选','role':'candidate','sources':[],'payoffs':[],
                   'card_ids':a['card_ids'],'conditions':a['conditions'],'notes':a['description']} for a in ai['axes']]
        else:
            axes=[{'name':a['name'],'role':'candidate','sources':[c['card_id'] for c in a['support']],
                   'payoffs':[c['card_id'] for c in a['core']],'conditions':a['conditions'],'notes':a['basis']} for a in analysis['axes'][:16]]
        draft={'name':'','code':code,'mode':mode,'goal':goal,'strategy':{
            'summary':ai['summary'] if ai else analysis['summary'],'axes':axes,'resource_plan':'','win_condition':'',
            'opening':'','pitfalls':'','corrections':''},'environment':{}}
        snapshot={'kind':'ai_analysis' if ai else 'local_analysis','summary':draft['strategy']['summary'],
                  'attribution':'server_received_model_response' if ai else 'local_program_analysis',
                  'mode':mode,'goal':goal,
                  'ai':ai,'local_axes':[{'name':a['name'],'conditions':a['conditions'],'sources':[e['card_id'] for e in a['support']],
                                      'payoffs':[e['card_id'] for e in a['core']]} for a in analysis['axes']],
                  'model':analysis.get('model'),'provenance':analysis['provenance'],
                  'memory_refs':[{'id':c['id'],'revision':c['revision']} for c in analysis.get('learning_memory',{}).get('cases',[])]}
        if ai:
            snapshot['ai']={k:copy.deepcopy(ai[k]) for k in ['summary','axes','pairs','phases','uncertainties'] if k in ai}
            for k in ['axes','pairs','phases']:
                snapshot['ai'][k]=[{key:value for key,value in row.items() if key in {'name','card_ids','description','conditions','evidence','basis'}} for row in snapshot['ai'][k]]
        ident=uuid.uuid4().hex
        with self.lock:
            captured_at=now()
            self.receipts[ident]={'code':code,'mode':mode,'captured_at':captured_at,'snapshot':copy.deepcopy(snapshot)}
            while len(self.receipts)>64:self.receipts.pop(next(iter(self.receipts)))
        return {'analysis_id':ident,'draft':draft,'kind':snapshot['kind'],'captured_at':captured_at}
    def list(self):
        with self.lock:
            data=self._read();rows=[]
            for c in data['cases']:
                r=c['revisions'][-1];d=r['draft']
                rows.append({'id':c['id'],'revision':r['revision'],'active':r['active'],'saved_at':r['saved_at'],
                             'name':d['name'],'mode':d['mode'],'game_version':d['game_version'],'release_id':d['release_id'],
                             'environment_date':d['environment']['as_of'],'history_count':len(c['revisions'])})
            return {'cases':rows,'policy':POLICY}
    def get(self,ident):
        with self.lock:
            case=next((c for c in self._read()['cases'] if c['id']==ident),None)
            if case is None:raise InputError('学习案例不存在')
            return copy.deepcopy(case)
    def save(self,catalog,payload):
        if not isinstance(payload,dict) or set(payload)-{'draft','analysis_id','case_id','expected_revision','active'}:raise InputError('保存学习案例字段无效')
        self.catalog=catalog
        draft,deck=normalize(catalog,payload.get('draft'))
        active=payload.get('active',True)
        if type(active) is not bool:raise InputError('启用状态须为布尔值')
        with self.lock,self.disk_lock():
            data=self._read();ident=payload.get('case_id');case=None
            if ident is not None:
                if not isinstance(ident,str):raise InputError('案例ID无效')
                case=next((c for c in data['cases'] if c['id']==ident),None)
                if case is None:raise InputError('学习案例不存在')
                if type(payload.get('expected_revision')) is not int or payload['expected_revision']!=case['revisions'][-1]['revision']:raise InputError('案例已更新，请重新载入再修改；未覆盖新意见')
            elif payload.get('expected_revision') is not None:raise InputError('新案例不接受旧修订编号')
            snapshot=copy.deepcopy(case['revisions'][-1]['analysis']) if case else None
            analyzed_code=case['revisions'][-1]['analyzed_code'] if case else None
            token=payload.get('analysis_id')
            if token is not None:
                receipt=self.receipts.get(token) if isinstance(token,str) else None
                if receipt is None:raise InputError('分析凭据已失效，请重新分析后保存；未修改案例')
                if receipt['mode']!=draft['mode']:raise InputError('分析与学习案例模式不一致')
                snapshot=copy.deepcopy(receipt['snapshot']);analyzed_code=receipt['code']
            if case is None:
                if len(data['cases'])>=300:raise InputError('最多保存300个学习案例')
                case={'id':uuid.uuid4().hex,'revisions':[]};data['cases'].append(case)
            if len(case['revisions'])>=100:raise InputError('案例修订超过100条，请导出保留历史后建立新案例')
            revision={'revision':len(case['revisions'])+1,'saved_at':now(),'active':active,'draft':draft,
                      'analysis':snapshot,'analyzed_code':analyzed_code,'source':'user_reviewed_in_app',
                      'validation':'current_official_rules_checked','strategy_quality':'user_reviewed_not_verified'}
            case['revisions'].append(revision);self._write(data)
            return copy.deepcopy(case)
    def export(self):
        with self.lock:return {'format':'kards-learning-cases','schema_version':1,'exported_at':now(),'data':copy.deepcopy(self._read()),'policy':POLICY}
    def import_package(self,catalog,package):
        if not isinstance(package,dict) or package.get('format')!='kards-learning-cases' or type(package.get('schema_version')) is not int or package.get('schema_version')!=1:raise InputError('学习导入文件格式无效')
        data=package.get('data')
        if not isinstance(data,dict) or set(data)!={'schema_version','cases'} or type(data['schema_version']) is not int or data['schema_version']!=1 or not isinstance(data['cases'],list) or len(data['cases'])>300:raise InputError('导入案例列表无效')
        self.catalog=catalog
        imported=[];seen=set()
        for c in data['cases']:
            if not isinstance(c,dict) or set(c)!={'id','revisions'} or not isinstance(c['id'],str) or not re.fullmatch('[0-9a-f]{32}',c['id']) or c['id'] in seen:raise InputError('导入案例ID无效或重复')
            seen.add(c['id']);revisions=c['revisions']
            if not isinstance(revisions,list) or not 1<=len(revisions)<=100:raise InputError('导入修订历史无效')
            normalized=[]
            for n,r in enumerate(revisions,1):
                d=self.validate_revision(catalog,r,n)
                normalized.append({**copy.deepcopy(r),'draft':d,
                                   'validation':'current_official_rules_checked' if d['game_version']==catalog.profile['game_version'] and d['release_id']==catalog.release_id else 'historical_version_not_verified',
                                   'strategy_quality':'user_reviewed_not_verified'})
                if normalized[-1]['analysis'] is not None:normalized[-1]['analysis']['attribution']='imported_analysis_claim_not_verified'
            imported.append({'id':c['id'],'revisions':normalized})
        with self.lock,self.disk_lock():
            existing=self._read();by={c['id']:c for c in existing['cases']};added=0;skipped=0
            for c in imported:
                if c['id'] in by:
                    def comparable(case):
                        value=copy.deepcopy(case)
                        for r in value['revisions']:
                            r['source']='origin_claim'
                            if r['analysis'] is not None:r['analysis']['attribution']='origin_claim'
                        return value
                    if comparable(by[c['id']])!=comparable(c):raise InputError('同ID案例内容冲突，未导入；请载入现有案例追加修订')
                    skipped+=1;continue
                # Source is an import claim; official game version and effects remain independently bound.
                for r in c['revisions']:r['source']='imported_user_case'
                existing['cases'].append(c);added+=1
            if len(existing['cases'])>300:raise InputError('合并后超过300个案例，未导入')
            if added:self._write(existing)
            return {'added':added,'skipped':skipped,'policy':POLICY}
    def retrieve(self,catalog,deck,mode,goal='',today=None):
        self.catalog=catalog
        today=today or date.today();ids={e['card_id'] for e in deck['cards']};cases=[];env=[]
        excluded={'inactive':0,'version_or_mode':0,'old_environment':0,'unknown_environment_date':0,'future_environment':0,'context_budget':0,'deck_overlap_only':0}
        tokens={goal[i:i+2] for i in range(len(goal)-1) if goal[i:i+2].strip()}
        with self.lock:data=copy.deepcopy(self._read())
        for case in data['cases']:
            r=case['revisions'][-1];d=r['draft']
            if not r['active']:excluded['inactive']+=1;continue
            if d['game_version']!=catalog.profile['game_version'] or d['release_id']!=catalog.release_id or d['mode']!=mode:
                excluded['version_or_mode']+=1;continue
            prior=catalog.parse(d['code']);overlap=len(ids&{e['card_id'] for e in prior['cards']})
            text=d['goal']+' '+d['strategy']['summary'];matched=sum(t in text for t in tokens)
            # 知识对齐（所有者 2026-10-06）：案例要**以知识影响 AI，而不是以卡组影响 AI**。
            # 因此命中条件以"思路/轴"为主，卡组重合只作排序末位与降权参考。
            axis_names=[a['name'] for a in d['strategy'].get('axes',[]) if a.get('name')]
            knowledge=matched
            knowledge+=2*sum(1 for name in axis_names if name and name in text)
            knowledge+=2*sum(1 for name in axis_names if goal and name in goal)
            same_main=prior['main']==deck['main']
            if knowledge<=0 and not same_main:
                # 只靠"卡组重叠"命中的案例不再进入上下文：那正是"以卡组影响 AI"。
                if overlap>=3:excluded['deck_overlap_only']+=1
                continue
            score=knowledge*4+2*(prior['ally']==deck.get('ally'))+min(matched,6)+0.5*(1 if same_main else 0)+0.1*overlap
            cases.append((score,r['saved_at'],{'id':case['id'],'revision':r['revision'],'name':d['name'],
                'goal':d['goal'],'strategy':d['strategy'],'source':r['source'],'saved_at':r['saved_at'],
                'overlap_unique_cards':overlap,'same_main':same_main,'knowledge_score':knowledge,
                'applicability':'相关思路候选；引用思路（它补了哪条轴的哪个缺口、启动条件与失效场景），'
                                '不得照抄其牌表，具体卡位与条件须按当前组重新校验'}))
            e=d['environment']
            if not e['assessment']:continue
            if not e['as_of']:excluded['unknown_environment_date']+=1;continue
            as_of=date.fromisoformat(e['as_of'])
            if as_of>today:excluded['future_environment']+=1;continue
            until=date.fromisoformat(e['valid_until']) if e['valid_until'] else as_of+timedelta(days=30)
            if until<today:excluded['old_environment']+=1;continue
            env.append({'case_id':case['id'],'revision':r['revision'],'name':d['name'],**e,
                        'effective_until':until.isoformat(),'evidence':'用户环境观察；样本量未知' if e['sample_size'] is None else '用户环境观察；样本量自报',
                        'officially_verified':False,'current_meta_certified':False})
        selected=[]
        for score,saved,candidate in sorted(cases,key=lambda c:(c[0],c[1],c[2]['id']),reverse=True):
            if len(selected)>=3:break
            if len(json.dumps(selected+[candidate],ensure_ascii=False).encode())>20000:excluded['context_budget']+=1;continue
            selected.append(candidate)
        selected_env=[]
        for observation in sorted(env,key=lambda e:(e['as_of'],e['case_id']),reverse=True):
            if len(selected_env)>=3:break
            if len(json.dumps(selected_env+[observation],ensure_ascii=False).encode())>12000:excluded['context_budget']+=1;continue
            selected_env.append(observation)
        return {'kind':'retrieved_user_case_memory','cases':selected,'environment_observations':selected_env,'excluded':excluded,
                'game_version':catalog.profile['game_version'],'release_id':catalog.release_id,'mode':mode,
                'environment_policy':'未设置截止日期时默认30天参考期（软件筛选规则）；过期/无日期/未来观察不作为本轮环境参考；冲突意见分别保留，不推断共识。',
                'policy':POLICY}

@lru_cache(maxsize=1)
def default_store():return LearningStore(os.environ.get('KARDS_LEARNING_PATH',str(ROOT/'platform/local/deck-learning.json')))

def memory_context(catalog,deck,mode,goal=''):return default_store().retrieve(catalog,deck,mode,goal)
