// 纠错与规则：卡牌平台记录 → 协作平台登记 → AI 作为已核实知识收到。
let correctionVocabulary=null;
function correctionPayload(){
  const cards=$('correction-cards').value.split(/[,，\s]+/).filter(Boolean);
  const keywords=$('correction-keywords').value.split(/[,，\s]+/).filter(Boolean);
  const matcher={};
  if(cards.length)matcher.card_ids=cards;
  if($('correction-effect').value.trim())matcher.effect_contains=$('correction-effect').value.trim();
  if($('correction-axis').value.trim())matcher.axis_id=$('correction-axis').value.trim();
  if(keywords.length)matcher.route_keywords=keywords;
  const kind=$('correction-kind').value;
  const verdict=kind==='uncertainty_route'?{destination:$('correction-destination').value}
    :kind==='axis_note'?{axis:$('correction-axis').value.trim()||'removal',note:$('correction-title').value}
    :{role:$('correction-role').value};
  return {kind,title:$('correction-title').value,body:$('correction-body').value,
    finding:$('correction-finding').value,scope:'global',source:'所有者',matcher,verdict};
}
function renderCorrections(body){
  const chain=$('corrections-chain');
  if(body.chain){
    chain.textContent=`链路：${body.chain.card_platform.name}（${body.chain.card_platform.role}）→ `
      +`${body.chain.collaboration_platform.name}（${body.chain.collaboration_platform.role}，${body.chain.collaboration_platform.url}）→ `
      +`AI（${body.chain.ai.role}）`;
  }
  const root=$('corrections-list');root.replaceChildren();
  const rows=body.corrections||[];
  if(!rows.length){root.append(text('p','还没有纠错记录。'));return;}
  for(const row of rows){
    const item=text('article','');item.className='understanding-axis';
    item.append(text('h4',`${row.title}${row.active?'':'（已停用）'}`),
      text('p',`类型：${row.kind}｜修订 ${row.revision}｜来源 ${row.source}｜核实结论 ${row.finding}`),
      text('p',`生效范围：${JSON.stringify(row.matcher)} → ${JSON.stringify(row.verdict)}`),
      text('p',`协作平台工作项：${row.work_item||'尚未登记'}`));
    if(row.body)item.append(text('small',row.body));
    if(row.active){
      const off=text('button','停用这条');
      off.onclick=async()=>{try{const r=await api('/api/corrections/disable',{id:row.id,expected_revision:row.revision});renderCorrections(r);$('correction-status').textContent='已停用；程序不再应用这条判定';}catch(e){$('correction-status').textContent=e.message;}};
      item.append(off);
    }
    root.append(item);
  }
}
async function refreshCorrections(){
  try{const r=await fetch('/api/corrections').then(x=>x.json());correctionVocabulary=r.vocabulary;renderCorrections(r);}
  catch(e){$('corrections-chain').textContent='纠错库读取失败：'+e.message;}
}
$('correction-save').onclick=async()=>{
  try{
    const r=await api('/api/corrections/save',correctionPayload());
    renderCorrections(r);
    $('correction-status').textContent='已记录（修订 '+r.saved.revision+'）。重新分析卡组即按你的判定执行；需要跟踪时再点「登记到协作平台」。';
  }catch(e){$('correction-status').textContent=e.message;}
};
$('correction-register').onclick=async()=>{
  try{
    const r=await api('/api/corrections/register',{});
    renderCorrections(r);
    $('correction-status').textContent=r.result==='REGISTERED'
      ?('已在协作平台登记：'+r.created.join('、'))
      :(r.result==='ALREADY_REGISTERED'?'所有启用的纠错都已登记工作项'
        :('未登记：'+r.result+'（'+(r.detail&&(r.detail.error||r.detail.stage||JSON.stringify(r.detail))||'')+'）——纠错本身已在程序内生效'));
  }catch(e){$('correction-status').textContent=e.message;}
};
$('correction-kind').onchange=()=>{
  const kind=$('correction-kind').value;
  $('correction-axis').closest('label').hidden=kind!=='axis_note';
  $('correction-keywords').closest('label').hidden=kind!=='uncertainty_route';
  $('correction-role').closest('label').hidden=kind!=='card_role';
  $('correction-destination').closest('label').hidden=kind!=='uncertainty_route';
  $('correction-cards').closest('label').hidden=kind==='uncertainty_route';
  $('correction-effect').closest('label').hidden=kind==='uncertainty_route';
};
$('correction-kind').onchange();
refreshCorrections();
