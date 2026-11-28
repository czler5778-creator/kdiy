const uiNations={Germany:'德国',Britain:'英国',USA:'美国',Soviet:'苏联',Japan:'日本',France:'法国',Italy:'意大利',Poland:'波兰',Finland:'芬兰',Anzac:'澳新军团'};
const uiRarities={Standard:'普通',Limited:'限定',Special:'特殊',Elite:'精英'};
let uiCatalog={cards:[],nations:[],game_version:218},appliedCollection=null;
const uiReady=fetch('/api/ui/catalog').then(r=>r.json()).then(r=>{
 if(r.error)throw Error(r.error);uiCatalog=r;
 for(const [id,main] of [['build-main',true],['build-ally',false]]){
  const select=document.getElementById(id),selected=select.value;select.replaceChildren();
  if(!main){const o=document.createElement('option');o.value='';o.textContent='无盟国';select.append(o);}
  for(const n of r.nations.filter(n=>!main||!n.ally_only)){const o=document.createElement('option');o.value=n.value;o.textContent=n.name;select.append(o);}
  if([...select.options].some(o=>o.value===selected))select.value=selected;
 }
 document.getElementById('card-search').addEventListener('input',renderCardSearch);
 return r;
}).catch(e=>{document.getElementById('config').textContent='卡牌目录未载入：'+e.message;throw e;});
function cardName(id){return uiCatalog.cards.find(c=>c.id===id)?.name||id;}
async function readNatural(kind,id){await uiReady;return (await api('/api/ui/parse',{kind,text:document.getElementById(id).value})).value;}
async function readConstraints(id="constraints"){
 const c=await readNatural('constraints',id),raw=document.getElementById(id).value.trim();
 if(raw.startsWith('{'))return c;
 const base=appliedCollection?Object.fromEntries(Object.entries(appliedCollection).filter(([k])=>['inventory_policy','inventory','inventory_complete','wildcards'].includes(k))):{};
 if(base.inventory_policy==='owned_only')delete base.wildcards;
 if(!raw)return Object.keys(base).length?base:{inventory_policy:'ignore'};
 if(c.inventory_policy==='ignore')return c;
 const result={...base,...c};
 if(result.inventory_policy==='owned_only')delete result.wildcards;
 else if(base.wildcards||c.wildcards)result.wildcards={...(base.wildcards||{}),...(c.wildcards||{})};
 return result;
}
function readBudgets(){const b={};for(const rarity of Object.keys(uiRarities)){const v=document.getElementById('budget-'+rarity).value;if(v!==''){if(!/^\d+$/.test(v))throw Error('万能牌预算须为非负整数或留空');b[rarity]=Number(v);}}return b;}
function fillCollection(c){document.getElementById('collection-editor').value=Object.entries(c.inventory).map(([id,n])=>cardName(id)+' '+n+'张').join('\n');document.getElementById('collection-policy').value=c.inventory_policy;document.getElementById('collection-complete').checked=c.inventory_complete;for(const r of Object.keys(uiRarities))document.getElementById('budget-'+r).value=c.wildcards?.[r]??'';}
function axesText(rows){return rows.map(a=>[(a.role==='main'?'主轴':a.role==='auxiliary'?'辅助轴':'候选轴')+'：'+a.name,'来源：'+(a.sources||[]).map(cardName).join('、'),'收益：'+(a.payoffs||[]).map(cardName).join('、'),'相关卡牌：'+(a.card_ids||[]).map(cardName).join('、'),'条件：'+a.conditions,'说明：'+(a.notes||'')].join('\n')).join('\n\n');}
function learningHistoryText(c){return c.revisions.map(r=>['修订 '+r.revision+' · '+(r.active?'启用':'停用')+' · '+r.saved_at,'案例：'+r.draft.name,'模式：'+(r.draft.mode==='standard'?'标准':'经典')+' · 版本 '+r.draft.game_version,'原分析：'+(r.analysis?.summary||'未附分析'),'构筑思路：'+r.draft.strategy.summary,'修正意见：'+(r.draft.strategy.corrections||'未填写'),axesText(r.draft.strategy.axes),'环境观察：'+(r.draft.environment.assessment||'未填写')+' · '+(r.draft.environment.as_of||'日期未知')].join('\n')).join('\n\n────────\n\n');}
const evidenceLabels={validation:'规则校验',diagnosis:'构筑诊断',valid:'合法性',status:'结果',issues:'问题',message:'说明',metrics:'指标',errors:'错误',warnings:'提示',code:'检查项',path:'位置',count:'数量',card_id:'卡牌',missing_cards:'已知缺卡',missing:'缺卡',wildcards:'万能牌',wildcards_required:'所需万能牌',known_wildcards_required:'已知万能牌成本',unknown_owned:'拥有数量未知',unknown_costs:'合成成本未知',unknown_budget:'预算未知',budget_exceeded:'超出预算',cost_provenance:'成本依据',provenance:'来源',game_version:'卡池版本',scope:'适用范围',source:'来源',proof:'校验依据',attempts:'尝试记录',model:'模型',name:'名称',before:'修改前',after:'修改后',reason:'原因',cards:'卡组',deck:'卡组',main:'主国',ally:'盟国',conditions:'条件',effect:'牌效',mode:'模式',summary:'摘要',axes:'轴',phases:'发力时段',resource_check:'资源核算',strategy_quality:'策略结论',total_cards:'普通卡副本',mean_cost:'平均费用',curve:'费用分布',inventory_policy:'收藏策略',inventory_complete:'收藏是否完整',locked_cards:'锁定卡牌',core:'核心牌',hq:'总部',constraints:'限制',trace:'核算过程',goal:'目标',count_total:'总副本'};
function readableEvidence(value,depth=0){
 if(value===null||value===undefined)return '未知';if(typeof value==='boolean')return value?'是':'否';
 if(typeof value!=='object'){const v=String(value);return uiNations[v]||uiRarities[v]||({standard:'标准',classic:'经典',proposed:'待审阅',accepted:'已接受',blocked:'未通过',invalid:'不合法',valid:'合法',ignore:'不限制收藏',owned_only:'仅自有',craft:'允许合成',facts_checked:'已核对事实',not_reviewed:'尚未审查',printed_costs_checked:'面板费用已核对',rejected:'已拒绝',complete:'完整',partial:'部分',current_official_rules_checked:'当前官方规则已校验'})[v]||cardName(v);}
 if(depth>5)return '详细依据已记录';
 if(Array.isArray(value))return value.length?value.map((v,i)=>'  '.repeat(depth)+(i+1)+' · '+readableEvidence(v,depth+1)).join('\n'):'无';
 return Object.entries(value).filter(([k])=>!['release_id','sha256','raw','raw_response','request','payload'].includes(k)).map(([k,v])=>'  '.repeat(depth)+(evidenceLabels[k]||uiRarities[k]||(uiCatalog.cards.some(c=>c.id===k)?cardName(k):/^\d+$/.test(k)?k+'费':'记录'))+'：'+readableEvidence(v,depth+1)).join('\n');
}
function renderCardSearch(){const q=document.getElementById('card-search').value.trim(),root=document.getElementById('card-search-results');root.replaceChildren();if(!q)return;const hits=uiCatalog.cards.filter(c=>c.name.includes(q)||c.id.includes(q)).slice(0,12);for(const c of hits){const b=document.createElement('button');b.type='button';b.textContent=c.name+' · '+c.cost+'费';b.onclick=async()=>{try{await navigator.clipboard.writeText(c.name);document.getElementById('card-search-status').textContent='已复制「'+c.name+'」，可粘贴到核心、收藏或轴中';}catch{document.getElementById('card-search-status').textContent='卡名：'+c.name;}};root.append(b);}if(!hits.length)root.textContent='未找到匹配的官方卡牌，请尝试卡名的一部分';}
