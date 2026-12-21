// Single source for the legal notice and public privacy notice (V161).
// No legal identifier may be published unless it is confirmed, sourced and validated
// by a named human reviewer. Unconfirmed fields stay null and render as "not published".
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

export const approvedContact='contact@dsig-consulting.com';
export const legalPaths={fr:{legal:'/mentions-legales.html',privacy:'/confidentialite.html'},en:{legal:'/legal-en.html',privacy:'/privacy-en.html'}};

// Facts already established in the repository (site content, approved V160 mailbox, public export tests).
export const confirmedFacts=[
 {id:'trade_name',fr:['Nom utilisé sur le site','DataSphere Innovation Guinée (DSIG)'],en:['Name used on this website','DataSphere Innovation Guinée (DSIG)']},
 {id:'status',fr:['Statut','DSIG-CONSULTING SARL, immatriculée au RCCM'],en:['Status','DSIG-CONSULTING SARL, registered with the RCCM']},
 {id:'contact',fr:['Contact',approvedContact],en:['Contact',approvedContact]},
 {id:'website',fr:['Site','https://dsig-consulting.com'],en:['Website','https://dsig-consulting.com']},
 {id:'area',fr:['Zone d’intervention','Conakry, Guinée et France, selon le projet'],en:['Service area','Conakry, Guinea and France, depending on the project']}
];

// A value stays null until an official document is provided and validated by a named human reviewer.
// To confirm a field: set value, confirmed:true, source (official document reference) and validatedBy.
// Optional valueEn: English rendering of the same validated value (subject to the same checks).
const rccmExtract='Extrait RCCM n° GN.TCC.2026.19431, communiqué par la direction le 2 décembre 2026';
const direction='Confirmation de la direction du 2 décembre 2026';
const ok=(source,value,valueEn)=>({value,...(valueEn?{valueEn}:{}),confirmed:true,source,validatedBy:'Moussa KABA'});
export const legalFields=[
 {id:'legal_name',section:'publisher',...ok(rccmExtract,'DSIG-CONSULTING'),fr:'Dénomination sociale officielle',en:'Registered company name'},
 {id:'legal_form',section:'publisher',...ok(rccmExtract,'Société à responsabilité limitée (SARL)','Limited liability company (SARL)'),fr:'Forme juridique',en:'Legal form'},
 {id:'share_capital',section:'publisher',...ok(rccmExtract,'20 000 000 GNF'),fr:'Capital social',en:'Share capital'},
 {id:'rccm',section:'publisher',...ok(rccmExtract,'GN.TCC.2026.19431'),fr:'Numéro RCCM',en:'RCCM registration number'},
 {id:'nif',section:'publisher',...ok('Numéro NIF communiqué par la direction le 2 décembre 2026','323766204'),fr:'Numéro d’identification fiscale (NIF)',en:'Tax identification number (NIF)'},
 {id:'registered_office',section:'publisher',...ok(rccmExtract,'Lambagny, commune de Ratoma, Conakry, Guinée','Lambagny, Ratoma, Conakry, Guinea'),fr:'Adresse du siège social',en:'Registered office address'},
 {id:'legal_representative',section:'publisher',...ok(rccmExtract,'Moussa KABA, gérant','Moussa KABA, manager (gérant)'),fr:'Représentant légal',en:'Legal representative'},
 {id:'publication_director',section:'publisher',...ok(rccmExtract,'Sekouna KABA'),fr:'Directeur de la publication',en:'Publication director'},
 {id:'host_name',section:'host',...ok(direction+' ; adresse IP du site attribuée à OVH (RIPE, OVH-MNT)','OVH SAS'),fr:'Hébergeur (raison sociale)',en:'Hosting provider (company name)'},
 {id:'host_address',section:'host',...ok(direction+' ; adresse IP du site attribuée à OVH (RIPE, OVH-MNT)','2 rue Kellermann, 59100 Roubaix, France'),fr:'Adresse de l’hébergeur',en:'Hosting provider address'},
 {id:'host_contact',section:'host',...ok(direction,'https://www.ovhcloud.com'),fr:'Contact de l’hébergeur',en:'Hosting provider contact'},
 {id:'data_controller',section:'privacy',...ok(direction,'DSIG-CONSULTING'),fr:'Responsable du traitement',en:'Data controller'},
 {id:'email_provider',section:'privacy',...ok(direction+' ; MX mx00/mx01.ionos.fr et SPF IONOS','IONOS'),fr:'Prestataire de messagerie',en:'Email service provider'},
 {id:'email_retention',section:'privacy',...ok(direction,'3 ans','3 years'),fr:'Durée de conservation des e-mails',en:'Email retention period'},
 {id:'log_retention',section:'privacy',...ok(direction,'12 mois','12 months'),fr:'Durée de conservation des journaux techniques',en:'Technical log retention period'},
 {id:'applicable_law',section:'privacy',fr:'Cadre juridique applicable (revue juridique)',en:'Applicable legal framework (legal review)'},
 {id:'supervisory_authority',section:'privacy',fr:'Autorité de contrôle compétente',en:'Competent supervisory authority'}
].map(field=>({value:null,confirmed:false,source:'',validatedBy:'',...field}));

