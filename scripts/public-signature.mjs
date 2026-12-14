// "Signature institutionnelle" (V360): private redesign of the home page and contact, applied AFTER the
// regular public export. build-public-site.mjs, Dockerfile.public and the release gate do not use this
// module, so the published website is unchanged until a separate decision.
import fs from 'node:fs';
import path from 'node:path';
import {approvedContact,legalPaths} from './legal-content.mjs';

const esc=value=>String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const plain=html=>html.replace(/<[^>]*>/g,' ').replaceAll('&amp;','&').replaceAll('&lt;','<').replaceAll('&gt;','>').replaceAll('&quot;','"').replace(/\s+/g,' ').trim();
export const copy=Object.freeze({
 fr:{title:['Des données fiables.','Des systèmes qui suivent.'],intro:'Conseil Data & IA, architecture SI et logiciels métiers pour les entreprises et institutions en Guinée.',
  action:'Parlons de votre projet',more:'Voir nos expertises',flow:'Comment les sources deviennent des décisions',
  steps:[['Sources','Applications, fichiers, terrain'],['Données','Contrôlées, reliées, documentées'],['Décisions','Indicateurs, alertes, pilotage']],
  nav:['Expertises','Offres','Solutions','À propos'],founder:'Parcours du fondateur',
  contact:['Parlons de votre projet','Décrivez votre besoin en quelques lignes. Votre message sert uniquement à vous répondre.','Vous préférez l’e-mail ?','Conakry, Guinée · France'],
  fields:['Organisation','E-mail professionnel','Sujet','Message'],
  errors:['Indiquez votre organisation.','Indiquez une adresse e-mail valide, par exemple nom@organisation.com.','Indiquez le sujet de votre demande.','Écrivez votre message.'],
  note:['Les quatre champs sont nécessaires. N’envoyez ni données sensibles, ni CV, ni document personnel.','Notice de confidentialité'],
  send:'Envoyer ma demande',off:'L’envoi demande JavaScript. Vous pouvez nous écrire par e-mail.',
  states:{sending:'Envoi en cours…',invalid:'Vérifiez les champs signalés.',failed:'L’envoi n’a pas abouti. Votre message est conservé ci-dessus. Réessayez, ou écrivez-nous à '+approvedContact+'.',busy:'Trop de demandes en peu de temps. Réessayez dans quelques minutes.'},
  needs:{'Conseil & expertise':'Conseil et expertise','Mission en régie':'Mission en régie','Projet au forfait':'Projet au forfait','Candidature spontanée':'Candidature'}},
 en:{title:['Reliable data.','Systems that keep pace.'],intro:'Data & AI consulting, systems architecture and business software for companies and institutions in Guinea.',
  action:'Discuss your project',more:'See our expertise',flow:'How sources become decisions',
  steps:[['Sources','Applications, files, field input'],['Data','Checked, connected, documented'],['Decisions','Indicators, alerts, steering']],
  nav:['Expertise','Services','Solutions','About'],founder:'Founder’s experience',
  contact:['Discuss your project','Describe your needs in a few lines. Your message is only used to answer you.','Prefer email?','Conakry, Guinea · France'],
  fields:['Organisation','Work email','Subject','Message'],
  errors:['Enter your organisation.','Enter a valid email address, for example name@organisation.com.','Enter the subject of your request.','Write your message.'],
  note:['All four fields are needed. Do not send sensitive data, CVs or personal documents.','Privacy notice'],
  send:'Send my request',off:'Sending requires JavaScript. You can email us instead.',
  states:{sending:'Sending…',invalid:'Please check the highlighted fields.',failed:'Your request could not be sent. Your message is kept above. Try again, or email us at '+approvedContact+'.',busy:'Too many requests in a short time. Please try again in a few minutes.'},
  needs:{'Conseil & expertise':'Consulting and expertise','Mission en régie':'Staff augmentation','Projet au forfait':'Fixed-price project','Candidature spontanée':'Application'}}
});
export const limits=Object.freeze({org:180,email:254,sujet:160,message:4000});

