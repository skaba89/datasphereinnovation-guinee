// Only activate on explicitly marked, private loopback HTTPS pages.
const form=document.getElementById('login'),status=document.getElementById('status'),password=document.getElementById('password'),otp=document.getElementById('otp'),identity=document.getElementById('identity'),submit=form.querySelector('button'),session=document.getElementById('session'),actor=document.getElementById('actor'),logout=document.getElementById('logout'),reveal=document.getElementById('password-reveal'),caps=document.getElementById('password-caps');
const enabled=location.protocol==='https:'&&location.hostname==='127.0.0.1'&&document.querySelector('meta[name="dsig-private-mfa"][content="required"]')!==null;
let csrf=null,busy=false;
function notice(text,tone){status.textContent=text;status.dataset.tone=tone;}
function conceal(){reveal.checked=false;password.type='password';caps.hidden=true;}
function clearSecrets(){conceal();password.value='';otp.value='';}
async function request(path,method='GET',body){
 const response=await fetch(path,{method,credentials:'same-origin',cache:'no-store',redirect:'error',headers:method==='POST'?{'Content-Type':'application/json',...(csrf?{'X-DSIG-CSRF':csrf}:{})}:{},...(body===undefined?{}:{body:JSON.stringify(body)})});
 if(!response.ok)throw Error('Access denied');
 const result=await response.json();if(result.publication_authorized!==false)throw Error('Invalid response');return result;
}
function show(result){if(typeof result.actor?.id!=='string'||typeof result.actor?.role!=='string'||typeof result.csrf!=='string'||!/^[a-f0-9]{64}$/.test(result.csrf))throw Error('Invalid session');csrf=result.csrf;actor.textContent=result.actor.id+' — '+result.actor.role;session.hidden=false;form.hidden=true;notice('Session authentifiée. Publication désactivée.','success');logout.focus();}
function reset(){csrf=null;actor.textContent='';session.hidden=true;form.hidden=false;clearSecrets();}
reveal.addEventListener('change',()=>{password.type=reveal.checked?'text':'password';});
password.addEventListener('keyup',event=>{if(typeof event.getModifierState==='function')caps.hidden=!event.getModifierState('CapsLock');});
password.addEventListener('blur',()=>{caps.hidden=true;});
// A backgrounded tab must not keep a revealed credential on screen.
document.addEventListener('visibilitychange',()=>{if(document.hidden)conceal();});
window.addEventListener('pagehide',clearSecrets);
window.addEventListener('blur',conceal);
otp.addEventListener('input',()=>{const digits=otp.value.replace(/\D/g,'').slice(0,6);if(digits!==otp.value)otp.value=digits;});
form.addEventListener('submit',async event=>{event.preventDefault();if(!enabled||busy){clearSecrets();return;}busy=true;submit.disabled=true;
 const payload={id:identity.value,password:password.value,otp:otp.value};clearSecrets();
 notice('Vérification en cours…','info');
 try{show(await request('/api/cms/login','POST',payload));}catch{reset();notice('Connexion refusée ou service indisponible.','error');password.focus();}finally{busy=false;submit.disabled=false;}
});
logout.addEventListener('click',async()=>{if(!enabled||busy)return;busy=true;logout.disabled=true;try{await request('/api/cms/logout','POST',{});reset();notice('Session terminée.','info');identity.focus();}catch{notice('Déconnexion non confirmée. Réessayer.','error');}finally{busy=false;logout.disabled=false;}});
if(enabled){notice('Connexion privée avec MFA.','info');busy=true;submit.disabled=true;request('/api/cms/session').then(show).catch(()=>{}).finally(()=>{busy=false;submit.disabled=false;});}

// A restored browser history page may carry a stale authenticated view.
window.addEventListener('pageshow',event=>{if(!event.persisted||!enabled)return;location.reload();});
