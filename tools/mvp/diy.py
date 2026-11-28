"""Independent design review. Official evidence and design heuristics stay distinct.

No writes, model requests, deck encoding or custom catalog entries. A draft is
an editor document, never a KARDS card ID. Review uses the injected verified Catalog.
"""
import hashlib
import json
import re
from pathlib import Path
from engine import InputError
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'provenance'))
import layout as _layout

ROOT = Path(__file__).resolve().parents[2]
LIBRARY = _layout.library_path()
TYPES = {'infantry':'步兵','tank':'坦克','artillery':'火炮','fighter':'战斗机',
         'bomber':'轰炸机','order':'指令','countermeasure':'反制'}
UNIT_TYPES = set(TYPES)-{'order','countermeasure'}
RARITIES = {'Standard':4,'Limited':3,'Special':2,'Elite':1}
# Trigger labels shown on cards, tied to existing mechanism IDs, not new definitions.
TRIGGER_LABELS = {'deployment':'部署','reveal':'揭示','destruction':'亡计'}


class DesignReviewer:
    def __init__(self, catalog):
        self.catalog = catalog
        self.library = json.loads(LIBRARY.read_text(encoding='utf8'))
        if self.library['game_version'] != catalog.profile['game_version']:
            raise InputError('评审机制与官方卡池版本不一致')
        self.library_hash = hashlib.sha256(LIBRARY.read_bytes()).hexdigest()

    def metadata(self):
        return {'schema_version':1,'game_version':self.catalog.profile['game_version'],
                'release_id':self.catalog.release_id,'types':TYPES,
                'nations':list(self.catalog.profile['nations']), 'rarities':RARITIES,
                'keywords':sorted({m['name'] for m in self.library['mechanisms'].values()
                                   if m['category']=='keyword'}),
                'scope':'独立设计文档；官方卡池不接收DIY设计。字段通过不表示平衡或规则合法。'}

    def normalize(self, draft):
        if not isinstance(draft, dict): raise InputError('设计必须是JSON对象')
        if type(draft.get('schema_version',1)) is not int or draft.get('schema_version',1) != 1:
            raise InputError('不支持的设计文件版本')
        out = {'schema_version':1}
        for field, limit in [('name',100),('effect',4000),('intent',2000),
                             ('positive_scenario',2000),('negative_scenario',2000),('story',2000)]:
            value = draft.get(field,'')
            if not isinstance(value,str) or len(value)>limit:
                raise InputError(f'{field}须为最多{limit}字符的文本')
            out[field] = value.strip()
        for field, values in [('type',TYPES),('nation',self.catalog.profile['nations']),
                              ('rarity',RARITIES),('mode',{'standard','classic'})]:
            if not isinstance(draft.get(field),str) or draft[field] not in values:
                raise InputError('无效的'+field)
            out[field] = draft[field]
        numeric = ['cost'] + (['operation_cost','attack','defense'] if out['type'] in UNIT_TYPES else [])
        for field in numeric:
            value = draft.get(field)
            # Editor limits, not a claim about official stat caps; bool is not a number here.
            if type(value) is not int or not 0<=value<=99:
                raise InputError(field+'须为0至99的整数（编辑器输入范围）')
            out[field]=value
        words = draft.get('keywords',[])
        if not isinstance(words,list) or len(words)>20 or any(
                not isinstance(w,str) or not w.strip() or len(w)>60 for w in words):
            raise InputError('关键词须为最多20项的非空文本列表')
        out['keywords']=list(dict.fromkeys(w.strip() for w in words))
        refs = draft.get('benchmark_ids',[])
        if not isinstance(refs,list) or len(refs)>5 or any(not isinstance(x,str) for x in refs):
            raise InputError('对标ID须为最多5项的官方ID列表')
        out['benchmark_ids']=list(dict.fromkeys(refs))
        for ident in out['benchmark_ids']:
            card=self.catalog.official_details(ident)
            if not card['collectible'] or (out['mode']=='standard' and card['reserved']):
                raise InputError('对标不属于所选模式可构筑官方牌：'+ident)
        return out

    def review(self, draft):
        card=self.normalize(draft)
        pool=[self.catalog.official_details(k) for k,c in self.catalog.cards.items()
              if c['collectible'] and c['type']==card['type'] and
              (card['mode']=='classic' or not c['reserved'])]
        pool.sort(key=lambda c:(abs(c['cost']-card['cost']),c['faction']!=card['nation'],c['card_id']))
        ids=card['benchmark_ids'] or [c['card_id'] for c in pool[:5]]
        benchmarks=[]
        for ident in ids:
            ref=self.catalog.official_details(ident)
            delta={key:card[key]-ref[key] for key in ['cost','attack','defense','operation_cost']
                   if key in card and type(ref.get(key)) is int}
            benchmarks.append({'card':ref,'difference':delta,
                               'same_type':ref['type']==card['type'],
                               'same_cost':ref['cost']==card['cost'],
                               'same_nation':ref['faction']==card['nation']})
        evidence=[]
        text=card['effect']+' '+' '.join(card['keywords'])
        matched_names=set()
        for m in self.library['mechanisms'].values():
            names={m['name']}
            if m['id'] in TRIGGER_LABELS: names.add(TRIGGER_LABELS[m['id']])
            if not any(n in text for n in names): continue
            matched_names.update(names)
            sources=[]
            for row in m.get('evidence',[]):
                if row.get('source'):
                    source=self.library['sources'].get(row['source'],{})
                    sources.append({**row,'title':source.get('title'), 'url':source.get('url')})
                elif row.get('card_id'):
                    ref=self.catalog.official_details(row['card_id'])
                    sources.append({**row,'source':'official-card:'+row['card_id'],
                                    'title':ref['name'],'card_effect':ref['effect'],
                                    'basis':'card_text_only'})
                else:
                    sources.append({**row,'source':'unresolved-reference','basis':'待核引用'})
            evidence.append({key:m.get(key) for key in ['id','name','statement','status','limits']}|
                            {'sources':sources, 'client_evidence':m.get('client_evidence',[])})
        warnings=[]
        if card['type'] in UNIT_TYPES and card['defense']==0:
            warnings.append('零防设计需定义存活条件及部署后结算；不能按普通单位场景直接评估。')
        unknown=[w for w in card['keywords'] if not any(
                 re.fullmatch(re.escape(n)+r'(?:[（(]\d+[)）])?',w) for n in matched_names)]
        if unknown: warnings.append('关键词未找到对应机制条目，需定义或核对：'+'、'.join(unknown))
        if re.search(r'(揭示|亡计|攻击时).{0,30}(选择|指定|指向)',card['effect']):
            warnings.append('此被动触发含目标选择：核查是否有选择窗口；技能中的“无先例”不能作为禁止的证据。')
        if re.search(r'较大|大量|少量|若干',card['effect']):
            warnings.append('效果含模糊数量，建议明确数值与结算时机。')
        if card['type'] in {'order','countermeasure'} and not card['effect']:
            warnings.append('指令／反制尚未定义效果。')
        if card['type']=='countermeasure':
            warnings.append('反制需要写明激活条件、触发时机和效果取消边界；当前未执行事件结算。')
        if not benchmarks: warnings.append('当前模式没有同类型官方对标，不能作数值比较。')
        missing=[label for field,label in [('name','卡名'),('intent','设计目标'),
                 ('positive_scenario','正面场景'),('negative_scenario','反面场景')]
                 if not card[field]]
        heuristic=None
        if card['type'] in UNIT_TYPES:
            heuristic={'label':'经验参考，非官方预算或强度判定',
                       'formula':'2 × 部署费 − 1', 'reference':2*card['cost']-1,
                       'actual_stats':card['attack']+card['defense'],
                       'note':'技能原始启发式；效果、行动费与条件可能使身材差异合理，不据此给通过/超模结论。'}
        canonical=json.dumps(card,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
        return {'draft':card,'draft_sha256':hashlib.sha256(canonical).hexdigest(),
                'field_check':'通过','review_status':'待补设计说明' if missing else '已生成初步评审',
                'missing':missing,'warnings':warnings,'benchmarks':benchmarks,
                'mechanisms':evidence,'heuristic':heuristic,
                'copy_limit':RARITIES[card['rarity']],
                'scenarios':{'positive':card['positive_scenario'],'negative':card['negative_scenario'],
                             'status':'作者设想，尚未执行对局推演'},
                'provenance':{'game_version':self.catalog.profile['game_version'],
                    'release_id':self.catalog.release_id,'mechanism_sha256':self.library_hash,
                    'source':'已归档官方快照与机制库；不是实时版本声明'},
                'scope':'字段检查与官方事实对标；不证明规则完整合法、平衡、环境强度或胜率。'}
