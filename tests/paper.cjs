const vm=require('vm'),fs=require('fs'),assert=require('node:assert/strict');
const code=['lab','paper'].map(name=>fs.readFileSync('app/'+name+'.js','utf8')).join('\n');
vm.runInNewContext(code+`
const feed=(ts,price,bull)=>({BTC:{ts,price,bull},ETH:{ts,price,bull}});
let p=freshPaper();
assert.equal(paperValue(p),100);
p=paperTick(p,feed(900,100,true),100);
assert.equal(p.cash,100);
p.status='run';p=paperTick(p,feed(900,100,true),101);
assert.equal(p.events.length,2);assert.equal(p.cash,50);assert.ok(Math.abs(paperValue(p)+p.fees-100)<1e-8);
p=paperTick(p,feed(900,110,false),102);assert.equal(p.events.length,2);
assert.throws(()=>paperTick(p,feed(1,100,true),103));
p.status='pause';p=paperTick(p,feed(1800,90,false),104);assert.equal(p.events.length,2);
p.status='closing';p=paperTick(p,feed(1800,90,false),105);assert.equal(p.status,'idle');assert.equal(p.units.BTC+p.units.ETH,0);
p.status='run';p=paperTick(p,feed(2700,100,true),106);
p=paperTick(p,feed(2700,50,true),107);assert.equal(p.status,'locked');assert.equal(p.units.BTC+p.units.ETH,0);
assert.throws(()=>paperFeed({rows:sample(15),live:[1,3]},Date.now()));
const a=sample(15),t=tail(a)[0]+900;
assert.equal(paperFeed({rows:a,live:[t,90]},t*1000).price,90);
assert.throws(()=>paperFeed({rows:a,live:[t,90]},(t+900)*1000));
p=freshPaper();p.status='run';p=paperTick(p,feed(900,100,true),100);
p=paperTick(p,feed(1800,110,false),200);assert.ok(p.cash>100&&p.cash<105);
`,{assert});
console.log('OK portefeuille simulé');
const elements={},storage=new Map(),values={};
const elem=()=>({style:{},append(){},setAttribute(){},replaceChildren(){}});
const ctx=vm.createContext({assert,window:{addEventListener(){}},setInterval(){},
 localStorage:{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)},
 document:{addEventListener(){},getElementById:id=>elements[id]??=elem(),createElement:elem,createTextNode:elem}});
vm.runInContext(code.replace("if(typeof document!=='undefined')","if(false)").replace("if(typeof window!=='undefined')startPaperUI()",""),ctx);
vm.runInContext(`
publicBars=async()=>{const t=Math.floor(Date.now()/900000)*900;return {rows:Array.from({length:140},(_,i)=>[t-(140-i)*900,i+1,i+1,i+1,i+1,1]),live:[t,141]}};
startPaperUI();
`,ctx);
const step=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
 await step();elements.pRun.onclick();await step();
 assert.equal(elements.pState.textContent,'Activée');
 assert.match(elements.pCash.textContent,/50,00/);
 elements.pPause.onclick();await step();assert.equal(elements.pState.textContent,'Suspendue');
 elements.pStop.onclick();await step();assert.equal(elements.pState.textContent,'À l’arrêt');
 assert.match(elements.pHold.textContent,/0,00/);
 console.log('OK commandes et sauvegarde')
})()