const placeholder=/^(?:todo|tbd|xxx+|n\/?a|pending|example|placeholder|lorem|à confirmer|a confirmer|to be confirmed|non validé|0+)$|xxx|lorem|placeholder|example\.|à compléter|to be completed/i;
const filled=s=>typeof s==='string'&&s.trim().length>=3&&!placeholder.test(s.trim());

// Throws on any field that could present unvalidated data as official.
export function assertPublishable(fields=legalFields){
 const ids=new Set();
 for(const f of fields){
  if(!/^[a-z_]+$/.test(f.id)||ids.has(f.id))throw Error('Invalid legal field id: '+f.id);
  ids.add(f.id);
  if(f.value===null){if(f.confirmed||'valueEn' in f)throw Error('Confirmed legal field without value: '+f.id);continue;}
  if(f.confirmed!==true)throw Error('Unconfirmed legal value must stay null: '+f.id);
  if(!filled(f.value))throw Error('Placeholder legal value refused: '+f.id);
  if('valueEn' in f&&!filled(f.valueEn))throw Error('Placeholder legal value refused: '+f.id);
  if(!filled(f.source)||!filled(f.validatedBy))throw Error('Legal value requires official source and human validator: '+f.id);
 }
 return true;
}

// Only the two external legal conclusions can be waived by the owner, never a company fact (V359, V366).
export const ownerWaivableLegalIds=Object.freeze(['applicable_law','supervisory_authority']);
// The contact form needs complete legal data, or an explicit owner waiver covering only the waivable fields.
export function contactFormAllowed(fields=legalFields,ownerLegalWaiver=false){
 const r=legalReadiness(fields);
 return r.complete||(ownerLegalWaiver===true&&r.missing.every(id=>ownerWaivableLegalIds.includes(id)));
}

const requiredLegalIds=Object.freeze(legalFields.map(f=>f.id));
export function legalReadiness(fields=legalFields){
 assertPublishable(fields);
 const indexed=new Map(fields.map(f=>[f.id,f]));
 const missing=requiredLegalIds.filter(id=>!indexed.has(id)||indexed.get(id).value===null);
 return {complete:missing.length===0,missing};
}

const esc=value=>String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const pending={fr:'Non publié — en attente de validation officielle',en:'Not published — awaiting official validation'};
const home=lang=>lang==='en'?'/en.html':'/';
const shown=(f,lang)=>lang==='en'&&f.valueEn?f.valueEn:f.value;

