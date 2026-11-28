const $=id=>document.getElementById(id);let imported=null,proposal=null,buildResult=null,busy=false;
function clearBuild(){buildResult=null;$('build-refs').replaceChildren();$('build-output').value='';$('build-cards').replaceChildren();$('build-workflow').replaceChildren();$('build-trace').textContent='';$('build-status').textContent='输入已变化，请重新构筑';}
for(const id of ['build-main','build-ally','build-style','build-goal','build-core','build-constraints'])$(id).addEventListener('input',clearBuild);
async function startBuild(ai){return guarded(async()=>{
  clearBuild();$('build-status').textContent='正在构筑与校验…';
  try{
    const payload={main:$('build-main').value,ally:$('build-ally').value||null,style:$('build-style').value,goal:$('build-goal').value,mode:$('mode').value,core:await readNatural('core','build-core'),constraints:await readConstraints('build-constraints')};
    payload.workflow=$('build-layered').checked;
    payload.strategy_review=true;
    if(ai)payload.model_id=$('model-select').value;
    const r=await api(ai?'/api/build-ai':'/api/build',payload);
    buildResult=r;$('build-status').textContent=r.message;$('build-trace').textContent=readableEvidence(r);
    renderBuildWorkflow(r);renderLearningRefs(r.learning_memory,"build-refs");
    if(r.status==='proposed'){$('build-output').value=r.code;for(const c of r.deck_cards)$('build-cards').append(text('p',`${c.count} × ${c.name} · ${c.cost}费｜${c.effect??'无效果文本'}`));}
  }catch(e){$('build-status').textContent=e.message;}
});}
function renderBuildWorkflow(result){
  const root=$('build-workflow');root.replaceChildren();renderValueReport(root,result.value_report);
  // 反样板检查：模型方案与程序种子/参考案例差异过小时提示核对（避免"以样板卡组为答案"）。
  for(const row of result.construction_warnings||[])root.append(text('p','⚠ '+row));
  if(result.strategy_review){const s=result.strategy_review;root.append(text('h3','卡组组件与起手核对'),text('p',s.scope));for(const axis of s.axes)root.append(text('p',`${axis.name}：来源 ${axis.source_copies} 张，收益 ${axis.payoff_copies} 张。${axis.status}；${axis.conditions}`));for(const row of s.opening)root.append(text('p',`${row.name}：部署 ${row.deployment_cost} 费，行动 ${row.operation_cost??'未知'} 费。${row.conditions}`));for(const row of s.scenarios)root.append(text('p',`${row.name}：${row.action}`));}
  for(const row of result.strategy_review?.retrieval||[])root.append(text('p',`最低费指令检索：${row.candidates.map(c=>`${c.card_id} × ${c.count}`).join('、')||'无已知候选'}。${row.scope}`));
  if(!result.workflow)return;
  const w=result.workflow;root.append(text('h3','分层构筑记录'),text('p',w.scope||w.message));
  if(w.status==='not_reviewed'){root.append(text('p','本地结果仅是资源可行种子；使用所选 AI 形成有依据的策略记录。'));return;}
  root.append(text('p','结构强弱判断：'+w.strength_reason),text('p','主要风险：'+w.risks));
  for(const row of w.layers){const details=text('details','');details.append(text('summary',`${row.stage}. ${row.name}：${row.decision}`),text('p',row.description),text('p','条件：'+row.conditions),text('p','备选取舍：'+row.rejected_alternative),text('p','未确定：'+row.uncertainty));for(const e of row.evidence)details.append(text('p',`${e.name}：${e.effect||'无牌效文字'}；基础攻击力 ${e.attack??'不适用'}；行动费 ${e.operation_cost??'不适用'}`));root.append(details);}
  for(const [title,rows] of [['取胜路线',[w.win_condition]],['资源路径',[w.resource_plan]],['起手建议',w.opening],['非理想上手与干扰',w.scenarios]]){root.append(text('h4',title));for(const row of rows)root.append(text('p',`${row.name?row.name+'：':''}${row.description} 条件：${row.conditions}`));}
  root.append(text('h4','缺卡替代'),text('p',result.alternatives.message));for(const item of result.alternatives.items)for(const option of item.options)root.append(text('p',`${item.missing_card.name} → ${option.replacement.name}：${option.reason} ${option.scope}`));
}
$('build-layered').addEventListener('change',clearBuild);
$('build-start').onclick=()=>startBuild(false);
const buildAI=text('button','使用所选 AI 从零构筑');buildAI.id='build-ai';$('build-start').after(buildAI);buildAI.onclick=()=>startBuild(true);
$('build-copy').onclick=async()=>{try{if(!$('build-output').value)throw Error('尚无合法从零卡组');await navigator.clipboard.writeText($('build-output').value);$('build-status').textContent='从零卡组代码已复制';}catch(e){$('build-status').textContent=e.message;}};
let models=[];
function renderModels(list,selected=$('model-select').value){models=list;$('model-select').replaceChildren();for(const m of list){const o=text('option',`${m.name} · ${m.model}`);o.value=m.id;$('model-select').append(o);}if(!list.length){const o=text('option','请添加模型');o.value='';$('model-select').append(o);}if(list.some(m=>m.id===selected))$('model-select').value=selected;}
function resetModel(){for(const id of ['model-id','model-name','model-url','model-name-api','model-key'])$(id).value='';$('model-editor').open=true;}
function clearProposal(){$('import-refs').replaceChildren();proposal=null;$('accept').disabled=true;$('reject').disabled=true;$('changes').replaceChildren();$('alternatives').replaceChildren();}
$('model-select').onchange=()=>{if(typeof invalidateActivePage==='function')invalidateActivePage();};
$('new-model').onclick=resetModel;
$('edit-model').onclick=()=>{const m=models.find(m=>m.id===$('model-select').value);if(!m)return;resetModel();$('model-id').value=m.id;$('model-name').value=m.name;$('model-url').value=m.url;$('model-name-api').value=m.model;};
$('save-model').onclick=async()=>{if(busy)return;const button=$('save-model');button.disabled=true;try{const r=await api('/api/models/save',{id:$('model-id').value,name:$('model-name').value,url:$('model-url').value,model:$('model-name-api').value,key:$('model-key').value});$('model-key').value='';$('model-id').value=r.id;renderModels(r.models,r.id);$('model-status').textContent='已保存到本机（Windows 用户加密），重启后自动恢复；密钥不会回显。';$('config').textContent='模型已配置 · 本地研究原型 · 版本218';}catch(e){$('model-status').textContent=e.message;}finally{button.disabled=false;}};
$('delete-model').onclick=async()=>{if(busy)return;try{const r=await api('/api/models/delete',{id:$('model-select').value});renderModels(r.models);resetModel();$('model-status').textContent='已删除所选模型';}catch(e){$('model-status').textContent=e.message;}};
function text(tag,value){const node=document.createElement(tag);node.textContent=value;return node;}
async function constraints(){return {...await readConstraints(),max_replacements:Number($('limit').value),locked_cards:[...document.querySelectorAll('.lock:checked')].map(n=>n.value)};}
async function api(path,payload){const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const result=await response.json();if(!response.ok)throw Error(result.error||'请求未完成，请检查输入');return result;}
function invalidate(){$('import-refs').replaceChildren();proposal=null;imported=null;$('recommend').disabled=true;$('accept').disabled=true;$('reject').disabled=true;$('output').value='';$('deck').replaceChildren();$('insights').replaceChildren();$('advice').replaceChildren();$('changes').replaceChildren();$('status').textContent='输入已变化，请重新导入并校验';}
for(const id of ['code','limit','constraints'])$(id).addEventListener('input',invalidate);
$('goal').addEventListener('input',()=>{proposal=null;$('accept').disabled=true;$('reject').disabled=true;$('changes').replaceChildren();$('alternatives').replaceChildren();});
$('import').onclick=()=>guarded(async()=>{invalidate();const result=await api('/api/import',{code:$('code').value,mode:$('mode').value,goal:$('goal').value,constraints:await constraints()});imported=result;$('output').value=result.validation.valid?result.code:'';$('diagnosis').textContent=readableEvidence({validation:result.validation,diagnosis:result.diagnosis});for(const card of result.cards){const row=text('label','');row.className='card';const lock=document.createElement('input');lock.type='checkbox';lock.className='lock';lock.value=card.card_id;lock.onchange=()=>{proposal=null;$('accept').disabled=true;$('reject').disabled=true;$('changes').replaceChildren();$('alternatives').replaceChildren();};row.append(lock,text('strong',`${card.count} × ${card.name} · ${card.cost}费`),text('small',`${card.effect??'无提供效果文本'}`));$('deck').append(row);}renderInsights(result);$('status').textContent=result.validation.valid?'原卡组合法，可以生成方案':'校验未通过，请查看规则诊断';});
$('reject').onclick=()=>{if(!imported)return;$('output').value=imported.code;$('status').textContent='已拒绝，保留原卡组';proposal=null;$('accept').disabled=true;$('reject').disabled=true;};
$('copy').onclick=async()=>{try{if(!$('output').value)throw Error('尚无合法导出代码');await navigator.clipboard.writeText($('output').value);$('status').textContent='代码已复制';}catch(e){$('status').textContent=e.message;}};
fetch('/api/config').then(r=>r.json()).then(c=>{renderModels(c.models||[]);$('config').textContent=`官方卡池 ${c.game_version} · ${c.model_configured?'模型已配置':'请在模型设置中添加服务'}`;}).catch(e=>{$('config').textContent=e.message;});

