// Regression actions navigate through the real tabs before operating a hidden panel.
exports.enableTabNavigation=function(page){
 const locate=page.locator.bind(page),actions=new Set(['click','fill','check','uncheck','selectOption','setInputFiles','focus']);
 function wrap(locator){return new Proxy(locator,{get(target,key){
  if(actions.has(key))return async(...args)=>{
   const info=await target.evaluate(n=>{const p=n.closest('[role=tabpanel]');return p?.hidden?p.getAttribute('aria-labelledby'):null;});
   if(info)await locate('#'+info).click();const isSummary=await target.evaluate(n=>n.tagName==='SUMMARY');const closed=target.locator(isSummary?'xpath=parent::details/ancestor::details[not(@open)]':'xpath=ancestor::details[not(@open)]');while(await closed.count())await closed.first().locator(':scope > summary').click();return target[key](...args);
  };
  if(['locator','first','last','nth','filter'].includes(key))return (...args)=>wrap(target[key](...args));
  const value=target[key];return typeof value==='function'?value.bind(target):value;
 }});}
 page.locator=(...args)=>wrap(locate(...args));
};
