const feedbackSection=document.getElementById('feedback-section');
const feedbackCase=document.getElementById('feedback-case');
const feedbackStatus=document.getElementById('feedback-status');
let feedbackReports=[];
async function feedbackJson(url,options){
  const response=await fetch(url,options);const result=await response.json();
  if(!response.ok||result.error)throw Error(result.error||`HTTP ${response.status}`);
  return result;
}
async function refreshFeedback(){
  const cases=await feedbackJson('/api/learning/cases');
  const prior=feedbackCase.value;feedbackCase.replaceChildren();
  const blank=document.createElement('option');blank.value='';blank.textContent='选择已保存的学习案例';feedbackCase.append(blank);
  for(const row of cases.cases){
    const option=document.createElement('option');option.value=row.id;option.dataset.revision=row.revision;
    option.textContent=`${row.name} · 修订 ${row.revision} · 版本 ${row.game_version}`;feedbackCase.append(option);
  }
  feedbackCase.value=prior;
  const result=await feedbackJson('/api/feedback/list');
  feedbackReports=result.reports;
  const output=document.getElementById('feedback-list');output.replaceChildren();
  for(const row of result.reports.slice(-20).reverse()){
    const line=document.createElement('p');
    const latest=cases.cases.find(item=>item.id===row.case_id)?.revision;
    const followup=latest>row.case_revision?` · 后续案例修订 ${latest}`:'';
    line.textContent=`${row.played_at} · ${row.outcome} · 案例 ${row.case_id.slice(0,8)} / 修订 ${row.case_revision}${followup} · ${row.opponent||'对手未填'} · ${row.notes||'无补充'}`;
    output.append(line);
  }
  if(!result.reports.length){const line=document.createElement('p');line.textContent='尚无用户报告的对局。';output.append(line);}
  feedbackStatus.textContent=`已记录 ${result.reports.length} 场（胜 ${result.counts.win}、负 ${result.counts.loss}、平 ${result.counts.draw}）。这些是用户报告，不据此推算胜率。`;
}
document.getElementById('feedback-refresh').onclick=()=>refreshFeedback().catch(e=>feedbackStatus.textContent=e.message);
document.getElementById('feedback-to-case').onclick=async()=>{
  try{
    const selected=feedbackCase.selectedOptions[0];if(!selected?.value)throw Error('先选择已保存的学习案例');
    const report=feedbackReports.filter(row=>row.case_id===selected.value).at(-1);
    if(!report)throw Error('该案例还没有实战反馈');
    const result=await feedbackJson('/api/learning/get',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:selected.value})});
    renderLearningCase(result.case);
    const field=document.getElementById('learning-corrections');
    const note=`[实战反馈 ${report.id}] ${report.played_at} ${report.outcome}：${report.notes||report.opponent||'未写经过'}`;
    if(!field.value.includes(report.id))field.value=(field.value?field.value+'\n':'')+note;
    document.getElementById('learning-status').textContent='已把反馈带入案例草稿；请审阅并保存为新修订，尚未自动认定改进有效。';
    document.getElementById('learning-section').scrollIntoView();
  }catch(e){feedbackStatus.textContent=e.message;}
};
document.getElementById('feedback-save').onclick=async()=>{
  try{
    const selected=feedbackCase.selectedOptions[0];if(!selected?.value)throw Error('先选择已保存的学习案例');
    const payload={case_id:selected.value,expected_revision:Number(selected.dataset.revision),
      played_at:document.getElementById('feedback-date').value,
      outcome:document.getElementById('feedback-outcome').value,
      opponent:document.getElementById('feedback-opponent').value,
      notes:document.getElementById('feedback-notes').value,
      match_ref:document.getElementById('feedback-match').value};
    const result=await feedbackJson('/api/feedback/record',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    feedbackStatus.textContent=`已记录对局 ${result.report.id.slice(0,8)}，绑定案例修订与卡组哈希；尚未验证实战质量。`;
    await refreshFeedback();
  }catch(e){feedbackStatus.textContent='记录失败：'+e.message;}
};
refreshFeedback().catch(e=>feedbackStatus.textContent='反馈读取失败：'+e.message);