async function guarded(action){
  if(busy)return;busy=true;
  const controls=[...document.querySelectorAll('input,textarea,select,button')],previous=controls.map(n=>n.disabled);
  controls.forEach(n=>n.disabled=true);
  try{await action();}catch(e){const page=typeof activePage==='function'?activePage():'import';const id=({build:'build-status',understanding:'understanding-status',learning:'learning-analysis-status',methods:'methods-status',settings:'model-status'})[page]||'status';$(id).textContent=e.message;}
  finally{busy=false;controls.forEach((n,i)=>n.disabled=previous[i]);$('import').disabled=false;$('recommend').disabled=!imported?.validation.valid;$('accept').disabled=proposal?.status!=='proposed';$('reject').disabled=proposal?.status!=='proposed';}
}
function renderAdvice(a){
  $('advice').replaceChildren();if(!a)return;$('advice').append(text('p',a.source));
  for(const [key,title] of [['opening','起手候选'],['play','打法提示']]){
    $('advice').append(text('h3',title));for(const c of a[key])$('advice').append(text('p',`${c.name}：${c.reason} 原文：${c.effect??'未提供'}`));
    if(!a[key].length)$('advice').append(text('p','当前没有符合低费单位筛选条件的卡，请结合真实牌效安排起手。'));
  }
}
function renderInsights(result){$('insights').replaceChildren();for(const issue of result.diagnosis.issues||[])$('insights').append(text('p',issue.message));renderAdvice(result.advice);}
function renderPlan(result){
 renderLearningRefs(result.learning_memory,"import-refs");


  $('changes').replaceChildren();$('alternatives').replaceChildren();$('status').textContent=result.message;
  $('trace').textContent=readableEvidence({status:result.status,model:result.model,proof:result.proof,attempts:result.attempts,validation:result.validation});
  renderValueReport($('changes'),result.value_report);
  for(const c of result.changes||[]){const row=text('div','');row.className='change';row.append(text('h3',`移除 ${c.count} × ${c.remove_card.name} → 加入 ${c.count} × ${c.add_card.name}`),text('p',c.reason),text('p',`真实效果：${c.add_card.effect??'未提供'}；${uiRarities[c.add_card.rarity]||'未标注稀有度'}`));$('changes').append(row);}
  if(result.deck_cards){
    const before=new Map(imported.cards.map(c=>[c.card_id,c])),after=new Map(result.deck_cards.map(c=>[c.card_id,c]));
    $('changes').append(text('h3','完整方案卡组'));
    for(const c of result.deck_cards)$('changes').append(text('p',`${c.count} × ${c.name} · ${c.cost}费`));
    $('changes').append(text('h3','相对原卡组的副本变化'));
    for(const id of new Set([...before.keys(),...after.keys()])){const delta=(after.get(id)?.count||0)-(before.get(id)?.count||0);if(delta)$('changes').append(text('p',`${delta>0?'加入':'移除'} ${Math.abs(delta)} × ${(after.get(id)||before.get(id)).name}`));}
  }
  if(result.validation)$('changes').append(text('p','缺卡及万能牌成本：'+readableEvidence({missing_cards:result.validation.metrics.missing_cards,wildcards_required:result.validation.metrics.wildcards_required})));
  if(result.goal_comparison){const c=result.goal_comparison;$('changes').append(text('p',`2费及以下卡：${c.before.early_count} → ${c.after.early_count}；平均部署费：${c.before.mean_cost?.toFixed(2)??'未知'} → ${c.after.mean_cost?.toFixed(2)??'未知'}。${c.scope}`));}
  if(result.candidate_reasons){const details=text('details','');details.append(text('summary','候选卡说明'));for(const c of result.candidate_reasons)details.append(text('p',`${c.name}：${c.reason} ${c.goal_match}。原文：${c.effect??'未提供'}`));$('changes').append(details);}
  renderAdvice(result.advice||imported.advice);
  if(result.alternatives){
    $('alternatives').append(text('h3','缺卡替代方案'),text('p',result.alternatives.message));
    for(const item of result.alternatives.items){
      $('alternatives').append(text('h4',`缺少 ${item.count} × ${item.missing_card.name}`));
      if(!item.options.length)$('alternatives').append(text('p','当前筛选未找到合法的自有替代；不代表全局无解。'));
      for(const option of item.options){
        const row=text('div','');row.className='alternative';row.append(text('p',`${option.replacement.name}：${option.reason}`),text('p',`${option.replacement.effect??'未提供效果'}。${option.scope}`));
        const button=text('button','选用此替代并审阅');
        button.onclick=()=>{if(busy)return;proposal={...result,...option,status:'proposed',message:'已选用合法自有替代，请审阅整个方案后接受',changes:[],alternatives:{items:[],message:'替代后显示完整卡组与全部差量；原模型理由不适用于新替代方案。'}};renderPlan(proposal);$('accept').disabled=false;$('reject').disabled=false;};
        row.append(button);$('alternatives').append(row);
      }
    }
  }
}
$('recommend').onclick=()=>guarded(async()=>{
  clearProposal();$('status').textContent='AI 正在生成并校验，最多3次尝试…';
  proposal=await api('/api/recommend',{code:imported.code,mode:$('mode').value,goal:$('goal').value,constraints:await constraints(),model_id:$('model-select').value});renderPlan(proposal);
});
$('accept').onclick=()=>guarded(async()=>{
  if(proposal?.status!=='proposed')return;
  const exported=await api('/api/export',{game_version:uiCatalog.game_version,mode:$('mode').value,deck:proposal.deck,original_deck:imported.deck,constraints:await constraints()});
  $('output').value=exported.code;$('status').textContent='已接受并重新校验方案，导出代码已更新';proposal.status='accepted';
});

