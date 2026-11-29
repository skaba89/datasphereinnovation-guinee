// Only activate on explicitly marked, private loopback HTTPS pages.
const form=document.getElementById('login'),status=document.getElementById('status'),password=document.getElementById('password'),otp=document.getElementById('otp'),identity=document.getElementById('identity'),submit=form.querySelector('button'),session=document.getElementById('session'),actor=document.getElementById('actor'),logout=document.getElementById('logout');
const enabled=location.protocol==='https:'&&location.hostname==='127.0.0.1'&&document.querySelector('meta[name="dsig-private-mfa"][content="required"]')!==null;
let csrf=null,busy=false;
async function request(path,method='GET',body){
 const response=await fetch(path,{method,credentials:'same-origin',cache:'no-store',redirect:'error',headers:method==='POST'?{'Content-Type':'application/json',...(csrf?{'X-DSIG-CSRF':csrf}:{})}:{},...(body===undefined?{}:{body:JSON.stringify(body)})});
 if(!response.ok)throw Error('Access denied');
 const result=await response.json();if(result.publication_authorized!==false)throw Error('Invalid response');return result;
}
function show(result){if(typeof result.actor?.id!=='string'||typeof result.actor?.role!=='string'||typeof result.csrf!=='string'||!/^[a-f0-9]{64}$/.test(result.csrf))throw Error('Invalid session');csrf=result.csrf;actor.textContent=result.actor.id+' — '+result.actor.role;session.hidden=false;form.hidden=true;status.textContent='Session authentifiée. Publication désactivée.';}
function reset(){csrf=null;actor.textContent='';session.hidden=true;form.hidden=false;password.value='';otp.value='';}
form.addEventListener('submit',async event=>{event.preventDefault();if(!enabled||busy){password.value='';otp.value='';return;}busy=true;submit.disabled=true;
 const payload={id:identity.value,password:password.value,otp:otp.value};password.value='';otp.value='';
 try{show(await request('/api/cms/login','POST',payload));}catch{reset();status.textContent='Connexion refusée ou service indisponible.';}finally{busy=false;submit.disabled=false;}
});
logout.addEventListener('click',async()=>{if(!enabled||busy)return;busy=true;logout.disabled=true;try{await request('/api/cms/logout','POST',{});reset();status.textContent='Session terminée.';}catch{status.textContent='Déconnexion non confirmée. Réessayer.';}finally{busy=false;logout.disabled=false;}});
if(enabled){submit.disabled=false;status.textContent='Connexion privée avec MFA.';busy=true;submit.disabled=true;request('/api/cms/session').then(show).catch(()=>{}).finally(()=>{busy=false;submit.disabled=false;});}
