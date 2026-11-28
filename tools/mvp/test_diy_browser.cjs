const fs=require('fs'),path=require('path'),assert=require('assert'),{spawn}=require('child_process');
const {chromium}=require('C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const root=path.resolve(__dirname,'../..'),out=path.join(root,'artifacts/diy');
const python='C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe';
let browser,child;const checks=[],errors=[];
async function run(){
  child=spawn(python,['-X','utf8','tools/mvp/server.py','--port','18779'],{cwd:root,env:{...process.env,KARDS_MODEL_STORAGE:'memory'}});
  await new Promise((resolve,reject)=>{child.stdout.once('data',resolve);child.once('error',reject);child.once('exit',code=>reject(Error('server exited '+code)));setTimeout(()=>reject(Error('server startup timeout')),10000).unref();});
  browser=await chromium.launch({channel:'msedge',headless:true});const page=await browser.newPage({acceptDownloads:true});page.on('pageerror',e=>errors.push(String(e)));
  await page.goto('http://127.0.0.1:18779/');await page.getByRole('link',{name:'DIY 制作／评审'}).click();
  await page.waitForFunction(()=>!document.getElementById('diy-example').disabled);checks.push('independent page reachable from deck workspace');
  await page.locator('#diy-example').click();await page.locator('#diy-review').click();await page.waitForFunction(()=>document.getElementById('diy-result').textContent.includes('官方 cardId'));
  assert((await page.locator('#diy-result').innerText()).includes('尚未执行对局推演'));checks.push('unit example official benchmarks and unexecuted scenarios render');
  await page.locator('#diy-cost').fill('4');assert(!(await page.locator('#diy-result').innerText()).includes('官方 cardId'));checks.push('edit invalidates previous review');
  await page.locator('#diy-review').click();await page.waitForFunction(()=>document.getElementById('diy-result').textContent.includes('官方 cardId'));
  await page.getByText('保存与恢复设计',{exact:true}).click();
  let download;
  try{[download]=await Promise.all([page.waitForEvent('download',{timeout:10000}),page.locator('#diy-download').click()]);}
  catch(e){throw Error('Download failed: '+await page.locator('#diy-status').innerText()+'; '+String(e));}
  const file=path.join(out,'browser-design.json');await download.saveAs(file);
  const doc=JSON.parse(fs.readFileSync(file,'utf8'));assert.equal(doc.kind,'kards-diy-design');assert.equal(doc.draft.cost,4);assert(doc.review.draft_sha256);checks.push('download includes independent draft and matching review');
  await page.locator('#diy-name').fill('编辑后');await page.locator('#diy-file').setInputFiles(file);await page.waitForFunction(()=>document.getElementById('diy-status').textContent.includes('已导入规格'));
  assert.equal(await page.locator('#diy-name').inputValue(),doc.draft.name);assert(!(await page.locator('#diy-result').innerText()).includes('官方 cardId'));checks.push('explicit file import restores draft and discards stale review');
  await page.locator('#diy-type').selectOption('order');assert(await page.locator('#diy-unit').isHidden());await page.locator('#diy-review').click();await page.waitForFunction(()=>document.getElementById('diy-result').textContent.includes('官方 cardId'));assert(!(await page.locator('#diy-result').innerText()).includes('经验提示'));checks.push('order review excludes irrelevant unit stats and heuristic');
  await page.getByText('对标范围与卡面故事',{exact:true}).click();
  await page.locator('#diy-benchmarks').fill('fake-diy-id');await page.locator('#diy-review').click();await page.waitForFunction(()=>document.getElementById('diy-status').textContent.includes('未知官方卡牌'));checks.push('custom benchmark rejected');
  await page.locator('#diy-example').click();await page.locator('#diy-name').fill('<img src=x onerror=alert(1)>');await page.locator('#diy-review').click();await page.waitForFunction(()=>document.getElementById('diy-result').textContent.includes('官方 cardId'));assert.equal(await page.locator('#diy-result img').count(),0);checks.push('draft text rendered without HTML execution');
  for(const width of [375,768,1440]){await page.setViewportSize({width,height:900});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));}checks.push('375/768/1440 no horizontal overflow');
  await page.locator('#diy-example').click();await page.locator('#diy-review').click();await page.waitForFunction(()=>document.getElementById('diy-result').textContent.includes('官方 cardId'));
  await page.setViewportSize({width:1440,height:1100});await page.evaluate(()=>window.scrollTo(0,0));await page.screenshot({path:path.join(out,'desktop.png'),fullPage:true});await page.setViewportSize({width:375,height:900});await page.evaluate(()=>window.scrollTo(0,0));await page.screenshot({path:path.join(out,'mobile.png'),fullPage:true});
  await page.getByRole('link',{name:'官方卡组构筑'}).click();assert(await page.locator('#import').isVisible());checks.push('return to official deck workspace');
  assert.deepEqual(errors,[]);fs.writeFileSync(path.join(out,'browser-tests.json'),JSON.stringify({result:'PASS',checks,page_errors:errors,scope:'actual Edge local page; no external model or client'},null,2));console.log(JSON.stringify({result:'PASS',checks:checks.length}));
}
run().catch(e=>{console.error(e);process.exitCode=1;fs.writeFileSync(path.join(out,'browser-tests.json'),JSON.stringify({result:'FAIL',error:String(e),checks,errors},null,2));}).finally(async()=>{if(browser)await browser.close();if(child)child.kill();});