function once(html,pattern,replacement,label){
 const found=typeof pattern==='string'?html.split(pattern).length-1:[...html.matchAll(new RegExp(pattern.source,pattern.flags.includes('g')?pattern.flags:pattern.flags+'g'))].length;
 if(found!==1)throw Error('Signature: expected one '+label+', found '+found);
 return html.replace(pattern,()=>replacement);
}
const diagram='<svg viewBox="0 0 560 230" aria-hidden="true" focusable="false"><g fill="none" stroke="#4A1590" stroke-width="1.5">'+
 [24,70,115,160,206].map((y,i)=>'<path d="M'+(i%2?77:97)+' '+y+'C185 '+y+' 190 115 243 115"/>').join('')+'</g>'+
 '<g fill="#350950">'+[24,70,115,160,206].map((y,i)=>'<rect x="'+(i%2?67:87)+'" y="'+(y-5)+'" width="10" height="10"/>').join('')+'</g>'+
 '<circle cx="280" cy="115" r="37" fill="none" stroke="#C6A467" stroke-width="1.5"/><circle cx="280" cy="115" r="24" fill="#350950"/>'+
 '<path d="M317 115H438" fill="none" stroke="#C6A467" stroke-width="3"/><path d="M430 107l9 8-9 8" fill="none" stroke="#C6A467" stroke-width="3"/>'+
 '<g fill="#350950"><rect x="450" y="119" width="12" height="24"/><rect x="469" y="103" width="12" height="40"/></g><rect x="488" y="85" width="12" height="58" fill="#C6A467"/></svg>';

