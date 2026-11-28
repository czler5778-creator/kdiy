const {enableTabNavigation}=require('./browser_tabs.cjs');
async function fillOpen(page,selector,value){const el=page.locator(selector);await el.evaluate(n=>{for(let p=n.parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;});await el.fill(value);}
// Real Edge and local HTTP fixture. No external provider calls.
const fs=require('fs'),path=require('path'),assert=require('assert'),http=require('http'),{spawn}=require('child_process');
const {chromium}=require('C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const root=path.resolve(__dirname,'../..'),art=path.join(root,'artifacts/understanding');
const decks=JSON.parse(fs.readFileSync(path.join(root,'artifacts/item-0015/owner-deck-audit.json'),'utf8')).decks;
const python='C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe';
const checks=[],errors=[];let calls=0,browser,service;
const fake=http.createServer((req,res)=>{let raw='';req.on('data',d=>raw+=d);req.on('end',()=>{
  calls++;const body=JSON.parse(raw);const text=body.messages[1].content;const cut=text.indexOf('\n\n上一次回复未通过程序校验');const context=JSON.parse(cut>=0?text.slice(0,cut):text);
  if(context.task!=='understand'){const fixture=JSON.parse(fs.readFileSync(path.join(root,'artifacts/item-0001/fixture-proposal.json'),'utf8'));res.setHeader('Content-Type','application/json');res.end(JSON.stringify({choices:[{message:{content:JSON.stringify({changes:fixture.changes.map(({remove_id,add_id,count,reason})=>({remove_id,add_id,count,reason}))})}}]}));return;}
  assert.equal(context.task,'understand');assert(body.messages[0].content.includes('不限'));
  assert(context.cards.every(c=>Object.hasOwn(c,'attack')&&Object.hasOwn(c,'defense')));
  const ids=context.cards.slice(0,2).map(c=>c.card_id);
  const result={summary:'受控AI新思路 <script>window.injected=1</script>',axes:[{name:'未预设的新轴',card_ids:context.goal==='测试虚构ID'?['fake-card']:ids,description:'测试发现新机制',conditions:'须在场并满足条件'}],pairs:[],phases:[{name:'准备与兑现',card_ids:ids,description:'测试运转'}],uncertainties:['未模拟实际时序'],assessment:{verdict:'受控结构判断',dimensions:[{dimension:'启动与主轴可靠性',level:'结构成立',evidence:'受控依据',counterexample:'受控反例'}]},suggestions:[{action:'受控建议：补一个启动来源',targets:ids.slice(0,1),reason:'受控缺口',expected:'启动更稳',uncertainty:'未验证',validation:'模型未验证'}]};
  res.setHeader('Content-Type','application/json');res.end(JSON.stringify({choices:[{message:{content:JSON.stringify(result)}}]}));
});});
async function run(){try{
  fs.mkdirSync(art,{recursive:true});await new Promise(r=>fake.listen(18777,'127.0.0.1',r));
  service=spawn(python,['tools/mvp/server.py','--port','18776'],{cwd:root,windowsHide:true,env:{...process.env,PYTHONIOENCODING:'utf-8',KARDS_MODEL_STORAGE:'memory',KARDS_AI_URL:'http://127.0.0.1:18777/chat',KARDS_AI_MODEL:'fixture-understanding',KARDS_AI_KEY:'fixture-only'},stdio:'pipe'});
  await new Promise((resolve,reject)=>{service.stdout.once('data',resolve);service.once('exit',c=>reject(Error('server exited '+c)));});
  browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
  const page=await browser.newPage();enableTabNavigation(page);page.on('pageerror',e=>errors.push(e.message));await page.goto('http://127.0.0.1:18776');
  for(const deck of decks){await page.locator('#understanding-code').fill(deck.code);await page.locator('#understanding-refresh').click();await page.waitForFunction(()=>document.querySelector('#understanding-status').textContent.includes('已分析'));assert((await page.locator('#understanding-content').innerText()).includes(deck.description));assert(await page.locator('.understanding-axis').count()>0);}
  checks.push('11 real owner decks render whole-plan descriptions and discovered axes on independent understanding page');
  await page.waitForFunction(()=>document.querySelector('#understanding-example').options.length===12);
  await page.locator('#understanding-example').selectOption('us-uk-defensive-ramp');await page.locator('#understanding-refresh').click();await page.waitForFunction(()=>document.querySelector('#understanding-status').textContent.includes('已分析'));
  assert.equal(await page.locator('#understanding-code').inputValue(),decks[10].code);checks.push('11 supplied examples selectable without manual code copying; arbitrary input remains available');
  await page.locator('#understanding-content > details').first().evaluate(el=>el.open=true);
  assert((await page.locator('#understanding-content').innerText()).includes('美国陆军航空队'));checks.push('Tutor tie condition and real supporting card text visible after expanding pair evidence');
  await page.locator('#understanding-ai').click();await page.waitForFunction(()=>document.querySelector('#understanding-content').textContent.includes('未预设的新轴'));
  assert.equal(await page.evaluate(()=>window.injected),undefined);checks.push('Selected local HTTP model discovers non-enumerated axis; response safely rendered as text');
  await page.locator('#understanding-goal').fill('测试虚构ID');assert.equal(await page.locator('#understanding-content').innerText(),'');
  await page.locator('#understanding-ai').click();await page.waitForFunction(()=>document.querySelector('#understanding-status').textContent.includes('当前卡组以外的卡牌ID'));assert.equal(await page.locator('#understanding-content').innerText(),'');assert((await page.locator('#understanding-status').textContent()).includes('fake-card'));checks.push('Hallucinated AI card rejected with the offending id named; stale analysis removed');
  await page.locator('#understanding-source').selectOption('proposal');await page.locator('#understanding-copy-source').click();await page.waitForFunction(()=>document.querySelector('#understanding-status').textContent.includes('所选来源还没有卡组'));checks.push('Missing proposal cannot reuse input analysis');
  const original=fs.readFileSync(path.join(root,'artifacts/item-0001/example-code.txt'),'utf8');
  await page.locator('#code').fill(original);await page.locator('#goal').fill('改善前期');await page.locator('#import').click();await page.waitForFunction(()=>!document.querySelector('#recommend').disabled);
  await page.locator('#recommend').click();await page.waitForFunction(()=>!document.querySelector('#accept').disabled);await page.locator('#understanding-source').selectOption('proposal');await page.locator('#understanding-copy-source').click();await page.locator('#understanding-refresh').click();await page.waitForFunction(()=>document.querySelector('#understanding-status').textContent.includes('已分析：本页卡组'));
  assert.equal(await page.locator('#output').inputValue(),original);checks.push('Actual pending replacement proposal analyzed independently without accepting or changing export');
  await page.locator('#build-start').click();await page.waitForFunction(()=>document.querySelector('#build-output').value.startsWith('%%'));await page.locator('#understanding-source').selectOption('build');await page.locator('#understanding-copy-source').click();await page.locator('#understanding-refresh').click();await page.waitForFunction(()=>document.querySelector('#understanding-status').textContent.includes('已分析：本页卡组'));checks.push('Generated future deck independently analyzed through source switch');
  await page.screenshot({path:path.join(art,'page.png'),fullPage:true});
  await page.locator('#tab-build').click();await page.locator('#mode').selectOption('classic');await page.locator('#build-main').selectOption('USA');await page.locator('#build-ally').selectOption('Germany');await fillOpen(page,'#build-core','[{"card_id":"b17_flying_fortress","count":1},{"card_id":"2nd_michigan","count":1},{"card_id":"production_order","count":1}]');await page.locator('#build-start').click();await page.waitForFunction(()=>document.querySelector('#build-output').value.startsWith('%%'));await page.locator('#understanding-copy-source').click();await page.locator('#understanding-refresh').click();await page.waitForFunction(()=>document.querySelector('#understanding-content').textContent.includes('高油／行动费用轴'));assert((await page.locator('#understanding-content').textContent()).includes('减费可能降低'));assert((await page.locator('#understanding-content').textContent()).includes('官方can_create → b24d'));checks.push('High operation source/payoff appears in actual generated deck with threshold and discount warning');
  await page.locator('#understanding-code').fill('invalid-code');assert.equal(await page.locator('#understanding-content').innerText(),'');checks.push('Edited deck clears understanding immediately');
  const forbidden=await page.request.post('http://127.0.0.1:18776/api/understand-ai',{headers:{Origin:'https://evil.example'},data:{}});assert.equal(forbidden.status(),403);assert.equal(calls,4);assert.equal(errors.length,0);checks.push('Cross-origin blocked, three controlled understanding calls plus one correction re-ask plus one replacement call, zero page errors');  const result={result:'PASS',assertion_groups:checks.length,checks,controlled_http_calls:calls,page_errors:errors};fs.writeFileSync(path.join(art,'browser.json'),JSON.stringify(result,null,2));console.log(JSON.stringify(result));
}finally{if(browser)await browser.close();if(service)service.kill();await new Promise(r=>fake.close(r));}}
run().catch(e=>{console.error(e);process.exitCode=1;});
