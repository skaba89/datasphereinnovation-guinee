// "Signature institutionnelle" (V360 to V362): home page and contact, applied at the end of the public export
// (build option "signature"). The published website has NO form: the contact section opens an email.
// The four-field form (form:true) exists only in the private preview, served with throwaway data.
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {approvedContact,legalPaths} from './legal-content.mjs';

const esc=value=>String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const plain=html=>html.replace(/<[^>]*>/g,' ').replaceAll('&amp;','&').replaceAll('&lt;','<').replaceAll('&gt;','>').replaceAll('&quot;','"').replace(/\s+/g,' ').trim();
export const copy=Object.freeze({
 fr:{title:['Des données fiables.','Des systèmes qui suivent.'],intro:'Conseil Data & IA, architecture SI et logiciels métiers pour les entreprises et institutions en Guinée.',
  action:'Parlons de votre projet',more:'Voir un exemple',flow:'Comment les sources deviennent des décisions',
  steps:[['Sources','Applications, fichiers, terrain'],['Données','Contrôlées, reliées, documentées'],['Décisions','Indicateurs, alertes, pilotage']],
  nav:['Expertises','Offres','Solutions','À propos'],founder:'Parcours du fondateur',
  contact:['Parlons de votre projet','Décrivez votre besoin en quelques lignes. Votre message sert uniquement à vous répondre.','Vous préférez l’e-mail ?','Conakry, Guinée · France'],
  mail:['Présentez votre organisation et votre besoin en quelques lignes, par e-mail.','Écrire à DSIG','Votre messagerie s’ouvre avec un nouveau message. Vous pouvez aussi copier cette adresse :','N’envoyez ni données sensibles, ni CV, ni document personnel lors du premier contact.','Demande de contact'],
  fields:['Organisation','E-mail professionnel','Sujet','Message'],
  errors:['Indiquez votre organisation.','Indiquez une adresse e-mail valide, par exemple nom@organisation.com.','Indiquez le sujet de votre demande.','Écrivez votre message.'],
  note:['Les quatre champs sont nécessaires. N’envoyez ni données sensibles, ni CV, ni document personnel.','Notice de confidentialité'],
  send:'Envoyer ma demande',off:'L’envoi demande JavaScript. Vous pouvez nous écrire par e-mail.',
  states:{sending:'Envoi en cours…',invalid:'Vérifiez les champs signalés.',failed:'L’envoi n’a pas abouti. Votre message est conservé ci-dessus. Réessayez, ou écrivez-nous à '+approvedContact+'.',busy:'Trop de demandes en peu de temps. Réessayez dans quelques minutes.',done:'Votre demande est enregistrée. Nous vous répondrons à l’adresse e-mail indiquée.'},
  offer:{title:'Ce que nous faisons',result:'Vous obtenez :',entries:[
   ['Data & IA','Réunir les données dispersées, les rendre fiables, puis les utiliser pour suivre et prévoir.','des données contrôlées, des tableaux de bord compris par vos équipes, des cas d’usage IA évalués avant d’investir.',[['Architecture Data','expertise-architecture-data'],['Business Intelligence','expertise-business-intelligence-analytics'],['Intelligence artificielle','expertise-intelligence-artificielle-data-science']]],
   ['Architecture SI','Mettre de l’ordre entre vos applications, vos échanges et votre hébergement.','une carte claire de l’existant, une cible réaliste et une feuille de route par étapes.',[['Architecture SI','expertise-architecture-si-solutions'],['Cloud et exploitation','expertise-cloud-devops-sre'],['Conseil et audit','offres-conseil-audit']]],
   ['Logiciels métiers','Concevoir l’outil qui correspond à votre façon de travailler, quand aucun logiciel existant ne convient.','une application testée avec vos utilisateurs, documentée et transmise à vos équipes.',[['Développement logiciel','expertise-developpement-logiciel'],['Solutions par secteur','offres-saas'],['Projet au forfait','offres-forfait']]]]},
  example:{flag:'Exemple fictif',title:'Un camion, trois identifiants : retrouver le coût réel d’un véhicule',lead:'Situation imaginée pour illustrer notre méthode. Ce n’est ni un client, ni une réalisation de DSIG.',
   sources:[['Carburant','Camion 12'],['Atelier','TR-0457'],['Comptabilité','IMMO-2031']],one:['Un seul véhicule','V-012','Carburant, entretien et amortissement réunis'],
   steps:[['Le problème','Chaque service suit le même camion sous un nom différent. Personne ne peut dire ce qu’il coûte vraiment.'],['Les données reliées','Une table de correspondance, validée par les équipes, rattache les trois identifiants au même véhicule.'],['La décision possible','Comparer les véhicules sur une base commune, puis choisir : réparer, remplacer ou réaffecter.'],['Ce que nous livrerions','La table de correspondance, les contrôles de qualité, un tableau de bord par véhicule et la formation des équipes.']],
   action:'Parler d’un besoin similaire',subject:'Relier des données dispersées'},
  institutions:{title:'Institutions publiques',text:'Nous partons du service rendu à l’usager et des moyens réels de l’administration, y compris lorsque la connexion est limitée.',page:'secteurs-administrations',action:'Voir notre approche pour les administrations',
   needs:[['Des démarches trop longues','Simplifier les étapes et les pièces demandées avant de les numériser.'],['Des services qui ne partagent pas leurs données','Définir des référentiels communs et des règles d’accès.'],['Des délais difficiles à suivre','Mesurer le traitement des dossiers avec quelques indicateurs partagés.']]},
  needs:{'Conseil & expertise':'Conseil et expertise','Mission en régie':'Mission en régie','Projet au forfait':'Projet au forfait','Candidature spontanée':'Candidature'}},
 en:{title:['Reliable data.','Systems that keep pace.'],intro:'Data & AI consulting, systems architecture and business software for companies and institutions in Guinea.',
  action:'Discuss your project',more:'See an example',flow:'How sources become decisions',
  steps:[['Sources','Applications, files, field input'],['Data','Checked, connected, documented'],['Decisions','Indicators, alerts, steering']],
  nav:['Expertise','Services','Solutions','About'],founder:'Founder’s experience',
  contact:['Discuss your project','Describe your needs in a few lines. Your message is only used to answer you.','Prefer email?','Conakry, Guinea · France'],
  mail:['Tell us about your organisation and your needs in a few lines, by email.','Email DSIG','Your email application opens with a new message. You can also copy this address:','Do not send sensitive data, CVs or personal documents during initial contact.','Contact request'],
  fields:['Organisation','Work email','Subject','Message'],
  errors:['Enter your organisation.','Enter a valid email address, for example name@organisation.com.','Enter the subject of your request.','Write your message.'],
  note:['All four fields are needed. Do not send sensitive data, CVs or personal documents.','Privacy notice'],
  send:'Send my request',off:'Sending requires JavaScript. You can email us instead.',
  states:{sending:'Sending…',invalid:'Please check the highlighted fields.',failed:'Your request could not be sent. Your message is kept above. Try again, or email us at '+approvedContact+'.',busy:'Too many requests in a short time. Please try again in a few minutes.',done:'Your request has been recorded. We will reply to the email address you provided.'},
  offer:{title:'What we do',result:'You get:',entries:[
   ['Data & AI','Bring scattered data together, make it reliable, then use it to monitor and forecast.','checked data, dashboards your teams understand, and AI use cases assessed before you invest.',[['Data Architecture','expertise-en-architecture-data'],['Business Intelligence','expertise-en-business-intelligence-analytics'],['Artificial intelligence','expertise-en-intelligence-artificielle-data-science']]],
   ['Systems architecture','Bring order to your applications, data exchanges and hosting.','a clear map of what exists, a realistic target and a step-by-step roadmap.',[['Systems architecture','expertise-en-architecture-si-solutions'],['Cloud and operations','expertise-en-cloud-devops-sre'],['Consulting and audit','offers-conseil-audit']]],
   ['Business software','Design the tool that fits the way you work when no existing software does.','an application tested with your users, documented and handed over to your teams.',[['Software development','expertise-en-developpement-logiciel'],['Solutions by sector','offers-saas'],['Fixed-price project','offers-forfait']]]]},
  example:{flag:'Fictitious example',title:'One truck, three identifiers: finding the real cost of a vehicle',lead:'An imagined situation to illustrate our method. It is neither a client nor a DSIG project.',
   sources:[['Fuel','Truck 12'],['Workshop','TR-0457'],['Accounting','IMMO-2031']],one:['A single vehicle','V-012','Fuel, maintenance and depreciation together'],
   steps:[['The problem','Each department tracks the same truck under a different name. Nobody can say what it really costs.'],['Connected data','A matching table, approved by the teams, links the three identifiers to the same vehicle.'],['The possible decision','Compare vehicles on a common basis, then choose: repair, replace or reassign.'],['What we would deliver','The matching table, data quality checks, a dashboard per vehicle and team training.']],
   action:'Discuss a similar need',subject:'Connecting scattered data'},
  institutions:{title:'Public institutions',text:'We start from the service provided to citizens and the actual means of the administration, including where connectivity is limited.',page:'sectors-administrations',action:'See our approach for public administrations',
   needs:[['Procedures that take too long','Simplify steps and required documents before digitising them.'],['Departments that do not share data','Define common reference data and access rules.'],['Processing times that are hard to track','Measure case handling with a few shared indicators.']]},
  needs:{'Conseil & expertise':'Consulting and expertise','Mission en régie':'Staff augmentation','Projet au forfait':'Fixed-price project','Candidature spontanée':'Application'}}
});
export const limits=Object.freeze({org:180,email:254,sujet:160,message:3000});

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
  '<div class="sig-actions"><a class="btn" href="#contact" data-contact>'+esc(t.action)+'</a><a class="sig-link" href="#exemple">'+esc(t.more)+'</a></div></div>'+
  '<figure class="sig-flow" aria-label="'+esc(t.flow)+'">'+diagram+'<ol>'+t.steps.map(([name,detail])=>'<li><strong>'+esc(name)+'</strong><span>'+esc(detail)+'</span></li>').join('')+'</ol></figure></section>';
}
// Three entries, then one fictitious example and the public institutions: rules and space, no stacked cards.
function offerSection(t){
 const o=t.offer;
 return '<section class="section sig-offer" aria-labelledby="pillars-title"><h2 id="pillars-title">'+esc(o.title)+'</h2>'+
  o.entries.map(([name,text,result,links])=>'<article class="sig-entry"><h3>'+esc(name)+'</h3><div><p>'+esc(text)+'</p><p class="sig-result"><strong>'+esc(o.result)+'</strong> '+esc(result)+'</p></div><ul>'+
   links.map(([label,href])=>'<li><a href="/'+href+'.html">'+esc(label)+'</a></li>').join('')+'</ul></article>').join('')+'</section>';
}
function exampleSection(t){
 const e=t.example;
 return '<section class="section sig-example" id="exemple" aria-labelledby="example-title"><p class="sig-flag">'+esc(e.flag)+'</p><h2 id="example-title">'+esc(e.title)+'</h2><p class="sig-lead">'+esc(e.lead)+'</p>'+
  '<div class="sig-match"><dl>'+e.sources.map(([who,id])=>'<div><dt>'+esc(who)+'</dt><dd>'+esc(id)+'</dd></div>').join('')+'</dl><p class="sig-one"><span>'+esc(e.one[0])+'</span><strong>'+esc(e.one[1])+'</strong><span>'+esc(e.one[2])+'</span></p></div>'+
  '<ol class="sig-steps">'+e.steps.map(([name,text])=>'<li><h3>'+esc(name)+'</h3><p>'+esc(text)+'</p></li>').join('')+'</ol>'+
  '<p><a class="sig-link" href="#contact" data-subject="'+esc(e.subject)+'">'+esc(e.action)+'</a></p></section>';
}
function publicSection(t){
 const p=t.institutions;
 return '<section class="section sig-public" id="institutions" aria-labelledby="public-title"><div><h2 id="public-title">'+esc(p.title)+'</h2><p>'+esc(p.text)+'</p><p><a class="sig-link" href="/'+p.page+'.html">'+esc(p.action)+'</a></p></div>'+
  '<ul>'+p.needs.map(([need,answer])=>'<li><strong>'+esc(need)+'</strong><span>'+esc(answer)+'</span></li>').join('')+'</ul></section>';
}
function contactSection(t,lang,subjects){
 const names=['org','email','sujet','message'],types={email:'type="email" pattern="[^\\s@]+@[^\\s@]+\\.[^\\s@]+" autocomplete="email" inputmode="email"',org:'autocomplete="organization"',sujet:'autocomplete="off"'};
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
function mailSection(t,lang){
 const [title,,,place]=t.contact,[text,button,help,note,subject]=t.mail;
 return '<section class="sig-contact sig-by-mail" id="contact" aria-labelledby="contact-title"><div class="sig-contact-text"><h2 id="contact-title">'+esc(title)+'</h2><p>'+esc(text)+'</p><p>'+esc(place)+'</p></div>'+
  '<div class="sig-contact-mail"><a class="btn" href="mailto:'+approvedContact+'?subject='+encodeURIComponent(subject)+'">'+esc(button)+'</a><p class="sig-mail">'+esc(help)+'<br><a href="mailto:'+approvedContact+'">'+approvedContact+'</a></p>'+
  '<p class="sig-note">'+esc(note)+' <a href="'+legalPaths[lang].privacy+'">'+esc(t.note[1])+'</a></p></div></section>';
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
  // 200: the same request was already accepted a moment ago, the server returns its reference again.
  if((response.status===201||response.status===200)&&typeof body?.id==='string'&&body.id&&typeof body.message==='string'&&body.message.includes(body.id)){form.reset();filled='';say(states.done,'done')}
  else if(response.status===429)say(states.busy,'error');
  else if(response.status===400&&typeof body?.error==='string')say(body.error,'error');
  else say(states.failed,'error');
 }catch{say(states.failed,'error')}
 finally{busy=false;button.disabled=false;status.focus()}
});})();
`;

function redesignHome(html,lang,offerSubjects,form){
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
 html=once(html,/<section class="hero" id="accueil">[\s\S]*?<\/section>/,hero(t)+(form?contactSection(t,lang,subjects):mailSection(t,lang)),'hero');
 html=once(html,/<section class="entry-band"[\s\S]*?<\/section>/,'','entry cards');
 html=once(html,/<section class="section corporate-pillars"[\s\S]*?<\/section>/,offerSection(t)+exampleSection(t)+publicSection(t),'three pillars');
 html=once(html,'<section class="section" id="contact">','<section class="section" id="accompagnement">','former contact section');
 html=once(html,/<div class="contact"><div>[\s\S]*?<div class="contact-public">[\s\S]*?<\/div><\/div>(?=<\/section>)/,'<p class="sig-back"><a class="btn" href="#contact" data-contact>'+esc(t.action)+'</a></p>','former email block');
 // The founder's experience is never labelled as DSIG references.
 html=html.replace(/(<a href="#references">)[^<]*(<\/a>)/g,(_,a,b)=>a+esc(t.founder)+b);
 // Subject of each remaining contact button, in the language of the page.
 if(form)html=html.replace(/<a ([^>]*)data-need="([^"]*)"([^>]*)>([\s\S]*?)<\/a>/g,(all,before,need,after,label,at)=>{
  const base=t.needs[plain(need)];if(!base)throw Error('Signature: unknown need '+need);
  const heading=before.includes('sector-choice')?plain(label):base===t.needs['Candidature spontanée']?plain([...html.slice(0,at).matchAll(/<h3>([\s\S]*?)<\/h3>/g)].at(-1)?.[1]??''):'';
  return '<a '+before+'data-subject="'+esc(heading?base+(en?': ':' : ')+heading:base)+'"'+after.replace(/ data-expertise="[^"]*"/,'')+'>'+label+'</a>';});
 html=once(html,'<body class="corporate-premium">','<body class="corporate-premium signature">','body');
 return !form?html:once(html,'</body>','<script defer src="/public-signature.js"></script></body>','end of body');
}

// Splits on a separator, outside parentheses, brackets and quotes.
function splitTop(text,separator){
 const parts=[''];let depth=0,quote='';
 for(const c of text){
  if(quote){if(c===quote)quote='';}else if(c==='"'||c==="'")quote=c;else if('(['.includes(c))depth++;else if(')]'.includes(c))depth--;
  if(c===separator&&!depth&&!quote)parts.push('');else parts[parts.length-1]+=c;
 }
 return parts;
}
// Drops the selectors that need a class or id absent from the known names. Anything uncertain is kept.
export function pruneCss(css,known){
 const alive=selector=>{
  let plain=selector.replace(/\[[^\]]*\]/g,''),before;
  do{before=plain;plain=plain.replace(/:[a-z-]+\([^()]*\)/g,'');}while(plain!==before);
  return [...plain.matchAll(/[.#]([a-zA-Z_][\w-]*)/g)].every(m=>known.has(m[1]));
 };
 let out='',i=0;
 while(i<css.length){
  const open=css.indexOf('{',i),semi=css.indexOf(';',i);
  if(open<0){out+=css.slice(i);break;}
  if(semi>=0&&semi<open){out+=css.slice(i,semi+1);i=semi+1;continue;}
  let depth=1,k=open+1;for(;k<css.length&&depth;k++){if(css[k]==='{')depth++;else if(css[k]==='}')depth--;}
  if(depth)throw Error('Signature: unbalanced stylesheet');
  const head=css.slice(i,open).trim(),body=css.slice(open+1,k-1);i=k;
  if(/^@(?:media|supports)\b/.test(head)){const inner=pruneCss(body,known);if(inner.trim())out+=head+'{'+inner+'}\n';}
  else if(head.startsWith('@'))out+=head+'{'+body+'}\n';
  else{const kept=splitTop(head,',').filter(alive);if(kept.length)out+=kept.map(x=>x.trim()).join(',')+'{'+body.trim()+'}\n';}
 }
 return out;
}
// Both home pages share one stylesheet, named after its content: the regular bundle without the rules they
// no longer use, then the redesign. Names found in any exported script count as used.
function homeBundle(out){
 const files=['index.html','en.html'].map(name=>path.join(out,name)),pages=files.map(f=>fs.readFileSync(f,'utf8'));
 const found=[...new Set(pages.flatMap(html=>[...html.matchAll(/<link rel="stylesheet" href="\/([^"]+)">/g)].map(m=>m[1])))];
 if(found.length!==1||!/^public-[a-f0-9]{16}\.css$/.test(found[0]))throw Error('Signature: expected one stylesheet');
 const scripts=[...fs.readdirSync(out).filter(f=>f.endsWith('.js')).map(f=>fs.readFileSync(path.join(out,f),'utf8'))];
 const known=new Set([...pages.flatMap(html=>[...html.matchAll(/ (?:class|id)="([^"]*)"/g)].flatMap(m=>m[1].split(/\s+/))),...scripts.flatMap(js=>js.match(/[a-zA-Z_][\w-]*/g)??[])]);
 const source=fs.readFileSync(path.join(out,found[0]),'utf8')+'\n'+fs.readFileSync(new URL('./public-signature.css',import.meta.url),'utf8');
 const css=pruneCss(source.replace(/\/\*[\s\S]*?\*\//g,''),known),name='public-'+createHash('sha256').update(css).digest('hex').slice(0,16)+'.css';
 fs.writeFileSync(path.join(out,name),css);
 files.forEach((file,i)=>fs.writeFileSync(file,pages[i].replace(found[0],()=>name)));
}
// Rewrites an existing export in place. Returns the changed files.
export function applySignature(out,{form=false}={}){
 const changed=[],edit=(name,fn)=>{const file=path.join(out,name),before=fs.readFileSync(file,'utf8'),after=fn(before);if(after!==before){fs.writeFileSync(file,after);changed.push(name);}};
 const offerSubjects={fr:{},en:{}};
 // Without a form, the expertise and offer pages keep their links: contact section or email with its subject.
 if(form)for(const name of fs.readdirSync(out).sort()){
  const expertise=name.match(/^expertise-(en-)?([a-z0-9-]+)\.html$/),offer=name.match(/^(offres|offers)-([a-z0-9-]+)\.html$/);
  if(expertise)edit(name,html=>once(html,/<a class="btn" id="expertise-contact" href="[^"]*"/,'<a class="btn" id="expertise-contact" href="'+(expertise[1]?'/en.html':'/')+'?sujet=expertise-'+expertise[2]+'#contact"','expertise contact button'));
  // Quote and demonstration buttons keep the subject they already had as email links.
  if(offer){const lang=offer[1]==='offers'?'en':'fr';let n=0;
   edit(name,html=>html.replace(/(<a class="btn" href=")mailto:[^"?]*\?subject=([^"]*)"/g,(_,before,subject)=>{const key='offre-'+offer[2]+(n++?'-'+n:'');offerSubjects[lang][key]=decodeURIComponent(subject);return before+(lang==='en'?'/en.html':'/')+'?sujet='+key+'#contact"';}));}
 }
 for(const lang of ['fr','en'])edit(lang==='fr'?'index.html':'en.html',html=>redesignHome(html,lang,offerSubjects[lang],form));
 if(form)fs.writeFileSync(path.join(out,'public-signature.js'),script);
 homeBundle(out);
 // The bundle replaced on the home pages is removed when no page requests it any more.
 const pages=fs.readdirSync(out).filter(f=>f.endsWith('.html')).map(f=>fs.readFileSync(path.join(out,f),'utf8'));
 for(const name of fs.readdirSync(out).filter(f=>/^public-[a-f0-9]{16}\.css$/.test(f)))if(!pages.some(html=>html.includes('/'+name)))fs.unlinkSync(path.join(out,name));
 return changed;
}
