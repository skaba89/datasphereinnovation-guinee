// Standalone private UI prototype. Never serve from the public site.
// Requires an explicit future server capability marker after MFA is enforced.
const form=document.getElementById('login'),status=document.getElementById('status'),password=document.getElementById('password');
form.addEventListener('submit',event=>{event.preventDefault();password.value='';status.textContent='Connexion indisponible : intégration sécurisée requise.';});
document.getElementById('logout').addEventListener('click',()=>{document.getElementById('session').hidden=true;password.value='';});
// Deliberately no network calls or credential persistence before secure integration.