async function checkedCollection(){
 const raw=$('collection-editor').value.trim();let value;
 if(raw.startsWith('{'))value=JSON.parse(raw);
 else value={schema_version:1,game_version:uiCatalog.game_version,inventory_policy:$('collection-policy').value,inventory:await readNatural('inventory','collection-editor'),inventory_complete:$('collection-complete').checked,wildcards:readBudgets()};
 if(value.inventory_policy==='owned_only')value.wildcards={};
 return (await api('/api/collection/validate',{collection:value})).collection;
}
$('collection-file').onchange=async()=>{try{const file=$('collection-file').files[0];if(!file)return;if(file.size>190000)throw Error('收藏文件过大');const r=await api('/api/collection/validate',{collection:JSON.parse(await file.text())});fillCollection(r.collection);$('collection-result').textContent='';$('collection-status').textContent='备份已载入，可修改卡名与数量后应用';}catch(e){$('collection-status').textContent=e.message;}finally{$('collection-file').value='';}};
$('collection-editor').oninput=()=>{$('collection-result').textContent='';$('collection-status').textContent='有未应用修改，请重新应用收藏';};
$('collection-apply').onclick=async()=>{if(busy)return;try{const c=await checkedCollection();appliedCollection=c;invalidate();clearBuild();$('collection-status').textContent='收藏已应用，请重新导入卡组校验';}catch(e){$('collection-status').textContent=e.message;}};
$('collection-download').onclick=async()=>{if(busy)return;try{const c=await checkedCollection();const url=URL.createObjectURL(new Blob([JSON.stringify(c,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='kards-collection-v218.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);$('collection-status').textContent='已下载收藏备份；下次选择文件即可恢复';}catch(e){$('collection-status').textContent=e.message;}};
$('collection-report').onclick=async()=>{if(busy)return;try{if(!$('collection-code').value.trim())throw Error('请在本页粘贴要检查成本的卡组代码');const d=await api('/api/import',{code:$('collection-code').value,mode:$('mode').value,constraints:{inventory_policy:'ignore'}});if(!d.validation.valid)throw Error('本页卡组未通过规则校验');const c=await checkedCollection();const r=await api('/api/collection/report',{collection:c,deck:d.deck});$('collection-result').textContent=readableEvidence(r);$('collection-status').textContent='已知缺卡和拥有数量未知分别列出，未知成本不会补零';}catch(e){$('collection-status').textContent=e.message;}};
fetch('/api/collection/costs').then(r=>r.json()).then(c=>{$('collection-costs').textContent='合成成本（每张所需万能牌）：'+Object.entries(c.by_rarity).map(([r,n])=>(uiRarities[r]||r)+' '+(n??'未知')+'张').join('；');}).catch(e=>{$('collection-status').textContent=e.message;});

(function(){
  const $=id=>document.getElementById(id);
  async function post(path,payload){
    const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    return r.json();
  }
  function bind(){
    const sim=$('deck-sim-btn'), ctx=$('deck-context-btn');
    if(!sim||!ctx) return;
    sim.addEventListener('click',async()=>{
      const status=$('evidence-status'); status.textContent='正在运行模拟…';
      try{
        const seeds=($('evidence-seeds').value||'1').split(',').map(x=>parseInt(x,10)).filter(x=>Number.isInteger(x)).slice(0,3);
        const data=await post('/api/deck-sim',{code:$('evidence-code').value,mode:$('evidence-mode').value,seeds:seeds.length?seeds:[1]});
        $('sim-output').textContent=JSON.stringify(data,null,2);
        status.textContent=data.error?('失败：'+data.error):('完成：'+JSON.stringify(data.summary||{}));
      }catch(e){status.textContent='请求失败：'+e;}
    });
    ctx.addEventListener('click',async()=>{
      const status=$('evidence-status'); status.textContent='正在查询能力库…';
      try{
        const data=await post('/api/deck-context',{code:$('evidence-code').value,mode:$('evidence-mode').value,question:$('evidence-question').value});
        $('ctx-output').textContent=JSON.stringify(data,null,2);
        status.textContent=data.error?('失败：'+data.error):('完成：组合='+(data.combos||[]).join('、')+'；证据等级='+(data.evidence_grade||'无'));
      }catch(e){status.textContent='请求失败：'+e;}
    });
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',bind); else bind();
})();
