// Read-only import into official builder. No login, save, publish or client mutation.
const fs=require('fs'),path=require('path'),assert=require('assert');
const {chromium}=require('C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const root=path.resolve(__dirname,'../..'),out=path.join(root,'artifacts/item-0001');
const fixture=JSON.parse(fs.readFileSync(path.join(out,'fixture-proposal.json'),'utf8'));
const classic=JSON.parse(fs.readFileSync(path.join(root,'artifacts/item-0005/valid-classic.json'),'utf8'));
const cases=[{name:'standard-original',code:fs.readFileSync(path.join(out,'example-code.txt'),'utf8').trim(),deck:fixture.original},
 {name:'standard-proposal',code:fixture.code,deck:fixture.deck},
 {name:'classic-original',code:fs.readFileSync(path.join(out,'classic-code.txt'),'utf8').trim(),deck:classic.deck}];
(async()=>{let browser;const report={result:'UNVERIFIED',checked_at:new Date().toISOString(),scope:'official web builder import only; no game client',cases:[]};
try{
browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
for(const sample of cases){
 const page=await browser.newPage();const item={name:sample.name,code:sample.code,requests:[],result:'UNVERIFIED'};report.cases.push(item);const pending=[];
 page.on('response',response=>{if(response.url().includes('herokuapi.kards.com/graphql'))pending.push((async()=>{try{const request=response.request().postDataJSON();if(JSON.stringify(request).includes('getCardsByImportCode'))item.requests.push({request,response:await response.json()});}catch{}})());});
 item.url='https://www.kards.com/decks/deck-builder?hash='+encodeURIComponent(sample.code.slice(2));
 await page.goto(item.url,{waitUntil:'domcontentloaded',timeout:45000});
 await page.waitForFunction(()=>document.body.innerText.includes('40/40'),{},{timeout:20000});
 item.body=(await page.locator('body').innerText()).slice(0,20000);await Promise.all(pending);
 assert(item.body.includes('40/40'));assert(item.requests.length>0);
 const capture=item.requests.find(r=>r.response.data?.getCardsByImportCode);assert(capture);
 assert(!capture.response.errors);const nodes=capture.response.data.getCardsByImportCode.edges.map(e=>e.node);
 const actual=nodes.map(n=>n.cardId).sort(),expected=sample.deck.cards.map(e=>e.card_id).sort();assert.deepEqual(actual,expected);
 const ids=new Map(nodes.map(n=>[n.cardId,n.importId]));const tokens=sample.deck.cards.flatMap(e=>Array(e.count).fill(ids.get(e.card_id))).sort();
 assert.deepEqual([...capture.request.variables.codes].sort(),tokens);assert.equal(tokens.length,39);
 item.result='PASS';item.assertions=['official page 40/40','official resolver exact stable IDs','request quantities exactly match39','no account or save action'];
 await page.close();
}
report.result='PASS';
}catch(e){report.error=String(e);}finally{if(browser)await browser.close();fs.writeFileSync(path.join(out,'official-builder-probe.json'),JSON.stringify(report,null,2));console.log(JSON.stringify({result:report.result,cases:report.cases.map(c=>({name:c.name,result:c.result})),error:report.error}));if(report.result!=='PASS')process.exitCode=2;}})();