function list(lang,fields){
 return '<dl class="legal-list">'+fields.map(f=>'<dt>'+esc(f[lang])+'</dt><dd'+(f.value===null?' class="legal-pending" data-legal-pending="'+f.id+'"':'')+'>'+esc(f.value===null?pending[lang]:shown(f,lang))+'</dd>').join('')+'</dl>';
}
function facts(lang,contact){
 return '<dl class="legal-list">'+confirmedFacts.map(f=>{const [label,value]=f[lang];return '<dt>'+esc(label)+'</dt><dd>'+(f.id==='contact'?'<a href="mailto:'+esc(contact)+'">'+esc(contact)+'</a>':esc(value))+'</dd>';}).join('')+'</dl>';
}
function banner(lang,ready){
 if(ready.complete)return '';
 return '<p class="legal-status" role="note"><strong>'+(lang==='en'?'Incomplete notice.':'Mentions incomplètes.')+'</strong> '+(lang==='en'
  ?'Some items are still awaiting official validation. Items marked “not published” must not be treated as official information.'
  :'Certaines informations sont encore en attente de validation officielle. Les éléments marqués « non publié » ne doivent pas être considérés comme des informations officielles.')+'</p>';
}

export function renderLegalMain(lang,contact=approvedContact,fields=legalFields){
 const en=lang==='en',ready=legalReadiness(fields),by=s=>fields.filter(f=>f.section===s);
 return '<main class="policy" id="main" tabindex="-1"><div class="tag">'+(en?'LEGAL':'INFORMATIONS LÉGALES')+'</div><h1>'+(en?'Legal notice':'Mentions légales')+'</h1>'+banner(lang,ready)+
  '<h2>'+(en?'Confirmed information':'Informations confirmées')+'</h2>'+facts(lang,contact)+
  '<h2>'+(en?'Website publisher':'Éditeur du site')+'</h2>'+list(lang,by('publisher'))+
  '<h2>'+(en?'Hosting':'Hébergement')+'</h2>'+list(lang,by('host'))+
  '<h2>'+(en?'Intellectual property':'Propriété intellectuelle')+'</h2><p>'+(en
   ?'Third-party names and logos shown on this website remain the property of their respective owners; they are not contractual references or partnerships.'
   :'Les noms et logos de tiers présentés sur ce site restent la propriété de leurs titulaires respectifs ; ils ne constituent pas des références contractuelles ou des partenariats.')+'</p>'+
  '<h2>'+(en?'Personal data':'Données personnelles')+'</h2><p><a href="'+legalPaths[lang].privacy+'">'+(en?'Read the privacy notice':'Consulter la notice de confidentialité')+'</a></p>'+
  '<p><a href="'+home(lang)+'">'+(en?'Back to website':'Retour au site')+'</a></p></main>';
}

// Public contact form (V175): described only when the form is enabled, which requires validated legal data.
function formSection(lang,fields){
 const value=id=>{const f=fields.find(f=>f.id===id);return esc(f?shown(f,lang)??'':'');};
 const en=lang==='en';
 return '<h2>'+(en?'Contact form':'Formulaire de contact')+'</h2><p>'+(en
  ?'The contact form collects your name, organisation, email address, the type and subject of your request and your message. They are used only to answer your request and follow up on it commercially. They are sent over HTTPS to a DSIG service, stored encrypted, accessible only to authorised DSIG staff, and kept for '+value('email_retention')+'. The internal notification sent to the team contains no personal data. An automatic acknowledgement is sent to the email address you provide, through the Resend sending service (a company established in the United States); it repeats none of the text you typed. Data controller: '+value('data_controller')+'.'
  :'Le formulaire de contact collecte votre nom, votre organisation, votre adresse e-mail, le type et le sujet de votre demande et votre message. Ces données servent uniquement à répondre à votre demande et à son suivi commercial. Elles sont transmises en HTTPS à un service DSIG, stockées chiffrées, accessibles aux seules personnes habilitées de DSIG et conservées '+value('email_retention')+'. La notification interne envoyée à l’équipe ne contient aucune donnée personnelle. Un accusé de réception automatique est envoyé à l’adresse e-mail indiquée, par le service d’envoi Resend (société établie aux États-Unis) ; il ne reprend aucun texte saisi. Responsable du traitement : '+value('data_controller')+'.')+'</p>';
}

