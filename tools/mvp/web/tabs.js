// Independent routes and page inputs; shared header remembers per-page preferences.
(() => {
 const nav=document.querySelector('.task-nav');
 const definitions=[
  ['import','导入与换卡','import-section',['import-section','deck-section','review-section','advice-section','export-section']],
  ['build','从零构筑','build-section',['build-section']],
  ['understanding','理解卡组','understanding-section',['understanding-section']],
  ['learning','我的学习案例','learning-section',['learning-section']],
  ['methods','结构复测','methods-section',['methods-section']],
  ['settings','设置与收藏','settings-section',['model-section','collection-section','card-search-section']]
 ];
 const shared=document.createElement('div');shared.className='shared-controls';shared.setAttribute('aria-label','当前页模式与模型');
 for(const id of ['mode','model-select'])shared.append(document.getElementById(id).closest('label'));
 nav.before(shared);nav.setAttribute('role','tablist');nav.setAttribute('aria-label','工作台分页');nav.replaceChildren();
 const tabs=[],panels=[];let current=null;window.pagePreferences={};
 window.activePage=()=>current||'import';
 for(const [key,title,hash,ids] of definitions){
  const tab=document.createElement('a');tab.id='tab-'+key;tab.href=key==='import'?'/':'/'+key;tab.textContent=title;tab.setAttribute('role','tab');tab.setAttribute('aria-controls','page-'+key);
  const panel=document.createElement('div');panel.id='page-'+key;panel.className='task-page';panel.setAttribute('role','tabpanel');panel.setAttribute('aria-labelledby',tab.id);panel.tabIndex=0;
  for(const id of ids)panel.append(document.getElementById(id));
  document.querySelector('main').insertBefore(panel,document.querySelector('footer'));nav.append(tab);tabs.push(tab);panels.push(panel);
  tab.addEventListener('click',event=>{event.preventDefault();select(key,true);});
 }
 function select(key,write=false){
  const index=definitions.findIndex(d=>d[0]===key),target=index<0?0:index;
  const next=definitions[target][0];
  if(current!==next){if(current)pagePreferences[current]={mode:$('mode').value,model:$('model-select').value};const pref=pagePreferences[next];$('mode').value=pref?.mode||'standard';if(pref&&[...$('model-select').options].some(o=>o.value===pref.model))$('model-select').value=pref.model;else if(models.length)$('model-select').value=models[0].id;current=next;}
  const titles={import:'导入并修改你的卡组',build:'从零构筑一套卡组',understanding:'理解你的卡组',learning:'学习你的构筑思路',methods:'复测卡组结构',settings:'模型设置与我的收藏'};document.querySelector('h1').textContent=titles[next];document.title=titles[next]+' · KARDS 构筑助手';
  for(let i=0;i<tabs.length;i++){const active=i===target;tabs[i].setAttribute('aria-selected',String(active));tabs[i].tabIndex=active?0:-1;panels[i].hidden=!active;}
  if(write){const url=target===0?'/':'/'+definitions[target][0];if(location.pathname+location.hash!==url)history.pushState(null,'',url);window.scrollTo({top:0,behavior:'instant'});tabs[target].scrollIntoView({block:'nearest',inline:'nearest',behavior:'instant'});}
 }
 function fromHash(){const hash=location.hash.slice(1),path=location.pathname.slice(1);const d=hash?definitions.find(d=>d[2]===hash||d[3].includes(hash)):definitions.find(d=>d[0]===path);select(d?.[0]||'import');}
 nav.addEventListener('keydown',event=>{
  const index=tabs.indexOf(event.target);if(index<0)return;
  let next;if(event.key==='ArrowRight')next=(index+1)%tabs.length;else if(event.key==='ArrowLeft')next=(index+tabs.length-1)%tabs.length;else if(event.key==='Home')next=0;else if(event.key==='End')next=tabs.length-1;else if(event.key===' '){event.preventDefault();select(definitions[index][0],true);return;}else return;
  event.preventDefault();select(definitions[next][0],true);tabs[next].focus();
 });
 window.addEventListener('popstate',fromHash);window.addEventListener('hashchange',fromHash);fromHash();document.body.classList.add('tabs-ready');
})();

function invalidateActivePage(){
 const page=activePage();if(page==='import')clearProposal();else if(page==='build')clearBuild();else if(page==='understanding')clearUnderstanding();else if(page==='methods')clearMethods();else if(page==='learning'){clearLearningAnalysis();$('learning-analysis-content').replaceChildren();$('learning-analysis-status').textContent='当前页模式或模型已变化，请重新分析；编辑草稿保留。';}
}
$('mode').addEventListener('input',()=>{if(activePage()==='import')invalidate();else invalidateActivePage();});
function copyPageSource(target){
 const source=$(target+'-source').value;
 const code=source==='proposal'?proposal?.code:source==='build'?$('build-output').value:$('code').value;
 if(!code){$(target+'-status').textContent='所选来源还没有卡组，请直接在本页粘贴代码。';return;}
 $(target+'-code').value=code;$(target+'-goal').value=source==='build'?$('build-goal').value:$('goal').value;
 const owner=source==='build'?'build':'import';$('mode').value=pagePreferences[owner]?.mode||'standard';
 if(target==='understanding')clearUnderstanding('已复制到本页，点击分析；来源页之后的修改不会同步。');else{methodHistory={};clearMethods('已复制到本页，点击审查；来源页之后的修改不会同步。');}
}
