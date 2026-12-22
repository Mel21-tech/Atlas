'use strict';
const by=id=>document.getElementById(id),tail=a=>a[a.length-1],mean=a=>a.reduce((s,x)=>s+x,0)/a.length;
const fmt=x=>x.toLocaleString('fr-FR',{maximumFractionDigits:5}),pct=x=>(100*x).toFixed(2)+' %';
function valid(a){
 if(a.length<120||a.length>20000)throw Error('Prévoir 120 à 20 000 bougies.');
 let prev=0;
 for(const [t,o,h,l,c,v] of a){
  if(![t,o,h,l,c,v].every(Number.isFinite)||!(t>prev&&t<=Date.now()/1000&&l>0&&l<=Math.min(o,c)&&h>=Math.max(o,c)&&v>=0))throw Error('Vérifier dates UTC croissantes, prix OHLC et volumes.');
  prev=t
 }
 return a
}
function sample(minutes){
 let seed=minutes+1,rand=()=>((seed=seed*16807%2147483647)/2147483647),c=100;
 return Array.from({length:620},(_,i)=>{
 const o=c;c*=1+.002*Math.sin(i/17)+.019*(rand()-.49);
 return [Date.UTC(2026,0,1)/1000+(i-620)*minutes*60,o,Math.max(o,c)+rand(),Math.min(o,c)-rand(),c,100+rand()*500]
 })
}
function smooth(a,n,w=2/(n+1)){
 let x;return a.map((v,i)=>i<n-1?null:x=i===n-1?mean(a.slice(0,n)):x+w*(v-x))
}
function metrics(a,fast,slow){
 const c=a.map(b=>b[4]),e12=smooth(c,12),e26=smooth(c,26),m=e26.map((v,i)=>e12[i]-v).slice(25);
 const diff=c.slice(1).map((v,i)=>v-c[i]),gain=smooth(diff.map(v=>Math.max(v,0)),14,1/14),loss=smooth(diff.map(v=>Math.max(-v,0)),14,1/14);
 const atr=smooth(a.slice(1).map((b,i)=>Math.max(b[2]-b[3],Math.abs(b[2]-c[i]),Math.abs(b[3]-c[i]))),14,1/14);
 const signal=smooth(m,9);return a.map(([t,o,h,l,p,v],i)=>{
 if(i<Math.max(slow-1,34))return null;
 const window=a.slice(i-20,i),lo=Math.min(...window.map(b=>b[3])),hi=Math.max(...window.map(b=>b[2])),vol=mean(window.map(b=>b[5])),g=gain[i-1],d=loss[i-1];
 return {fast:mean(c.slice(i-fast+1,i+1)),slow:mean(c.slice(i-slow+1,i+1)),rsi:g+d?100*g/(g+d):50,atr:atr[i-1],lo,hi,volume:vol?v/vol:null,
 fvg:l>a[i-2][2]?'Haussier':h<a[i-2][3]?'Baissier':'Absent',bos:p>hi?'Haussier':p<lo?'Baissier':'Absent',macd:m[i-25]}
 }).map((point,i)=>point&&({...point,signal:signal[i-25]}))
}
function simulate(a,z,mode,start,end,fee,exposure,limit,minutes=240){
 let entered=0,cash=100,units=0,peak=cash,dd=0,halt=false,ledger=[],curve=[];
 for(let i=start;i<end;i++){
 const [t,o,,,p]=a[i],s=z[i-1],prev=a[i-1][4];
 const expired=mode!=='Indice'&&units&&minutes===1&&t-entered>=300;
 const want=!expired&&!halt&&(mode==='Indice'||(mode==='SMA'?s.fast>s.slow:mode==='RSI'?(units?s.rsi<55:s.rsi<30):(units?prev>=s.lo:prev>s.hi)));
 function sell(px,reason){cash+=units*px*(1-fee);units=0;ledger.push([t,reason,px,cash])}
 if(units&&!want)sell(o,halt?'Arrêt simulé':expired?'Durée maximale':'Vente');
 else if(!units&&want){entered=t;units=cash*exposure/(o*(1+fee));cash*=1-exposure;ledger.push([t,'Achat',o,cash+units*o])}
 if(units&&mode!=='Indice'&&minutes<=60&&(t%86400)+minutes*60>=86400)sell(p,'Fin UTC');
 if(i===end-1&&units)sell(p,'Fin · clôture');
 const eq=cash+units*p;peak=Math.max(peak,eq);dd=Math.max(dd,1-eq/peak);curve.push(eq);
 if(dd>=limit&&mode!=='Indice')halt=true
 }
 return {net:tail(curve)/100-1,dd,halt,ledger,curve}
}
let rows=[],label='',account=null,period=60;
const date=t=>new Date(t*1000).toISOString().slice(0,16).replace('T',' ');
function show(id,text){by(id).textContent=text}
function table(id,heads,records){
 const el=by(id);el.replaceChildren();
 for(const [i,row] of [heads,...records].entries()){
 const tr=el.insertRow();row.forEach((x,j)=>{const cell=document.createElement(i?'td':'th');cell.textContent=x;if(i)cell.setAttribute("data-label",heads[j]);tr.append(cell)})
 }
}
function graph(data,lines=false){
 const w=940,H=290,n=data.length,bw=w/n,up='#61e4bc',down='#ff887b';
 const max=Math.max(...data.map(x=>lines?x:x[2])),min=Math.min(...data.map(x=>lines?x:x[3])),y=p=>245-220*(p-min)/(max-min||1);
 let svg='';
 for(let i=0;i<5;i++){const py=25+i*55;svg+='<path d="M0 '+py+'H940" stroke="#223047"/><text x="950" y="'+(py+5)+'" fill="#8da7bd" font-size="15">'+fmt(max-(max-min)*i/4)+'</text>'}
 if(lines)svg+='<polyline stroke="'+up+'" stroke-width="2.6" fill="none" points="'+data.map((v,i)=>i*bw+','+y(v)).join(' ')+'"/>';
 else data.forEach(([t,o,h,l,c],i)=>{
 const x=(i+.5)*bw,color=c>=o?up:down;
 svg+='<g stroke="'+color+'"><title>'+date(t)+' UTC · O '+fmt(o)+' H '+fmt(h)+' B '+fmt(l)+' C '+fmt(c)+'</title><path d="M'+x+' '+y(l)+'V'+y(h)+'"/><path stroke-width="'+bw*.67+'" d="M'+x+' '+y(o)+'V'+(y(c)===y(o)?y(c)+1:y(c))+'"/></g>';
 if(i%20===0)svg+='<text x="'+i*bw+'" y="276" fill="#91aacf" font-size="15">'+date(t).slice(5)+'</text>'
 });
 by(lines?'equityPlot':'pricePlot').innerHTML=svg
}
function analyze(){
 if(!rows.length)return;
 const a=rows,[f,s,cost,exp,risk]=['ma1','ma2','bps','allocation','cut'].map(id=>by(id).valueAsNumber);
 if(!(Number.isInteger(f)&&Number.isInteger(s)&&2<=f&&f<s&&s<=60&&cost>=0&&cost<=500&&exp>=1&&exp<=100&&risk>=1&&risk<=100)){
 show('labMsg','Paramètres invalides. Moyennes entières de 2 à 60, courte < longue, frais 0–500 et pourcentages 1–100.');by('results').hidden=true;return}
 show('labMsg',label+'  /  '+a.length+' bougies  ·  dernière ouverture '+date(tail(a)[0])+' UTC');
 by('results').hidden=false;
 const z=metrics(a,f,s),k=tail(z),p=tail(a)[4],split=Math.floor(a.length*.7);
 const warnings=[];
 if(k.volume===null||k.volume<.5)warnings.push('Volume faible ou non mesurable');
 if(k.atr/p>.03)warnings.push('ATR supérieur à 3 %');
 if(a.some((b,i)=>i&&b[0]-a[i-1][0]!==period*60))warnings.push('Intervalles irréguliers ou séances fermées');
 if(Date.now()/1000-tail(a)[0]>period*180)warnings.push('Données historiques ou retardées');
 show('flags',warnings.join(' · ')||'Aucune alerte selon les seuils expérimentaux');
 by('facts').replaceChildren();
 for(const [name,value] of [['Clôture',fmt(p)],['Tendance SMA',k.fast===k.slow?'Neutre':k.fast>k.slow?'Haussière':'Baissière'],['RSI · 14',k.rsi.toFixed(1)],['ATR / cours',pct(k.atr/p)],['SMA '+f+' / '+s,fmt(k.fast)+' / '+fmt(k.slow)],['MACD / signal',fmt(k.macd)+' / '+fmt(k.signal)],['Support / résistance',fmt(k.lo)+' / '+fmt(k.hi)],['Volume / moy. 20',k.volume===null?'N/D':k.volume.toFixed(2)+' ×'],['FVG · expérimental',k.fvg],['BOS · expérimental',k.bos]]){
 const el=document.createElement('div');const small=document.createElement('small');small.textContent=name;el.append(small,document.createTextNode(value));by('facts').append(el)}
 graph(a.slice(-80));
 const modes=['SMA','RSI','Cassure','Indice'],mode=by('strategy').value;
 const run=(m,start,end,b)=>simulate(a,z,m,start,end,b/10000,exp/100,risk/100,period);
 const res=run(mode,split,a.length,cost);
 table('scores',['Méthode','Début','Test final','Coûts × 2','Recul max.','Ordres'],modes.map(m=>{
 const r=run(m,split,a.length,cost);return [m,pct(run(m,60,split,cost).net),pct(r.net),pct(run(m,split,a.length,cost*2).net),pct(r.dd),r.ledger.length]}));
 graph(res.curve,true);
 const stress=run(mode,split,a.length,cost*2);
 show('costImpact','Résultat net '+(res.net*100).toFixed(2)+' € · Coûts doublés '+(stress.net*100).toFixed(2)+' € · Recul maximal '+pct(res.dd));
 show('report',mode+' · '+date(a[split][0])+' UTC → '+tail(res.curve).toFixed(2)+' €'+(res.halt?' · seuil de recul atteint':''));
 table('trades',['Ouverture bougie UTC','Action','Prix','Capital après opération'],res.ledger.map(([t,side,px,e])=>[date(t),side,fmt(px),fmt(e)]));
 by('mtPanel').hidden=!account;
 if(account){
 show('account','Démo · Solde '+fmt(account.balance)+' · Valeur '+fmt(account.equity)+' '+account.currency);
 table('positions',['Position','Volume','Résultat ouvert'],account.positions);
 table('deals',['UTC','Actif','Sens','Lots','Prix','Net exécution'],account.deals.map(([t,...rest])=>[date(t),...rest]).reverse())}
}
function horizon(){
 const n=+by('period').value;
 for(const [id,active] of [['scalp',n===1],['day',n===15||n===60],['swing',n>=240]])by(id).setAttribute('aria-pressed',String(active));
 show('horizon',n===1?'Simulation à la minute, sans carnet ni latence. Sortie au premier cours disponible après 5 minutes.':n<=60?'Sortie à la clôture de la dernière bougie UTC sur série continue.':'Les positions peuvent rester ouvertes plusieurs jours.');
}
async function publicBars(symbol,minutes){
 if(!['XBTEUR','ETHEUR'].includes(symbol))throw Error('Choisis XBTEUR ou ETHEUR pour la simulation en euros.');
 try{
 const r=await fetch('https://api.kraken.com/0/public/OHLC?pair='+symbol+'&interval='+minutes,{credentials:'omit',cache:'no-store',signal:AbortSignal.timeout(15000)});
 const obj=await r.json();if(!r.ok||obj.error.length)throw Error();
 const data=Object.values(obj.result).find(Array.isArray);
 return {live:[Number(tail(data)[0]),Number(tail(data)[4])],rows:data.slice(0,-1).map(b=>[0,1,2,3,4,6].map(i=>Number(b[i])))}
 }catch{throw Error('Flux Kraken indisponible dans ce navigateur. Choisis CSV ou Fictif.')}
}
async function loadMarket(){
 horizon();
 const venue=by('venue').value,sym=by('symbol').value.trim(),button=by('refresh');
 const controls=['venue','period','symbol','ohlc','scalp','day','swing','refresh'];
 controls.forEach(id=>by(id).disabled=true);rows=[];account=null;by('results').hidden=true;show('labMsg','Lecture…');
 try{
 period=+by('period').value;
 if(venue==='Fictif'){rows=valid(sample(period));label='SIMULATION · série fictive '+period+' min'}
 else if(venue==='CSV'){
 const file=by('ohlc').files[0];if(!file||file.size>4000000)throw Error('Choisir un fichier CSV de moins de 4 Mo.');
 const [head,...lines]=(await file.text()).trim().split(/\r?\n/);
 if(head.trim().toLowerCase()!=='date,open,high,low,close,volume')throw Error('En-tête attendu : date,open,high,low,close,volume');
 rows=valid(lines.map(line=>{const [d,...v]=line.split(',');if(v.length!==5||v.some(x=>!x.trim())||!(/^\d{4}-\d\d-\d\d$/.test(d)||/Z$/.test(d)))throw Error('Date ISO UTC ou colonnes invalides');return [Date.parse(d)/1000,...v.map(Number)]}));label='CSV · '+file.name
 }else{
 if(venue==='MT5'&&!by('token'))throw Error('MT5 en lecture seule nécessite le serveur Windows.');
 const data=!by('token')?await publicBars(sym,period):await api('/api/market',{venue,symbol:sym,minutes:period});rows=valid(data.rows);account=data.account;label=venue+' · '+sym+' · '+period+' min'+(account?' · volumes de ticks':'')}
 analyze()
 }catch(e){show('labMsg',e.message)}finally{controls.forEach(id=>by(id).disabled=false)}
}
function selectSource(){
 const v=by('venue').value;
 by('symbol').hidden=!['MT5','Kraken'].includes(v);by('ohlc').hidden=v!=='CSV';
 by('symbol').value=v==='MT5'?'EURUSD':'XBTEUR';
 by('results').hidden=true;rows=[];show('labMsg','Choisis les paramètres puis actualise.')
}
if(typeof document!=='undefined'){
 for(const [id,n] of [['scalp',1],['day',15],['swing',240]])by(id).onclick=()=>{by('period').value=String(n);if(by('venue').value==='CSV'){rows=[];by('results').hidden=true;horizon();show('labMsg','Choisis un CSV correspondant à cette durée puis actualise.')}else return loadMarket()};
 by('venue').onchange=selectSource;by('refresh').onclick=loadMarket;
 for(const id of ['period','symbol','ohlc'])by(id).onchange=()=>{horizon();rows=[];by('results').hidden=true;show('labMsg','Actualise la série.')};
 by('settings').onchange=analyze;selectSource();loadMarket()
}