export function renderPrivacyMain(lang,contact=approvedContact,fields=legalFields,options={}){
 if(options.form&&!contactFormAllowed(fields,options.ownerLegalWaiver))throw Error('Public contact form refused: legal information is incomplete.');
 const en=lang==='en',ready=legalReadiness(fields),mail='<a href="mailto:'+esc(contact)+'">'+esc(contact)+'</a>';
 const p=(fr,english)=>'<p>'+(en?english:fr)+'</p>';
 return '<main class="policy" id="main" tabindex="-1"><div class="tag">'+(en?'TRANSPARENCY':'TRANSPARENCE')+'</div><h1>'+(en?'Privacy and personal data':'Confidentialité et données personnelles')+'</h1>'+banner(lang,ready)+
  '<h2>'+(en?'Scope':'Périmètre')+'</h2>'+p('Cette notice concerne uniquement le site public dsig-consulting.com. L’environnement de recette (REC) est distinct, à accès restreint, non destiné au public et couvert par sa propre notice.','This notice only covers the public website dsig-consulting.com. The test environment (REC) is separate, access-restricted, not intended for the public and covered by its own notice.')+
  (options.form?formSection(lang,fields):'')+
  '<h2>'+(en?'What this website does not collect':'Ce que ce site ne collecte pas')+'</h2>'+p((options.form?'En dehors du formulaire de contact décrit ci-dessus, ce site ne contient':'Ce site statique ne contient aucun formulaire,')+' aucun compte utilisateur, aucun cookie, aucun outil de mesure d’audience ou de publicité. Polices, images et scripts sont servis depuis ce site, sans ressource tierce. Le menu de navigation n’utilise aucun stockage dans votre navigateur.',(options.form?'Apart from the contact form described above, this website has':'This static website has no form,')+' no user account, no cookies, and no analytics or advertising tools. Fonts, images and scripts are served from this website, with no third-party resources. The navigation menu stores nothing in your browser.')+
  '<h2>'+(en?'Contact by email':'Contact par e-mail')+'</h2>'+p('Les liens e-mail ouvrent votre propre messagerie. Si vous écrivez à '+mail+', nous recevons votre adresse, le nom associé et le contenu de votre message. Ces données servent à répondre à votre demande et à en assurer le suivi. Elles sont destinées aux personnes de DSIG chargées de vous répondre et transitent par le prestataire de messagerie indiqué ci-dessous. Les messages reçus sur cette adresse sont ensuite transférés automatiquement vers une boîte Gmail fournie par Google, où ils sont lus et conservés pour la durée indiquée ci-dessous. Nous écrire est facultatif. Ne transmettez ni données sensibles, ni CV, ni document personnel lors du premier contact.','Email links open your own email application. If you write to '+mail+', we receive your address, the associated name and your message. This data is used to answer your request and follow up on it. It is intended for the DSIG staff who answer you and passes through the email provider listed below. Messages received at this address are then automatically forwarded to a Gmail mailbox supplied by Google, where they are read and kept for the period shown below. Writing to us is optional. Do not send sensitive data, CVs or personal documents during initial contact.')+
  '<h2>'+(en?'Technical logs':'Journaux techniques')+'</h2>'+p('Ce site ne tient pas de journal des visites. En cas d’erreur, le serveur peut enregistrer des données techniques (adresse IP, date, page demandée, navigateur) pour la sécurité et le bon fonctionnement du service. Elles sont supprimées au terme de la durée indiquée ci-dessous. L’hébergeur peut aussi traiter des données de connexion pour protéger son réseau.','This website keeps no log of visits. When an error occurs, the server may record technical data (IP address, date, requested page, browser) for security and service operation. It is deleted at the end of the period shown below. The hosting provider may also process connection data to protect its network.')+
  '<h2>'+(en?'Processing outside Guinea':'Traitement hors de Guinée')+'</h2>'+p('L’hébergement et la messagerie sont fournis par des prestataires établis hors de Guinée : OVH et IONOS en France, et Google pour la boîte Gmail, dont les serveurs peuvent se trouver dans d’autres pays, notamment aux États-Unis. Les données décrites dans cette notice peuvent donc être traitées hors de Guinée.','Hosting and email are supplied by providers established outside Guinea: OVH and IONOS in France, and Google for the Gmail mailbox, whose servers may be located in other countries, including the United States. The data described in this notice may therefore be processed outside Guinea.')+
  '<h2>'+(en?'Your rights':'Vos droits')+'</h2>'+p('Vous pouvez demander à savoir si nous détenons des données vous concernant, à y accéder, à les faire rectifier ou effacer, et vous opposer à leur utilisation, notamment à des fins de prospection. Écrivez à '+mail+' en précisant votre demande. Nous pouvons vous demander de confirmer votre identité.','You may ask whether we hold data about you, access it, have it corrected or erased, and object to its use, in particular for marketing. Write to '+mail+' and describe your request. We may ask you to confirm your identity.')+
  (fields.some(f=>f.id==='supervisory_authority'&&f.value!==null)
   ?p('Vous pouvez aussi adresser une réclamation à l’autorité de contrôle indiquée ci-dessous.','You may also lodge a complaint with the supervisory authority listed below.')
   :p('L’autorité de recours sera précisée après revue juridique.','The authority competent for complaints will be specified after legal review.'))+
  '<h2>'+(en?'Controller, providers and retention':'Responsable, prestataires et conservation')+'</h2>'+list(lang,fields.filter(f=>f.section==='privacy'||f.id==='host_name'))+
  '<p><a href="'+legalPaths[lang].legal+'">'+(en?'Legal notice':'Mentions légales')+'</a> · <a href="'+home(lang)+'">'+(en?'Back to website':'Retour au site')+'</a></p></main>';
}

