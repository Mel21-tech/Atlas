const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');
for(const file of ['index.html','app/index.html']){
 const html=fs.readFileSync(file,'utf8');
 function el(){return {append(){},setAttribute(){},insertRow:el,replaceChildren(){},value:'',textContent:'',valueAsNumber:0}}
 const elements=Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(m=>[m[1],el()]));
 Object.assign(elements.venue,{value:'Fictif'});elements.period.value='60';elements.strategy.value='SMA';
 for(const [id,n] of Object.entries({ma1:10,ma2:30,bps:10,allocation:50,cut:10}))elements[id].valueAsNumber=n;
 const ctx=vm.createContext({document:{getElementById:id=>elements[id],createElement:el,createTextNode:el},assert});
 for(const script of html.matchAll(/<script>([\s\S]*?)<\/script>/g))vm.runInContext(script[1],ctx);
 assert.match(elements.report.textContent,/SMA/);
 elements.strategy.value='RSI';elements.settings.onchange();assert.match(elements.report.textContent,/RSI/);
 vm.runInContext(`
 for(const n of [1,15,60,240,1440]){
 const a=sample(n),z=metrics(a,10,30);
 assert.deepEqual(z[200],metrics(a.slice(0,201),10,30)[200]);
 for(const m of ['SMA','RSI','Cassure','Indice']){
 const r=simulate(a,z,m,434,620,.001,.5,.1);
 assert.ok(Number.isFinite(r.net)&&r.ledger.length%2===0&&r.curve.length===186);
 }}
 const bars=sample(1),long=bars.map(()=>({fast:2,slow:1}));
 const scalp=simulate(bars,long,'SMA',60,200,0,.5,1,1);
 assert.equal(scalp.ledger[1][0]-scalp.ledger[0][0],300);
 const day=simulate(bars.map((b,i)=>[86400+i*900,...b.slice(1)]),long,'SMA',60,140,0,.5,1,15);
 assert.equal(day.ledger[1][1],'Fin UTC');
 const flat=sample(60).map(([t])=>[t,2,2,2,2,0]);
 const zflat=metrics(flat,10,30);
 assert.equal(simulate(flat,zflat,'Indice',100,200,0,1,1).curve[0],100);assert.equal(tail(zflat).rsi,50);assert.equal(tail(zflat).macd,0);
 assert.equal(simulate(flat,zflat,'Indice',100,200,0,1,1).net,0);
 assert.throws(()=>valid(flat.reverse()));
 `,ctx);
 console.log('OK',file)
}
