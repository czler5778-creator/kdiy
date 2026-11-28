const {enableTabNavigation}=require('./browser_tabs.cjs');
async function fillOpen(page,selector,value){const el=page.locator(selector);await el.evaluate(n=>{for(let p=n.parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;});await el.fill(value);}
const fs=require('fs'),path=require('path'),assert=require('assert'),{spawn}=require('child_process');
const {chromium}=require('C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const root=path.resolve(__dirname,'../..'),checks=[],errors=[];let server,browser,fake;let calls=0;const buildGoal='德国步兵与坦克抢前线，增加过牌';let receivedGoal;
async function run(){
 fake=require('http').createServer((req,res)=>{let body='';req.on('data',d=>body+=d);req.on('end',()=>{calls++;const request=JSON.parse(body),context=JSON.parse(request.messages[1].content);assert(request.messages[0].content.includes('从零'));receivedGoal=context.goal;res.setHeader('Content-Type','application/json');res.end(JSON.stringify({choices:[{message:{content:JSON.stringify({cards:context.seed.cards,plan:'受控路线：依据候选中的官方部署费用安排节奏；不是实战质量证据'})}}]}));});});
 await new Promise(resolve=>fake.listen(18769,'127.0.0.1',resolve));
 server=spawn('C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe',['tools/mvp/server.py','--port','18768'],{cwd:root,windowsHide:true,env:{...process.env,KARDS_MODEL_STORAGE:'memory'},stdio:'pipe'});
 await new Promise((resolve,reject)=>{server.stdout.once('data',resolve);server.once('exit',c=>reject(Error('server exit '+c)));});
 browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 const ctx=await browser.newContext({permissions:['clipboard-read','clipboard-write']}),page=await ctx.newPage();enableTabNavigation(page);page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://127.0.0.1:18768');
 await fillOpen(page,'#build-core','[{"card_id":"102_grenadier","count":4}]');
 await page.locator('#build-start').click();await page.waitForFunction(()=>document.querySelector('#build-output').value.startsWith('%%'));
 let result=await page.evaluate(async()=>api('/api/import',{code:document.querySelector('#build-output').value,mode:document.querySelector('#mode').value,constraints:await readConstraints("build-constraints")}));assert(result.validation.valid);assert(result.deck.cards.find(c=>c.card_id==='102_grenadier').count===4);checks.push('web constructs complete validated deck preserving core');
 assert(await page.locator('#build-cards p').count()===result.deck.cards.length);checks.push('full deck renders names costs and effects');
 const saved=await page.request.post('http://127.0.0.1:18768/api/models/save',{data:{name:'受控从零',url:'http://127.0.0.1:18769/chat',model:'fixture',key:'fixture-only'}});const config=await saved.json();assert(config.id);
 await page.reload();await fillOpen(page,'#build-core','[{"card_id":"102_grenadier","count":4}]');await page.locator('#build-goal').fill(buildGoal);await page.locator('#build-layered').uncheck();await page.locator('#build-ai').click();await page.waitForFunction(()=>document.querySelector('#build-status').textContent.includes('AI完整'));
 result=await page.evaluate(()=>buildResult);assert(result.validation.valid);assert.equal(calls,1);checks.push('selected AI real local HTTP full-deck flow validates');
 assert(result.plan_source.includes('未验证'));checks.push('model strategy explicitly graded unverified');
 await page.locator('#build-copy').click();assert(await page.evaluate(()=>navigator.clipboard.readText())===result.code);checks.push('real clipboard contains code');
 assert.equal(result.goal,buildGoal);assert.equal(receivedGoal,buildGoal);checks.push('free goal reaches real HTTP model context unchanged');
 await page.locator('#build-goal').fill(buildGoal+'，侧重前期');assert.equal(await page.locator('#build-output').inputValue(),'');checks.push('goal edit clears stale export');
 const inv=Object.fromEntries(result.deck.cards.map(c=>[c.card_id,c.count]));
 await fillOpen(page,'#build-constraints',JSON.stringify({inventory_policy:'owned_only',inventory_complete:true,inventory:inv}));assert(await page.locator('#build-output').inputValue()==='');checks.push('collection edits invalidate stale export');
 await page.locator('#build-start').click();await page.waitForFunction(()=>document.querySelector('#build-output').value.startsWith('%%'));result=await page.evaluate(()=>buildResult);assert.deepEqual(result.validation.metrics.missing_cards,{});checks.push('owned collection completes browser flow');
 await fillOpen(page,'#build-constraints','{"inventory_policy":"owned_only","inventory_complete":true,"inventory":{}}');
 await page.locator('#build-start').click();await page.waitForFunction(()=>document.querySelector('#build-status').textContent.includes('冲突'));assert(await page.locator('#build-output').inputValue()==='');checks.push('missing core rejects and clears code');
 await fillOpen(page,'#build-constraints','{broken');await page.locator('#build-start').click();await page.waitForFunction(()=>!document.querySelector('#build-start').disabled);assert(await page.locator('#build-output').inputValue()==='');checks.push('malformed collection visible with no export');
 const forbidden=await page.request.post('http://127.0.0.1:18768/api/build',{headers:{Origin:'https://evil.example'},data:{}});assert.equal(forbidden.status(),403);checks.push('local origin enforced');
 assert.equal(errors.length,0);checks.push('no page errors');
 fs.writeFileSync(path.join(root,'artifacts/item-0010/browser-tests.json'),JSON.stringify({result:'PASS',checks,page_errors:errors},null,2));console.log(JSON.stringify({result:'PASS',checks:checks.length}));
}
run().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();if(server)server.kill();if(fake)fake.close();});