// Static REC page shell (flat relative links, same layout as the REC privacy page).
export function renderLegalPage(lang,contact=approvedContact,fields=legalFields){
 const en=lang==='en',back=en?'en.html':'index.html';
 return '<!doctype html><html lang="'+lang+'"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+(en?'Legal notice':'Mentions légales')+' | DataSphere Innovation Guinée</title><link rel="icon" href="favicon.svg">'+
  ['style.css','brand.css','premium.css','studio.css','identity.css'].map(c=>'<link rel="stylesheet" href="'+c+'">').join('')+
  '<meta name="robots" content="noindex,nofollow"><meta property="og:site_name" content="DSIG — DataSphere Innovation Guinée"><link rel="stylesheet" href="local-intake.css"><link rel="stylesheet" href="accessibility.css"></head><body><a class="skip-link" href="#main">'+(en?'Skip to content':'Aller au contenu')+'</a><header class="nav"><a class="brand" href="'+back+'"><img class="dsig-logo" src="dsig-mark.svg" width="100" height="40" alt="DSIG"><span class="brand-name">DataSphere<small>INNOVATION GUINÉE</small></span></a><a href="'+(en?'mentions-legales.html':'legal-en.html')+'" hreflang="'+(en?'fr':'en')+'">'+(en?'Français':'English')+'</a></header>'+
  renderLegalMain(lang,contact,fields)+
  '<footer><p>DataSphere Innovation Guinée · '+(en?'DSIG-CONSULTING SARL.':'DSIG-CONSULTING SARL.')+'</p><a href="'+(en?'privacy-en.html':'confidentialite.html')+'">'+(en?'Privacy notice':'Confidentialité')+'</a></footer></body></html>';
}

export function writeDistLegalPages(dist){
 fs.writeFileSync(path.join(dist,'mentions-legales.html'),renderLegalPage('fr'));
 fs.writeFileSync(path.join(dist,'legal-en.html'),renderLegalPage('en'));
}

if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 if(process.argv[2]==='--write-dist'){writeDistLegalPages(path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..','dist'));console.log('Legal pages written to dist/');}
 else{const r=legalReadiness();console.log(JSON.stringify(r,null,2));if(!r.complete)process.exitCode=1;}
}
