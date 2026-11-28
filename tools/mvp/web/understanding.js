let understandingSeed=null;
function clearUnderstanding(message='输入已变化，请重新分析卡组'){
  understandingSeed=null;$('understanding-refs').replaceChildren();
  $('understanding-content').replaceChildren();$('understanding-status').textContent=message;
}
function understandingEvidence(parent,cards){
  const details=document.createElement('details');details.append(text('summary','卡牌原文与依据'));
  for(const c of cards)details.append(text('p',`${c.count?c.count+' × ':''}${c.name}｜${c.card_id}：${c.effect??'未提供效果文本'}；词条 ${(c.attributes||[]).join('、')||'未提供'}${c.promoted_effect?'；'+c.promoted_effect:''}；${c.attack!=null?'基础攻击力 '+c.attack+'；':''}${Object.values(c.axis_features||{}).flat().map(f=>f.label+'：'+f.basis).join('；')}`));
  parent.append(details);
}
// 关键牌在两条链上形状不同：程序给 "名称×张数" 字符串，AI 给 {card_id,name,effect} 对象。
// 以前只按字符串拼，对象就渲染成 [object Object]。
function cardLabel(entry){
  if(entry==null)return '';
  if(typeof entry==='string')return entry;
  if(typeof entry==='object'){
    const name=entry.name||entry.card_id||entry.id||'';
    const count=entry.count?`×${entry.count}`:'';
    return name+count;
  }
  return String(entry);
}
function strategyCards(block){
  const rows=[];
  // 虚轴（打法原型）：作为主轴栏的标签；机制主轴并列显示，两者不互相覆盖。
  const arche=block.archetype;
  if(block.main_axis_label&&block.main_axis_label!==block.main_axis){
    rows.push(text('p',`打法原型：${block.main_axis_label}`));
    rows.push(text('small',`机制主轴仍是：${block.real_mechanic_main_axis||block.main_axis}。${block.real_mechanic_axis_note||''}`));
  }
  for(const [title,value] of [['主轴',block.main_axis],['启动',block.startup],['运转',block.operation],
      ['资源',block.resources],['终结',block.win_condition]]){
    if(value)rows.push(text('p',`${title}：${value}`));
  }
  // 虚轴的命中与强度（主＋副最多 2 条），以及双阶段。
  if(arche?.ranked?.length){
    rows.push(text('p','原型判定：'+arche.ranked.map(row=>`${row.axis} ${row.score}${row.via?`（${row.via}）`:''}`).join('；')));
  }
  if(arche?.two_phase&&arche.phases?.length){
    rows.push(text('p','双阶段：'+arche.phases.join('；')));
  }
  if(arche?.scope)rows.push(text('small','原型口径：'+arche.scope));
  // 移除收益组合：收益端（单位离开战场的触发）＋让单位离场的手段。优先用后端给的可读卡名。
  const combo=arche?.removal_combo;
  if(combo?.available){
    const names=key=>(combo[key+'_names']?.length?combo[key+'_names']:(combo[key]||[]));
    rows.push(text('p',`移除收益组合：收益端 ${names('payoffs').join('、')}（${combo.demand} 副本）`));
    rows.push(text('p',`让单位离场的手段（${(combo.enablers||[]).length} 张）：${names('enablers').join('、')}`));
    if(combo.repeatable?.length)rows.push(text('p',`可重复触发：${names('repeatable').join('、')}（每回合可再触发一次）`));
    if(combo.double_trigger?.length)rows.push(text('p',`一回合可多次触发：${names('double_trigger').join('、')}`));
  }
  // 守护收益组合（组合技第三条腿）：低费守护铺场宽度 → 被兑现牌变成攻击力/闪击。
  const guard=arche?.guard_combo;
  if(guard?.available){
    rows.push(text('p',`守护收益组合：守护 ${guard.guard_copies} 副本｜兑现牌 ${guard.payoffs.join('、')}（${guard.payoff_copies} 副本，集中度 ${guard.concentration}）`));
  }
  // OTK 引擎标注：不夺主标签，只说明"有一套集中在少数牌上的斩杀手段"。
  const otk=arche?.otk_engine;
  if(otk?.available){
    rows.push(text('p',`OTK 引擎：${otk.payoff_cards.join('、')}（${otk.copies} 副本，集中度 ${otk.concentration}）｜所在轴：${otk.axis}`));
  }
  // 部署循环引擎（如"别4 OTK"：每次部署触发一次离场收益 ＋ 产出部署源）。
  const loop=arche?.deployment_loop;
  if(loop?.available){
    rows.push(text('p',`部署循环：${loop.triggers.join('、')}（可重复：${(loop.repeatable||[]).join('、')||'—'}）＋ 产出部署源 ${loop.enablers.join('、')}（${loop.demand} 副本）`));
  }
  // 机制级引擎核验（所有权者口述的复杂 OTK，如"别4 OTK"的多体互斥循环）。
  const engine=arche?.engine_verify;
  if(engine?.available){
    rows.push(text('p',`机制核验：${engine.verdict}（基础费 ${engine.base_cost}，减费上限 ${engine.reduction_cap}，各张实际费用 ${(engine.deploy_costs||[]).join('→')}）`));
    if(engine.sequence?.length)rows.push(text('small',engine.sequence.join(' ')));
    rows.push(text('small',`${engine.scope}｜来源：${engine.source}`));
  }else if((engine?.missing||[]).length){
    rows.push(text('small',`机制核验：不成立，缺少 ${engine.missing.join('、')}`));
  }
  // 一回合可行性：启动成本 vs 一回合指挥点上限（不承诺斩杀线，只报预算）。
  const budget=arche?.one_turn_budget;
  if(budget?.start_cost){
    const repeat=[...(budget.cp_repeatable||[]).map(r=>r.card),...(budget.cp_scaling||[])];
    rows.push(text('p',`一回合预算：启动成本 ${budget.start_cost}／上限 ${budget.cp_per_turn}${repeat.length?'｜可重复回槽 '+repeat.join('、'):'｜无可重复回槽'}｜槽 +${budget.cp_slots||0}`));
    rows.push(text('small',budget.verdict));
  }
  // 虚轴判定失败时把类型与消息直接显示出来（早先只存不显示，用户与模型都看不到）。
  if(arche?.error)rows.push(text('p','原型判定失败：'+arche.error));
  // 散件归类：单张就能用的牌按功能归类，并写明"为什么没归轴、什么条件下有价值"。
  const stray=arche?.stray_breakdown;
  if(stray?.cards?.length){
    const byBucket=new Map();
    for(const card of stray.cards){
      if(!byBucket.has(card.bucket))byBucket.set(card.bucket,[]);
      byBucket.get(card.bucket).push(card);
    }
    rows.push(text('p',`散件归类（${stray.cards.length} 张）：轴说的是关系，散件说的是功能`));
    for(const [bucket,cards] of byBucket){
      const first=cards[0];
      rows.push(text('p',`${bucket}（${cards.length}）：${cards.map(c=>c.name).join('、')}`));
      rows.push(text('small',`为什么没归轴：${first.why_not_axis}；何时有价值：${first.when_valuable}`));
    }
  }
  // 子轴：卡组里已有、但未被主标签覆盖的打法线索（如德芬车的贴膜与走路）。
  const sub=arche?.sub_axes;
  if(sub&&Object.keys(sub).length){
    for(const [label,info] of Object.entries(sub)){
      rows.push(text('p',`子轴·${label}：${info.count} 张／${info.copies} 副本 ｜ ${info.cards.join('、')}`));
    }
  }
  if(block.main_axis_intent)rows.push(text('small',`主轴意图：${block.main_axis_intent}（组内占 ${block.main_axis_use_copies??'未知'} 张）。${block.intent_note||''}`));
  if(block.support_axis_details?.length)rows.push(text('p','辅助轴：'+block.support_axis_details.map(a=>`${a.name}（${a.use_copies}张／${a.intent}）`).join('、')));
  else if(block.support_axes?.length)rows.push(text('p','辅助轴：'+block.support_axes.join('、')));
  if(block.main_axis_cards?.length)rows.push(text('p','主轴关键牌：'+block.main_axis_cards.map(cardLabel).join('、')));
  if(block.win_condition_cards?.length)rows.push(text('p','终结关键牌：'+block.win_condition_cards.map(cardLabel).join('、')));
  for(const row of block.risks||[])rows.push(text('p','主要风险：'+row));
  if(block.unknowns?.length)rows.push(text('p','未验证：'+block.unknowns.join('；')));
  if(block.gaps?.length)rows.push(text('p','缺口：'+block.gaps.join('；')));
  if(block.assessment){
    rows.push(text('p','结构评价：'+(block.assessment.verdict||'')));
    for(const row of block.assessment.dimensions||[]){
      rows.push(text('p',`${row.dimension}：${row.level}。依据：${row.evidence}`));
      if(row.next_step)rows.push(text('p','下一步：'+row.next_step));
      if(row.counterexample)rows.push(text('small',`反例／失效条件：${row.counterexample}`));
    }
    rows.push(text('small',block.assessment.scope||''));
  }
  return rows;
}
function renderSuggestions(root,suggestions){
  if(!suggestions||!suggestions.length)return;
  const article=text('article','');article.className='understanding-strategy understanding-suggestions';
  article.append(text('h4',`修改建议（${suggestions.length}）`));
  for(const row of suggestions){
    const block=text('article','');
    block.append(text('p','调整：'+row.action),
      text('p','针对：'+row.reason),
      text('p','预期改变：'+row.expected));
    if(row.targets?.length)block.append(text('p','涉及卡牌：'+row.targets.map(c=>`${c.name}（${c.card_id}）`).join('、')));
    if(row.uncertainty)block.append(text('p','仍需验证：'+row.uncertainty));
    block.append(text('small',row.basis||'AI修改建议；未生成代码、未通过构筑校验'));
    article.append(block);
  }
  article.append(text('p','以上只是建议，不是可导出卡组：采纳请到「结构与换卡」页按目标执行，由程序生成并校验代码。'));
  root.append(article);
}
function renderUncertaintyRoutes(root,routes){
  if(!routes?.items?.length)return;
  const destinations=['ITEM-0015','ITEM-0017','ITEM-0018','ITEM-0022','ITEM-0042','ITEM-0043'];
  const article=text('article','');article.className='understanding-strategy';
  article.append(text('h4','待核查问题的去向'));
  for(const row of routes.items){
    article.append(text('p',`【${row.category}｜${row.origin}】${row.text} → 去向 ${row.destination}：${row.action}`));
    const pick=document.createElement('select');
    for(const option of destinations){const node=text('option',option);node.value=option;if(option===row.destination)node.selected=true;pick.append(node);}
    const button=text('button','按我的判定归到此项');
    button.onclick=async()=>{
      try{
        await api('/api/corrections/save',{kind:'uncertainty_route',
          title:('待核查去向：'+row.text).slice(0,60),
          body:('原去向 '+row.destination+'，改为 '+pick.value+'。问题：'+row.text).slice(0,4000),
          finding:'程序判断错误',scope:'global',source:'所有者',
          matcher:{text_contains:row.text.slice(0,120)},verdict:{destination:pick.value}});
        if(typeof refreshCorrections==='function')await refreshCorrections();
        article.append(text('small','已记录纠错：今后同类问题归 '+pick.value+'（可在「纠错与规则」里停用）'));
      }catch(error){article.append(text('small','记录失败：'+error.message));}
    };
    const box=text('p','');box.append(pick,button);article.append(box);
  }
  article.append(text('small',routes.scope||''));
  root.append(article);
}
function multiFacetLines(facet){
  if(!facet)return [];
  const rows=[];
  rows.push(text('p',`主轴：${facet.axis}（${facet.axis_use}）`));
  rows.push(text('p',`威胁处理：${facet.threat_handling.copies} 张${facet.threat_handling.cards.length?'（'+facet.threat_handling.cards.join('、')+'）':''}｜${facet.threat_handling.note}`));
  rows.push(text('p',`资源压制：${facet.resource_suppression.copies} 张${facet.resource_suppression.cards.length?'（'+facet.resource_suppression.cards.join('、')+'）':''}｜${facet.resource_suppression.note}`));
  if(facet.multi_role_cards?.length)rows.push(text('p','一牌多职：'+facet.multi_role_cards.map(c=>`${c.name}（${c.roles.join('＋')}）`).join('；')));
  if(facet.axis_gaps?.length)rows.push(text('p','主轴缺口：'+facet.axis_gaps.join('；')));
  rows.push(text('small',facet.note||''));
  return rows;
}
function renderStrategy(root,result){
  const local=result.strategy;
  if(local){
    const article=text('article','');article.className='understanding-strategy';
    article.append(text('h4','整组思路 · 程序合成'),text('p',local.label||''),text('p',local.summary||''));
    for(const row of strategyCards(local))article.append(row);
    for(const row of multiFacetLines(local.multi_facet))article.append(row);
    if(local.basis)article.append(text('small',local.basis));
    root.append(article);
  }
  const ai=result.ai?.strategy;
  if(ai){
    const article=text('article','');article.className='understanding-strategy understanding-strategy-ai';
    article.append(text('h4','整组思路 · AI 深入理解'),text('p',ai.label||''),text('p',ai.summary||''));
    for(const row of strategyCards(ai))article.append(row);
    if(ai.assessment){
      for(const row of ai.assessment.dimensions||[]){
        article.append(text('p',`${row.dimension}：${row.level}${row.source?`（来源：${row.source}）`:''}。依据：${row.evidence||'未给'}${row.counterexample?`。反例：${row.counterexample}`:''}`));
      }
      if(ai.assessment.dimension_source_note)article.append(text('small',ai.assessment.dimension_source_note));
    }
    // AI 漏字段时程序降级保留：把说明显示出来，避免误以为被静默忽略。
    for(const row of result.ai?.warnings||[])article.append(text('p','⚠ '+row));
    if(ai.basis)article.append(text('small',ai.basis));
    root.append(article);
  }
}
function renderUnderstanding(result,label,view="understanding"){
  if(view==='understanding'){understandingSeed=result.learning_seed||null;renderLearningRefs(result.learning_memory,'understanding-refs');}
  const root=$(view+'-content');root.replaceChildren();$(view+'-status').textContent=`已分析：${label} · 数据版本 ${result.provenance.game_version}`;
  // A-a（2026-10-27 所有者决定）：展示卡组名称与说明；来源为 owner-deck-audit 的 11 副样例。
  if(result.deck_note){root.append(text('h3',result.deck_note.name||'卡组说明'),text('p',result.deck_note.description||''));}
  renderValueReport(root,result.value_report);
  root.append(text('h3','整组思路'),text('p',result.summary));
  for(const plan of result.matched_plans)root.append(text('p',`资源路径：${plan.resource_plan}。注意：${plan.pitfall}。依据：${plan.basis}`));
  renderStrategy(root,result);
  renderSuggestions(root,result.ai?.suggestions);
  renderUncertaintyRoutes(root,result.uncertainty_routes);
  if(!result.ai)root.append(text('p','以上为程序按卡牌原文合成的整组思路；点「使用所选 AI 深入理解」可让 AI 给出整组打法判断、整体评价与修改建议，并与程序合成结果对照。'));
  root.append(text('h3',`特效核心与轴（${result.axes.length}）`));
  if(!result.axes.length)root.append(text('p','当前未发现同时具备核心与支持配合的轴，可用所选 AI 进一步分析。'));
  for(const axis of result.axes){const card=text('article','');card.className='understanding-axis';card.append(text('h4',axis.name),text('p',axis.status),text('p',`收益／核心：${axis.core.map(c=>c.name).join('、')||'尚未发现'}`),text('p',`触发来源／支持：${axis.support.map(c=>c.name).join('、')||'尚未发现'}`),text('p',axis.conditions),text('small',axis.basis));understandingEvidence(card,[...axis.core,...axis.support]);root.append(card);}
  const pairs=document.createElement('details');pairs.append(text('summary',`卡牌搭配候选（${result.pairs.length}）`));
  for(const pair of result.pairs){const item=text('article','');item.className='understanding-pair';item.append(text('h4',`${pair.left.name} × ${pair.right.name}`),text('p',pair.reason),text('p',`条件：${pair.conditions} · ${pair.basis}`));understandingEvidence(item,[pair.left,pair.right]);pairs.append(item);}root.append(pairs);
  root.append(text('h3','启动、运转与兑现'));for(const phase of result.phases)root.append(text('p',`${phase.phase}：${phase.description}`));
  if(result.ai){root.append(text('h3','AI 深入理解 · 策略推断'));if(!result.ai.strategy)root.append(text('p',result.ai.summary));for(const key of ['axes','pairs','phases'])for(const row of result.ai[key]){const item=text('article','');item.className='understanding-axis';item.append(text('h4',row.name||'策略发现'),text('p',row.description),text('p',row.conditions||''),text('small',row.basis));understandingEvidence(item,row.evidence);root.append(item);}for(const x of result.ai.uncertainties||[])root.append(text('p',`AI待核查：${x}`));}
  const bridge=result.strategy?.bridge;
  const remaining=document.createElement('details');
  const counts=bridge?.counts||{};
  remaining.append(text('summary',`未归入机制轴的卡牌（${result.unclassified.length}）——轴间润滑${counts['轴间润滑']||0}／万金油${counts['万金油']||0}／通用职责${counts['通用职责']||0}／独立卡位${counts['独立卡位']||0}`));
  if(bridge){
    remaining.append(text('p',bridge.scope));
    for(const row of bridge.cards)remaining.append(text('p',`${row.count} × ${row.name}｜${row.kind}：${row.why}${row.axes.length?'（引用轴：'+row.axes.join('、')+'）':''}`));
  }
  understandingEvidence(remaining,result.unclassified);root.append(remaining);
  for(const limit of result.limitations)root.append(text('p',limit));
}
async function refreshUnderstanding(ai){return guarded(async()=>{
  try{
  clearUnderstanding('正在发现搭配与机制轴…');
  const code=$('understanding-code').value;
  if(!code)throw Error('请在本页粘贴卡组代码，或选择一个样例');
  const r=await api(ai?'/api/understand-ai':'/api/understand',{code,mode:$('mode').value,goal:$('understanding-goal').value,model_id:$('model-select').value});
  renderUnderstanding(r,'本页卡组');
  }catch(e){clearUnderstanding(`分析未完成：${e.message}`);}
});}
$('understanding-refresh').onclick=()=>refreshUnderstanding(false);
$('understanding-ai').onclick=()=>refreshUnderstanding(true);
for(const id of ['understanding-code','understanding-goal'])$(id).addEventListener('input',()=>clearUnderstanding());
$('understanding-copy-source').onclick=()=>copyPageSource('understanding');
let understandingExamples=[];
fetch('/api/understanding/examples').then(r=>r.json()).then(r=>{understandingExamples=r.examples;for(const e of r.examples){const option=text('option',e.name);option.value=e.id;$('understanding-example').append(option);}}).catch(e=>{$('understanding-status').textContent=`样例载入失败：${e.message}`;});
$('understanding-example').onchange=()=>{const e=understandingExamples.find(x=>x.id===$('understanding-example').value);if(!e||busy)return;$('understanding-code').value=e.code;$('mode').value='standard';clearUnderstanding('样例已载入本页，请点击分析卡组');};
