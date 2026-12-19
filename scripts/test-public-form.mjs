// V175: public contact form is only built with validated legal data; Caddy route only when enabled.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {build} from './build-public-site.mjs';
import {legalFields} from './legal-content.mjs';
import {publicCaddyfile,contactUpstream} from './public-caddyfile.mjs';

const email='contact@dsig-consulting.com';
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-public-form-'));
const caddy=fs.readFileSync(new URL('../deploy/public/Caddyfile',import.meta.url),'utf8');
try{
 // 1. Real legal data is incomplete: the form build must be refused, the default build must not contain it.
 assert.throws(()=>build(path.join(tmp,'refused'),email,{form:true}),/legal information is incomplete/);
 // V366: an explicit owner waiver covers only the two external legal conclusions, never a company fact.
 {
  const waived=path.join(tmp,'waived');
  build(waived,email,{form:true,ownerLegalWaiver:true});
  assert(fs.readFileSync(path.join(waived,'confidentialite.html'),'utf8').includes('Non publié'),'waived fields stay visibly unpublished');
  assert.throws(()=>build(path.join(tmp,'waiver-truthy'),email,{form:true,ownerLegalWaiver:'yes'}),/legal information is incomplete/);
  const noCompany=legalFields.map(f=>f.id==='rccm'?{...f,value:null,confirmed:false,source:'',validatedBy:''}:f);
  assert.throws(()=>build(path.join(tmp,'waiver-company'),email,{form:true,ownerLegalWaiver:true,fields:noCompany}),/legal information is incomplete/);
 }
 build(path.join(tmp,'default'),email);
 const plain=name=>fs.readFileSync(path.join(tmp,'default',name),'utf8');
 for(const page of ['index.html','en.html']){
  assert(!plain(page).includes('id="request"'),page+': no form by default');
  assert(plain(page).includes('href="mailto:'+email+'"'));
  assert(!plain(page).includes('public-contact.js'));
 }
 assert(!fs.existsSync(path.join(tmp,'default','public-contact.js')));
 assert(plain('confidentialite.html').includes('ne contient aucun formulaire'));

 // 2. With (fictitious, test-only) validated legal data, the form is rendered in FR and EN.
 const validated=legalFields.map(f=>({...f,value:'Valeur validée '+f.id,confirmed:true,source:'Pièce officielle de recette',validatedBy:'Validateur de recette'}));
 build(path.join(tmp,'form'),email,{form:true,fields:validated});
 const read=name=>fs.readFileSync(path.join(tmp,'form',name),'utf8');
 const needs=['Demande de devis','Demande de démonstration','Partenariat','Conseil &amp; expertise','Formation','Autre demande'];
 for(const [page,lang] of [['index.html','fr'],['en.html','en']]){
  const html=read(page),form=html.match(/<form id="request"[\s\S]*?<\/form>/)?.[0];
  assert(form,page+': form rendered');
  assert(html.includes('href="mailto:'+email+'"'),page+': fallback mailbox');
  assert(form.includes('tabindex="-1"'));
  for(const name of ['nom','org','email','besoin','solution','message','consent','website'])assert(form.includes('name="'+name+'"'),page+': '+name);
  assert.deepEqual([...form.matchAll(/<option value="([^"]+)"/g)].map(m=>m[1]),needs);
  // No phone number is collected (data minimisation, 13 Dec 2026), and the privacy notice agrees.
  assert(!/telephone|type="tel"|WhatsApp/i.test(form),page+': phone field');
  assert(!/WhatsApp|téléphone|phone/i.test(read(lang==='en'?'privacy-en.html':'confidentialite.html')),page+': phone in the privacy notice');
  assert(form.includes('href="'+(lang==='en'?'/privacy-en.html':'/confidentialite.html')+'"'));
  assert(form.includes('class="request-honeypot" aria-hidden="true"'));
  assert(!/ on[a-z]+=|style="/.test(form),page+': CSP-safe markup');
  assert(html.includes('<script defer src="public-contact.js"></script>'));
  assert(!html.includes('app.js')&&!html.includes('/api/requests'),page+': no REC code or API');
 }
 // Offer pages lead to the prefilled form and keep the email link; the default export keeps email only.
 for(const [page,target] of [['offres-saas.html','/?offre=saas&amp;demande=devis#request'],['offres-saas.html','/?offre=saas&amp;demande=demonstration#request'],['offers-regie.html','/en.html?offre=regie&amp;demande=devis#request']]){
  assert(read(page).includes('href="'+target+'"'),page+': '+target);
  assert(read(page).includes('href="mailto:'+email+'?subject='),page+': email fallback');
  assert(!plain(page).includes('#request')&&plain(page).includes('class="btn" href="mailto:'+email+'?subject='),page+': email only by default');
 }
 assert(!read('index.html').includes('type="file"'));
 assert(/<button class="btn" type="submit" disabled>/.test(read('index.html')),'no native submission without the script');
 const script=read('public-contact.js');
 assert(script.includes("fetch('/api/contact'")&&script.includes("credentials:'omit'"));
 assert(script.includes('body.message.includes(body.id)'));
 // The visitor never sees the internal request identifier (UUID): fixed confirmation text only.
 assert(!script.includes('textContent=body.message')&&script.includes('Votre demande est enregistrée. Nous vous répondrons'),'no UUID shown');
 assert(!/https?:\/\//.test(script),'same-origin only');
 assert(read('confidentialite.html').includes('Formulaire de contact')&&read('confidentialite.html').includes('Valeur validée email_retention'));
 assert(read('privacy-en.html').includes('Contact form')&&read('privacy-en.html').includes('Valeur validée data_controller'));
 assert(!read('confidentialite.html').includes('ne contient aucun formulaire'));

 // 3. Caddyfile: unchanged when disabled; dedicated route, connect-src self and trusted proxies when enabled.
 const normalized=caddy.split('\r\n').join('\n');
 assert.equal(publicCaddyfile(caddy),normalized);
 assert(normalized.includes("connect-src 'none'")&&!normalized.includes('/api/contact'));
 const enabled=publicCaddyfile(caddy,'enabled');
 assert(enabled.includes("connect-src 'self'")&&!enabled.includes("connect-src 'none'"));
 assert(enabled.includes('reverse_proxy '+contactUpstream)&&enabled.includes('trusted_proxies static private_ranges'));
 assert(enabled.indexOf('handle @contact')<enabled.indexOf('@private path'),'contact route before the private 404 rule');
 assert(enabled.includes('method POST')&&enabled.includes('max_size 8KB'));
 assert(enabled.includes('read_header 5s')&&enabled.includes('read_body 10s'),'slow clients cut by Caddy');
 assert(/reverse_proxy dsig-contact:8090 \{\s+request_buffers 8KB\s+\}/.test(enabled),'body buffered before proxying');
 assert.throws(()=>publicCaddyfile(caddy,'on'));
 assert.throws(()=>publicCaddyfile('no markers','enabled'));
 console.log('PASS: public contact form gated by legal validation, Caddy route only when enabled');
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
