'use strict';
const $=id=>document.getElementById(id);
const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money=v=>Number.isFinite(v)?v.toLocaleString('fr-FR',{style:'currency',currency:'EUR'}):'—';
const price=v=>Number.isFinite(v)?v.toLocaleString('fr-FR',{maximumFractionDigits:v<1?8:4}):'—';
const pct=v=>Number.isFinite(v)?(v*100).toFixed(2)+' %':'—';
const stamp=t=>t?new Date(t*1000).toLocaleString('fr-FR',{timeZone:'Europe/Paris',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'}):'—';
const date=t=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Paris'}).format(new Date(t*1000));
const fmtStatus={run:'Autonome',pause:'Entrées suspendues',closing:'Liquidation en attente',stop:'Arrêté',locked:'Verrou de risque'};
let state=null,selected=null,chartData=null,chartOffset=0,chartCount=120,marketPage=0,journal=[],journalOffset=0,hasMore=true,current='home',lastChart=0,chartLoading=false,journalLoading=false,revision=0;
const pageSize=10;
async function api(url,body){
 const r=await fetch(url,body===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 const x=await r.json();if(!r.ok)throw Error(x.error||'Erreur serveur');return x;
}
function set(id,val){$(id).textContent=val}
function empty(text){return '<div class="empty">'+esc(text)+'</div>'}
function go(name){
 current=name;document.querySelectorAll('.page').forEach(p=>p.hidden=p.id!==name);
 document.querySelectorAll('nav button').forEach(b=>b.dataset.nav===name?b.setAttribute('aria-current','page'):b.removeAttribute('aria-current'));
 window.scrollTo(0,0);
 if(name==='markets'){renderMarkets();if(!selected&&state?.markets?.length)choose(state.markets[0].symbol);else loadChart()}
 if(name==='history')loadHistory(true);
 if(name==='home'&&state) drawEquity();
}
document.querySelectorAll('[data-nav]').forEach(x=>x.onclick=()=>go(x.dataset.nav));
function statusClass(v){return v>=0?'pos':'neg'}
function entry(e){
 const net=e.type==='VENTE'?'<b class="'+statusClass(e.net)+'">'+esc(money(e.net))+'</b>':e.type==='ACHAT'?'<b>'+esc(money(e.budget))+'</b>':'';
 return '<button class="entry" data-event="'+e.id+'"><div class="topline"><b>'+esc(e.type+' · '+e.symbol)+'</b>'+net+'</div><small>'+esc(stamp(e.time))+'</small><p>'+esc(e.reason)+'</p></button>';
}
function attachEvents(el){el.querySelectorAll('[data-event]').forEach(b=>b.onclick=()=>openEvent(b.dataset.event))}
function positionCard(p){
 return '<button class="entry" data-pair="'+esc(p.symbol)+'"><div class="topline"><b>'+esc(p.name)+'</b><b class="'+statusClass(p.net)+'">'+esc(money(p.net))+'</b></div><div class="rowmeta"><span>Entrée '+esc(price(p.entry))+'</span><span>Actuel '+esc(price(p.mark))+(p.fresh?'':' · périmé')+'</span></div><div class="rowmeta"><span>SL '+esc(price(p.stop))+'</span><span>TP '+esc(price(p.take))+'</span></div><p>'+esc(p.analysis.choice)+' · '+esc(p.analysis.style)+'</p></button>';
}
function render(){
 if(!state)return;
 const s=state,age=s.at-s.heartbeat,stale=!s.heartbeat||age>90,err=s.last_error;
 set('mode',s.demo?'DÉMONSTRATION':'SIMULATION KRAKEN');
 set('connection',stale?'Moteur sans cotation récente · '+(err||'attente du premier cycle'):(err?'Moteur actif · '+err:'Moteur serveur actif · '+(s.demo?'données synthétiques':'cours publics en lecture seule')));
 $('connection').classList.toggle('bad',!!err||stale);
 set('status',fmtStatus[s.status]||s.status);set('total',money(s.total));set('change',(s.total>=100?'+':'')+money(s.total-100)+' / '+pct(s.total/100-1));$('change').className='gain '+statusClass(s.total-100);
 set('cash',money(s.cash));set('invested',money(s.total-s.cash));set('fees',money(s.fees));set('heartbeat','Dernier cycle : '+stamp(s.heartbeat));set('catalog',s.markets.length);set('analyzed',s.stats.analyzed+' actifs analysés');set('realized',money(s.stats.net));set('winrate',s.stats.closed?s.stats.closed+' clôtures · '+pct(s.stats.wins/s.stats.closed)+' gagnantes':'Aucune position clôturée');set('cycle',s.scan_at?'Dernière analyse '+stamp(s.scan_at):'En attente');set('posCount',s.positions.length);
 $('positions').innerHTML=s.positions.length?s.positions.map(positionCard).join(''):empty('Aucune position ouverte. Atlas peut décider de rester liquide.');
 $('positions').querySelectorAll('[data-pair]').forEach(b=>b.onclick=()=>{go('markets');choose(b.dataset.pair)});
 document.querySelectorAll('[data-control]').forEach(b=>b.disabled=!(b.dataset.control==='resume'?['pause','stop'].includes(s.status):b.dataset.control==='pause'?s.status==='run':['run','pause'].includes(s.status)));
 set('scanTotal',s.scanned);set('brainState',stale?'Données en attente':fmtStatus[s.status]);set('brainText',s.scan_at?'Dernière analyse : '+stamp(s.scan_at)+'. '+(s.scan_error?s.scan_error+'. ':'')+'Les marchés sont étudiés progressivement, par rotation. Le score ML et la validation ne suffisent jamais sans les filtres de risque.':'Premier scan en attente. Aucun signal n’est inventé.');
 set('sourceState',s.demo?'Synthétiques':stale?'Indisponibles':'Kraken public');
 set('serverInfo','Cycle cible : '+s.interval+' secondes · dernière cotation '+stamp(s.heartbeat)+' · '+(s.demo?'Base de démonstration isolée':'Base de simulation Kraken'));
 set('eventCount',s.stats.events+' événements');if(current==='home')drawEquity();if(current==='markets')renderMarkets();
}
async function refresh(){
 try{state=await api('/api/state');render();
 if(current==='home'){const events=await api('/api/history?limit=4');$('recent').innerHTML=events.length?events.map(entry).join(''):empty('Le journal est encore vide.');attachEvents($('recent'))}
 if(current==='markets'&&selected&&Date.now()-lastChart>15000)loadChart();
 }catch(e){set('connection','Serveur non connecté. Valeurs précédentes éventuellement périmées.');$('connection').classList.add('bad')}
}
document.querySelectorAll('[data-control]').forEach(b=>b.onclick=async()=>{
 if(b.dataset.control==='stop'&&!confirm('Liquider les positions fictives au prochain cours valide puis arrêter les entrées ?'))return;
 b.disabled=true;
 try{await api('/api/control',{action:b.dataset.control});await refresh()}catch(e){alert(e.message);render()}
});
function matchingMarkets(){
 const query=$('marketSearch').value.toLowerCase(),filter=$('marketFilter').value;
 let arr=(state?.markets||[]).filter(m=>(m.name+' '+m.symbol).toLowerCase().includes(query)&&(filter!=='positions'||m.position));
 if($('marketSort').value==='name')arr.sort((a,b)=>a.name.localeCompare(b.name));return arr;
}
function renderMarkets(){
 const arr=matchingMarkets();marketPage=Math.min(marketPage,Math.max(0,Math.ceil(arr.length/pageSize)-1));
 set('marketCount',arr.length+' paires');set('marketPage',(marketPage+1)+' / '+Math.max(1,Math.ceil(arr.length/pageSize)));
 $('prevMarket').disabled=marketPage<=0;$('nextMarket').disabled=(marketPage+1)*pageSize>=arr.length;
 $('list').innerHTML=arr.slice(marketPage*pageSize,(marketPage+1)*pageSize).map(m=>'<button class="marketrow '+(m.symbol===selected?'selected':'')+'" data-pair="'+esc(m.symbol)+'"><div><b>'+esc(m.name)+'</b><small>'+esc(m.position?'Position ouverte':m.category)+' · Vol. '+esc(m.volume?money(m.volume):'—')+'</small></div><span>'+esc(m.last?price(m.last)+' €':'—')+'</span></button>').join('')||empty('Aucune paire disponible.');
 $('list').querySelectorAll('[data-pair]').forEach(b=>b.onclick=()=>choose(b.dataset.pair));
}
['marketSearch','marketFilter','marketSort'].forEach(id=>$(id).addEventListener('input',()=>{marketPage=0;renderMarkets()}));
$('prevMarket').onclick=()=>{marketPage--;renderMarkets()};$('nextMarket').onclick=()=>{marketPage++;renderMarkets()};
function choose(symbol){
 selected=symbol;chartOffset=0;chartData=null;revision++;renderMarkets();set('symbolName',state?.markets.find(x=>x.symbol===symbol)?.name||symbol);set('quote','—');$('marketAnalysis').innerHTML='';drawMarket();loadChart(true);
 $('marketDetail').scrollIntoView({block:'start',behavior:'smooth'});
}
$('frame').onchange=()=>{chartOffset=0;chartData=null;revision++;drawMarket();loadChart(true)};
$('count').onchange=()=>{chartCount=+$('count').value;chartOffset=0;drawMarket()};
async function loadChart(force=false){
 if(!selected||chartLoading&&!force)return;
 chartLoading=true;const rev=++revision,frame=+$('frame').value,sym=selected;
 try{lastChart=Date.now();const d=await api('/api/chart?symbol='+encodeURIComponent(sym)+'&frame='+frame);
 if(rev!==revision)return;chartData=d;set('symbolName',d.meta.name);set('quote',d.quote?price(d.quote.last)+' €':'—');
 set('chartStatus',d.rows.length?'Dernière bougie close : '+stamp(d.rows.at(-1)[0])+' · '+d.rows.length+' bougies':'Analyse mise en file. Reviens dans quelques instants.');
 $('marketAnalysis').innerHTML=analysisHtml(d.analysis);drawMarket();
 }catch(e){if(rev===revision)set('chartStatus',e.message)}finally{if(rev===revision)chartLoading=false}
}
function analysisHtml(a){
 if(!a)return empty('Aucune analyse disponible sur cet intervalle.');
 const f=a.features,lines=[['Régime',f.regime],['RSI',price(f.rsi)],['ATR',price(f.atr)],['SMA 10',price(f.sma10)],['SMA 30',price(f.sma30)],['Volume moyen',price(f.volume_ratio)+'×'],['Support',price(f.support)],['Résistance',price(f.resistance)],['Structure',f.pattern],['Bougie',f.candle],['MACD',price(f.macd)],['Signal MACD',price(f.macd_signal)],['Bollinger haut',price(f.band_upper)],['Bollinger bas',price(f.band_lower)],['FVG (contexte)',f.fvg]];
 let h='<h3>Analyse · '+esc(a.style)+' · '+esc(stamp(a.at))+'</h3><div class="model"><strong>'+esc(a.decision||a.choice||'Abstention')+'</strong><p>'+esc(a.explanation)+'</p></div><div class="facts">'+lines.map(([k,v])=>'<div class="fact"><small>'+esc(k)+'</small><b>'+esc(v)+'</b></div>').join('')+'</div><h3>Validation chronologique</h3>';
 if(a.evidence?.length)h+='<div class="model"><strong>Éléments motivant le signal</strong>'+a.evidence.map(x=>'<p>'+esc(x)+'</p>').join('')+'</div>';
 if(a.cautions?.length)h+='<div class="model"><strong>Signaux défavorables / limites</strong>'+a.cautions.map(x=>'<p>'+esc(x)+'</p>').join('')+'</div>';
 if(a.plan)h+='<div class="model"><strong>Plan de risque</strong><p>'+esc(a.plan.reason)+'</p><p>Budget '+esc(money(a.plan.budget))+' · risque estimé '+esc(money(a.plan.estimated_risk))+' · spread '+esc(pct(a.plan.spread))+'</p></div>';
 h+=a.models.map(m=>'<div class="model"><div class="topline"><strong>'+esc(m.kind)+'</strong><span class="'+(m.eligible?'pos':'warn')+'">'+esc(m.eligible?'Admissible':'Non validée')+'</span></div><p>'+esc(m.reason)+'</p><p>Entraînement '+m.train+' · test '+m.test+' · opérations proxy '+m.valid+'</p><p>Résultat moyen net '+esc(pct(m.net))+' · score ML '+esc(pct(m.prob))+'</p></div>').join('');
 if(a.paper_feedback)h+='<p>Retour des opérations fictives · '+esc(a.paper_feedback.count)+' clôtures · '+esc(money(a.paper_feedback.net))+' net.</p>';
 return h+'<p class="note">Indicateurs calculés sur bougies closes. Validation à horizon fixe ; ce n’est ni une garantie ni un backtest complet des stops.</p>';
}
function histMatch(e){
 const filter=$('histFilter').value,day=$('histDate').value,sym=$('histSymbol').value.toLowerCase();
 return (!day||date(e.time)===day)&&(!sym||e.symbol.toLowerCase().includes(sym))&&(filter==='all'||filter===e.type||(filter==='Gain'&&e.type==='VENTE'&&e.net>0)||(filter==='Perte'&&e.type==='VENTE'&&e.net<0));
}
function renderHistory(){
 const list=journal.filter(histMatch);
 $('journal').innerHTML=list.length?list.map(entry).join(''):empty(hasMore?'Aucun résultat dans les événements chargés. Charge la suite si nécessaire.':'Aucune opération correspondant aux filtres.');
 attachEvents($('journal'));$('more').disabled=!hasMore||journalLoading;
}
async function loadHistory(reset=false){
 if(journalLoading)return;journalLoading=true;
 if(reset){journal=[];journalOffset=0;hasMore=true}
 try{const rows=await api('/api/history?limit=100'+(journal.length?'&before='+journal.at(-1).id:''));journal.push(...rows);journalOffset+=rows.length;hasMore=rows.length===100;}catch(e){set('eventCount','Historique indisponible')}finally{journalLoading=false;renderHistory()}
}
$('more').onclick=()=>loadHistory();['histDate','histSymbol','histFilter'].forEach(id=>$(id).addEventListener('input',renderHistory));
$('filterReset').onclick=()=>{$('histDate').value='';$('histSymbol').value='';$('histFilter').value='all';renderHistory()};
async function openEvent(id){
 try{const e=await api('/api/event?id='+encodeURIComponent(id));
 set('tradeTitle',e.type+' · '+e.symbol);const a=e.analysis;
 const fields=[['Date',stamp(e.time)],['Prix exécuté simulé',price(e.price)],['Budget',money(e.budget)],['Frais',money(e.fee)],['Résultat net',money(e.net)],['Stop loss',price(e.stop??e.exit_stop)],['Take profit',price(e.take)]];
 $('tradeDetail').innerHTML='<p>'+esc(e.reason)+'</p><div class="facts">'+fields.filter(x=>x[1]!=='—').map(([k,v])=>'<div class="fact"><small>'+esc(k)+'</small><b>'+esc(v)+'</b></div>').join('')+'</div>'+(e.review?'<div class="model"><strong>Bilan après clôture</strong><p>'+esc(e.review)+'</p></div>':'')+analysisHtml(a);
 $('tradeChart').hidden=!a;$('tradeChartNote').hidden=!a;$('tradeDialog').showModal();
 if(a)drawCandles($('tradeChart'),a.chart,a,{entry:e.entry??e.price,stop:e.stop??e.exit_stop,take:e.take},0,a.chart.length);
 }catch(e){alert(e.message)}
}
$('closeDialog').onclick=()=>$('tradeDialog').close();
$('expand').onclick=()=>{let on=$('marketDetail').classList.toggle('full');set('expand',on?'Réduire':'Agrandir');drawMarket()};
function canvasCtx(el){const {width,height}=el.getBoundingClientRect();if(!width||!height)return null;const ratio=Math.min(2,window.devicePixelRatio||1);el.width=width*ratio;el.height=height*ratio;const ctx=el.getContext('2d');ctx.scale(ratio,ratio);return [ctx,width,height]}
function drawEquity(){
 const c=canvasCtx($('equityChart'));if(!c)return;const [ctx,w,h]=c;const arr=state?.stats.curve||[];if(arr.length<2){ctx.fillStyle='#a1b4cb';ctx.font='12px system-ui';ctx.fillText('Historique en construction',10,40);return}
 const vals=arr.map(a=>a[1]);const mn=Math.min(...vals,100)-.01,mx=Math.max(...vals,100)+.01;ctx.strokeStyle='#73eaca';ctx.lineWidth=2;ctx.beginPath();vals.forEach((v,i)=>{const x=8+i/(vals.length-1)*(w-16),y=8+(mx-v)/(mx-mn)*(h-16);i?ctx.lineTo(x,y):ctx.moveTo(x,y)});ctx.stroke();
}
function drawCandles(el,rows,a,levels,offset,count){
 const cc=canvasCtx(el);if(!cc)return;const [ctx,w,h]=cc;
 if(!rows?.length){ctx.font='13px system-ui';ctx.fillStyle='#a1b4cb';ctx.fillText('En attente des bougies',12,35);return}
 const end=Math.max(1,rows.length-offset),slice=rows.slice(Math.max(0,end-count),end);
 const left=8,right=Math.min(80,w*.22),top=18,bottom=28,ww=w-left-right,hh=h-top-bottom,
    marks=[['Support',a?.features?.support,'#77c6ee'],['Résistance',a?.features?.resistance,'#e3bf7b'],['Entrée',levels?.entry,'#b1b8ff'],['SL',levels?.stop,'#ffa59a'],['TP',levels?.take,'#73eaca']].filter(v=>Number.isFinite(v[1])&&v[1]>0);
 let hi=Math.max(...slice.map(v=>v[2]),...marks.map(v=>v[1])),lo=Math.min(...slice.map(v=>v[3]),...marks.map(v=>v[1]));let pad=Math.max((hi-lo)*.08,hi*.0002);hi+=pad;lo-=pad;const y=p=>top+(hi-p)/(hi-lo)*hh,dx=ww/slice.length;
 ctx.font='10px system-ui';ctx.lineWidth=1;
 for(let i=0;i<5;i++){const v=hi-(hi-lo)*i/4,yy=y(v);ctx.strokeStyle='#203346';ctx.beginPath();ctx.moveTo(left,yy);ctx.lineTo(w-right,yy);ctx.stroke();ctx.fillStyle='#a1b4cb';ctx.fillText(price(v),w-right+4,yy+3);}
 slice.forEach((r,i)=>{let x=left+(i+.5)*dx;ctx.strokeStyle=ctx.fillStyle=r[4]>=r[1]?'#72dcb8':'#ee928d';ctx.beginPath();ctx.moveTo(x,y(r[2]));ctx.lineTo(x,y(r[3]));ctx.stroke();ctx.fillRect(x-Math.min(5,dx*.32),Math.min(y(r[1]),y(r[4])),Math.min(10,dx*.64),Math.max(1,Math.abs(y(r[1])-y(r[4]))));});
 const trend=a?.features?.trendline;if(trend){const [t1,p1,t2,p2]=trend;const i1=slice.findIndex(r=>r[0]===t1),i2=slice.findIndex(r=>r[0]===t2);if(i1>=0&&i2>=0){ctx.strokeStyle='#bba6ff';ctx.lineWidth=1.5;ctx.beginPath();ctx.moveTo(left+(i1+.5)*dx,y(p1));ctx.lineTo(left+(i2+.5)*dx,y(p2));ctx.stroke();ctx.fillStyle='#bba6ff';ctx.fillText('Tendance',left+(i1+.5)*dx,Math.max(12,y(p1)-4));}}
 for(const [label,p,color] of marks){let yy=y(p);ctx.strokeStyle=color;ctx.setLineDash([5,4]);ctx.beginPath();ctx.moveTo(left,yy);ctx.lineTo(w-right,yy);ctx.stroke();ctx.setLineDash([]);ctx.fillStyle=color;ctx.fillText(label,left+4,Math.max(12,yy-3));}
 for(let i=0;i<3;i++){const idx=Math.floor((slice.length-1)*i/2),x=left+idx*dx;ctx.fillStyle='#a1b4cb';ctx.fillText(stamp(slice[idx][0]).slice(0,11),Math.min(x,w-86),h-8);}
 el._data={slice,left,dx};
}
function drawMarket(){drawCandles($('marketChart'),chartData?.rows,chartData?.analysis,state?.positions.find(p=>p.symbol===selected),chartOffset,chartCount)}
function zoom(f){chartCount=Math.round(Math.max(15,Math.min(720,chartCount*f)));drawMarket()}
$('zoomIn').onclick=()=>zoom(.7);$('zoomOut').onclick=()=>zoom(1.4);
$('older').onclick=()=>{chartOffset=Math.min(Math.max(0,(chartData?.rows.length||0)-chartCount),chartOffset+Math.max(1,Math.floor(chartCount/3)));drawMarket()};
$('newer').onclick=()=>{chartOffset=Math.max(0,chartOffset-Math.max(1,Math.floor(chartCount/3)));drawMarket()};
$('latest').onclick=()=>{chartOffset=0;drawMarket()};
const canvas=$('marketChart'),points=new Map();let pinch=0;
canvas.addEventListener('pointerdown',e=>{canvas.setPointerCapture(e.pointerId);points.set(e.pointerId,[e.clientX,e.clientY]);if(points.size===2){let [a,b]=points.values();pinch=Math.hypot(a[0]-b[0],a[1]-b[1])}});
canvas.addEventListener('pointermove',e=>{if(!points.has(e.pointerId))return;points.set(e.pointerId,[e.clientX,e.clientY]);if(points.size===2){const [a,b]=points.values(),d=Math.hypot(a[0]-b[0],a[1]-b[1]);if(pinch&&Math.abs(d-pinch)>15){zoom(pinch/d);pinch=d}}else{const d=canvas._data;if(d){const i=Math.max(0,Math.min(d.slice.length-1,Math.floor((e.clientX-canvas.getBoundingClientRect().left-d.left)/d.dx))),r=d.slice[i];set('readout',stamp(r[0])+' · O '+price(r[1])+' · H '+price(r[2])+' · B '+price(r[3])+' · C '+price(r[4]))}}});
['pointerup','pointercancel'].forEach(x=>canvas.addEventListener(x,e=>{points.delete(e.pointerId);pinch=0}));
canvas.addEventListener('click',e=>{const d=canvas._data;if(!d)return;const i=Math.max(0,Math.min(d.slice.length-1,Math.floor((e.clientX-canvas.getBoundingClientRect().left-d.left)/d.dx))),r=d.slice[i];set('readout',stamp(r[0])+' · O '+price(r[1])+' · H '+price(r[2])+' · B '+price(r[3])+' · C '+price(r[4]))});
$('research').onclick=async()=>{const f=$('csvFile').files[0];if(!f){set('researchResults','Sélectionne un CSV.');return}if(f.size>4000000){set('researchResults','Fichier trop volumineux (4 Mo maximum).');return}
 $('research').disabled=true;set('researchResults','Analyse…');try{const d=await api('/api/research',{csv:await f.text(),frame:+$('csvFrame').value});$('researchResults').innerHTML=analysisHtml(d.analysis);$('researchChart').hidden=false;drawCandles($('researchChart'),d.rows,d.analysis,null,0,120)}catch(e){set('researchResults',e.message);$('researchChart').hidden=true}finally{$('research').disabled=false}};
window.addEventListener('resize',()=>{if(current==='home')drawEquity();if(current==='markets')drawMarket()});refresh();setInterval(refresh,5000);
