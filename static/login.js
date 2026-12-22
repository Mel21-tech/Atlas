'use strict';
const form=document.getElementById('login'),out=document.getElementById('loginError'),button=form.querySelector('button');
form.addEventListener('submit',async e=>{
 e.preventDefault();button.disabled=true;out.textContent='';
 try{
  const r=await fetch('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({password:document.getElementById('password').value})});
  if(r.ok){location.replace('/');return}
  out.textContent=(await r.json()).error;
 }catch(_){out.textContent='Serveur injoignable.'}
 button.disabled=false;
});
document.addEventListener('pointermove',e=>{const s=document.documentElement.style;s.setProperty('--px',(e.clientX/innerWidth-.5).toFixed(3));s.setProperty('--py',(e.clientY/innerHeight-.5).toFixed(3))});
