const {enableTabNavigation}=require('./browser_tabs.cjs');
async function fillOpen(page,selector,value){const el=page.locator(selector);await el.evaluate(n=>{for(let p=n.parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;});await el.fill(value);}
const fs=require('fs'),path=require('path'),http=require('http'),assert=require('assert');
const {spawn}=require('child_process');
const {chromium}=require('C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const root=path.resolve(__dirname,'../..');let browser,server,fake;
async function run(){
 const fixture=JSON.parse(fs.readFileSync(path.join(root,'artifacts/item-0012/layered-fixture.json'),'utf8'));let invalid=false;
 fake=http.createServer((req,res)=>{let b='';req.on('data',c=>b+=c);req.on('end',()=>{const data=JSON.parse(b),ctx=JSON.parse(data.messages[1].content);assert(ctx.workflow);const response=structuredClone(fixture);if(invalid)response.workflow.win_condition.facts[0].value='不存在的牌效';res.setHeader('Content-Type','application/json');res.end(JSON.stringify({choices:[{message:{content:JSON.stringify(response)}}]}));});});
 await new Promise(r=>fake.listen(18783,'127.0.0.1',r));
 server=spawn('C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe',['tools/mvp/server.py','--port','18782'],{cwd:root,windowsHide:true,env:{...process.env,KARDS_MODEL_STORAGE:'memory'},stdio:'pipe'});
 await new Promise((r,j)=>{server.stdout.once('data',r);server.once('exit',c=>j(Error('server '+c)));});
 browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 const page=await browser.newPage();enableTabNavigation(page);const errors=[];page.on('pageerror',e=>errors.push(e.message));await page.goto('http://127.0.0.1:18782');
 const checks=[];assert(await page.locator('#build-layered').isChecked());
 await page.locator('#build-start').click();await page.waitForFunction(()=>document.querySelector('#build-output').value.startsWith('%%'));
 assert((await page.locator('#build-workflow').textContent()).includes('五层策略尚未形成'));checks.push('local seed never claims strategy reviewed');
 const seed=await page.evaluate(()=>buildResult);assert.deepEqual(seed.strategy_review.deck_cards,seed.deck.cards);assert.equal(Object.values(seed.strategy_review.card_counts).reduce((a,b)=>a+b,0),39);assert((await page.locator('#build-workflow').textContent()).includes('卡组组件与起手核对'));checks.push('local component facts bind current deck and remain bounded');
 await page.request.post('http://127.0.0.1:18782/api/models/save',{data:{name:'受控五层',url:'http://127.0.0.1:18783/chat',model:'fixture',key:'fixture-only'}});
 await page.reload();await fillOpen(page,'#build-core','[{"card_id":"102_grenadier","count":4}]');await page.locator('#build-ai').click();
 await page.waitForFunction(()=>document.querySelector('#build-status').textContent.includes('AI完整'));
 // 轮 421：卡池已迁到 219，收藏夹具原写 game_version:218 会被现产品拒绝（#collection-status 永不变「已应用」），
// 故按现行版本改成 219；同一处顺带修 `#build-workflow` 计数：除五层决策外还有两个辅助块——`.value-report`（卡位价值）与 `.deck-radar`（卡组雷达图，后续轮次新增）。原断言只排除 value-report，新增雷达图后被算成第 6 项而红；按事实改成只数**五层决策**（排除两个辅助块），断言仍是 5。
 assert.equal(await page.locator('#build-workflow > details:not(.value-report):not(.deck-radar)').count(),5);assert((await page.locator('#build-workflow').textContent()).includes('轴被打断'));checks.push('five decisions and adverse draws visible through actual HTTP');
 const result=await page.evaluate(()=>buildResult);assert.equal(result.workflow.status,'facts_checked');assert(result.validation.valid);assert(result.model.id);checks.push('validated export and safe model receipt');
 assert.deepEqual(result.strategy_review.deck_cards,result.deck.cards);assert.equal(result.strategy_review.measured_win_rate,null);assert.equal(result.strategy_review.scenarios.length,5);checks.push('AI component facts bind final deck without measured win rate');
 await fillOpen(page,'#collection-editor',JSON.stringify({schema_version:1,game_version:219,inventory_policy:'owned_only',inventory_complete:true,inventory:{}}));await page.locator('#collection-apply').click();await page.waitForFunction(()=>document.querySelector('#collection-status').textContent.includes('已应用'));
 assert.equal(await page.locator('#build-output').inputValue(),'');assert.equal(await page.locator('#build-workflow').textContent(),'');checks.push('applied collection clears stale strategy and export');
 await fillOpen(page,'#build-constraints','{}');await page.locator('#build-ai').click();await page.waitForFunction(()=>document.querySelector('#build-output').value.startsWith('%%'));
 await page.locator('#build-goal').fill('不同目标');assert.equal(await page.locator('#build-output').inputValue(),'');assert.equal(await page.locator('#build-workflow').textContent(),'');checks.push('changed target clears all strategy and code');
 invalid=true;await page.locator('#build-ai').click();await page.waitForFunction(()=>document.querySelector('#build-status').textContent.includes('三次'));
 assert.equal(await page.locator('#build-output').inputValue(),'');assert.equal(await page.locator('#build-workflow').textContent(),'');checks.push('false effect rejected without stale strategy or export');
 assert.deepEqual(errors,[]);checks.push('zero page errors');
 fs.writeFileSync(path.join(root,'artifacts/item-0012/layered-browser.json'),JSON.stringify({result:'PASS',checks,page_errors:errors},null,2));console.log('PASS '+checks.length+' layered browser groups');
}
run().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();if(server)server.kill();if(fake)fake.close();});
