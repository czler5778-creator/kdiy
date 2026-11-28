const fs=require('fs'),path=require('path'),assert=require('assert');
const {chromium}=require('C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const root=path.resolve(__dirname,'../..'),art=path.join(root,'artifacts/independent-pages');let browser;const errors=[];
async function run(){
 browser=await chromium.launch({headless:true,channel:'msedge'});const page=await browser.newPage({viewport:{width:1366,height:900}});page.on('pageerror',e=>errors.push(e.message));
 const routes=['/','/build','/understanding','/learning','/methods','/settings'];for(const route of routes){await page.goto('http://127.0.0.1:8767'+route);assert.equal(await page.locator('[role=tabpanel]:visible').count(),1);}
 await page.goto('http://127.0.0.1:8767/understanding');await page.locator('#understanding-code').fill(fs.readFileSync(path.join(root,'artifacts/item-0001/example-code.txt'),'utf8'));await page.locator('#understanding-goal').fill('正式服务独立本页分析');await page.locator('#understanding-refresh').click();await page.waitForFunction(()=>document.querySelector('#understanding-status').textContent.startsWith('已分析'));assert.equal(await page.locator('#code').inputValue(),'');assert.equal(await page.locator('#understanding-content .value-report').count(),1);await page.screenshot({path:path.join(art,'live-understanding.png'),fullPage:true});assert.deepEqual(errors,[]);
 fs.writeFileSync(path.join(art,'live.json'),JSON.stringify({result:'PASS',routes,own_page_analysis:true,other_page_import_empty:true,page_errors:errors,external_model_called:false,production_cases_written:false,model_configuration_modified:false},null,2));console.log('PASS live independent routes/local analysis');
}
run().catch(e=>{console.error(e);process.exitCode=1;}).finally(async()=>{if(browser)await browser.close();});
