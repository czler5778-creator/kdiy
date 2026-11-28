const methodNations={Germany:'德国',Soviet:'苏联',Britain:'英国',Japan:'日本',USA:'美国',France:'法国',Italy:'意大利',Poland:'波兰',Finland:'芬兰',Anzac:'澳新军团'};
const methodTypes={infantry:'步兵',tank:'坦克',artillery:'炮兵',fighter:'战斗机',bomber:'轰炸机',order:'指令',countermeasure:'反制'};
function clearMethods(message='输入已变化，请重新审查所选卡组'){
  $('methods-content').replaceChildren();$('methods-status').textContent=message;
}
function renderMethods(r,label){
  const root=$('methods-content');root.replaceChildren();
  if(!r){clearMethods('所选结果没有结构审查记录');return;}
  renderValueReport(root,r.value_report);
  $('methods-status').textContent='已审查：'+label+' · 官方版本 '+r.provenance.game_version;
  root.append(text('p',r.scope),text('h3','主国思路与盟国职责'),text('p',r.goal||'未填写本轮目标'));
  if(r.owner_plan)root.append(text('p','已有组卡思路：'+r.owner_plan.description),text('p','资源路径：'+r.owner_plan.resource_plan),text('p','保留判断：'+r.owner_plan.avoid),text('small',r.owner_plan.basis));
  root.append(text('p',`主国 ${methodNations[r.national_plan.main]||r.national_plan.main}；盟国 ${methodNations[r.national_plan.ally]||r.national_plan.ally||'无盟国'}。${r.national_plan.note}`));
  const allyRoles=Object.entries(r.national_plan.ally_role_copies).filter(([key,n])=>n).map(([key,n])=>`${r.role_labels[key]}候选 ${n}张`).join('；');
  if(allyRoles)root.append(text('p','盟国实际补缺：'+allyRoles));
  root.append(text('h3','主轴／辅助轴与发力条件'));
  if(!r.axes.length)root.append(text('p','未识别成对轴；请明确独立交换或尚未识别的协同路径。'));
  for(const a of r.axes){const section=text('details','');section.className='understanding-axis';section.append(text('summary',`${a.name} · 来源 ${a.source_copies}张／收益 ${a.payoff_copies}张`),text('p',a.priority),text('p',a.conditions),text('p',`组件部署费 ${a.deployment_range.join('–')}；行动费 ${a.operation_range?.join('–')??'非单位或未知'}。${a.timing}`),text('p',a.status));for(const pair of a.relations||[])section.append(text('p',`配对依据：${pair.source} → ${pair.payoff}。${pair.reason}；${pair.conditions}；${pair.basis}`));for(const e of a.evidence)section.append(text('p',`${e.count} × ${e.name}：${e.effect||'无文本'}；部署 ${e.cost}，行动 ${e.operation_cost??'不适用'}`));for(const f of a.field_dependencies)section.append(text('p','场位前提：'+f.requirement+'。原文：'+f.effect));root.append(section);}
  const shared=text('details','');shared.append(text('summary','轴之间的共享组件与兼容性'));for(const c of r.compatibility)shared.append(text('p',`${c.left} × ${c.right}：${c.shared_cards.join('、')}。${c.judgement}`));if(!r.compatibility.length)shared.append(text('p','未识别共享组件；独立轴仍可能争用资源或相互补缺。'));root.append(shared);
  root.append(text('h3','骨架、资源与终结候选'),text('p','部署费分布：'+Object.entries(r.metrics.curve).map(([k,n])=>`${k}费 ${n}张`).join('；')),text('p','单位/指令等副本：'+Object.entries(r.metrics.type_counts).map(([k,n])=>`${methodTypes[k]||k} ${n}张`).join('；')+'；不含总部。比例不作为合法性门槛。'),text('p',r.resource_note));
  for(const [key,values] of Object.entries(r.roles)){const d=text('details','');d.append(text('summary',`${r.role_labels[key]}候选：${values.reduce((n,c)=>n+c.count,0)}张`));for(const c of values)d.append(text('p',`${c.count} × ${c.name}：${c.basis.join('；')}。原文：${c.effect||'无文本'}`));if(!values.length)d.append(text('p','未匹配不等于没有此能力；间接组件和效果主体仍须核对。'));root.append(d);}
  root.append(text('h3','有条件的起手与非理想局面'));
  for(const c of r.opening)root.append(text('p',`${c.name}：部署 ${c.cost}／行动 ${c.operation_cost??'不适用'}。${c.condition}`));
  for(const s of r.scenarios){const d=text('details','');d.append(text('summary',s.name+' → '+s.stage_name),text('p',s.condition+'。'+s.action),text('p',s.status));for(const a of s.axes)d.append(text('p',`${a.id}：来源 ${a.sources.join('、')}，收益 ${a.payoffs.join('、')}。${a.conditions}`));root.append(d);}
  root.append(text('h3','缺口与返回前层调整'));
  if(!r.issues.length)root.append(text('p','本轮没有触发预设结构提示；仍不表示策略或完整规则已经通过。'));
  for(const i of r.issues)root.append(text('p',`${i.gap} → 返回第${i.return_stage}层「${i.stage_name}」：${i.action}`));
  if(r.resource_check){const check=r.resource_check;root.append(text('h3','给定上手与费用的核算'),text('p',check.scope));for(const t of check.trace)root.append(text('p',`${t.step} · ${t.name} ${t.kind==='deploy'?'部署':'行动'}：预算 ${t.before_budget} → ${t.after_budget}；${t.gap||t.status}。${t.unknown_conditions}`));for(const t of check.retrieval)root.append(text('p','剩余最低费指令候选：'+(t.candidates.map(c=>`${c.card_id} × ${c.remaining}`).join('；')||'无')+'；唯一候选 '+(t.guaranteed_target||'未确定')+'。'+t.scope));}
  if(r.iteration?.card_changes?.length)root.append(text('p','实际副本调整：'+r.iteration.card_changes.map(c=>`${c.card_id} ${c.before} → ${c.after}`).join('；')));
  if(r.iteration)root.append(text('p','调整复测：减少的提示 '+(r.iteration.removed_flags.join('、')||'无')+'；新增提示 '+(r.iteration.new_flags.join('、')||'无')+'。'+r.iteration.status));
  root.append(text('p','环境与策略质量：未验证；没有本轮实时环境证据或胜率。'));
  const raw=text('details','');raw.append(text('summary','完整审查依据与前后记录'),text('pre',readableEvidence(r)));root.append(raw);
}
let methodHistory={};
$('methods-copy-source').onclick=()=>copyPageSource('methods');
$('methods-refresh').onclick=()=>guarded(async()=>{
  const code=$('methods-code').value;
  if(!code){clearMethods('请在本页粘贴要复测的卡组代码');return;}
  clearMethods('正在审查轴、资源与结构…');
  try{const payload={code,mode:$('mode').value,goal:$('methods-goal').value,constraints:await readConstraints('methods-constraints')};
  delete payload.constraints.locked_cards;delete payload.constraints.max_replacements;

  if($('methods-resource').value.trim())payload.resource_state=await readNatural('resource','methods-resource');
  const historyKey=payload.mode;
  if(methodHistory[historyKey])payload.before_code=methodHistory[historyKey];
  const r=await api('/api/deck-review',payload);methodHistory[historyKey]=code;renderMethods(r,'本页卡组');}catch(e){clearMethods(e.message);}
});
for(const id of ['methods-resource','methods-code','methods-goal','methods-constraints'])$(id).addEventListener('input',()=>clearMethods());
