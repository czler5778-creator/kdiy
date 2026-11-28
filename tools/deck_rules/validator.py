"""Pure local validation of a structured deck against a captured official version."""
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/provenance'))
import layout
# 版本由绑定解析（换一份数据＝换一个 release，不再写死档名）
PROFILE=layout.profile_path()

def integer(value, minimum=0):
    return type(value) is int and value>=minimum

def load_profile(path=PROFILE):
    profile=json.loads(Path(path).read_text(encoding='utf-8'))
    canonical={k:v for k,v in profile.items() if k!='profile_version'}
    actual=hashlib.sha256(json.dumps(canonical,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if actual!=profile['profile_version']: raise ValueError('Rule profile hash mismatch')
    return profile

def validate(payload, profile=None):
    profile=profile or load_profile()
    issues=[]; metrics={'non_hq_count':None,'ally_count':None,'reserve_count':None,
                        'removed':None,'added':None,'replacements':None,
                        'missing_cards':None,'wildcards_required':None}
    checked=[]; skipped=[]
    def issue(code,path,message,card_id=None,unknown=False,**details):
        record={'code':code,'path':path,'message':message,'severity':'unknown' if unknown else 'error'}
        if card_id is not None: record['card_id']=card_id
        if details: record['details']=details
        issues.append(record)
    def unknown_keys(value,allowed,path):
        for key in value:
            if key not in allowed: issue('UNKNOWN_FIELD',path+'/'+str(key),'未支持的字段，不能静默忽略。')
    def finish():
        status='invalid' if any(i['severity']=='error' for i in issues) else 'indeterminate' if issues else 'valid'
        return {'valid':status=='valid','status':status,'issues':issues,'metrics':metrics,
                'checked':checked,'skipped':skipped,
                'provenance':{k:profile[k] for k in ['game_version','game_version_label','catalog_version','profile_version','verified_at']},
                'scope':'结构化卡组的本地规则校验；不是客户端导入成功、可发布许可或实时版本查询。'}
    if not isinstance(payload,dict):
        issue('INVALID_INPUT','/','输入必须为 JSON 对象。'); return finish()
    unknown_keys(payload,{'game_version','mode','deck','original_deck','constraints'},'')
    if payload.get('game_version')!=profile['game_version'] or type(payload.get('game_version')) is not int:
        issue('UNSUPPORTED_VERSION','/game_version','必须显式指定已核实的游戏版本。',unknown=True,
              expected=profile['game_version'],actual=payload.get('game_version'))
    mode=payload.get('mode')
    if mode not in ('standard','classic'):
        issue('UNSUPPORTED_MODE','/mode','只支持 standard 或 classic。',unknown=True)
    catalog=profile['cards']; nations=profile['nations']; rules=profile['rules']

    def parse_deck(deck,path,enforce):
        if not isinstance(deck,dict):
            issue('INVALID_DECK',path,'卡组必须为对象。'); return None
        unknown_keys(deck,{'main','ally','hq','cards'},path)
        main=deck.get('main'); ally=deck.get('ally')
        if not isinstance(main,str) or main not in nations or nations.get(main,{}).get('ally_only'):
            issue('INVALID_MAIN',path+'/main','主国必须是已核实可作主国的国家。')
            if not isinstance(main,str): main=None
        if ally is not None and (not isinstance(ally,str) or ally not in nations or ally=='Neutral'):
            issue('INVALID_ALLY',path+'/ally','盟国必须是有效国家，或 null。')
            if not isinstance(ally,str): ally=None
        if ally is not None and ally==main: issue('SAME_NATION',path+'/ally','主国和盟国不能相同。')
        if isinstance(main,str) and main in nations and deck.get('hq')!=nations[main]['hq']:
            issue('HQ_MISMATCH',path+'/hq','总部应与主国对应，且总部独立于39张普通卡。',expected=nations[main]['hq'])
        entries=deck.get('cards')
        if not isinstance(entries,list):
            issue('INVALID_CARDS',path+'/cards','cards 必须为 card_id/count 对象数组。'); return None
        counts=Counter(); locations={}
        for idx,entry in enumerate(entries):
            p=f'{path}/cards/{idx}'
            if not isinstance(entry,dict): issue('INVALID_CARD_ENTRY',p,'卡牌条目必须为对象。'); continue
            unknown_keys(entry,{'card_id','count'},p)
            ident=entry.get('card_id'); count=entry.get('count')
            if not isinstance(ident,str) or not ident:
                issue('INVALID_CARD_ID',p+'/card_id','card_id 必须是非空稳定ID。'); continue
            if not integer(count,1):
                issue('INVALID_COUNT',p+'/count','数量必须为正整数；拒绝布尔值、小数、负数和字符串。',ident); continue
            counts[ident]+=count; locations.setdefault(ident,[]).append(p)
            if ident not in catalog: issue('UNKNOWN_CARD',p+'/card_id','卡牌ID不在该官方版本中。',ident)
        if not enforce and sum(counts.values())!=rules['non_hq_count']:
            issue('ORIGINAL_DECK_SIZE',path+'/cards','原卡组也必须有39张普通卡，才能可靠计算替换量。',expected=39,actual=sum(counts.values()))
        if enforce:
            total=sum(counts.values()); metrics['non_hq_count']=total
            if total!=rules['non_hq_count']:
                issue('DECK_SIZE',path+'/cards','必须有39张普通卡，加一个总部共40张。',expected=39,actual=total)
            allies=reserved=0
            for ident,count in counts.items():
                card=catalog.get(ident)
                if card is None: continue
                p=locations[ident][0]
                if not card['collectible']: issue('NOT_CONSTRUCTIBLE',p,'衍生/生成卡不能直接加入构筑卡组。',ident)
                limit=rules['copy_limits'].get(card['rarity'])
                if limit is None: issue('UNKNOWN_RARITY',p,'稀有度未知，不能确认重复上限。',ident,unknown=True)
                elif count>limit: issue('COPY_LIMIT',p,'同一ID所有行合并后超过稀有度上限。',ident,limit=limit,actual=count,rows=locations[ident])
                # Exile may use its native faction or host; main takes precedence.
                allowed={card['faction'],card['exile']}-{None}
                if main in allowed: slot='main'
                elif ally is not None and ally in allowed: slot='ally'; allies+=count
                else: slot=None; issue('WRONG_NATION',p,'卡牌所属国及流亡国均不匹配主/盟国。',ident,eligible_nations=sorted(allowed))
                if slot=='ally' and card['rarity']=='Elite' and not rules['ally_elite_allowed']:
                    issue('ALLY_ELITE',p,'盟国槽位不能使用精英卡。',ident)
                if card['reserved'] is None: issue('UNKNOWN_AVAILABILITY',p,'缺少该版本的预备状态。',ident,unknown=True)
                elif card['reserved']:
                    reserved+=count
                    if mode=='standard': issue('RESERVE_IN_STANDARD',p,'标准构筑不允许预备卡。',ident)
            metrics['ally_count']=allies; metrics['reserve_count']=reserved
            if allies>rules['ally_max']: issue('ALLY_LIMIT',path+'/cards','盟国最多12张，流亡归属已计入。',limit=12,actual=allies)
            if mode=='classic' and rules['classic_requires_reserve'] and reserved==0:
                issue('CLASSIC_QUEUE_UNAVAILABLE','/mode','官方经典队列仅在所选卡组包含预备卡时显示；该卡组可选标准模式。')
            checked.append('game_rules')
        return {'counts':counts,'locations':locations,'main':main,'ally':ally,'hq':deck.get('hq')}

    deck=parse_deck(payload.get('deck'),'/deck',True)
    original=parse_deck(payload['original_deck'],'/original_deck',False) if 'original_deck' in payload else None
    constraints=payload.get('constraints',{})
    if not isinstance(constraints,dict): issue('INVALID_CONSTRAINTS','/constraints','约束必须为对象。'); return finish()
    unknown_keys(constraints,{'inventory_policy','inventory','inventory_complete','locked_cards',
                            'max_replacements','wildcards'},'/constraints')
    if deck is None: return finish()
    counts=deck['counts']
    if original is not None:
        removed=original['counts']-counts; added=counts-original['counts']
        metrics.update(removed=dict(removed),added=dict(added),replacements=max(sum(removed.values()),sum(added.values())))
        if any(deck[k]!=original[k] for k in ['main','ally','hq']):
            issue('NATION_CHANGE','/deck','修改已有卡组时，首版固定主国、盟国和总部。')
        checked.append('deck_diff')
    locks=constraints.get('locked_cards',[])
    if not isinstance(locks,list) or any(not isinstance(x,str) for x in locks):
        issue('INVALID_LOCKS','/constraints/locked_cards','锁定卡牌必须为ID数组。')
    elif locks:
        if original is None: issue('ORIGINAL_REQUIRED','/original_deck','锁定核心卡需要原卡组。',unknown=True)
        else:
            for idx,ident in enumerate(locks):
                if original['counts'].get(ident,0)==0: issue('LOCK_NOT_IN_ORIGINAL',f'/constraints/locked_cards/{idx}','锁定卡不在原卡组中。',ident)
                elif counts.get(ident,0)<original['counts'][ident]:
                    issue('LOCKED_CARD_REMOVED',f'/constraints/locked_cards/{idx}','不能减少锁定卡在原卡组中的数量。',ident,
                          expected_min=original['counts'][ident],actual=counts.get(ident,0))
            checked.append('locked_cards')
    else: skipped.append('locked_cards')
    if 'max_replacements' in constraints:
        cap=constraints['max_replacements']
        if not integer(cap): issue('INVALID_REPLACEMENT_LIMIT','/constraints/max_replacements','换卡上限必须为非负整数。')
        elif original is None: issue('ORIGINAL_REQUIRED','/original_deck','换卡数量校验需要原卡组。',unknown=True)
        elif metrics['replacements']>cap:
            issue('REPLACEMENT_LIMIT','/constraints/max_replacements','按副本数计算的替换量超过上限。',limit=cap,actual=metrics['replacements'])
        checked.append('max_replacements')
    else: skipped.append('max_replacements')

    policy=constraints.get('inventory_policy','ignore')
    if policy not in ('ignore','owned_only','craft'):
        issue('INVALID_INVENTORY_POLICY','/constraints/inventory_policy','库存策略为 ignore / owned_only / craft。'); return finish()
    if policy=='ignore':
        if any(k in constraints for k in ('inventory','inventory_complete','wildcards')):
            issue('INVENTORY_POLICY_REQUIRED','/constraints/inventory_policy','提供库存或预算时必须显式选择库存策略。')
        skipped.extend(['inventory','wildcards']); return finish()
    inventory=constraints.get('inventory'); complete=constraints.get('inventory_complete',False)
    if type(complete) is not bool: issue('INVALID_INVENTORY_COMPLETENESS','/constraints/inventory_complete','必须为布尔值。')
    if not isinstance(inventory,dict):
        issue('INVENTORY_REQUIRED','/constraints/inventory','需要明确的玩家拥有数量。',unknown=True); return finish()
    for ident,value in inventory.items():
        if ident not in catalog: issue('UNKNOWN_INVENTORY_CARD','/constraints/inventory/'+ident,'库存ID不在官方版本中。',ident)
        if not integer(value): issue('INVALID_OWNED_COUNT','/constraints/inventory/'+ident,'拥有数量必须为非负整数。',ident)
    missing={}; incomplete=False
    for ident,count in counts.items():
        if ident not in catalog: incomplete=True; continue
        owned=inventory.get(ident,0 if complete is True else None)
        if owned is None:
            incomplete=True; issue('UNKNOWN_OWNED_COUNT','/constraints/inventory/'+ident,'库存不完整；未列出的卡牌不能默认为零。',ident,unknown=True)
        elif integer(owned):
            deficit=max(0,count-owned)
            if deficit: missing[ident]=deficit
        else: incomplete=True
    metrics['missing_cards']=None if incomplete else missing; checked.append('inventory')
    if policy=='owned_only':
        for ident,deficit in missing.items(): issue('NOT_OWNED','/deck/cards','所需数量超过拥有数量，且不允许合成。',ident,missing=deficit)
        if 'wildcards' in constraints: issue('BUDGET_WITH_OWNED_ONLY','/constraints/wildcards','owned_only 不执行合成；请改用 craft。')
        skipped.append('wildcards'); return finish()
    required=Counter(); costs_unknown=False
    for ident,deficit in missing.items():
        card=catalog[ident]; rarity=card['rarity']; price=rules['wildcard_cost_by_rarity'].get(rarity)
        if not card['collectible']:
            costs_unknown=True; issue('NOT_CRAFTABLE','/deck/cards','衍生卡不可作为可合成库存缺口。',ident)
        elif not integer(price):
            costs_unknown=True; issue('UNKNOWN_CRAFT_COST','/deck/cards','合成费用缺失，不能默认为零。',ident,unknown=True)
        else: required[rarity]+=deficit*price
    metrics['wildcards_required']=None if incomplete or costs_unknown else {r:required[r] for r in rules['copy_limits']}
    budget=constraints.get('wildcards')
    if not isinstance(budget,dict):
        issue('WILDCARD_BUDGET_REQUIRED','/constraints/wildcards','craft 策略需要分稀有度万能牌预算。',unknown=True)
    else:
        unknown_keys(budget,set(rules['copy_limits']),'/constraints/wildcards')
        for rarity,value in budget.items():
            if not integer(value): issue('INVALID_WILDCARD_BUDGET','/constraints/wildcards/'+rarity,'万能牌预算必须为非负整数。')
        for rarity,need in required.items():
            available=budget.get(rarity)
            if available is None: issue('UNKNOWN_WILDCARD_BUDGET','/constraints/wildcards/'+rarity,'该稀有度预算缺失，不能默认为零。',unknown=True)
            elif integer(available) and need>available:
                issue('WILDCARD_BUDGET_EXCEEDED','/constraints/wildcards/'+rarity,'不能跨稀有度挪用万能牌，预算不足。',required=need,available=available)
        if not incomplete and not costs_unknown:
            metrics['wildcards_remaining']={r:budget[r]-required[r] if integer(budget.get(r)) else None for r in rules['copy_limits']}
    checked.append('wildcards')
    return finish()
