'use strict';
const paperCoins=['BTC','ETH'],paperKey='TradeIA.atlas.paper19.v2',commission=.004;
function freshPaper(){
 return {cash:100,units:{BTC:0,ETH:0},basis:{BTC:0,ETH:0},fees:0,peak:100,status:'idle',last:0,events:[],marks:{BTC:0,ETH:0},updated:0}
}
function paperValue(p){
 return p.cash+paperCoins.reduce((sum,c)=>sum+p.units[c]*p.marks[c],0)
}
function record(p,message,ts=Date.now(),meta={}){
 p.events.unshift({message,ts,...meta});p.events.length=Math.min(500,p.events.length)
}
function paperFeed(raw,now){
 const a=valid(raw.rows),bar=tail(a),live=raw.live;
 if(!live||live[0]!==Math.floor(now/900000)*900||live[0]-bar[0]!==900||!Number.isFinite(live[1])||live[1]<=0||
 a.slice(-60).some((b,i,list)=>i&&b[0]-list[i-1][0]!==900))throw Error('Bougies décalées ou incomplètes');
 const closes=a.slice(-60).map(b=>b[4]);
 return {ts:bar[0],price:live[1],bull:mean(closes.slice(-10))>mean(closes.slice(-30)),closes,bars:a.slice(-120)}
}
function paperTick(input,f,now){
 const p=JSON.parse(JSON.stringify(input));
 if(f.BTC.ts!==f.ETH.ts||f.BTC.ts<p.last)throw Error('Horaires incompatibles');
 for(const c of paperCoins)p.marks[c]=f[c].price;
 p.updated=now;
 if(!['run','closing'].includes(p.status))return p;
 let value=paperValue(p);
 p.peak=Math.max(value,p.peak);
 const stop=p.status==='closing',blocked=value<=p.peak*.9;
 const exit=stop||blocked;
 if(!exit&&p.last===f.BTC.ts)return p;
 p.last=f.BTC.ts;
 for(const c of paperCoins){
  const px=f[c].price;
  if(p.units[c]&&(exit||!f[c].bull)){
   const gross=p.units[c]*px,fee=gross*commission;
   const pnl=gross-fee-p.basis[c];p.cash+=gross-fee;p.fees+=fee;p.units[c]=0;p.basis[c]=0;
   record(p,'Vente '+c+' · '+euro(gross-fee)+' net à '+euro(px)+' · frais '+euro(fee)+' · '+(blocked?'Limite de recul':stop?'Arrêt demandé':'SMA 10 ≤ SMA 30'),now,{coin:c,side:'sell',pnl,price:px})
  }
 }
 if(exit){
  p.status=blocked?'locked':'idle';

  record(p,blocked?'Limite de recul atteinte · simulation bloquée':'Simulation arrêtée · aucune position',now)
 }else{
  for(const c of paperCoins){
   if(!p.units[c]&&f[c].bull){
    const budget=Math.min(value*.25,p.cash),gross=budget/(1+commission);
    if(budget<=0)continue;
    p.cash-=budget;p.fees+=budget-gross;p.units[c]=gross/f[c].price;p.basis[c]=budget;
    record(p,'Achat '+c+' · '+euro(budget)+' à '+euro(f[c].price)+' · frais '+euro(budget-gross)+' · SMA 10 > SMA 30',now,{coin:c,side:'buy',price:f[c].price})
   }
  }
 }
 return p
}
const euro=x=>x.toLocaleString('fr-FR',{style:'currency',currency:'EUR'});
function startPaperUI(){
 const paris=t=>new Date(t).toLocaleString('fr-FR',{timeZone:'Europe/Paris',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'});
 let p,loading=false;
 const read=()=>JSON.parse(localStorage.getItem(paperKey)||'null')||freshPaper();
 function save(next){
  localStorage.setItem(paperKey,JSON.stringify(next));p=next;paint()
 }
 function paint(){
  const v=paperValue(p);
  show('pTotal',euro(v));show('pGain',(v>=100?'+':'')+euro(v-100));by('pGain').style.color=v>=100?'#8ceccc':'#ff9b94';
  show('pCash',euro(p.cash));show('pHold',euro(v-p.cash));show('pFees',euro(p.fees));
  show('pState',({idle:'À l’arrêt',run:'Activée',pause:'Suspendue',closing:'Sortie en attente',locked:'Bloquée'})[p.status]);
  by('pRun').disabled=!['idle','pause'].includes(p.status);by('pPause').disabled=p.status!=='run';
  by('pStop').disabled=!['run','pause'].includes(p.status);by('pReset').disabled=!['idle','locked'].includes(p.status);
  const log=by('pLog');log.replaceChildren();
  if(!p.events.length)log.textContent='Aucune opération. Démarre la simulation pour suivre les prochaines décisions.';
  for(const event of p.events.slice(0,3)){
   const el=document.createElement('article'),time=document.createElement('b');
   time.textContent=paris(event.ts);el.append(time,document.createTextNode('\n'+event.message));log.append(el)
  }
  if(typeof receiveHistory==='function')receiveHistory(p.events);
  for(const c of paperCoins)show('pos'+c,p.units[c]?'Position · '+euro(p.units[c]*p.marks[c]):'Hors position')
 }
 function prices(f){
  for(const c of paperCoins){
   const a=f[c].closes.slice(-30),min=Math.min(...a),h=Math.max(...a)-min||1;
   show('price'+c,euro(f[c].price));show('sig'+c,f[c].bull?'SMA 10 > 30':'SMA 10 ≤ 30');
   by('line'+c).setAttribute('points',a.map((v,i)=>[i*6,39-36*(v-min)/h].join(',')).join(' '));
  }
  if(typeof receiveFeeds==='function')receiveFeeds(f);
 }
 async function refresh(){
  if(loading||document.hidden)return;
  loading=true;by('pSync').disabled=true;
  try{
   const bars=await Promise.all(['XBTEUR','ETHEUR'].map(pair=>publicBars(pair,15)));
   if(document.hidden)return;
   const now=Date.now(),f={BTC:paperFeed(bars[0],now),ETH:paperFeed(bars[1],now)};
   save(paperTick(read(),f,now));prices(f);
   show('pStatus','Kraken · '+paris(now)+' · Actualisation chaque minute')
  }catch{
   show('pStatus','Actualisation impossible. Dernière valorisation conservée'+(p.updated?' du '+paris(p.updated):'')+'. Opérations suspendues jusqu’au retour des deux flux et du stockage.')
  }finally{loading=false;by('pSync').disabled=false}
 }
 function change(state){
  try{
   const next=read();
   if(state==='reset'){
    if(['idle','locked'].includes(next.status)&&confirm('Effacer le journal et repartir avec 100 € fictifs ?'))save(freshPaper());
    return
   }
   if(!({run:['idle','pause'],pause:['run'],closing:['run','pause']})[state].includes(next.status))return;
   next.status=state;record(next,({run:'Simulation activée',pause:'Pause · positions conservées',closing:'Arrêt demandé'})[state]);
   save(next);refresh()
  }catch{show('pStatus','Stockage local indisponible. Simulation interrompue.')}
 }
 for(const c of paperCoins){
  const el=document.createElement('div');el.className='passet';
  el.innerHTML='<small>'+c+' / EUR</small><h3 id="price'+c+'">—</h3><svg viewBox="0 0 174 42" aria-label="30 dernières clôtures"><polyline id="line'+c+'" fill="none" stroke="'+(c==='BTC'?'#75e7c3':'#99b3ff')+'" stroke-width="2"/></svg><small id="sig'+c+'"></small><br><b id="pos'+c+'"></b>';
  el.tabIndex=0;el.setAttribute('role','button');el.setAttribute('aria-label','Agrandir le graphique '+c);el.onclick=()=>{if(typeof openChart==='function')openChart(c)};el.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();el.onclick()}};by('pAssets').append(el)
 }
 try{p=read();paint()}catch{show('pStatus','Sauvegarde inaccessible. Autorise le stockage local.');return}
 for(const [id,state] of Object.entries({pRun:'run',pPause:'pause',pStop:'closing',pReset:'reset'}))by(id).onclick=()=>change(state);
 by('pSync').onclick=refresh;
 window.addEventListener('storage',e=>{if(e.key===paperKey){p=read();paint()}});
 document.addEventListener('visibilitychange',refresh);setInterval(refresh,60000);refresh()
}
if(typeof window!=='undefined')startPaperUI()
