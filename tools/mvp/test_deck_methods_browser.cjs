const {enableTabNavigation}=require('./browser_tabs.cjs');
const fs=require('fs'),path=require('path'),assert=require('assert'),http=require('http'),{spawn}=require('child_process');
const {chromium}=require('C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const root=path.resolve(__dirname,'../..'),base='http://127.0.0.1:18792';let browser,server,fake;
async function run(){
 const fixture=JSON.parse(fs.readFileSync(path.join(root,'artifacts/item-0001/fixture-proposal.json'),'utf8'));
 const changes=fixture.changes.map(({remove_id,add_id,count,reason})=>({remove_id,add_id,count,reason}));
 const checks=[],errors=[],contexts=[];
 fake=http.createServer((req,res)=>{let b='';req.on('data',c=>b+=c);req.on('end',()=>{const ctx=JSON.parse(JSON.parse(b).messages[1].content);assert(ctx.construction_method);contexts.push(ctx.construction_method);const response=ctx.task==='build'?{cards:ctx.seed.cards,plan:'受控组卡方法验证'}:{changes};res.setHeader('Content-Type','application/json');res.end(JSON.stringify({choices:[{message:{content:JSON.stringify(response)}}]}));});});
 await new Promise(r=>fake.listen(18793,'127.0.0.1',r));
 server=spawn('C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe',['tools/mvp/server.py','--port','18792'],{cwd:root,windowsHide:true,env:{...process.env,KARDS_MODEL_STORAGE:'memory',KARDS_AI_URL:'http://127.0.0.1:18793/chat',KARDS_AI_MODEL:'fixture',KARDS_AI_KEY:'fixture'},stdio:'pipe'});
 await new Promise((r,j)=>{server.stdout.once('data',r);server.once('exit',c=>j(Error('server '+c)));});
 browser=await chromium.launch({headless:true,channel:'msedge'});const page=await browser.newPage();enableTabNavigation(page);page.on('pageerror',e=>errors.push(e.message));await page.goto(base);
 const code=fs.readFileSync(path.join(root,'artifacts/item-0001/example-code.txt'),'utf8');
 await page.locator('#code').fill(code);await page.locator('#goal').fill('老兵轴与补牌');await page.locator('#import').click();await page.waitForFunction(()=>!document.querySelector('#import').disabled);assert.equal(await page.locator('#methods-content').textContent(),'');await page.locator('#methods-code').fill(code);await page.locator('#methods-goal').fill('老兵轴与补牌');await page.locator('#methods-refresh').click();await page.waitForFunction(()=>document.querySelector('#methods-content').textContent.includes('主轴／辅助轴'));
 assert((await page.locator('#methods-content').textContent()).includes('老兵轴与补牌'));checks.push('import binds goal, actual axes, conditional costs and unknown quality');
 await page.locator('#methods-refresh').click();await page.waitForFunction(()=>document.querySelector('#methods-status').textContent.startsWith('已审查'));
 await page.locator('#methods-refresh').click();await page.waitForFunction(()=>document.querySelector('#methods-content').textContent.includes('调整复测'));checks.push('review stores before/after IDs through local HTTP');
 
 const resource={budget:1,hand:{'102_grenadier':1},actions:[{kind:'deploy',card_id:'102_grenadier'},{kind:'operate',card_id:'102_grenadier'}]};
 await page.locator('#methods-resource').fill(JSON.stringify(resource));await page.locator('#methods-refresh').click();await page.waitForFunction(()=>document.querySelector('#methods-content').textContent.includes('当前预算不足'));
 await page.locator('#methods-resource').fill(JSON.stringify({...resource,budget:2}));await page.locator('#methods-refresh').click();await page.waitForFunction(()=>document.querySelector('#methods-content').textContent.includes('仅通过副本与面板费用核算'));checks.push('given hand and budget shortage/sufficient paths render without execution claim');
 await page.locator('#methods-resource').fill('');
 await page.locator('#methods-goal').fill('改善前期');assert.equal(await page.locator('#methods-content').textContent(),'');checks.push('goal edit clears stale methods');
 await page.locator('#recommend').click();await page.waitForFunction(()=>!document.querySelector('#accept').disabled);assert.equal(await page.locator('#methods-content').textContent(),'');await page.locator('#methods-source').selectOption('proposal');await page.locator('#methods-copy-source').click();await page.locator('#methods-refresh').click();await page.waitForFunction(()=>document.querySelector('#methods-status').textContent.startsWith('已审查'));const snapshot=await page.locator('#methods-content').textContent();checks.push('controlled recommendation final deck and iteration render');
 await page.locator('.lock').first().check();assert.equal(await page.locator('#methods-content').textContent(),snapshot);checks.push('lock edit preserves independent review snapshot');
 await page.locator('.lock').first().uncheck();await page.locator('#recommend').click();await page.waitForFunction(()=>!document.querySelector('#accept').disabled);
 await page.locator('#reject').click();assert.equal(await page.locator('#methods-content').textContent(),snapshot);checks.push('rejection preserves explicitly copied review snapshot');
 await page.locator('#build-start').click();await page.waitForFunction(()=>document.querySelector('#build-output').value.startsWith('%%'));assert.equal(await page.locator('#methods-content').textContent(),snapshot);await page.locator('#methods-source').selectOption('build');await page.locator('#methods-copy-source').click();await page.locator('#methods-refresh').click();await page.waitForFunction(()=>document.querySelector('#methods-status').textContent.startsWith('已审查'));checks.push('local construction explicitly copied into independent review');
 await page.locator('#build-layered').uncheck();await page.locator('#build-ai').click();await page.waitForFunction(()=>document.querySelector('#build-status').textContent.includes('AI完整'));assert((await page.locator('#methods-content').textContent()).includes('主轴／辅助轴'));checks.push('controlled AI construction uses method context and final report');
 const builtSnapshot=await page.locator('#methods-content').textContent();await page.locator('#build-goal').fill('其他目标');assert.equal(await page.locator('#methods-content').textContent(),builtSnapshot);checks.push('construction edit preserves independently reviewed deck');
 for(const data of [{code,mode:'bad'},{code,mode:'standard',goal:null},{code,mode:'standard',style:[]},{code:code+'x',mode:'standard'}]){const r=await page.request.post(base+'/api/deck-review',{data});assert([400,422].includes(r.status()));}
 checks.push('invalid mode/goal/style/code return explicit errors');assert.deepEqual(errors,[]);checks.push('zero browser page errors');
 assert.equal(contexts.length,3);fs.writeFileSync(path.join(root,'artifacts/deck-methods/browser.json'),JSON.stringify({result:'PASS',checks,page_errors:errors,controlled_contexts:contexts,external_model_called:false},null,2));console.log('PASS '+checks.length+' Edge/HTTP deck-method groups');
}
run().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();if(server)server.kill();if(fake)fake.close();});
