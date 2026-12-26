'use strict';
const $=id=>document.getElementById(id);
const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money=v=>Number.isFinite(v)?v.toLocaleString('fr-FR',{style:'currency',currency:'USD',currencyDisplay:'narrowSymbol'}):'—';
const price=v=>Number.isFinite(v)?v.toLocaleString('fr-FR',{maximumFractionDigits:v<1?8:4}):'—';
const pct=v=>Number.isFinite(v)?(v*100).toFixed(2).replace('.',',')+' %':'—';
const stamp=t=>t?new Date(t*1000).toLocaleString('fr-FR',{timeZone:'Europe/Paris',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'}):'—';
const wait=()=>{const n=state?.fast?36e5:144e5;return n-Date.now()%n};
const nextCandle=()=>new Date((Math.floor(Date.now()/(state?.fast?36e5:144e5))+1)*(state?.fast?36e5:144e5)).toLocaleTimeString('fr-FR',{timeZone:'Europe/Paris',hour:'2-digit',minute:'2-digit'}).replace(':',' h ');
const date=t=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Paris'}).format(new Date(t*1000));
const fmtStatus={run:'En marche',pause:'En pause',closing:'Vente en cours',stop:'Arrêté',locked:'Bloqué par la limite de perte'};
let lastStatus='run',state=null,selected=null,chartData=null,chartOffset=0,chartCount=120,marketPage=0,journal=[],journalOffset=0,hasMore=true,current='home',lastChart=0,chartLoading=false,journalLoading=false,revision=0;
const pageSize=10;
async function api(url,body){
 const r=await fetch(url,body===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 if(r.status===401){location.replace('/');throw Error('Connexion requise')}
 const x=await r.json();if(!r.ok)throw Error(x.error||'Erreur serveur');return x;
}
function set(id,val){const el=$(id);val=String(val);if(el.textContent!==val)el.textContent=val}
const drawn=new WeakMap();
// Rewrites a block only when it really changed, so animations do not replay at each refresh.
function put(el,html){if(drawn.get(el)===html)return false;drawn.set(el,html);el.innerHTML=html;layBars(el);return true}
const signed=v=>Number.isFinite(v)?(v>=0?'+':'')+money(v):'—';
const calm=matchMedia('(prefers-reduced-motion: reduce)');
function empty(text){return '<div class="empty">'+esc(text)+'</div>'}
function go(name){
 current=name;document.querySelectorAll('.page').forEach(p=>p.hidden=p.id!==name);
 document.querySelectorAll('nav button').forEach(b=>b.dataset.nav===(name==='stats'?'history':name)?b.setAttribute('aria-current','page'):b.removeAttribute('aria-current'));
 window.scrollTo(0,0);moveNav();
 if(name==='stats')loadStats();
 if(name==='brain')loadNews();
 if(name==='markets')refresh().then(()=>{if(current!=='markets')return;renderMarkets();if(!selected&&state?.markets?.length)choose(state.markets[0].symbol,true);else loadChart()});
 if(name==='history')loadHistory(true);
 if(name==='home'&&state) growEquity();
}
document.querySelectorAll('[data-nav]').forEach(x=>x.onclick=()=>go(x.dataset.nav));
function statusClass(v){return v>=0?'pos':'neg'}
const kind=e=>e.type==='ORDRE'?e.order.toUpperCase()+' EN ATTENTE':e.type==='ANNULÉ'?e.order.toUpperCase()+' ANNULÉ':e.side==='short'?(e.type==='ACHAT'?'PARI À LA BAISSE':e.type==='VENTE'?'FIN DU PARI':e.type):e.type;
// One line per trade: name and result. The rest unfolds, and stays open across refreshes.
const opened=new Set();
document.addEventListener('toggle',e=>{const k=e.target.dataset?.row;if(k)e.target.open?opened.add(k):opened.delete(k)},true);
function row(key,look,name,tag,right,body){return '<details class="entry row '+look+'" data-row="'+esc(key)+'"'+(opened.has(key)?' open':'')+'><summary><span><b>'+esc(name)+'</b>'+tag+'</span>'+right+'</summary>'+body+'</details>'}
const tagOf=(text,down)=>' <span class="tag'+(down?' down':'')+'">'+esc(text)+'</span>';
const times=v=>'×'+(Math.round(v*10)/10+'').replace('.',',');
function entry(e){
 const net=e.type==='VENTE'?'<b class="'+statusClass(e.net)+'">'+esc(signed(e.net))+'</b>':e.type==='ACHAT'?'<b>'+esc(money(e.budget))+'</b>':'',sys=e.symbol==='—';
 return row('e'+e.id,e.type==='ACHAT'?'buy':e.type==='VENTE'?(e.net>=0?'win':'loss'):'',sys?'Système':e.name||e.symbol,sys?'':' <small>'+esc((e.test?'Test · ':'')+label(e))+'</small>',net||'<small>'+esc(stamp(e.time).slice(0,11))+'</small>','<small>'+esc(stamp(e.time))+'</small><p>'+esc(e.plain||e.reason)+'</p>'+(sys?'':'<button class="ghost" data-event="'+e.id+'">Voir le détail</button>'));
}
const label=e=>e.type==='ORDRE'?'Ordre en attente':e.type==='ANNULÉ'?'Ordre annulé':e.side==='short'?(e.type==='ACHAT'?'Pari à la baisse':'Fin du pari'):e.type==='ACHAT'?'Achat':'Vente';
function attachEvents(el){el.querySelectorAll('[data-event]').forEach(b=>b.onclick=()=>openEvent(b.dataset.event))}
function positionCard(p){
 const warn=p.watch&&p.watch.state!=='ok'?' <i class="eye '+p.watch.state+'"></i>':'';
 return row('p'+p.symbol,p.net>=0?'win':'loss',p.label,tagOf(!p.fast?'Lent':p.style==='Éclair'?'Éclair':'Rapide')+(p.side==='short'?tagOf('à la baisse',true):'')+(p.lev>1?tagOf(times(p.lev)):'')+warn,'<b class="'+statusClass(p.net)+'">'+esc(signed(p.net))+'</b>'+strip(p),
  track(p)+ends(p)+'<div class="rowmeta"><span>Entrée '+esc(price(p.entry))+'</span><span>Actuel '+esc(price(p.mark))+(p.fresh?'':' · périmé')+'</span><span>Ouvert depuis '+esc(lasting(state.at-p.opened))+'</span>'+(p.expires?'<span>Fermé au plus tard le '+esc(stamp(p.expires).slice(0,11))+'</span>':'')+'</div>'+watchHtml(p.watch)+'<button class="ghost" data-pair="'+esc(p.symbol)+'">Voir le graphique</button>');
}
// Thin line under each trade: to the right it wins, to the left it loses.
const reach=p=>{const up=p.side!=='short',gain=up?p.mark-p.entry:p.entry-p.mark,full=gain>=0?(p.take?Math.abs(p.take-p.entry):p.risk*2):Math.abs(p.entry-(p.initial_stop||p.stop));return full&&gain>=0===p.net>=0?Math.max(-1,Math.min(1,gain/full)):0};
const strip=p=>'<span class="strip"><i data-reach="'+reach(p).toFixed(2)+'"></i></span>';
function layStrips(el){el.querySelectorAll('[data-reach]').forEach(i=>{const v=+i.dataset.reach;i.className=v>=0?'up':'down';i.style.width=Math.abs(v)*50+'%';i.style.left=v>=0?'50%':50+v*50+'%'})}
const ends=p=>'<div class="ends"><span>Stop '+esc(price(p.stop))+'</span><span>'+(p.take?'Objectif '+esc(price(p.take)):'Suit la tendance')+'</span></div>';
// Where the price stands between the stop and the target.
const trackAt=v=>'<div class="track"><i data-at="'+(v*100).toFixed(1)+'"></i></div>';
function layBars(el){layStrips(el);el.querySelectorAll('[data-at]').forEach(i=>i.style.left=i.dataset.at+'%');el.querySelectorAll('[data-w]').forEach(i=>i.style.width=i.dataset.w+'%')}
function track(p){if(p.side==='short'){const end=p.take||Math.min(p.low,p.entry-p.risk);return trackAt(Math.max(0,Math.min(1,(p.stop-p.mark)/(p.stop-end))))}return trackAt(Math.max(0,Math.min(1,(p.mark-p.stop)/((p.take||Math.max(p.high,p.entry+p.risk))-p.stop))))}
let shown=null,counting=0;
function countTo(v){
 const el=$('total');if(shown===null||calm.matches||Math.abs(v-shown)<.005){shown=v;el.textContent=money(v);return}
 const from=shown,t0=performance.now();shown=v;cancelAnimationFrame(counting);
 el.classList.remove('up','down');void el.offsetWidth;el.classList.add(v>from?'up':'down');
 (function step(t){const k=Math.min(1,Math.max(0,(t-t0)/900)),e=1-(1-k)**3;el.textContent=money(from+(v-from)*e);if(k<1)counting=requestAnimationFrame(step)})(t0);
}
function render(){
 if(!state)return;
 const s=state,age=s.at-s.heartbeat,stale=!s.heartbeat||age>90,err=s.last_error;
 set('mode',s.demo?'DÉMONSTRATION':'SIMULATION KRAKEN');
 set('connection',stale?'Moteur sans cotation récente · '+(err||'attente du premier cycle'):(err?'Moteur actif · '+err:'Moteur serveur actif · '+(s.demo?'données synthétiques':'cours publics en lecture seule')));
 $('connection').classList.toggle('bad',!!err||stale);$('connection').hidden=!err&&!stale;
 set('status',fmtStatus[s.status]||s.status);countTo(s.total);const gain=s.total-s.start;set('change',signed(gain)+' ('+(gain>=0?'+':'')+pct(gain/s.start)+')');$('change').className='gain '+statusClass(gain);set('benchName',s.bench_name);set('vsAtlas',pct(gain/s.start));set('vsBtc',s.bench?pct(s.bench/s.start-1):'—');
 set('cash',money(s.cash));set('invested',money(s.total-s.cash));set('fees',money(s.fees));set('closedLabel',s.stats.closed?s.stats.closed+' trade'+(s.stats.closed>1?'s':'')+' terminé'+(s.stats.closed>1?'s':''):'Trades terminés');set('catalog',s.catalog);set('realized',s.stats.closed?signed(s.stats.net):'—');$('realized').className=s.stats.closed?statusClass(s.stats.net):'';set('nextScan',s.status==='run'?'dans '+Math.max(1,Math.ceil(wait()/6e4))+' min, à '+nextCandle():s.status==='locked'?'Bloqué par la limite de perte':'En pause');if(s.status!==lastStatus){lastStatus=s.status;if(s.status!=='run')$('controls').open=true}set('posCount',s.positions.length);const open=s.positions.reduce((a,p)=>a+p.net,0);set('posSum',s.positions.length?s.positions.length+' ouvert'+(s.positions.length>1?'s':'')+', '+signed(open):'');
 const day=s.total-s.day_start;set('today',signed(Math.abs(day)<.005?0:day));$('today').className=statusClass(Math.abs(day)<.005?0:day);
 const h=s.hour||{};set('lastScan',s.fast&&h.looked?'Dernière : '+h.looked+' cryptos regardées, '+(h.taken?h.taken+' trade'+(h.taken>1?'s':'')+' pris':'aucun bon signal')+'.':'');$('hourBar').style.width=s.status==='run'?100-wait()/(s.fast?36e3:144e3)+'%':'0';
 if(put($('positions'),s.positions.length?s.positions.map(positionCard).join(''):empty(s.guard&&s.market_up===false?s.shorts?'Aucune position ouverte. Le marché global baisse : Atlas cherche des paris à la baisse.':'Aucune position ouverte. Le marché global baisse : Atlas reste à l’écart. À changer dans Réglages.':'Aucune position ouverte. Atlas attend un bon signal.')))$('positions').querySelectorAll('[data-pair]').forEach(b=>b.onclick=()=>{go('markets');choose(b.dataset.pair)});
 document.querySelectorAll('[data-control]').forEach(b=>b.disabled=b.dataset.control!=='restart'&&!(b.dataset.control==='resume'?['pause','stop'].includes(s.status):b.dataset.control==='pause'?s.status==='run':['run','pause'].includes(s.status)));
 set('scanTotal',s.scanned);set('brainState',stale?'Données en attente':fmtStatus[s.status]);set('brainText',s.scan_at?'Dernière analyse : '+stamp(s.scan_at)+'. '+(s.scan_error?s.scan_error+'. ':''):'Première analyse en attente.');
 set('sourceState',s.demo?'Synthétiques':stale?'Indisponibles':'Kraken public');
 set('serverInfo','Atlas '+s.version+' · prix mis à jour le '+stamp(s.heartbeat)+' · toutes les '+s.interval+' s');
 set('orderCount',s.orders.length);$('orderBox').hidden=!s.orders.length;if(put($('orders'),s.orders.length?s.orders.map(orderCard).join(''):empty('Aucun ordre en attente.')))$('orders').querySelectorAll('[data-cancel]').forEach(b=>b.onclick=async()=>{b.disabled=true;try{await api('/api/cancel-order',{symbol:b.dataset.cancel});await refresh()}catch(e){alert(e.message)}});
 set('fear',s.fear==null?(s.demo?'Coupé en démo':'En attente'):s.fear+' sur 100'+(s.fear<=25?' · peur':s.fear>=75?' · avidité':''));set('coinState',s.demo?'Coupées en démo':s.coins?s.coins+' projets':(s.source_error||'En attente'));
 set('maxPositions',s.max_positions+(s.fast?' lentes, '+(20+(s.spark?5:0))+' rapides':''));$('fast').checked=s.fast;$('spark').checked=s.spark;$('spark').disabled=!s.fast;set('maxExposure',pct(s.max_exposure).replace(',00',''));set('positionCap',pct(s.position_cap).replace(',00',''));if(document.activeElement!==$('tradeMode'))$('tradeMode').value=s.mode;set('followed',{expert:20,agressif:120}[s.mode]||60);set('modeText',s.mode==='expert'?'Les 20 marchés les plus échangés, 12 positions au maximum. C’est le réglage qui a le mieux tenu sur deux ans, avec un gain fragile.':s.mode==='agressif'?'120 marchés, 12 positions au maximum. Plus de trades, mais il perd dans le test sur deux ans.':'60 marchés, 6 positions au maximum, 60 % du portefeuille investi au plus.');if(document.activeElement!==$('leverage'))$('leverage').value=s.leverage;set('perTrade',s.leverage==='auto'?'de '+s.risk_usd+' à '+s.risk_usd*2+' $ ':'environ '+s.risk_usd*s.leverage+' $');set('dayLimit','à −'+Math.round(s.limits[0]*100)+' %');set('totalLimit','à −'+Math.round(s.limits[1]*100)+' %');
 set('leverageText',s.leverage==='auto'?'×1 en temps normal, ×2 quand le Bitcoin monte, que le prix est au plus haut depuis 60 jours et que le marché est calme.':s.leverage===1?'Environ '+s.risk_usd+' $ perdus si le stop est touché.':'Gains et pertes multipliés par '+s.leverage+' : environ '+s.risk_usd*s.leverage+' $ perdus si le stop est touché. Moins si le marché est très agité.');$('memes').checked=s.memes;$('guard').checked=s.guard;$('shorts').checked=s.shorts;set('guardText',(s.market_up===null?'Tendance du Bitcoin en cours de calcul.':s.market_up?'Le Bitcoin est au-dessus de sa moyenne de 100 jours : achats autorisés.':'Le Bitcoin est sous sa moyenne de 100 jours : '+(s.guard?'achats suspendus'+(s.shorts?', Atlas cherche des baisses.':'.'):'achats autorisés quand même, à tes risques.')));renderWorld(s.news);renderAnalyst(s.analyst,s.demo);
 document.body.classList.toggle('live',!stale&&s.status==='run');
 set('eventCount',s.stats.events+' événements');if(current==='home')drawEquity();if(current==='markets')renderMarkets();
}
async function refresh(){
 try{const next=await api('/api/state'+(current==='markets'?'':'?lite=1'));if(!next.markets)next.markets=state?.markets||[];state=next;render();
 if(current==='home'){const last=await api('/api/history?limit=40'),only=last.filter(e=>e.type==='ACHAT'||e.type==='VENTE'),events=(only.length?only:last).slice(0,4);if(put($('recent'),events.length?events.map(entry).join(''):empty('Le journal est encore vide.')))attachEvents($('recent'))}
 if(current==='stats'&&Date.now()-lastStats>20000)loadStats();if(current==='brain'&&Date.now()-lastNews>60000)loadNews();
 if(current==='markets'&&selected&&Date.now()-lastChart>15000)loadChart();
 }catch(e){set('connection','Serveur non connecté. Valeurs précédentes éventuellement périmées.');$('connection').hidden=false;$('connection').classList.add('bad')}
}
document.querySelectorAll('[data-control]').forEach(b=>b.onclick=async()=>{
 if(b.dataset.control==='stop'&&!confirm('Liquider les positions fictives au prochain cours valide puis arrêter les entrées ?'))return;
 if(b.dataset.control==='restart'&&!confirm('Remettre Atlas à 1 000 $ fictifs et repartir de zéro ?'))return;
 b.disabled=true;
 try{await api('/api/control',{action:b.dataset.control});await refresh()}catch(e){alert(e.message);render()}
});
function matchingMarkets(){
 const query=$('marketSearch').value.toLowerCase(),filter=$('marketFilter').value;
 let arr=(state?.markets||[]).filter(m=>(m.name+' '+m.symbol+' '+m.label).toLowerCase().includes(query)&&(filter==='all'?true:filter==='positions'?m.position:filter==='favorites'?m.favorite:filter==='banned'?m.banned:m.category===filter));
 if($('marketSort').value==='name')arr.sort((a,b)=>a.name.localeCompare(b.name));return arr;
}
const lastPrice=new Map();
function tick(m){const old=lastPrice.get(m.symbol);return old===undefined||old===m.last?'':m.last>old?'tickup':'tickdown'}
function renderMarkets(){
 const arr=matchingMarkets();marketPage=Math.min(marketPage,Math.max(0,Math.ceil(arr.length/pageSize)-1));
 set('marketCount',arr.length+' paires');set('marketPage',(marketPage+1)+' / '+Math.max(1,Math.ceil(arr.length/pageSize)));
 $('prevMarket').disabled=marketPage<=0;$('nextMarket').disabled=(marketPage+1)*pageSize>=arr.length;
 const fresh=put($('list'),arr.slice(marketPage*pageSize,(marketPage+1)*pageSize).map(m=>'<button class="marketrow '+(m.symbol===selected?'selected':'')+'" data-pair="'+esc(m.symbol)+'"><div><b>'+(m.favorite?'★ ':'')+esc(m.label)+' <em>'+esc(m.name)+'</em></b><small>'+esc(m.banned?'Liste noire':m.position?'Position ouverte':m.category)+' · Vol. '+esc(m.volume?money(m.volume):'—')+'</small></div><span class="'+tick(m)+'">'+esc(m.last?price(m.last)+' $':'—')+'</span></button>').join('')||empty('Aucun marché ici pour le moment.'));
 arr.slice(marketPage*pageSize,(marketPage+1)*pageSize).forEach(m=>lastPrice.set(m.symbol,m.last));
 if(fresh)$('list').querySelectorAll('[data-pair]').forEach(b=>b.onclick=()=>choose(b.dataset.pair));
}
['marketSearch','marketFilter','marketSort'].forEach(id=>$(id).addEventListener('input',()=>{marketPage=0;renderMarkets()}));
$('prevMarket').onclick=()=>{marketPage--;renderMarkets()};$('nextMarket').onclick=()=>{marketPage++;renderMarkets()};
function choose(symbol,quiet){
 selected=symbol;chartOffset=0;chartData=null;revision++;renderMarkets();set('symbolName',state?.markets.find(x=>x.symbol===symbol)?.name||symbol);set('quote','—');$('favorite').disabled=$('ban').disabled=true;put($('marketAnalysis'),'');drawMarket();loadChart(true);
 if(!quiet)$('marketDetail').scrollIntoView({block:'start',behavior:'smooth'});
}
$('frame').onchange=()=>{chartOffset=0;chartData=null;revision++;drawMarket();loadChart(true)};
$('count').onchange=()=>{chartCount=+$('count').value;chartOffset=0;drawMarket()};
async function loadChart(force=false){
 if(!selected||chartLoading&&!force)return;
 chartLoading=true;const rev=++revision,frame=+$('frame').value,sym=selected;
 try{lastChart=Date.now();const d=await api('/api/chart?symbol='+encodeURIComponent(sym)+'&frame='+frame);
 if(rev!==revision)return;chartData=d;set('symbolName',d.meta.name);set('quote',d.quote?price(d.quote.last)+' $':'—');showPrefs(d.meta);
 set('chartStatus',d.rows.length?'Dernière bougie close : '+stamp(d.rows.at(-1)[0])+' · '+d.rows.length+' bougies':'Analyse mise en file. Reviens dans quelques instants.');
 put($('marketAnalysis'),dossierHtml(d.analysis)+newsHtml(d.news)+analysisHtml(d.analysis));drawMarket();
 }catch(e){if(rev===revision)set('chartStatus',e.message)}finally{if(rev===revision)chartLoading=false}
}
const marks={ok:['✓','pos'],prudence:['!','warn'],bloque:['✕','neg'],manque:['?','neg']};
function dossierHtml(a){
 const d=a?.dossier;if(!d)return '';
 return '<div class="model dossier"><strong>Dossier d’analyse · '+(d.ready?'complet':'pas d’ordre')+'</strong>'+d.checks.map(c=>'<div class="check"><b class="'+marks[c.status][1]+'">'+marks[c.status][0]+'</b><div><b>'+esc(c.name)+'</b><p>'+esc(c.text)+'</p></div></div>').join('')+'</div>';
}
function watchHtml(w){
 if(!w)return '';
 const t={ok:['Tout va bien','pos'],attention:['À surveiller','warn'],sortie:['Problème, sortie en cours','neg']}[w.state],more=w.checks.filter(c=>c.status!=='ok');
 return '<div class="watch"><i class="eye '+w.state+'"></i><span class="'+t[1]+'">'+t[0]+'</span>'+(more.length?'<small>'+esc(more.map(c=>c.text).join(' '))+'</small>':'<small>'+esc(w.checks.map(c=>c.name.toLowerCase()).join(', ')||'cours')+' : rien à signaler</small>')+'</div>';
}
function orderCard(o){
 return row('o'+o.symbol,o.short?'loss':'buy',o.label,o.short?tagOf('à la baisse',true):'','<small>'+esc(o.name)+'</small>','<div class="rowmeta"><span>Niveau '+esc(price(o.level))+'</span><span>Actuel '+esc(price(o.mark))+'</span>'+(o.limit?'<span>Limite '+esc(price(o.limit))+'</span>':'')+'<span>Stop '+esc(price(o.stop))+'</span><span>'+(o.take?'Objectif '+esc(price(o.take)):'Gain sans plafond')+'</span></div><p>'+esc(o.why[0].toUpperCase()+o.why.slice(1))+'. Expire le '+esc(stamp(o.until).slice(0,11))+'.</p><button data-cancel="'+esc(o.symbol)+'" class="ghost">Annuler l’ordre</button>');
}
function newsHtml(n){
 if(!n)return '';
 return '<div class="model news"><strong>Actualité</strong><p>'+esc(n.text)+'</p>'+n.titles.map(headline).join('')+'</div>';
}
function headline(t){const inner=esc(t.resume||t.title)+'<small>'+(t.resume?esc(t.title)+'<br>':'')+esc(t.source)+' · '+esc(stamp(t.t).slice(0,11))+'</small>';return /^https:\/\//.test(t.link)?'<a class="headline" target="_blank" rel="noopener noreferrer" href="'+esc(t.link)+'">'+inner+'</a>':'<div class="headline">'+inner+'</div>'}
function showPrefs(m){
 for(const id of ['favorite','ban'])$(id).disabled=false;
 set('favorite',m.favorite?'★ Favori':'☆ Favori');set('ban',m.listed?'Retirer de la liste noire':'Ne jamais acheter');
 $('favorite').classList.toggle('on',m.favorite);$('ban').classList.toggle('off',m.listed);
 $('favorite').onclick=()=>pref({symbol:m.symbol,list:m.favorite?'none':'favorites'});$('ban').onclick=()=>pref({symbol:m.symbol,list:m.listed?'none':'blacklist'});
}
async function pref(body){try{await api('/api/prefs',body);await refresh();if(selected)loadChart(true)}catch(e){alert(e.message)}}
$('memes').onchange=()=>pref({memes:$('memes').checked});
$('shorts').onchange=()=>pref({shorts:$('shorts').checked});
$('fast').onchange=()=>pref({fast:$('fast').checked});
$('spark').onchange=()=>pref({spark:$('spark').checked});
$('tradeMode').onchange=()=>pref({mode:$('tradeMode').value});
$('leverage').onchange=()=>pref({leverage:$('leverage').value==='auto'?'auto':+$('leverage').value});
$('guard').onchange=()=>pref({guard:$('guard').checked});
function analysisHtml(a){
 if(!a)return empty('Aucune analyse disponible sur cet intervalle.');
 const f=a.features,lines=[['Régime',f.regime],['RSI',price(f.rsi)],['ATR',price(f.atr)],['SMA 10',price(f.sma10)],['SMA 30',price(f.sma30)],['Volume moyen',price(f.volume_ratio)+'×'],['Support',price(f.support)],['Résistance',price(f.resistance)],['Structure',f.pattern],['Bougie',f.candle],['MACD',price(f.macd)],['Signal MACD',price(f.macd_signal)],['Bollinger haut',price(f.band_upper)],['Bollinger bas',price(f.band_lower)],['FVG (contexte)',f.fvg]];
 let h='<h3>Analyse · '+esc(a.style)+' · '+esc(stamp(a.at))+'</h3><div class="model"><strong>'+esc(a.decision||a.choice||'Abstention')+'</strong><p>'+esc(a.explanation)+'</p></div><details class="model"><summary>Indicateurs techniques</summary><div class="facts">'+lines.map(([k,v])=>'<div class="fact"><small>'+esc(k)+'</small><b>'+esc(v)+'</b></div>').join('')+'</div><h3>Validation chronologique</h3>';
 if(a.evidence?.length)h+='<div class="model"><strong>Éléments motivant le signal</strong>'+a.evidence.map(x=>'<p>'+esc(x)+'</p>').join('')+'</div>';
 if(a.cautions?.length)h+='<div class="model"><strong>Signaux défavorables / limites</strong>'+a.cautions.map(x=>'<p>'+esc(x)+'</p>').join('')+'</div>';
 if(a.plan)h+='<div class="model"><strong>Plan de risque</strong><p>'+esc(a.plan.reason)+'</p><p>Budget '+esc(money(a.plan.budget))+' · risque estimé '+esc(money(a.plan.estimated_risk))+' · spread '+esc(pct(a.plan.spread))+'</p></div>';
 h+=a.models.map(m=>'<div class="model"><div class="topline"><strong>'+esc(m.kind)+'</strong><span class="'+(m.eligible?'pos':'warn')+'">'+esc(m.eligible?'Admissible':'Non validée')+'</span></div><p>'+esc(m.reason)+'</p><p>Entraînement '+m.train+' · test '+m.test+' · opérations proxy '+m.valid+'</p><p>Résultat moyen net '+esc(pct(m.net))+' · score ML '+esc(pct(m.prob))+'</p></div>').join('');
 if(a.paper_feedback)h+='<p>Retour des opérations fictives · '+esc(a.paper_feedback.count)+' clôtures · '+esc(money(a.paper_feedback.net))+' net.</p>';
 return h+'<p class="note">Indicateurs calculés sur bougies closes. Ils sont affichés pour info et ne garantissent rien.</p></details>';
}
function histMatch(e){
 const filter=$('histFilter').value,day=$('histDate').value,sym=$('histSymbol').value.toLowerCase();
 return (!day||date(e.time)===day)&&(!sym||e.symbol.toLowerCase().includes(sym))&&(filter==='all'||filter==='trades'&&(e.type==='ACHAT'||e.type==='VENTE')||filter===e.type||(filter==='Gain'&&e.type==='VENTE'&&e.net>0)||(filter==='Perte'&&e.type==='VENTE'&&e.net<0));
}
function byDay(list){
 const days=new Map(),today=date(Date.now()/1000),before=date(Date.now()/1000-86400);list.forEach(e=>{const k=date(e.time);days.has(k)?days.get(k).push(e):days.set(k,[e])});
 return [...days].map(([k,l])=>{const sold=l.filter(e=>e.type==='VENTE'),net=sold.reduce((a,e)=>a+e.net,0);return '<div class="dayhead"><span>'+(k===today?'Aujourd’hui':k===before?'Hier':esc(new Date(k+'T12:00:00').toLocaleDateString('fr-FR',{weekday:'long',day:'numeric',month:'long'})))+'</span>'+(sold.length?'<span class="'+statusClass(net)+'">'+esc(signed(net))+'</span>':'')+'</div><div class="stack">'+l.map(entry).join('')+'</div>'}).join('');
}
function renderHistory(){
 let list=journal.filter(histMatch);if(!list.length&&!hasMore&&$('histFilter').value==='trades'&&!$('histDate').value&&!$('histSymbol').value)list=journal;
 if(put($('journal'),list.length?byDay(list):empty(hasMore?'Aucun résultat dans les événements chargés. Charge la suite si nécessaire.':'Aucune opération correspondant aux filtres.')))attachEvents($('journal'));$('more').disabled=!hasMore||journalLoading;
}
async function loadHistory(reset=false){
 if(journalLoading)return;journalLoading=true;
 if(reset){journal=[];journalOffset=0;hasMore=true}
 try{const rows=await api('/api/history?limit=100'+(journal.length?'&before='+journal.at(-1).id:''));journal.push(...rows);journalOffset+=rows.length;hasMore=rows.length===100;}catch(e){set('eventCount','Historique indisponible')}finally{journalLoading=false;renderHistory()}
}
$('more').onclick=()=>loadHistory();['histDate','histSymbol','histFilter'].forEach(id=>$(id).addEventListener('input',renderHistory));
$('filterReset').onclick=()=>{$('histDate').value='';$('histSymbol').value='';$('histFilter').value='trades';renderHistory()};
async function openEvent(id){
 try{const e=await api('/api/event?id='+encodeURIComponent(id));
 set('tradeTitle',kind(e)+' · '+(e.name||e.symbol));const a=e.analysis;
 const fields=[['Date',stamp(e.time)],['Prix exécuté simulé',price(e.price)],['Budget',money(e.budget)],['Frais',money(e.fee)],['Résultat net',money(e.net)],['Type d’ordre',e.order||'—'],['Niveau',e.level?price(e.level):'—'],['Stop loss',price(e.stop??e.exit_stop)],['Objectif',e.take?price(e.take):'Aucun, le stop suit']];
 $('tradeDetail').innerHTML='<p class="plain">'+esc(e.plain||e.reason)+'</p><div class="facts">'+fields.filter(x=>x[1]!=='—').map(([k,v])=>'<div class="fact"><small>'+esc(k)+'</small><b>'+esc(v)+'</b></div>').join('')+'</div>'+(e.review?'<div class="model"><strong>Bilan après clôture</strong><p>'+esc(e.review)+'</p></div>':'')+(a?dossierHtml(a)+newsHtml(a.news)+analysisHtml(a):'');
 $('tradeChart').hidden=!a;$('tradeChartNote').hidden=!a;$('tradeDialog').showModal();
 if(a)drawCandles($('tradeChart'),a.chart,a,{entry:e.entry??e.price,stop:e.stop??e.exit_stop,take:e.take},0,a.chart.length);
 }catch(e){alert(e.message)}
}
$('closeDialog').onclick=()=>$('tradeDialog').close();
$('expand').onclick=()=>{let on=$('marketDetail').classList.toggle('full');set('expand',on?'Réduire':'Agrandir');drawMarket()};
function canvasCtx(el){const {width,height}=el.getBoundingClientRect();if(!width||!height)return null;const ratio=Math.min(2,window.devicePixelRatio||1);el.width=width*ratio;el.height=height*ratio;const ctx=el.getContext('2d');ctx.scale(ratio,ratio);return [ctx,width,height]}
// The starting money is the sea level: above it the land rises, below it Atlas is under water.
function drawCurve(el,arr,k=1){
 const c=canvasCtx(el);if(!c)return null;const [ctx,w,h]=c;el._curve=null;ctx.font='12px Archivo,system-ui';
 if(arr.length<2){ctx.fillStyle='#a6bfca';ctx.fillText('La courbe se construit, reviens dans quelques minutes.',18,40);return null}
 const start=state.start,all=arr.flatMap(a=>[a[1],a[2]]).filter(Number.isFinite).concat(start);let mn=Math.min(...all),mx=Math.max(...all);const pad=Math.max((mx-mn)*.14,start*.0008);mn-=pad;mx+=pad;
 const t0=arr[0][0],span=Math.max(1,arr.at(-1)[0]-t0),right=18,x=t=>(t-t0)/span*(w-right),y=v=>14+(mx-v)/(mx-mn)*(h-28),sea=y(start);
 const step=[1,2,5,10,20,50,100,200,500,1000].find(s=>(mx-mn)/s<=5)||2000,mark=(s,yy)=>{ctx.save();ctx.strokeStyle='#0d2c40';ctx.lineWidth=4;ctx.lineJoin='round';ctx.strokeText(s,18,yy);ctx.restore();ctx.fillText(s,18,yy)};ctx.lineWidth=1;
 for(let v=Math.ceil(mn/step)*step;v<=mx;v+=step){if(Math.abs(y(v)-sea)<15)continue;ctx.strokeStyle='#27516a88';ctx.beginPath();ctx.moveTo(0,y(v));ctx.lineTo(w,y(v));ctx.stroke();ctx.fillStyle='#8fadba';mark((v>start?'+':'−')+Math.abs(Math.round(v-start))+' $',y(v)-4)}
 ctx.save();ctx.beginPath();ctx.rect(0,0,w*k,h);ctx.clip();ctx.lineJoin='round';
 const path=n=>{const pts=arr.filter(a=>Number.isFinite(a[n]));if(pts.length<2)return null;ctx.beginPath();pts.forEach((a,i)=>i?ctx.lineTo(x(a[0]),y(a[n])):ctx.moveTo(x(a[0]),y(a[n])));return pts};
 for(const [top,bottom,near,far] of [[0,sea,'#93d89a99','#93d89a1f'],[sea,h,'#ff9a831f','#ff9a8399']]){ctx.save();ctx.beginPath();ctx.rect(0,top,w,bottom-top);ctx.clip();const p=path(1);if(p){ctx.lineTo(x(p.at(-1)[0]),sea);ctx.lineTo(x(p[0][0]),sea);ctx.closePath();const g=ctx.createLinearGradient(0,top,0,bottom);g.addColorStop(0,near);g.addColorStop(1,far);ctx.fillStyle=g;ctx.fill()}ctx.restore()}
 if(path(2)){ctx.strokeStyle='#f3cd74';ctx.lineWidth=1.6;ctx.setLineDash([4,3]);ctx.stroke();ctx.setLineDash([])}
 if(path(1)){ctx.strokeStyle='#f3f1e6';ctx.lineWidth=2.4;ctx.stroke()}
 ctx.restore();ctx.strokeStyle='#7fb8e6';ctx.lineWidth=1.4;ctx.beginPath();ctx.moveTo(0,sea);ctx.lineTo(w,sea);ctx.stroke();ctx.fillStyle='#7fb8e6';mark('Départ '+money(start).replace(',00',''),sea-5);
 el._curve={arr,x,y,w};return [x(arr.at(-1)[0]),y(arr.at(-1)[1])];
}
let range=0;
const ranged=()=>{const all=state?.stats.curve||[];if(!range||!all.length)return all;const from=all.at(-1)[0]-range,cut=all.filter(a=>a[0]>=from);return cut.length>1?cut:all};
document.querySelectorAll('[data-range]').forEach(b=>b.onclick=()=>{range=+b.dataset.range;document.querySelectorAll('[data-range]').forEach(o=>{o.classList.toggle('on',o===b);o.setAttribute('aria-pressed',o===b)});growEquity()});
// Slide a finger on the curve to read any moment.
let probing=false;
function probe(e){const el=$('equityChart'),c=el._curve;if(!c||growing)return;probing=true;const px=e.clientX-el.getBoundingClientRect().left;let near=c.arr[0];for(const a of c.arr)if(Math.abs(c.x(a[0])-px)<Math.abs(c.x(near[0])-px))near=a;
 const box=$('probe');$('probe').hidden=false;placePulse([c.x(near[0]),c.y(near[1])]);put(box,'<b>'+esc(money(near[1]))+'</b>'+esc(stamp(near[0]).slice(0,11))+(Number.isFinite(near[2])?'<br>'+esc(state.bench_name)+' '+esc(money(near[2])):''));box.style.left=Math.max(8,Math.min(c.w-box.offsetWidth-8,c.x(near[0])-box.offsetWidth/2))+'px'}
function unprobe(){if(!probing)return;probing=false;$('probe').hidden=true;drawEquity()}
$('equityChart').addEventListener('pointerdown',probe);$('equityChart').addEventListener('pointermove',probe);['pointerup','pointerleave','pointercancel'].forEach(n=>$('equityChart').addEventListener(n,unprobe));
function placePulse(at){const p=$('pulse');p.hidden=!at;if(at){p.style.left=at[0]+'px';p.style.top=at[1]+'px'}}
let growing=0;
function grow(el,arr,done){
 cancelAnimationFrame(growing);if(calm.matches||arr.length<2){done?.(drawCurve(el,arr));return}
 const t0=performance.now();(function step(t){const k=Math.min(1,Math.max(.01,(t-t0)/1100)),at=drawCurve(el,arr,1-(1-k)**3);if(k<1)growing=requestAnimationFrame(step);else{growing=0;done?.(at)}})(t0);
}
function growEquity(){$('pulse').hidden=true;grow($('equityChart'),ranged(),placePulse)}
let firstCurve=true;
function drawEquity(){if(firstCurve){firstCurve=false;growEquity();return}if(!growing&&!probing)placePulse(drawCurve($('equityChart'),ranged()))}
function drawCandles(el,rows,a,levels,offset,count){
 const cc=canvasCtx(el);if(!cc)return;const [ctx,w,h]=cc;
 if(!rows?.length){ctx.font='13px Archivo,system-ui';ctx.fillStyle='#a6bfca';ctx.fillText('En attente des bougies',12,35);return}
 const end=Math.max(1,rows.length-offset),slice=rows.slice(Math.max(0,end-count),end);
 const left=8,right=Math.min(80,w*.22),top=18,bottom=28,ww=w-left-right,hh=h-top-bottom,
    marks=[['Support',a?.features?.support,'#7fb8e6'],['Résistance',a?.features?.resistance,'#f3cd74'],['Entrée',levels?.entry,'#f3f1e6'],['SL',levels?.stop,'#ff9a83'],['TP',levels?.take,'#93d89a']].filter(v=>Number.isFinite(v[1])&&v[1]>0);
 let hi=Math.max(...slice.map(v=>v[2]),...marks.map(v=>v[1])),lo=Math.min(...slice.map(v=>v[3]),...marks.map(v=>v[1]));let pad=Math.max((hi-lo)*.08,hi*.0002);hi+=pad;lo-=pad;const y=p=>top+(hi-p)/(hi-lo)*hh,dx=ww/slice.length;
 ctx.font='10px Archivo,system-ui';ctx.lineWidth=1;
 for(let i=0;i<5;i++){const v=hi-(hi-lo)*i/4,yy=y(v);ctx.strokeStyle='#27516a';ctx.beginPath();ctx.moveTo(left,yy);ctx.lineTo(w-right,yy);ctx.stroke();ctx.fillStyle='#a6bfca';ctx.fillText(price(v),w-right+4,yy+3);}
 slice.forEach((r,i)=>{let x=left+(i+.5)*dx;ctx.strokeStyle=ctx.fillStyle=r[4]>=r[1]?'#93d89a':'#ff9a83';ctx.beginPath();ctx.moveTo(x,y(r[2]));ctx.lineTo(x,y(r[3]));ctx.stroke();ctx.fillRect(x-Math.min(5,dx*.32),Math.min(y(r[1]),y(r[4])),Math.min(10,dx*.64),Math.max(1,Math.abs(y(r[1])-y(r[4]))));});
 const trend=a?.features?.trendline;if(trend){const [t1,p1,t2,p2]=trend;const i1=slice.findIndex(r=>r[0]===t1),i2=slice.findIndex(r=>r[0]===t2);if(i1>=0&&i2>=0){ctx.strokeStyle='#bba6ff';ctx.lineWidth=1.5;ctx.beginPath();ctx.moveTo(left+(i1+.5)*dx,y(p1));ctx.lineTo(left+(i2+.5)*dx,y(p2));ctx.stroke();ctx.fillStyle='#bba6ff';ctx.fillText('Tendance',left+(i1+.5)*dx,Math.max(12,y(p1)-4));}}
 for(const [label,p,color] of marks){let yy=y(p);ctx.strokeStyle=color;ctx.setLineDash([5,4]);ctx.beginPath();ctx.moveTo(left,yy);ctx.lineTo(w-right,yy);ctx.stroke();ctx.setLineDash([]);ctx.fillStyle=color;ctx.fillText(label,left+4,Math.max(12,yy-3));}
 for(let i=0;i<3;i++){const idx=Math.floor((slice.length-1)*i/2),x=left+idx*dx;ctx.fillStyle='#a6bfca';ctx.fillText(stamp(slice[idx][0]).slice(0,11),Math.min(x,w-86),h-8);}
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
// --- statistics -------------------------------------------------------
let lastStats=0,lastNews=0;
const lasting=v=>v>=86400?(v/86400).toFixed(1).replace('.',',')+' j':v>=3600?(v/3600).toFixed(1).replace('.',',')+' h':Math.round(v/60)+' min';
function tradeCard(t){return t?'<button class="entry '+(t.net>=0?'win':'loss')+'" data-event="'+t.id+'"><div class="topline"><b>'+esc(t.name)+'</b><b class="'+statusClass(t.net)+'">'+esc(signed(t.net))+'</b></div><small>'+esc(stamp(t.time))+'</small></button>':empty('Pas encore de vente')}
function bars(rows){
 if(!rows.length)return empty('Les chiffres arrivent dès la première vente.');
 const max=Math.max(...rows.map(r=>Math.abs(r.net)),.01);
 return rows.slice(0,12).map(r=>'<div class="bar"><div class="topline"><span>'+esc(r.name)+' <small>'+r.wins+' gagnant'+(r.wins>1?'s':'')+' sur '+r.count+'</small></span><b class="'+statusClass(r.net)+'">'+esc(signed(r.net))+'</b></div><div class="fill '+(r.net>=0?'good':'badfill')+'\"><i data-w=\"'+Math.max(5,Math.round(Math.abs(r.net)/max*20)*5)+'\"></i></div></div>').join('');
}
function drawDays(days){
 const l=(days||[]).slice(-14);if(!l.length){put($('days'),empty('Le premier jour est en cours.'));return}
 const max=Math.max(...l.map(d=>Math.abs(d[1])),.5),n=Math.max(7,l.length),w=350/n,many=l.length>8,today=date(Date.now()/1000);
 const good=l.filter(d=>d[1]>0).length;set('daysNote',good+' jour'+(good>1?'s':'')+' gagnant'+(good>1?'s':'')+' sur '+l.length);
 put($('days'),'<svg class="days" viewBox="0 0 350 152" role="img" aria-label="Résultat de chaque jour">'+l.map((d,i)=>{const h=Math.max(2,Math.abs(d[1])/max*46),x=i*w,up=d[1]>=0;return '<rect class="'+(up?'up':'down')+'" x="'+(x+w*.2)+'" y="'+(up?66-h:66)+'" width="'+w*.6+'" height="'+h+'" rx="3"/><text class="now" text-anchor="middle" x="'+(x+w/2)+'" y="'+(up?61-h:79+h)+'">'+esc((d[1]>=0?'+':'−')+Math.abs(d[1]).toFixed(Math.abs(d[1])<10&&!many?1:0).replace('.',','))+'</text><text text-anchor="middle" x="'+(x+w/2)+'" y="148">'+(d[0]===today?'auj.':esc(d[0].slice(8)+(many?'':'/'+d[0].slice(5,7))))+'</text>'}).join('')+'<line x1="0" y1="66" x2="350" y2="66"/></svg>');
}
async function loadStats(){
 const first=!lastStats;lastStats=Date.now();
 try{const d=await api('/api/stats');if(!state)return;
 set('statCount',d.count+(d.count>1?' ventes':' vente'));
 const me=d.total/d.start-1,btc=d.bench?d.bench/d.start-1:null,gap=btc===null?null:me-btc;
 set('versusTitle',gap===null?'Comparaison en attente':Math.abs(gap)<.0005?'À égalité avec le Bitcoin':gap>0?'Atlas fait mieux de '+(gap*100).toFixed(2).replace('.',',')+' points':'Atlas fait moins bien de '+(-gap*100).toFixed(2).replace('.',',')+' points');
 set('versusText',btc===null?'Le prix du Bitcoin arrive au premier cycle.':'Atlas : '+signed(d.total-d.start)+' ('+pct(me)+'). '+state.bench_name+' seul : '+signed(d.bench-d.start)+' ('+pct(btc)+').'+(d.count<30?' Encore trop peu de ventes pour conclure.':''));
 put($('statFacts'),[['Trades gagnants',d.win_rate===null?'—':pct(d.win_rate)],['Résultat des ventes',d.count?signed(d.net):'—'],['Gain moyen',d.average_win===null?'—':signed(d.average_win)],['Perte moyenne',d.average_loss===null?'—':signed(d.average_loss)],['Gains ÷ pertes',d.profit_factor===null?'—':d.profit_factor.toFixed(2).replace('.',',')],['Plus forte baisse',pct(d.drawdown)],['Durée moyenne',d.duration===null?'—':lasting(d.duration)],['Frais payés',money(d.fees)]].map(([k,v])=>'<div class="fact"><small>'+esc(k)+'</small><b>'+esc(v)+'</b></div>').join(''));
 for(const [id,t] of [['bestTrade',d.best],['worstTrade',d.worst]])if(put($(id),tradeCard(t)))attachEvents($(id));
 drawDays(d.days);put($('statMarkets'),bars(d.markets));put($('statModes'),bars(d.modes));put($('statOrders'),bars(d.orders.map(o=>o.name==='—'?{...o,name:'Avant la version 5'}:o)));
 put($('lessons'),d.lessons.length?d.lessons.map(l=>'<div class="headline"><div class="topline"><b>'+esc(l.name)+' · '+l.count+' fois</b><b class="neg">'+esc(signed(l.net))+'</b></div><small>'+esc(l.rule)+'</small></div>').join(''):empty('Aucune erreur repérée pour le moment.'));
 renderPast(d);const r=d.replay;set('replay',r.markets?'Sur les '+Math.round(r.days)+' derniers jours et '+r.markets+' marchés, les achats auraient fait '+(r.count?r.count+' trades : '+pct(r.average)+' en moyenne par trade après frais, '+pct(r.win_rate)+' de gagnants':'aucun trade')+'. Sans la règle « rester à l’écart quand le marché baisse » : '+r.all_count+' trades, '+(r.all_count?pct(r.all_average):'—')+' en moyenne. Paris à la baisse : '+(r.short_count?r.short_count+' trades, '+pct(r.short_average)+' en moyenne, '+pct(r.short_win)+' de gagnants':'aucun trade')+'. Garder ces marchés sans rien faire : '+pct(r.hold)+' en moyenne. Le passé ne garantit rien.':'Le calcul se fait au fil des analyses.');put($('statStrategies'),bars(d.strategies));
 if(current==='stats'){const c=$('versusChart');first?grow(c,state.stats.curve):drawCurve(c,state.stats.curve)}
 }catch(e){set('statCount',e.message)}
}
// --- news -------------------------------------------------------------
function renderWorld(n){
 const words={Normal:'Normale',Tendu:'Élevée',Extrême:'Extrême',Inconnu:'En attente'},level=words[n.level];
 set('tension',level);$('tension').className='tension '+({Normal:'pos',Tendu:'warn',Extrême:'neg'}[n.level]||'');
 set('mood',n.mood===null?'En attente':n.mood<=-1?'Très négative':n.mood<-.3?'Négative':n.mood>.3?'Positive':'Neutre');
 $('gauge').style.width=Math.min(100,Math.round(n.tension*150))+'%';
 const bad=Object.keys(n.errors||{}).length;
 set('newsState',state.demo?'Coupées en démo':n.at?(bad?bad+' source'+(bad>1?'s':'')+' en panne':'Connectées'):'En attente');
 set('newsAt',n.at?'Mis à jour à '+stamp(n.at).slice(-8,-3):'En attente');
 set('newsText',n.level==='Extrême'?'Nouveaux ordres suspendus, sauf l’achat d’or.':n.level==='Tendu'?'Compte comme un point de prudence avant tout achat, sauf l’or.':n.level==='Normal'?'Pas de restriction liée au contexte mondial.'+(n.learned?'':' Atlas apprend encore le niveau habituel (2 jours).'):'Atlas attend assez de titres pour juger.');
 put($('countries'),(n.countries||[]).map(c=>'<span class="chip '+(c.tension>=.5?'hot':c.tension>=.25?'mild':'')+'" title="'+esc(c.title)+'">'+esc(c.name)+' <b>'+c.count+'</b></span>').join(''));
}
function renderAnalyst(a,demo){
 set('aiState',demo?'Coupé en démo':!a.on?'Pas activé':a.error?'Problème':a.at?'Actif':'Démarrage');$('aiState').className=a.on?a.error?'neg':'pos':'';
 set('aiText',demo?'L’analyste ne lit pas l’actualité en démonstration.':!a.on?'Atlas lit encore l’actu par mots-clés. Pour activer l’IA, ajoute la variable ANTHROPIC_API_KEY sur Railway.':a.error?a.error+' En attendant, Atlas lit l’actu par mots-clés.':a.read+' articles lus aujourd’hui.'+(a.known_price?' Coût estimé ce mois-ci : '+a.month_usd.toFixed(2).replace('.',',')+' $.':'')+' Il donne aussi son avis avant chaque ordre, et peut le bloquer.');
}
function renderPast(d){
 const p=d.past;set('pastWhen',p?'Fait le '+stamp(p.at).slice(0,5):d.past_step?'En cours':'En attente');$('pastChart').hidden=!p;
 if(!p){set('pastText',d.past_step?'Atlas télécharge deux ans de prix et rejoue tous ses trades : '+d.past_step+'.':'Le test démarre tout seul après la mise en route.');return}
 const v=p.variants,m=v[0],n=v=>v===null?'—':signed(v);
 const fv=p.fast&&p.fast.variants;$('fastPast').hidden=!fv;if(fv){const q=fv[0];set('fastText','Mêmes deux ans, '+p.fast.markets+' marchés : '+n(q.net)+' pour 1 000 $ au départ, '+q.count+' trades, environ '+Math.round(q.per_day)+' par jour, '+(q.win===null?'—':pct(q.win))+' de gagnants, plus forte baisse '+pct(q.drawdown)+'.');put($('fastVariants'),fv.map(r=>'<div class="bar"><div class="topline"><span>'+esc(r.name)+' <small>'+r.count+' trades · 1re année '+n(r.halves[0])+' · 2e '+n(r.halves[1])+'</small></span><b class="'+statusClass(r.net)+'">'+esc(signed(r.net))+'</b></div></div>').join('')+'<h3>Par méthode</h3>'+q.rules.map(r=>'<div class="bar"><div class="topline"><span>'+esc(r[0])+' <small>'+r[1]+' trades</small></span><b class="'+statusClass(r[2])+'">'+esc(signed(r[2]))+'</b></div></div>').join(''))}
 const T=p.total;$('totalPast').hidden=!T;if(T){set('totalNet',signed(T.net));$('totalNet').className='quote '+statusClass(T.net);set('totalText','Tous les trades ensemble, sur deux ans et avec 1 000 $ au départ. Plus forte baisse en route : '+pct(T.drawdown)+'. Jours gagnants : '+pct(T.good_days)+'. Semaines gagnantes : '+pct(T.good_weeks)+'.')}
 set('pastText','Trades lents, rejoués sur '+Math.round(p.days/365)+' ans et '+p.markets+' marchés, avec ses vrais ordres, ses stops, ses '+({prudent:'6 ',agressif:'12 ',expert:'12 '}[(p.config||{}).mode]||'')+'positions'+' au maximum'+' et ses frais : '+n(m.net)+' pour 1 000 $ au départ, '+m.count+' trades, '+(m.win===null?'—':pct(m.win))+' de gagnants, plus forte baisse '+pct(m.drawdown)+'.'+(m.lock_at?' Son verrou des '+Math.min(50,10*((p.config||{}).lev==='auto'?2:(p.config||{}).lev||1))+' % l’aurait arrêté le '+new Date(m.lock_at*1000).toLocaleDateString('fr-FR')+'. Le test continue quand même, pour mesurer toute la période.':''));
 const all=new Map((T||p).curve.map(c=>[c[0],[c[0],c[1],NaN]]));p.bench.forEach(c=>{const o=all.get(c[0]);o?o[2]=c[1]:all.set(c[0],[c[0],NaN,c[1]])});drawCurve($('pastChart'),[...all.values()].sort((a,b)=>a[0]-b[0]));
 const max=Math.max(...v.map(r=>Math.abs(r.net)),.01);
 put($('pastVariants'),v.map(r=>'<div class="bar"><div class="topline"><span>'+esc(r.name)+' <small>'+r.count+' trades · 1re année '+n(r.halves[0])+' · 2e '+n(r.halves[1])+'</small></span><b class="'+statusClass(r.net)+'">'+esc(signed(r.net))+'</b></div><div class="fill '+(r.net>=0?'good':'badfill')+'\"><i data-w=\"'+Math.max(5,Math.round(Math.abs(r.net)/max*20)*5)+'\"></i></div></div>').join(''));
 set('pastNote','En blanc Atlas, en pointillé le Bitcoin gardé sans rien faire. Prix : Coinbase, par heure. L’actualité, les fiches et les carnets d’ordres du passé ne sont pas rejoués, et les marchés sont ceux d’aujourd’hui, ce qui embellit un peu le résultat.');
}
let newsShown=6;$('moreNews').onclick=()=>{newsShown+=12;loadNews()};
$('pastBox').addEventListener('toggle',()=>{if($('pastBox').open)loadStats()});
async function loadNews(){
 lastNews=Date.now();
 try{const d=await api('/api/news');put($('headlines'),d.items.length?d.items.slice(0,newsShown).map(headline).join(''):empty(state?.demo?'Les actualités sont coupées en démonstration.':'Les premiers titres arrivent.'));$('moreNews').hidden=d.items.length<=newsShown}catch(e){put($('headlines'),empty(e.message))}
}
// --- notifications ----------------------------------------------------
const canPush='serviceWorker'in navigator&&'PushManager'in window&&'Notification'in window;
const apple=/iPad|iPhone|iPod/.test(navigator.userAgent)||navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1;
const installed=matchMedia('(display-mode: standalone)').matches||navigator.standalone===true;
const bytes=s=>Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')+'='.repeat((4-s.length%4)%4)),c=>c.charCodeAt(0));
let worker=null,subscription=null;
function pushUi(){
 const on=!!subscription&&Notification.permission==='granted';
 const text=on?'Actives sur cet appareil.':!canPush?(apple&&!installed?'Ouvre Atlas depuis l’écran d’accueil : Partager, puis « Sur l’écran d’accueil ». Les notifications ne marchent que là.':'Ce navigateur ne gère pas les notifications.'):Notification.permission==='denied'?'Bloquées. Autorise Atlas dans les réglages de notifications de ton appareil.':'Pas encore actives sur cet appareil.';
 set('pushState',text);$('pushOn').hidden=on||!canPush||Notification.permission==='denied';$('pushOff').hidden=$('pushTest').hidden=!on;
 $('notifyCard').hidden=on||!canPush&&!(apple&&!installed)||canPush&&Notification.permission==='denied';
 set('notifyTitle',canPush?'Sois prévenu à chaque trade':'Installe Atlas sur ton écran d’accueil');set('notifyText',canPush?'Achats, ventes, bilan du soir et pannes.':'Partager, puis « Sur l’écran d’accueil ». Tu pourras ensuite activer les notifications.');$('notifyButton').hidden=!canPush;
}
async function setupPush(){
 if(canPush)try{await navigator.serviceWorker.register('/sw.js');worker=await navigator.serviceWorker.ready;subscription=await worker.pushManager.getSubscription();
  if(subscription)await api('/api/subscribe',subscription.toJSON())}catch(e){console.warn(e)}
 pushUi();
}
async function enablePush(){
 try{
  if(await Notification.requestPermission()!=='granted'){pushUi();return}
  worker=worker||await navigator.serviceWorker.ready;const {key}=await api('/api/push');
  subscription=await worker.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:bytes(key)});
  await api('/api/subscribe',subscription.toJSON());pushUi();await testPush();
 }catch(e){alert('Activation impossible : '+e.message)}
}
async function testPush(){const r=await api('/api/push-test',{});set('pushState',r.sent?'Test envoyé.':'Le test n’est pas parti : '+(r.errors[0]||'aucun appareil inscrit'))}
$('notifyButton').onclick=$('pushOn').onclick=enablePush;$('pushTest').onclick=()=>testPush().catch(e=>alert(e.message));
$('pushOff').onclick=async()=>{if(!subscription)return;const endpoint=subscription.endpoint;try{await subscription.unsubscribe();await api('/api/unsubscribe',{endpoint})}catch(e){alert(e.message)}subscription=null;pushUi()};
$('logout').onclick=async()=>{try{await api('/api/logout',{});location.replace('/')}catch(e){alert(e.message)}};
// --- light and motion -------------------------------------------------
function moveNav(){const b=document.querySelector('nav button[aria-current]'),g=$('navGlow');if(b){g.style.width=b.offsetWidth+'px';g.style.transform='translateX('+b.offsetLeft+'px)'}}
const root=document.documentElement.style;let aim=[0,0],now=[0,0],gliding=false;
function glide(){now=now.map((v,i)=>v+(aim[i]-v)*.09);root.setProperty('--px',now[0].toFixed(4));root.setProperty('--py',now[1].toFixed(4));
 if(Math.abs(aim[0]-now[0])+Math.abs(aim[1]-now[1])>.002)requestAnimationFrame(glide);else gliding=false}
document.addEventListener('pointermove',e=>{
 if(calm.matches)return;aim=[e.clientX/innerWidth-.5,e.clientY/innerHeight-.5];if(!gliding){gliding=true;requestAnimationFrame(glide)}
},{passive:true});
window.addEventListener('resize',()=>{if(current==='home')drawEquity();if(current==='markets')drawMarket();if(current==='stats'&&state)drawCurve($('versusChart'),state.stats.curve)});
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()});
moveNav();setupPush();refresh();setInterval(()=>{if(!document.hidden)refresh()},5000);
