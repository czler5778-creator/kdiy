'use strict';
(() => {
  const $=id=>document.getElementById(id);
  const names={Germany:'德国',Britain:'英国',Soviet:'苏联',USA:'美国',Japan:'日本',France:'法国',Italy:'意大利',Poland:'波兰',Finland:'芬兰',Anzac:'ANZAC',Neutral:'中立'};
  const rarities={Standard:'普通',Limited:'限定',Special:'特殊',Elite:'精英'};
  const fieldNames={cost:'部署费',attack:'攻击',defense:'防御',operation_cost:'行动费'};
  const evidenceStates={documented:'已有来源定义',partial:'部分定义',card_text_only:'仅有卡文依据',owner_reported:'所有者报告',player_reported:'玩家报告'};
  let meta=null,last=null,revision=0,busy=false;
  function node(tag,value){const n=document.createElement(tag);n.textContent=value;return n;}
  function split(value){return value.split(/[,，\n]/).map(x=>x.trim()).filter(Boolean);}
  function draft(){return {schema_version:1,name:$('diy-name').value,nation:$('diy-nation').value,type:$('diy-type').value,rarity:$('diy-rarity').value,cost:number('diy-cost'),attack:number('diy-attack'),defense:number('diy-defense'),operation_cost:number('diy-operation'),keywords:split($('diy-keywords').value),effect:$('diy-effect').value,intent:$('diy-intent').value,positive_scenario:$('diy-positive').value,negative_scenario:$('diy-negative').value,mode:$('diy-mode').value,benchmark_ids:split($('diy-benchmarks').value),story:$('diy-story').value};}
  function number(id){return $(id).value===''?null:Number($(id).value);}
  function invalidate(){revision++;last=null;$('diy-result').replaceChildren(node('p','规格已变化，请重新评审。'));$('diy-status').textContent='尚未评审当前设计。';}
  function unitFields(){const unit=!['order','countermeasure'].includes($('diy-type').value);$('diy-unit').hidden=!unit;for(const id of ['diy-attack','diy-defense','diy-operation']){$(id).required=unit;$(id).disabled=!unit;}}
  function fill(c){
    const fields={name:'name',nation:'nation',type:'type',rarity:'rarity',cost:'cost',attack:'attack',defense:'defense',operation:'operation_cost',effect:'effect',intent:'intent',positive:'positive_scenario',negative:'negative_scenario',mode:'mode',story:'story'};
    for(const [suffix,key] of Object.entries(fields))$('diy-'+suffix).value=c[key]??'';
    $('diy-keywords').value=c.keywords.join('，');$('diy-benchmarks').value=c.benchmark_ids.join('，');unitFields();invalidate();
  }
  function render(r){const root=$('diy-result');root.replaceChildren(node('h3',r.review_status),node('p','字段检查：'+r.field_check+'。'+r.scope));
    if(r.missing.length)root.append(node('p','待补：'+r.missing.join('、')));
    root.append(node('p','稀有度携带上限参考：'+r.copy_limit+'；不是把设计加入游戏的许可。'));
    for(const warning of r.warnings)root.append(node('p','提示：'+warning));
    root.append(node('h3','官方卡对标'));
    for(const b of r.benchmarks){const c=b.card,a=document.createElement('article');a.append(node('h4',c.name+' · '+c.cost+'K'),node('p',(names[c.faction]||c.faction)+' / '+(meta.types[c.type]||c.type)+' / '+(rarities[c.rarity]||c.rarity)),node('p',c.attack==null?'非单位卡':`攻防 ${c.attack}/${c.defense} · 行动费 ${c.operation_cost??'未知'}`),node('p',c.effect||'无效果文本'),node('p',`同类型：${b.same_type?'是':'否'}；同费：${b.same_cost?'是':'否'}；同国：${b.same_nation?'是':'否'}`),node('p','设计与对标差值：'+Object.entries(b.difference).map(([key,value])=>`${fieldNames[key]} ${value>=0?'+':''}${value}`).join('；')),node('small','官方 cardId：'+c.card_id));root.append(a);}
    root.append(node('h3','机制依据与未定边界'));
    if(!r.mechanisms.length)root.append(node('p','未匹配机制条目；自定义效果需单独定义和核验。'));
    for(const m of r.mechanisms){const a=document.createElement('article');a.append(node('h4',m.name+' · '+(evidenceStates[m.status]||'待核对')),node('p',m.statement||'尚无定义'),node('p','边界：'+(m.limits||'未提供')));for(const s of m.sources){const p=node('p','来源 '+(s.title||s.source)+' · '+(s.anchor||'待核对'));if(s.card_effect)p.append(node('p','对标卡文：'+s.card_effect));if(s.url&&/^https?:\/\//.test(s.url)){const link=node('a',s.title||'来源页面');link.href=s.url;link.target='_blank';link.rel='noopener noreferrer';p.append(' ',link);}a.append(p);}root.append(a);}
    if(r.heuristic)root.append(node('h3','经验提示'),node('p',`${r.heuristic.formula} = ${r.heuristic.reference}；实际攻防合计 ${r.heuristic.actual_stats}`),node('p',r.heuristic.note));
    root.append(node('h3','正反场景'),node('p','理想发挥：'+(r.scenarios.positive||'待填写')),node('p','受针对：'+(r.scenarios.negative||'待填写')),node('p',r.scenarios.status));
    const d=document.createElement('details');d.append(node('summary','版本与完整评审记录'),node('pre',JSON.stringify(r,null,2)));root.append(d);
  }
  async function review(c){const response=await fetch('/api/diy/review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({draft:c})});const value=await response.json();if(!response.ok)throw Error(value.error||'评审失败');return value;}
  $('diy-form').addEventListener('input',()=>{unitFields();invalidate();});
  $('diy-form').addEventListener('submit',async e=>{e.preventDefault();if(busy||!meta)return;busy=true;$('diy-review').disabled=true;const rev=revision;$('diy-status').textContent='正在核对规格与官方对标…';try{const r=await review(draft());if(rev!==revision)return;last=r;render(r);$('diy-status').textContent='初步评审已生成；对局与平衡未验证。';}catch(error){if(rev===revision)$('diy-status').textContent=error.message;}finally{busy=false;$('diy-review').disabled=false;}});
  $('diy-example').addEventListener('click',()=>fill({schema_version:1,name:'勃兰登堡特种部队（设计示例）',nation:'Germany',type:'infantry',rarity:'Special',cost:3,attack:3,defense:4,operation_cost:1,keywords:['隐蔽','揭示'],effect:'隐蔽。揭示：消灭1个防御不大于2的随机敌方单位。',intent:'伪装渗透，以揭示条件换取小单位解场。',positive_scenario:'对手场上存在2防单位，揭示时随机消灭一个合格目标。',negative_scenario:'无合格目标时揭示效果空转，单位可被直接攻击。',mode:'standard',benchmark_ids:[],story:''}));
  $('diy-download').addEventListener('click',async()=>{const rev=revision;try{const r=last||await review(draft());if(rev!==revision)throw Error('输入已变化，请重新保存');const file={schema_version:1,kind:'kards-diy-design',draft:r.draft,review:last,provenance:r.provenance};const url=URL.createObjectURL(new Blob([JSON.stringify(file,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='kards-diy-design.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);$('diy-status').textContent='已下载独立设计文件。';}catch(e){$('diy-status').textContent=e.message;}});
  $('diy-file').addEventListener('change',async()=>{const rev=revision;try{const file=$('diy-file').files[0];if(!file)return;if(file.size>200000)throw Error('文件须不超过200000字节');const doc=JSON.parse(await file.text());if(doc.kind!=='kards-diy-design'||doc.schema_version!==1)throw Error('请选择本工作台导出的设计JSON');const r=await review(doc.draft);if(rev!==revision)throw Error('导入期间输入已变化，请重试');fill(r.draft);$('diy-status').textContent='已导入规格；保存的历史评审未作为当前结论，请重新评审。';}catch(e){$('diy-status').textContent=e.message;}finally{$('diy-file').value='';}});
  fetch('/api/diy/meta').then(async r=>{if(!r.ok)throw Error('无法读取评审配置');return r.json();}).then(value=>{meta=value;for(const [id,options] of [['diy-nation',Object.fromEntries(meta.nations.map(n=>[n,names[n]||n]))],['diy-type',meta.types],['diy-rarity',rarities]])for(const [key,label] of Object.entries(options)){$(id).append(new Option(label,key));}$('diy-nation').value='Germany';unitFields();$('diy-version').textContent='官方对标：绑定版本 '+meta.game_version+' · '+meta.scope;for(const id of ['diy-review','diy-example','diy-download','diy-file'])$(id).disabled=false;}).catch(e=>{$('diy-status').textContent=e.message;});
})();