function hero(t){
 return '<section class="sig-hero" id="accueil"><div class="sig-intro"><h1>'+t.title.map(line=>'<span>'+esc(line)+'</span>').join(' ')+'</h1><p>'+esc(t.intro)+'</p>'+
  '<div class="sig-actions"><a class="btn" href="#contact" data-contact>'+esc(t.action)+'</a><a class="sig-link" href="#services">'+esc(t.more)+'</a></div></div>'+
  '<figure class="sig-flow" aria-label="'+esc(t.flow)+'">'+diagram+'<ol>'+t.steps.map(([name,detail])=>'<li><strong>'+esc(name)+'</strong><span>'+esc(detail)+'</span></li>').join('')+'</ol></figure></section>';
}
function contactSection(t,lang,subjects){
 const names=['org','email','sujet','message'],types={email:'type="email" autocomplete="email" inputmode="email"',org:'autocomplete="organization"',sujet:'autocomplete="off"'};
 const fields=names.map((name,i)=>{
  const common='id="f-'+name+'" name="'+name+'" required maxlength="'+limits[name]+'" aria-describedby="e-'+name+'" data-error="'+esc(t.errors[i])+'"';
  return '<div class="sig-field sig-'+name+'"><label for="f-'+name+'">'+esc(t.fields[i])+'</label>'+
   (name==='message'?'<textarea '+common+' rows="5"></textarea>':'<input '+common+' '+types[name]+'>')+'<p class="sig-error" id="e-'+name+'"></p></div>';}).join('');
 const [title,text,prefer,place]=t.contact;
 return '<section class="sig-contact" id="contact" aria-labelledby="contact-title"><div class="sig-contact-text"><h2 id="contact-title">'+esc(title)+'</h2><p>'+esc(text)+'</p></div>'+
  // The button is enabled by the script: without it, a native submission would put personal data in the address bar.
  '<form id="demande" method="post" action="/api/contact" novalidate data-states="'+esc(JSON.stringify(t.states))+'" data-subjects="'+esc(JSON.stringify(subjects))+'">'+fields+
  '<label class="sig-trap" aria-hidden="true">Website<input name="website" tabindex="-1" autocomplete="off"></label>'+
  '<p class="sig-note">'+esc(t.note[0])+' <a href="'+legalPaths[lang].privacy+'">'+esc(t.note[1])+'</a></p>'+
  '<button class="btn" type="submit" disabled>'+esc(t.send)+'</button><p class="sig-off">'+esc(t.off)+'</p>'+
  '<p class="sig-status" id="demande-status" role="status" tabindex="-1"></p></form>'+
  '<div class="sig-contact-mail"><p class="sig-mail">'+esc(prefer)+'<br><a href="mailto:'+approvedContact+'">'+approvedContact+'</a></p><p>'+esc(place)+'</p></div></section>';
}
export const script=`// Contact form: same-origin only, no double submission, a receipt is shown only when the server returned one.
(()=>{const form=document.getElementById('demande');if(!form)return;
const status=document.getElementById('demande-status'),button=form.querySelector('[type=submit]'),states=JSON.parse(form.dataset.states),subjects=JSON.parse(form.dataset.subjects);
const inputs=['org','email','sujet','message'].map(name=>form.elements[name]),subject=form.elements.sujet;
let busy=false,filled='';button.disabled=false;form.querySelector('.sig-off').remove();
// Known subjects only, never free text from the address; what the visitor typed is never replaced.
const prefill=value=>{if(value&&(subject.value===''||subject.value===filled)){subject.value=filled=value;check(subject,false)}};
const say=(text,kind)=>{status.textContent=text;status.dataset.kind=kind;};
function check(input,show=true){const bad=!input.value.trim()||!input.validity.valid;
 if(bad&&!show)return bad;
 input.toggleAttribute('aria-invalid',false);if(bad)input.setAttribute('aria-invalid','true');
 document.getElementById('e-'+input.name).textContent=bad?input.dataset.error:'';return bad}
const key=new URLSearchParams(location.search).get('sujet');if(key&&Object.hasOwn(subjects,key))prefill(subjects[key]);
document.addEventListener('click',e=>{const link=e.target.closest?.('a[href="#contact"]');if(!link)return;prefill(link.dataset.subject);
 // On a phone, focusing a field would open the keyboard over the form.
 if(matchMedia('(min-width:821px)').matches)requestAnimationFrame(()=>inputs.find(i=>!i.value)?.focus({preventScroll:true}))});
for(const input of inputs)input.addEventListener('input',()=>{if(input.hasAttribute('aria-invalid'))check(input)});
form.addEventListener('submit',async e=>{e.preventDefault();if(busy)return;
 const wrong=inputs.filter(i=>check(i));if(wrong.length){say(states.invalid,'error');wrong[0].focus();return}
 busy=true;button.disabled=true;say(states.sending,'wait');
 const data=Object.fromEntries(new FormData(form).entries());data.language=document.documentElement.lang==='en'?'en':'fr';
 try{const response=await fetch('/api/contact',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data),credentials:'omit',signal:AbortSignal.timeout(20000)});
  const body=await response.json().catch(()=>({}));
  if(response.status===201&&typeof body?.id==='string'&&body.id&&typeof body.message==='string'&&body.message.includes(body.id)){form.reset();filled='';say(body.message,'done')}
  else if(response.status===429)say(states.busy,'error');
  else if(response.status===400&&typeof body?.error==='string')say(body.error,'error');
  else say(states.failed,'error');
 }catch{say(states.failed,'error')}
 finally{busy=false;button.disabled=false;status.focus()}
});})();
`;

