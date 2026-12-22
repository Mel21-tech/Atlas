
const $=id=>document.getElementById(id);async function api(url,body,isFile=false){const headers={'X-Atlas-Token':$('token').value};if(!isFile)headers['Content-Type']='application/json';const r=await fetch(url,{method:'POST',headers,body:isFile?body:JSON.stringify(body)});const d=await r.json();if(!r.ok)throw Error(d.detail||'Erreur API');return d}
async function upload(){try{const f=$('file').files[0];if(!f)throw Error('Choisir un fichier');const fd=new FormData();fd.append('file',f);const r=await api('/api/upload',fd,true);$('status').textContent=`${r.rows} lignes : ${r.first} → ${r.last}`}catch(e){$('status').textContent=e.message}}
async function test(){try{const d=await api('/api/backtest',{short:+$('short').value,long:+$('long').value,fee_bps:+$('fee').value});$('metrics').textContent=`Capital final : ${d.final_equity.toFixed(2)} €\nPerformance : ${d.return_pct}%\nDrawdown max : ${d.max_drawdown_pct}%\nOrdres : ${d.trade_count}`;const a=d.equity,min=Math.min(...a),max=Math.max(...a),span=max-min||1,points=a.map((v,i)=>`${i/(a.length-1)*900},${205-(v-min)/span*190}`).join(' ');$('chart').innerHTML=`<polyline points="${points}" fill="none" stroke="#6e9aff" stroke-width="2.5"/>`}catch(e){$('metrics').textContent=e.message}}
async function ask(local=false){try{$('answer').textContent='Analyse en cours...';const d=await api(local?'/api/knowledge':'/api/ask',{question:$('question').value});$('answer').replaceChildren();for(const line of d.answer.split('\n')){let el=document.createElement(line.startsWith('https://')?'a':'span');el.textContent=line+'\n';if(el.tagName==='A'){el.href=line;el.rel='noopener noreferrer';el.target='_blank';el.style.color='#93b7ff'}$('answer').append(el)}}catch(e){$('answer').textContent=e.message}}
let page=0;
function put(parent,tag,txt){
 const el=document.createElement(tag);el.textContent=txt;parent.append(el);return el
}
async function loadWatch(n){
 $('entries').replaceChildren();$('runs').replaceChildren();$('info').textContent='Chargement…';
 $('next').hidden=$('prev').hidden=true;
 try{
 const d=await api('/api/watch',{q:$('filter').value,state:$('state').value,page:n});
 page=n;$('next').hidden=!d.more;$('prev').hidden=!page;
 $('info').textContent=(d.counts.pending||0)+' à examiner · '+(d.counts.accepted||0)+' relues · '+(d.counts.rejected||0)+' écartées';
 const u=d.quota;
 put($('runs'),'p',(d.configured?'Analyse automatique configurée':'Analyse automatique non configurée')+' · Appels IA réservés UTC · '+u.day+'/'+u.daily+' aujourd’hui · '+u.month+'/'+u.monthly+' ce mois');
 if(!d.runs.length)put($('runs'),'p','Aucune collecte enregistrée. Voir le guide de lancement.');
 for(const r of d.runs)put($('runs'),'small',r.source+' · '+r.at.slice(0,16).replace('T',' ')+' UTC · '+r.result);
 if(!d.items.length)put($('entries'),'p','Aucune publication pour cette sélection.');
 for(const item of d.items){
 const card=put($('entries'),'article','');
 put(card,'small','V'+item.id+'  /  '+item.source+'  /  '+(item.published||'Date non renseignée'));
 const link=put(card,'a',item.title);link.href=item.url;link.target='_blank';link.rel='noopener noreferrer';
 if(item.previous)put(card,'p','Nouvelle version de V'+item.previous);
 if(item.newer)put(card,'p','Version remplacée par V'+item.newer+' · exclue des réponses');
 put(card,'p',item.summary||'Ouvre la publication pour lire le texte.');
 const a=item.analysis;
 if(a && !item.newer){
 const panel=put(card,'section','');panel.className='analysis';
 put(panel,'small','ANALYSE IA · '+a.status+' · '+a.at.slice(0,16).replace('T',' ')+' UTC');
 if(a.mode)put(panel,'small',a.mode+' · '+a.chars+' caractères · '+a.model);
 if(a.draft){
 const v=a.draft;
 put(panel,'h4','Brouillon • confiance déclarée '+v.confiance);
 put(panel,'p',v.resume);
 put(panel,'blockquote',v.extrait);
 put(panel,'p','Limites — '+v.limite);
 if(!v.comparaisons.length)put(panel,'small','Aucune fiche comparable identifiée.');
 for(const x of v.comparaisons){
 const c=a.cards.find(c=>c.id===x.fiche);
 put(panel,'h4',x.relation.toUpperCase()+' · '+x.fiche+' · '+c.title);
 put(panel,'p',x.motif);
 put(panel,'small','Fiche initiale • '+c.status+' · '+c.claim+' '+c.limit);
 }
 }else if(a.status!=='lecture' && item.state==='pending'){
 const retry=put(panel,'button','Remettre en file pour le prochain passage');
 retry.onclick=async()=>{try{await api('/api/retry',{id:item.id});await loadWatch(page)}catch(e){retry.textContent=e.message}}
 }
 }else if(!item.newer && item.state==='pending'){put(card,'small','Aucun brouillon disponible pour le moment.')}
 const box=put(card,'details','');put(box,'summary','Comparer aux fiches proches ('+item.related.length+')');
 put(box,'small','Correspondances lexicales uniquement. Compare les dates, les échantillons, les résultats et les limites.');
 for(const c of item.related){put(box,'h4',c.id+' · '+c.status+' · '+c.title);put(box,'p',c.claim+' '+c.limit)}
 const note=put(card,'textarea','');note.maxLength=1500;note.value=item.note;note.placeholder='Après lecture, indique ce que la source confirme ou contredit et les limites du résultat.';
 const bar=put(card,'div','');bar.className='tools';
 const err=put(card,'p','');
 for(const [state,title] of [['accepted','Intégrer ma note'],['rejected','Écarter'],['pending','Rouvrir']]){
 if(state===item.state&&state!=='accepted')continue;
 const b=put(bar,'button',title);b.onclick=async()=>{b.disabled=true;try{
 await api('/api/review',{id:item.id,state,note:note.value});await loadWatch(page)
 }catch(e){err.textContent=e.message;b.disabled=false}}
 }
 }
 }catch(e){$('info').textContent=e.message}
}
$('state').onchange=()=>loadWatch(0);
