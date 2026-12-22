const vm=require('vm'),fs=require('fs'),assert=require('node:assert/strict');
const html=fs.readFileSync('index.html','utf8');
function elem(){
 return {children:[],style:{},value:'',valueAsNumber:0,textContent:'',open:false,hidden:false,
 append(...x){this.children.push(...x)},replaceChildren(){this.children=[]},setAttribute(k,v){this[k]=v},insertRow(){const e=elem();this.append(e);return e},showModal(){this.open=true},close(){this.open=false}}
}
const ids=Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(m=>[m[1],elem()]));
Object.assign(ids.venue,{value:'Fictif'});ids.period.value='15';ids.strategy.value='SMA';
for(const [id,n] of Object.entries({ma1:10,ma2:30,bps:10,allocation:50,cut:10}))ids[id].valueAsNumber=n;
const nav=['home','markets','history','intel','settings','lab'].map(x=>Object.assign(elem(),{dataset:{tab:x}})),storage=new Map();
const t=Math.floor(Date.now()/900000)*900;
const document={hidden:false,getElementById:id=>ids[id]??=elem(),createElement:elem,createTextNode:x=>x,querySelectorAll:()=>nav,addEventListener(){}};
const ctx=vm.createContext({document,window:{scrollTo(){},addEventListener(){}},localStorage:{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)},setInterval(){},assert});
const scripts=[...html.matchAll(/<script>([\s\S]*?)<\/script>/g)];
for(let i=0;i<scripts.length;i++){
 const code=scripts[i][1];
 vm.runInContext(code,ctx);
 if(code.includes('async function publicBars('))vm.runInContext('publicBars=async()=>({rows:Array.from({length:140},(_,i)=>['+t+'-(140-i)*900,i+1,i+1,i+1,i+1,1]),live:['+t+',141]})',ctx);
}
const step=()=>new Promise(r=>setImmediate(r));
(async()=>{
 await step();assert.match(ids.pTotal.textContent,/100,00/);assert.match(ids.pStatus.textContent,/Kraken/);
 assert.equal(ids.paper.hidden,false);assert.equal(ids.marketLab.hidden,true);
 ids.pRun.onclick();await step();assert.match(ids.pCash.textContent,/50,00/);
 assert.equal(ids.pState.textContent,'Activée');
 nav[1].onclick();assert.equal(ids.marketsPanel.hidden,false);assert.equal(ids.paper.hidden,true);
 assert.equal(ids.corrValue.textContent,'1.00');
 vm.runInContext("openChart('BTC');zoom(20)",ctx);assert.equal(ids.chartDialog.open,true);assert.match(ids.chartPrice.textContent,/140/);
 nav[2].onclick();assert.equal(ids.historyPanel.hidden,false);
 vm.runInContext("receiveHistory(Array.from({length:55},(_,i)=>({ts:Date.now(),coin:i%2?'BTC':'ETH',side:'sell',pnl:i%2?1:-1,message:'fiction'})))",ctx);
 assert.equal(ids.fullLog.children.length,20);
 ids.histNext.onclick();assert.equal(ids.histPage.textContent,'2 / 3');
 ids.histAsset.value='BTC';ids.histType.value='win';ids.histType.onchange();assert.equal(ids.histPage.textContent,'1 / 2');
 nav[3].onclick();assert.equal(ids.intelPanel.hidden,false);assert.match(ids.cardCount.textContent,/25/);
 nav[4].onclick();assert.equal(ids.settingsPanel.hidden,false);nav[5].onclick();assert.equal(ids.marketLab.hidden,false);
 ids.pStop.onclick();await step();assert.equal(ids.pState.textContent,'À l’arrêt');
 console.log('OK navigation, compte, filtres, fiches, graphique et arrêt (DOM simulé)')
})().catch(e=>{console.error(e);process.exitCode=1})
