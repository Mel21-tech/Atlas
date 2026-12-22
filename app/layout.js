'use strict';
let viewHistory=[],historyPage=0,marketFeeds={},chartCoin=null,chartSelected=null,chartCount=60;
const parisTime=t=>new Date(t).toLocaleString('fr-FR',{timeZone:'Europe/Paris',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'});
const parisDay=t=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Paris',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(t));
function tab(t){
 const panels={home:'paper',markets:'marketsPanel',history:'historyPanel',lab:'marketLab',intel:'intelPanel',settings:'settingsPanel'};
 if(!panels[t])t='home';
 Object.entries(panels).forEach(([name,id])=>by(id).hidden=name!==t);
 for(const button of document.querySelectorAll('#atlasNav button'))button.setAttribute('aria-current',String(button.dataset.tab===(t==='lab'?'settings':t)));
 window.scrollTo(0,0);
 if(t==='history')renderHistory();
}
function renderHistory(){
 const asset=by('histAsset').value,kind=by('histType').value,day=by('histDate').value;
 const all=viewHistory.filter(e=>(!asset||(asset==='system'?!e.coin:e.coin===asset))&&
 (!kind||e.side===kind||(e.side==='sell'&&Number.isFinite(e.pnl)&&(kind==='win'?e.pnl>0:kind==='loss'?e.pnl<0:false)))&&(!day||parisDay(e.ts)===day));
 const pages=Math.max(1,Math.ceil(all.length/20));
 historyPage=Math.min(Math.max(0,historyPage),pages-1);
 const out=by('fullLog');out.replaceChildren();
 show('historyCount',all.length+' événements');show('histPage',(historyPage+1)+' / '+pages);
 by('histPrev').disabled=historyPage===0;by('histNext').disabled=historyPage+1===pages;
 if(!all.length)out.textContent='Aucun événement pour ces filtres.';
 for(const e of all.slice(historyPage*20,historyPage*20+20)){
  const el=document.createElement('article'),title=document.createElement('b');
  title.textContent=parisTime(e.ts)+(Number.isFinite(e.pnl)?' · Résultat net '+euro(e.pnl):'');
  el.append(title,document.createTextNode(e.message));out.append(el)
 }
}
function receiveHistory(events){viewHistory=events;renderHistory()}
function corr(f){
 const a=f.BTC.closes,b=f.ETH.closes;
 if(a.length!==b.length||a.length<3)return null;
 const x=a.slice(1).map((v,i)=>Math.log(v/a[i])),y=b.slice(1).map((v,i)=>Math.log(v/b[i]));
 const m=mean(x),n=mean(y);
 const cov=x.reduce((s,v,i)=>s+(v-m)*(y[i]-n),0),d=Math.sqrt(x.reduce((s,v)=>s+(v-m)**2,0)*y.reduce((s,v)=>s+(v-n)**2,0));
 return d?Math.max(-1,Math.min(1,cov/d)):null
}
function receiveFeeds(f){
 marketFeeds=f;
 const cards=by('marketCards');cards.replaceChildren();
 for(const c of paperCoins){
  const btn=document.createElement('button');btn.type='button';
  const data=f[c].closes,lo=Math.min(...data),hi=Math.max(...data);const points=data.map((v,i)=>[i*180/(data.length-1),45-40*(v-lo)/(hi-lo||1)].join(',')).join(' ');
  btn.innerHTML='<small>'+c+' / EUR</small><h3>'+euro(f[c].price)+'</h3><svg viewBox="0 0 180 50" aria-hidden="true"><polyline points="'+points+'" fill="none" stroke="#70e7c4" stroke-width="2"/></svg><small>Graphique détaillé ↗</small>';
  btn.onclick=()=>openChart(c);cards.append(btn);
 }
 show('quoteTime',parisTime(Date.now()));
 const v=corr(f);show('corrValue',v===null?'Indéterminée':v.toFixed(2));
 show('corrText',v===null?'Variations insuffisantes.':Math.abs(v)>=.7?'Dépendance élevée sur cette fenêtre. Les positions peuvent amplifier le même risque.':'Dépendance moins forte sur cette fenêtre. Elle peut changer.');
 if(by('chartDialog').open&&chartCoin)drawChart()
}
function visibleBars(){
 const a=marketFeeds[chartCoin]?.bars||[];return a.slice(-chartCount)
}
function drawChart(){
 const a=visibleBars();if(!a.length)return;
 const svg=by('bigChart'),lo=Math.min(...a.map(b=>b[3])),hi=Math.max(...a.map(b=>b[2])),span=hi-lo||1;
 const left=12,w=508,top=20,h=285,step=w/a.length,x=i=>left+(i+.5)*step,y=v=>top+h-h*(v-lo)/span;
 let content='';
 for(let i=0;i<5;i++){
  const price=hi-i*span/4,py=top+i*h/4;
  content+='<path d="M12 '+py+'H520" stroke="#25364b"/><text x="528" y="'+(py+5)+'" font-size="15" fill="#9db1c7">'+price.toFixed(2)+'</text>';
 }
 for(const [i,b] of a.entries()){
  const [t,o,high,low,c]=b,color=c>=o?'#70e7c4':'#f28893';
  content+='<path d="M'+x(i)+' '+y(high)+'V'+y(low)+'" stroke="'+color+'"/><rect x="'+(x(i)-step*.32)+'" y="'+Math.min(y(o),y(c))+'" width="'+step*.64+'" height="'+Math.max(1,Math.abs(y(c)-y(o)))+'" fill="'+color+'"/>';
  if(i===0||i===Math.floor(a.length/2)||i===a.length-1)content+='<text x="'+Math.max(10,Math.min(460,x(i)-30))+'" y="336" fill="#9db1c7" font-size="13">'+parisTime(t*1000).slice(-5)+'</text>';
 }
 for(const e of viewHistory){
  if(e.coin!==chartCoin||!e.side)continue;
  const i=a.findIndex(b=>e.ts>=b[0]*1000&&e.ts<(b[0]+900)*1000);
  if(i>=0)content+='<circle cx="'+x(i)+'" cy="'+(e.side==='buy'?y(a[i][3])+10:y(a[i][2])-10)+'" r="8" fill="'+(e.side==='buy'?'#187560':'#a94355')+'"/><text x="'+x(i)+'" y="'+((e.side==='buy'?y(a[i][3])+10:y(a[i][2])-10)+4)+'" text-anchor="middle" fill="#fff" font-size="10">'+(e.side==='buy'?'A':'V')+'</text>';
 }
 const i=chartSelected===null?a.length-1:Math.max(0,Math.min(a.length-1,chartSelected)),b=a[i];
 content+='<path d="M'+x(i)+' 15V310M12 '+y(b[4])+'H520" stroke="#e8eef5" stroke-dasharray="5 6" opacity=".8"/>';
 svg.innerHTML=content;
 show('chartPrice',euro(b[4]));show('chartTime',parisTime((b[0]+900)*1000)+' · clôture');
}
function openChart(c){
 if(!marketFeeds[c])return;
 chartCoin=c;chartSelected=null;chartCount=60;by('chartRange').value=String(chartCount);
 show('chartTitle',c+' / EUR');drawChart();if(!by('chartDialog').open)by('chartDialog').showModal()
}
function zoom(count){
 chartCount=Math.max(10,Math.min(120,Math.round(count)));chartSelected=null;by('chartRange').value=chartCount;drawChart()
}
function setChartPointer(e){
 const svg=by('bigChart'),box=svg.getBoundingClientRect();
 const a=visibleBars();if(a.length&&box.width>0){
  chartSelected=Math.max(0,Math.min(a.length-1,Math.floor(((e.clientX-box.left)/box.width*640-12)/508*a.length)));drawChart()
 }
}
function initLayout(){
 const rules=by('paperRules'),reset=by('pReset');
 by('rulesSlot').append(rules);by('resetSlot').append(reset);
 document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>tab(b.dataset.tab));
 by('allHistory').onclick=()=>tab('history');
 for(const id of ['histAsset','histType','histDate'])by(id).onchange=()=>{historyPage=0;renderHistory()};
 by('histPrev').onclick=()=>{historyPage--;renderHistory()};by('histNext').onclick=()=>{historyPage++;renderHistory()};
 by('closeChart').onclick=()=>by('chartDialog').close();
 by('zoomIn').onclick=()=>zoom(chartCount-15);by('zoomOut').onclick=()=>zoom(chartCount+15);
 by('chartRange').oninput=e=>zoom(+e.target.value);
 const svg=by('bigChart'),pointers=new Map();let start=null;
 svg.onpointerdown=e=>{svg.setPointerCapture(e.pointerId);pointers.set(e.pointerId,e.clientX);if(pointers.size===2){const [x,y]=pointers.values();start={dist:Math.abs(x-y)||1,count:chartCount}}else setChartPointer(e)};
 svg.onpointermove=e=>{if(pointers.has(e.pointerId)){pointers.set(e.pointerId,e.clientX);if(start&&pointers.size===2){const [x,y]=pointers.values();zoom(start.count*start.dist/Math.max(1,Math.abs(x-y)))}else setChartPointer(e)}};
 svg.onpointerup=svg.onpointercancel=e=>{pointers.delete(e.pointerId);if(pointers.size<2)start=null};
 function knowledge(){
  const q=by('knowledgeFilter').value.toLowerCase().trim(),out=by('intelCards');out.replaceChildren();
  const matches=staticCards.filter(c=>[c.domain,c.title,c.claim,c.status].join(' ').toLowerCase().includes(q));
  show('cardCount',staticCards.length+' fiches');
  if(!matches.length)out.textContent='Aucune fiche correspondante.';
  for(const c of matches){
   const el=document.createElement('details'),summary=document.createElement('summary');summary.textContent=c.title+' · '+c.status;el.append(summary);
   for(const line of [c.claim,'Limites — '+c.limit,'Test proposé — '+c.test]){const p=document.createElement('p');p.textContent=line;el.append(p)}
   for(const id of c.refs){const source=staticSources.find(s=>s.id===id);if(!source)continue;const a=document.createElement('a');a.textContent=source.title;a.href=source.url;a.target='_blank';a.rel='noopener noreferrer';el.append(a)}
   out.append(el)
  }
 }
 by('knowledgeFilter').oninput=knowledge;knowledge();tab('home')
}
if(typeof window!=='undefined')initLayout()