function redesignHome(html,lang,offerSubjects){
 const t=copy[lang],en=lang==='en',subjects={};
 for(const [,title,slug] of html.matchAll(/<h4>([^<]*)<\/h4>(?:(?!<\/article>)[\s\S])*?href="\/expertise-(?:en-)?([a-z0-9-]+)\.html"/g))subjects['expertise-'+slug]=plain(title);
 if(Object.keys(subjects).length<20)throw Error('Signature: expertise subjects not found');
 Object.assign(subjects,offerSubjects);
 // Header: one flat bar, five entries. The sector menu keeps its links; the other pages stay in the footer.
 html=once(html,/<div class="utility">[\s\S]*?<\/div>(?=<header)/,'','utility bar');
 const sectors=html.match(/<details class="corporate-mega public-sector-mega">[\s\S]*?<\/details>/)?.[0],other=html.match(/<a[^>]*href="(?:\/|\/?en\.html|\/?index\.html)"[^>]*>(?:English|Français)<\/a>/)?.[0];
 if(!sectors||!other)throw Error('Signature: menu entries not found');
 const page=en?'offers':'offres',[expertise,services,solutions,about]=t.nav;
 html=once(html,/<nav id="links"[^>]*>[\s\S]*?<\/nav>/,'<nav id="links" aria-label="'+(en?'Main navigation':'Navigation principale')+'"><a href="#services">'+expertise+'</a><a href="/'+page+'.html">'+services+'</a><a href="/'+page+'-saas.html">'+solutions+'</a>'+sectors+'<a href="#apropos">'+about+'</a>'+other+'<a class="sig-menu-contact" href="#contact">Contact</a></nav>','menu');
 // First screen, then the contact form, before any offer card. The entry cards only repeated the menu.
 html=once(html,/<section class="hero" id="accueil">[\s\S]*?<\/section>/,hero(t)+contactSection(t,lang,subjects),'hero');
 html=once(html,/<section class="entry-band"[\s\S]*?<\/section>/,'','entry cards');
 html=once(html,'<section class="section" id="contact">','<section class="section" id="accompagnement">','former contact section');
 html=once(html,/<div class="contact"><div>[\s\S]*?<div class="contact-public">[\s\S]*?<\/div><\/div>(?=<\/section>)/,'<p class="sig-back"><a class="btn" href="#contact" data-contact>'+esc(t.action)+'</a></p>','former email block');
 // The founder's experience is never labelled as DSIG references.
 html=html.replace(/(<a href="#references">)[^<]*(<\/a>)/g,(_,a,b)=>a+esc(t.founder)+b);
 // Subject of each remaining contact button, in the language of the page.
 html=html.replace(/<a ([^>]*)data-need="([^"]*)"([^>]*)>([\s\S]*?)<\/a>/g,(all,before,need,after,label,at)=>{
  const base=t.needs[plain(need)];if(!base)throw Error('Signature: unknown need '+need);
  const heading=before.includes('sector-choice')?plain(label):base===t.needs['Candidature spontanée']?plain([...html.slice(0,at).matchAll(/<h3>([\s\S]*?)<\/h3>/g)].at(-1)?.[1]??''):'';
  return '<a '+before+'data-subject="'+esc(heading?base+(en?': ':' : ')+heading:base)+'"'+after.replace(/ data-expertise="[^"]*"/,'')+'>'+label+'</a>';});
 html=once(html,'</head>','<link rel="stylesheet" href="/public-signature.css"></head>','head');
 html=once(html,'<body class="corporate-premium">','<body class="corporate-premium signature">','body');
 return once(html,'</body>','<script defer src="/public-signature.js"></script></body>','end of body');
}

// Rewrites an existing export in place. Returns the changed files.
export function applySignature(out){
 const changed=[],edit=(name,fn)=>{const file=path.join(out,name),before=fs.readFileSync(file,'utf8'),after=fn(before);if(after!==before){fs.writeFileSync(file,after);changed.push(name);}};
 const offerSubjects={fr:{},en:{}};
 for(const name of fs.readdirSync(out).sort()){
  const expertise=name.match(/^expertise-(en-)?([a-z0-9-]+)\.html$/),offer=name.match(/^(offres|offers)-([a-z0-9-]+)\.html$/);
  if(expertise)edit(name,html=>once(html,/<a class="btn" id="expertise-contact" href="[^"]*"/,'<a class="btn" id="expertise-contact" href="'+(expertise[1]?'/en.html':'/')+'?sujet=expertise-'+expertise[2]+'#contact"','expertise contact button'));
  // Quote and demonstration buttons keep the subject they already had as email links.
  if(offer){const lang=offer[1]==='offers'?'en':'fr';let n=0;
   edit(name,html=>html.replace(/(<a class="btn" href=")mailto:[^"?]*\?subject=([^"]*)"/g,(_,before,subject)=>{const key='offre-'+offer[2]+(n++?'-'+n:'');offerSubjects[lang][key]=decodeURIComponent(subject);return before+(lang==='en'?'/en.html':'/')+'?sujet='+key+'#contact"';}));}
 }
 for(const lang of ['fr','en'])edit(lang==='fr'?'index.html':'en.html',html=>redesignHome(html,lang,offerSubjects[lang]));
 fs.copyFileSync(new URL('./public-signature.css',import.meta.url),path.join(out,'public-signature.css'));
 fs.writeFileSync(path.join(out,'public-signature.js'),script);
 return changed;
}
