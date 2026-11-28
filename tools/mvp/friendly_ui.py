"""Chinese presentation and explicit card-name input; never guess hard constraints."""
import json,re
from engine import InputError

NATIONS={'Germany':'德国','Britain':'英国','USA':'美国','Soviet':'苏联','Japan':'日本',
         'France':'法国','Italy':'意大利','Poland':'波兰','Finland':'芬兰','Anzac':'澳新军团'}
RARITIES={'普通':'Standard','标准':'Standard','限定':'Limited','特殊':'Special','精英':'Elite'}

def metadata(catalog):
    return {'nations':[{'value':k,'name':NATIONS.get(k,k),'ally_only':v['ally_only']} for k,v in catalog.profile['nations'].items() if k in NATIONS],
            'cards':[{'id':i,'name':c['name'],'cost':c['cost']} for i,c in catalog.cards.items() if catalog.profile['cards'][i]['collectible']],
            'game_version':catalog.profile['game_version']}

class Names:
    def __init__(self,catalog):
        self.catalog=catalog;self.by={}
        for i,c in catalog.cards.items():
            if c['collectible']:self.by.setdefault(c['name'].casefold(),[]).append(i)
    def resolve(self,name):
        name=name.strip().strip('“”「」《》');ids=[name] if name in self.catalog.cards else self.by.get(name.casefold(),[])
        if not ids:raise InputError('没有找到官方卡牌「'+name+'」。请使用完整卡名，可从卡牌搜索中选择；原输入已保留。')
        if len(ids)!=1:raise InputError('卡名「'+name+'」对应多张牌，请从卡牌搜索选择具体卡牌；原输入已保留。')
        return ids[0]
    def copies(self,text,zero=False):
        rows=[];seen=set()
        for line in re.split(r'[\n；;]+',text.strip()):
            if not line.strip():continue
            line=re.sub(r'^(?:保留|至少|拥有|手牌|场上)\s*[:：]?\s*','',line.strip())
            m=re.fullmatch(r'(.+?)\s*[×xX：:]?\s+(\d+)\s*张?',line) or re.fullmatch(r'(.+?)[：:×]\s*(\d+)\s*张?',line)
            if m:name,count=m[1],int(m[2])
            else:
                m=re.fullmatch(r'(\d+)\s*张?\s*[×xX]?\s+(.+)',line)
                if not m:raise InputError('请每行写「完整卡名 2张」，例如从卡牌搜索复制卡名。原输入已保留。')
                name,count=m[2],int(m[1])
            i=self.resolve(name)
            if i in seen:raise InputError('「'+self.catalog.cards[i]['name']+'」重复出现，请合并数量')
            if count<(0 if zero else 1) or count>10000:raise InputError('卡牌数量超出允许范围')
            rows.append({'card_id':i,'count':count});seen.add(i)
        return rows
    def ids(self,text):return [self.resolve(n) for n in re.split(r'[、，,；;\n]+',text) if n.strip()]

def parse(catalog,payload):
    kind=payload.get('kind');text=payload.get('text','')
    if not isinstance(text,str) or len(text)>60000:raise InputError('输入文字无效或过长')
    names=Names(catalog)
    # Previously saved data remains compatible; the UI never asks users to author it.
    if text.strip().startswith(('{','[')):
        try:return json.loads(text)
        except ValueError:raise InputError('旧数据无法读取，请使用卡名和中文说明重新填写')
    if kind=='core':return names.copies(text)
    if kind=='inventory':return {r['card_id']:r['count'] for r in names.copies(text,True)}
    if kind=='ids':return names.ids(text)
    if kind=='constraints':
        result={'inventory_policy':'ignore'}
        for line in re.split(r'[\n；;]+',text.strip()):
            line=line.strip()
            if not line or line in ['不限收藏','不限制收藏','忽略收藏','不限']:continue
            if line in ['仅用已有卡牌','只用已有卡牌','仅自有']:result['inventory_policy']='owned_only';continue
            if line in ['允许合成','可合成']:result['inventory_policy']='craft';continue
            m=re.fullmatch(r'(普通|标准|限定|特殊|精英)\s*万能牌\s*[:：]?\s*(\d+)\s*张?',line)
            if m:
                if result['inventory_policy']=='owned_only':raise InputError('只用已有卡牌时无需万能牌预算；如需合成请写允许合成')
                result['inventory_policy']='craft';result.setdefault('wildcards',{})[RARITIES[m[1]]]=int(m[2]);continue
            raise InputError('这条限制尚未识别：「'+line+'」。请选择收藏策略和预算；打法偏好请写在构筑目标中。')
        if result['inventory_policy']=='owned_only' and result.get('wildcards'):raise InputError('只用已有卡牌与合成预算冲突，请明确选择一种策略')
        return result
    if kind=='axes':
        if text.strip() and not re.search(r'(主轴|辅助轴|候选轴)\s*[:：]',text):
            return [{'name':'用户补充构筑思路','role':'candidate','sources':[],'payoffs':[],'card_ids':[],
                     'conditions':'用户尚未明确触发条件，后续须结合官方牌效复核','notes':text.strip()}]
        axes=[];row=None;last_key=None
        keys={'来源':'sources','收益':'payoffs','相关卡牌':'card_ids','条件':'conditions','说明':'notes','理由':'notes'}
        for line in text.splitlines():
            if not line.strip():continue
            m=re.fullmatch(r'\s*(主轴|辅助轴|候选轴)\s*[:：]\s*(.+)',line)
            if m:
                row={'name':m[2].strip(),'role':{'主轴':'main','辅助轴':'auxiliary','候选轴':'candidate'}[m[1]],'sources':[],'payoffs':[],'card_ids':[],'conditions':'','notes':''};axes.append(row);continue
            m=re.fullmatch(r'\s*(来源|收益|相关卡牌|条件|说明|理由)\s*[:：]\s*(.*)',line)
            if row and not m and last_key in ['notes','conditions']:
                row[last_key]+='\n'+line.strip();continue
            if not row or not m:raise InputError('轴请以「主轴：名称」开始，接着写来源、收益、条件或说明；普通建议可直接写在构筑思路中。')
            key=keys[m[1]];last_key=key;row[key]=names.ids(m[2]) if key in ['sources','payoffs','card_ids'] else m[2].strip()
        return axes
    if kind=='resource':
        if not text.strip():return None
        result={'budget':None,'hand':{},'deployed':{},'actions':[]}
        for line in text.splitlines():
            if not line.strip():continue
            m=re.fullmatch(r'\s*(指挥点|预算|手牌|场上)\s*[:：]\s*(.*)',line)
            if m:
                if m[1] in ['指挥点','预算']:
                    if not re.fullmatch(r'\d+',m[2]):raise InputError('指挥点须为整数')
                    result['budget']=int(m[2])
                else:
                    rows=names.copies(m[2],True);result['hand' if m[1]=='手牌' else 'deployed'].update({r['card_id']:r['count'] for r in rows})
                continue
            m=re.fullmatch(r'\s*(部署|行动)\s*[:：]?\s+(.+)',line)
            if not m:raise InputError('请写「指挥点：2」「手牌：完整卡名 1张」，动作每行写「部署 卡名」或「行动 卡名」')
            result['actions'].append({'kind':'deploy' if m[1]=='部署' else 'operate','card_id':names.resolve(m[2])})
        if result['budget'] is None:raise InputError('请先填写指挥点，例如「指挥点：2」')
        return result
    raise InputError('不支持的输入类型')
