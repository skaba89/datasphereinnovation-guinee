const $=id=>document.getElementById(id);const notice=(s,tone='info')=>{$('notice').textContent=s;$('notice').dataset.tone=s?tone:''};
const titles={login:'Connexion à votre espace professionnel',workspace:'Mon espace professionnel'};
function concealAll(){for(const box of document.querySelectorAll('[data-reveal]')){box.checked=false;for(const id of box.dataset.reveal.split(' '))$(id).type='password'}}
for(const box of document.querySelectorAll('[data-reveal]'))box.onchange=()=>{for(const id of box.dataset.reveal.split(' '))$(id).type=box.checked?'text':'password'};
for(const [field,hint] of [['signin-password','signin-caps'],['activate-password','activate-caps'],['activate-key','activate-caps']])for(const type of ['keydown','keyup'])$(field).addEventListener(type,e=>{if(e.getModifierState)$(hint).hidden=!e.getModifierState('CapsLock')});
for(const form of ['signin','activate'])$(form).addEventListener('submit',()=>concealAll());
const pages={requests:['admin.html','Demandes'],crm:['crm.html','CRM'],quotes:['quotes.html','Devis'],tenders:['tenders.html','Appels d’offres'],consultants:['consultants.html','Consultants'],recruitment:['recruitment.html','Recrutement'],missions:['missions.html','Missions'],billing:['billing.html','Finance'],direction:['direction.html','Direction'],accounts:['accounts.html','Comptes'],audit:['audit.html','Journal'],documents:['documents.html','Documents privés'],alerts:['alerts.html','Alertes métier'],notifications:['notifications.html','Notifications'],'my-activity':['my-activity.html','Mes CRA'],'client-portal':['client-portal.html','Espace client']};
async function api(action,data){const r=await fetch('/api/auth/'+action,{method:data?'POST':'GET',headers:{'Content-Type':'application/json',Authorization:'Bearer session','X-DSIG-Session':'cookie'},...(data?{body:JSON.stringify(data)}:{})});const d=await r.json();if(!r.ok)throw Error(d.error);return d}
function show(d){$('role').textContent=d.role;$('modules').replaceChildren();for(const [resource,[url,label]] of Object.entries(pages)){const mode=d.permissions[resource]??d.permissions['*'];if(!mode)continue;const a=document.createElement('a');a.className='count';a.href=url;const name=document.createElement('span'),access=document.createElement('span');name.className='module-name';name.textContent=label;access.className='module-mode';access.textContent=mode.includes('W')?'Lecture / écriture':'Lecture';a.append(name,access);$('modules').append(a);if(resource==='crm'){const agenda=a.cloneNode(true);agenda.href='appointments.html';const tasks=a.cloneNode(true);tasks.href='taches.html';tasks.querySelector('.module-name').textContent='Tâches commerciales';$('modules').append(tasks);agenda.querySelector('.module-name').textContent='Rendez-vous commerciaux';$('modules').append(agenda);const support=a.cloneNode(true);support.href='support.html';support.querySelector('.module-name').textContent='Support client';$('modules').append(support)}}$('workspace').hidden=false;$('login').hidden=true;$('page-title').textContent=titles.workspace;document.body.classList.remove('login-page');const pending=d.mfa_required&&!d.mfa_enabled;notice(pending?'Activation MFA obligatoire avant accès aux modules.':'Connecté.',pending?'warning':'success')}

// Enrollment image is kept in memory only and removed on navigation/reset.
let enrollmentEpoch=0;
const qrBox=document.createElement('div');
qrBox.className='mfa-qr-box';
qrBox.hidden=true;
const qrHint=document.createElement('p');
qrHint.textContent='Scannez ce QR code dans Microsoft Authenticator, Google Authenticator ou une application TOTP compatible.';
const qrImage=document.createElement('img');
qrImage.alt='QR code individuel de configuration MFA';
qrImage.width=240;qrImage.height=240;
qrBox.append(qrHint,qrImage);
$('mfa-pending').prepend(qrBox);
function clearEnrollment(){enrollmentEpoch++;qrImage.removeAttribute('src');qrBox.hidden=true;$('secret').value='';$('mfa-pending').hidden=true;$('mfa-confirm').reset()}
function clearRecovery(){$('recovery-codes').textContent='';$('recovery').hidden=true}
window.addEventListener('pagehide',()=>{clearEnrollment();clearRecovery();concealAll();});
function renderEnrollment(d){
  $('secret').value=d.secret;
  $('mfa-pending').hidden=false;
  if(typeof d.qr_image==='string' && /^data:image\/svg\+xml;base64,[A-Za-z0-9+/=]+$/.test(d.qr_image)){
    qrImage.src=d.qr_image;qrBox.hidden=false;
  }
}

function reset(){clearEnrollment();clearRecovery();$('workspace').hidden=true;$('login').hidden=false;$('page-title').textContent=titles.login;document.body.classList.add('login-page');concealAll();$('secret').value='';$('mfa-pending').hidden=true;$('modules').replaceChildren()}
for(const [id,action] of [['activate','activate'],['signin','login'],['mfa-setup','mfa-setup'],['mfa-confirm','mfa-confirm']])$(id).onsubmit=async e=>{e.preventDefault();const b=e.submitter;b.disabled=true;if(action==='mfa-setup')clearEnrollment();const epoch=enrollmentEpoch;try{const d=await api(action,Object.fromEntries(new FormData(e.target)));if(action==='mfa-setup'&&epoch!==enrollmentEpoch)return;e.target.reset();if(action==='activate'){notice('Activation effectuée. Connectez-vous.','success');$('signin-username').focus()}else if(action==='login')show(d);else if(action==='mfa-setup'){renderEnrollment(d);notice('Configurez puis confirmez le code.')}else{reset();$('recovery-codes').textContent=d.recovery_codes.join('\n');$('recovery').hidden=false;notice('MFA activée. Conservez vos codes de secours avant de vous reconnecter.','success')}}catch(err){notice(err.message,'error')}finally{b.disabled=false}};
$('dismiss-recovery').onclick=clearRecovery;
$('logout').onclick=async()=>{try{await api('logout',{});reset();notice('Session révoquée.','success')}catch(e){notice(e.message,'error')}};
async function refreshSecurity(){const d=await api('me');$('session-status').textContent=`${d.active_sessions} session(s) active(s)`;$('mfa-status').textContent=d.mfa_enabled?'MFA activée':d.mfa_required?'MFA obligatoire — activation nécessaire':'MFA non activée';$('mfa-setup').hidden=d.mfa_enabled;}
$('revoke-others').onsubmit=async e=>{e.preventDefault();const b=e.submitter;b.disabled=true;try{const d=await api('revoke-others',Object.fromEntries(new FormData(e.target)));await refreshSecurity();notice(`${d.revoked} session(s) révoquée(s).`,'success')}catch(err){notice(err.message,'error')}finally{e.target.reset();b.disabled=false}};
$('change-password').onsubmit=async e=>{e.preventDefault();const b=e.submitter;b.disabled=true;try{await api('change-password',Object.fromEntries(new FormData(e.target)));reset();notice('Mot de passe modifié. Reconnectez-vous avec votre nouveau mot de passe.','success')}catch(err){notice(err.message,'error')}finally{e.target.reset();b.disabled=false}};
const originalShow=show;show=d=>{originalShow(d);refreshSecurity().catch(err=>notice(err.message,'error'))};api('me').then(show).catch(()=>{});

