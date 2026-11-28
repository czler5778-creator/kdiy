let learningSeed=null,learningEdit={caseId:null,revision:null,analysisId:null,version:null,release:null};
function clearLearningAnalysis(){learningSeed=null;$('learning-refs').replaceChildren(text('p','输入或模型已变化，重新分析后展示本次引用。'));}
function rememberLearningAnalysis(result){learningSeed=result.learning_seed||null;}
function renderLearningRefs(memory,id="learning-refs"){
  const root=$(id);root.replaceChildren();
  if(!memory){root.append(text('p','当前结果没有学习检索记录'));return;}
  root.append(text('p',memory.policy));
  if(!memory.cases.length)root.append(text('p','没有命中相关启用案例；按官方牌效与当前输入分析。'));
  for(const c of memory.cases){const d=text('details','');d.append(text('summary',`${c.name} · 修订 ${c.revision} · ${c.id}`),text('p',c.strategy.summary),text('p','你的修正：'+(c.strategy.corrections||'未填写')),text('p',`共享 ${c.overlap_unique_cards} 种牌。${c.applicability}`));root.append(d);}
  root.append(text('h4','本次环境参考'));
  if(!memory.environment_observations.length)root.append(text('p','没有符合日期、版本和模式条件的环境观察，当前环境保持未知。'));
  for(const e of memory.environment_observations)root.append(text('p',`${e.name}／修订 ${e.revision}：${e.assessment}；观察 ${e.as_of}，参考截止 ${e.effective_until}；范围 ${e.scope||'未填写'}；来源 ${e.source||'未填写'}；样本 ${e.sample_size??'未知'}。${e.evidence}`));
  root.append(text('small',memory.environment_policy));
  const excluded=Object.entries(memory.excluded).filter(([k,n])=>n);if(excluded.length)root.append(text('p','未使用：'+excluded.map(([k,n])=>`${({inactive:'已停用',version_or_mode:'版本／模式不匹配',old_environment:'环境已过期',unknown_environment_date:'环境日期未知',future_environment:'环境日期在未来',context_budget:'上下文容量限制'})[k]} ${n}`).join('；')));
}
function fillLearning(d){
  $('learning-editor').hidden=false;
  $('learning-name').value=d.name;$('learning-code').value=d.code;$('learning-mode').value=d.mode;$('learning-goal').value=d.goal;
  const map={summary:'summary',resource:'resource_plan',win:'win_condition',opening:'opening',pitfalls:'pitfalls',corrections:'corrections'};
  for(const [id,key] of Object.entries(map))$('learning-'+id).value=d.strategy[key]||'';
  $('learning-axes').value=axesText(d.strategy.axes||[]);
  for(const [id,key] of Object.entries({date:'as_of',until:'valid_until',scope:'scope',assessment:'assessment',source:'source',samples:'sample_size'}))$('learning-env-'+id).value=d.environment[key]??'';
}
function renderLearningCase(c){
  const r=c.revisions.at(-1);learningEdit={caseId:c.id,revision:r.revision,analysisId:null,version:r.draft.game_version,release:r.draft.release_id};
  fillLearning(r.draft);$('learning-active').checked=r.active;
  $('learning-history').textContent=learningHistoryText(c);$('learning-status').textContent=`正在编辑 ${r.draft.name} · 修订 ${r.revision} · ${r.active?'已启用':'已停用'}；原分析及全部修订保留。`;
}
async function refreshLearningList(selectId){
  const r=await (await fetch('/api/learning/cases')).json();if(r.error)throw Error(r.error);
  const selected=selectId||$('learning-case').value;const list=$('learning-case');list.replaceChildren();const blank=text('option','选择案例');blank.value='';list.append(blank);
  for(const c of r.cases){const o=text('option',`${c.name} · 修订${c.revision} · ${c.active?'启用':'停用'} · 版本${c.game_version}`);o.value=c.id;list.append(o);}list.value=selected;
  return r;
}
function createLearningDraft(source=learningSeed){
  if(!source){$('learning-status').textContent='先在本页分析卡组；也可直接新建人工案例。';return;}
  const seed=structuredClone(source);learningEdit={caseId:null,revision:null,analysisId:seed.analysis_id,version:null,release:null};
  fillLearning({...seed.draft,name:seed.draft.name||'新构筑学习案例'});$('learning-case').value='';$('learning-active').checked=true;
  $('learning-history').textContent='原分析：'+(seed.kind==='ai_analysis'?'AI分析':'本地分析')+'\n分析时间：'+seed.captured_at+'\n原卡组代码：'+seed.draft.code;
  $('learning-status').textContent=(seed.kind==='ai_analysis'?'已载入AI分析':'已载入本地分析')+'；请修改思路、建议及环境判断，再保存并学习。';
}
$('learning-draft').onclick=()=>{if(!busy)createLearningDraft();};
$('learning-copy-analysis').onclick=()=>{if(busy)return;if(!understandingSeed){$('learning-status').textContent='理解页尚无可复制的分析；可以直接在本页分析或新建人工案例。';return;}createLearningDraft(understandingSeed);};
$('learning-load').onclick=()=>guarded(async()=>{try{const id=$('learning-case').value;if(!id)throw Error('请选择已保存案例');const r=await api('/api/learning/get',{id});renderLearningCase(r.case);}catch(e){$('learning-status').textContent=e.message;}});
$('learning-list-refresh').onclick=()=>guarded(async()=>{try{const r=await refreshLearningList();$('learning-status').textContent=`案例库已刷新：${r.cases.length}例。当前编辑草稿保持。`;}catch(e){$('learning-status').textContent=e.message;}});
$('learning-save').onclick=()=>guarded(async()=>{try{
  if(($('learning-case').value||null)!==learningEdit.caseId)throw Error('所选案例尚未载入，请先载入再编辑；当前草稿保持');
  const strategy={};for(const [id,key] of Object.entries({summary:'summary',resource:'resource_plan',win:'win_condition',opening:'opening',pitfalls:'pitfalls',corrections:'corrections'}))strategy[key]=$('learning-'+id).value;
  strategy.axes=await readNatural('axes','learning-axes');
  const sample=$('learning-env-samples').value;if(sample!==''&&!/^\d+$/.test(sample))throw Error('样本量须为非负整数或留空');
  const draft={name:$('learning-name').value,code:$('learning-code').value,mode:$('learning-mode').value,goal:$('learning-goal').value,strategy,
    environment:{as_of:$('learning-env-date').value||null,valid_until:$('learning-env-until').value||null,scope:$('learning-env-scope').value,
      assessment:$('learning-env-assessment').value,source:$('learning-env-source').value,sample_size:sample===''?null:Number(sample)}};
  if(learningEdit.version!==null){draft.game_version=learningEdit.version;draft.release_id=learningEdit.release;}
  const payload={draft,active:$('learning-active').checked};if(learningEdit.caseId){payload.case_id=learningEdit.caseId;payload.expected_revision=learningEdit.revision;}
  if(learningEdit.analysisId)payload.analysis_id=learningEdit.analysisId;
  const r=await api('/api/learning/save',payload);renderLearningCase(r.case);await refreshLearningList(r.case.id);
  $('learning-status').textContent=`已保存并学习：${r.case.revisions.at(-1).draft.name} · 修订${r.case.revisions.length}。后续请求会按版本、模式与相关性检索，停用时保留历史。`;
}catch(e){$('learning-status').textContent='保存未完成：'+e.message;}});
$('learning-export').onclick=()=>guarded(async()=>{try{
  const r=await (await fetch('/api/learning/export')).json();if(r.error)throw Error(r.error);
  const url=URL.createObjectURL(new Blob([JSON.stringify(r.package,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='kards-learning-cases.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);$('learning-status').textContent='已导出案例库及全部修订，模型密钥不在案例文件中。';
}catch(e){$('learning-status').textContent=e.message;}});
$('learning-import').onchange=()=>guarded(async()=>{try{
  const file=$('learning-import').files[0];if(!file)return;if(file.size>16*1024*1024)throw Error('学习文件超过16MB');
  $('learning-status').textContent='正在校验并合并学习案例…';
  const r=await api('/api/learning/import',{package:JSON.parse(await file.text())});await refreshLearningList();$('learning-status').textContent=`已导入 ${r.added} 例，跳过 ${r.skipped} 例；原分析为导入文件声明，环境判断仍为用户观察。当前编辑草稿保持。`;
}catch(e){$('learning-status').textContent='导入未完成：'+e.message;}finally{$('learning-import').value='';}});
for(const el of $('learning-editor').querySelectorAll('input:not([type=file]),textarea,select'))el.addEventListener('input',()=>{$('learning-status').textContent='有未保存修改；后续检索继续使用上次已保存修订。';});
refreshLearningList().catch(e=>{$('learning-status').textContent='案例库读取未完成：'+e.message;});

async function analyzeLearning(ai){return guarded(async()=>{try{
  clearLearningAnalysis();$('learning-analysis-content').replaceChildren();$('learning-analysis-status').textContent='正在分析本页卡组…';
  const code=$('learning-input-code').value;if(!code.trim())throw Error('请在本页填写官方卡组代码');
  const r=await api(ai?'/api/understand-ai':'/api/understand',{code,goal:$('learning-input-goal').value,mode:$('mode').value,model_id:$('model-select').value});
  rememberLearningAnalysis(r);renderUnderstanding(r,'本页学习卡组','learning-analysis');renderLearningRefs(r.learning_memory);createLearningDraft();
}catch(e){$('learning-analysis-status').textContent='分析未完成：'+e.message;}});}
$('learning-analyze').onclick=()=>analyzeLearning(false);
$('learning-analyze-ai').onclick=()=>analyzeLearning(true);
$('learning-new').onclick=()=>{if(busy)return;learningEdit={caseId:null,revision:null,analysisId:null,version:null,release:null};
 fillLearning({name:'新构筑学习案例',code:$('learning-input-code').value,mode:$('mode').value,goal:$('learning-input-goal').value,strategy:{},environment:{}});
 $('learning-case').value='';$('learning-active').checked=true;$('learning-history').textContent='人工案例：没有附带AI原分析';$('learning-status').textContent='请填写思路与建议，保存为人工学习案例。';};
for(const id of ['learning-input-code','learning-input-goal'])$(id).addEventListener('input',()=>{clearLearningAnalysis();$('learning-analysis-content').replaceChildren();$('learning-analysis-status').textContent='本页输入已变化，请重新分析；编辑草稿保留。';});
