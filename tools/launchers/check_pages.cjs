const fs=require('fs'),path=require('path'),assert=require('assert');
const {chromium}=require('C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
(async()=>{let browser;try{
browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
const page=await browser.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
await page.goto('http://127.0.0.1:8766/');await page.waitForFunction(()=>state.mode==='live'&&state.data?.items?.length===31);
assert(!(await page.locator('#notice').innerText()).includes('尚未载入仓库数据'));
const collab={url:page.url(),mode:await page.evaluate(()=>state.mode),items:await page.evaluate(()=>state.data.items.length)};
await page.goto('http://127.0.0.1:8767/');await page.locator('#model-select').waitFor();assert((await page.locator('body').innerText()).includes('模型 API 设置'));
assert(!(await page.locator('body').innerText()).includes('尚未载入仓库数据'));assert.equal(errors.length,0);
const report={result:'PASS',collaboration:collab,cards:{url:page.url(),model_settings:true,deck_input:await page.locator('#code').count()===1},page_errors:errors};
fs.writeFileSync(path.resolve(__dirname,'../../artifacts/launchers/page-verification.json'),JSON.stringify(report,null,2));console.log(JSON.stringify(report));
}finally{if(browser)await browser.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
