// V365: "DSIG Software Collection" premium redesign. Applied last (build option "--collection", after "--design"),
// on an export that already went through applyPremium(). It never changes an existing address, a legal text,
// the contact rules or the product publication gate:
// - the homepage keeps five sections; the detailed content moves, unchanged, to dedicated pages;
// - products are listed only if product-approvals.mjs approves them (or in the noindex catalogue preview);
// - no remote request: fonts and pictures are served by the site itself (CSP "default-src 'self'").
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {approvedContact,legalPaths} from './legal-content.mjs';
import {products} from './product-content.mjs';
import {availabilityLabels} from './product-approvals.mjs';
import {publicSolutionFamilies} from './public-solution-families.mjs';
import {photo} from './public-photos.mjs';
import {heroIllustration} from './public-hero-illustration.mjs';
import {collectionText,needBySector,sectorLabel,movedAnchors} from './public-collection-content.mjs';

const origin='https://dsig-consulting.com';
// Hero: modern work scene from the licensed registry (Burst). Not taken in Guinea and not DSIG: no place caption.
// V374: Palais du Peuple, Conakry (16/12/2026).
// V380: a consulting conversation (Nappy, CC0) replaced it on 17/12/2026.
// LinkedIn showcase brief (17/12/2026): the Palais du Peuple, taken in Conakry (Soman, CC BY 2.5).
// V384 (19/12/2026): the owner rejects both the Palais and the conversation and delegates the choice. A consultant designing
// a solution on a whiteboard (WOCInTech/Nappy, CC0) says data, architecture and advice. Not DSIG staff nor a client: no caption.
// The Palais du Peuple stays on À propos, Secteurs, Administrations and the PDF cover.
export const heroPhoto='tableau';
// V385 (21/12/2026): the owner still dislikes the photograph and chooses a brand illustration on a night background (option B).
export const heroArt=true;
export const variants=Object.freeze(['final','a','b','c']);
export const collectionPages=Object.freeze(Object.fromEntries(['fr','en'].map(lang=>[lang,Object.fromEntries(Object.entries(collectionText[lang].pages).map(([k,v])=>[k,v.path]))])));
const esc=value=>String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const fail=label=>{throw Error('Collection design: '+label);};
const one=(html,pattern,label)=>{const found=[...html.matchAll(new RegExp(pattern.source,'g'))];if(found.length!==1)fail('expected one '+label+', found '+found.length);return found[0];};
const home=lang=>lang==='fr'?'/':'/en.html';
const other=lang=>lang==='fr'?'en':'fr';
const sectorPath=(lang,slug)=>(lang==='fr'?'/secteurs':'/sectors')+(slug?'-'+slug:'')+'.html';
const productPath=(lang,slug='')=>(lang==='en'?'/products':'/produits')+(slug?'-'+slug:'')+'.html';
const offersPath=lang=>lang==='fr'?'/offres.html':'/offers.html';
const solutionsPath=lang=>lang==='fr'?'/offres-saas.html':'/offers-saas.html';
const mail=subject=>'mailto:'+approvedContact+'?subject='+encodeURIComponent(subject);
// V373: the call to action follows the verified commercial status, never more than it allows.
// Publishable statuses only; anything else keeps the private presentation request.
export const availabilityActions=Object.freeze({
 fr:{'private-acceptance':[['Demander un accès à la recette privée','Accès recette privée : ']],
  'authorised-pilot':[['Candidater au pilote','Candidature pilote : '],['Demander une présentation privée','Présentation privée : ']],
  available:[['Demander un devis','Demande de devis : '],['Prendre rendez-vous','Rendez-vous : ']]},
 en:{'private-acceptance':[['Request private acceptance access','Private acceptance access: ']],
  'authorised-pilot':[['Apply for the pilot','Pilot application: '],['Request a private presentation','Private presentation: ']],
  available:[['Request a quote','Quote request: '],['Book a meeting','Meeting: ']]}
});
export function productActions(product,availability,lang){
 // Internal preview of a sheet that is not publishable: the private presentation request only.
 const list=availabilityActions[lang][availability]??[[collectionText[lang].sheet.contact,lang==='fr'?'Présentation privée : ':'Private presentation: ']];
 return list.map(([label,subject])=>[label,mail(subject+product.name)]);
}

// One stroke icon set, 24px grid, drawn for this site. Colour comes from CSS (currentColor).
const paths={
 data:'<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v6c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 11v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/>',
 strategy:'<path d="M4 20V10"/><path d="M10 20V4"/><path d="M16 20v-7"/><path d="M3 20h18"/><path d="M14 7l3-3 3 3"/>',
 code:'<path d="M8 8l-4 4 4 4"/><path d="M16 8l4 4-4 4"/><path d="M13.5 5l-3 14"/>',
 tender:'<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5"/><path d="M10 13l2 2 4-4"/>',
 tech:'<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M9 9h6v6H9z"/><path d="M9 1v3M15 1v3M9 20v3M15 20v3M1 9h3M1 15h3M20 9h3M20 15h3"/>',
 local:'<path d="M12 21s-7-6.2-7-11.5A7 7 0 0 1 19 9.5C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>',
 near:'<circle cx="8" cy="8" r="3"/><circle cx="17" cy="9" r="2.5"/><path d="M2.5 20c.6-3.6 2.8-5.5 5.5-5.5s4.9 1.9 5.5 5.5"/><path d="M14 15.2c.9-.5 1.9-.7 3-.7 2.3 0 4 1.6 4.5 4.5"/>',
 arrow:'<path d="M5 12h14"/><path d="M13 6l6 6-6 6"/>',
 search:'<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>',
 grid:'<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/><rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>',
 operations:'<path d="M3 16V8l6-3 6 3 6-3v8l-6 3-6-3z"/><path d="M9 5v8M15 8v8"/>',
 finance:'<path d="M4 19h16"/><path d="M6 15l4-4 3 3 5-6"/><path d="M15 8h3v3"/>',
 administration:'<path d="M5 4h10l4 4v12H5z"/><path d="M9 12h6M9 16h6M9 8h3"/>',
 commerce:'<path d="M4 6h2l2 10h10l2-7H7.2"/><circle cx="9" cy="19.5" r="1.3"/><circle cx="17" cy="19.5" r="1.3"/>',
 public:'<path d="M3 9l9-5 9 5"/><path d="M5 9v9M10 9v9M14 9v9M19 9v9"/><path d="M3 20h18"/>',
 mail:'<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3.5 6.5L12 13l8.5-6.5"/>'
};
const icon=(name,extra='')=>'<svg class="cx-icon'+extra+'" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'+(paths[name]??fail('icon '+name))+'</svg>';

function header(lang,alternate,current){
 const t=collectionText[lang].nav,p=collectionPages[lang],x=collectionText[lang].expertise.cards;
 const here=key=>current===key?' aria-current="page"':'';
 const panel=(label,key,links)=>'<details class="corporate-mega cx-sub"><summary'+(current===key?' class="is-current"':'')+'>'+label+'</summary><div class="corporate-mega-panel">'+links.map(([href,text,strong])=>'<a href="'+href+'"'+(strong?' class="cx-sub-all"':'')+'>'+esc(text)+'</a>').join('')+'</div></details>';
 const sectors=collectionText[lang].sectors.map(([slug,label])=>[sectorPath(lang,slug),label]);
 return '<header class="cx-top"><div class="cx-top-in"><a class="cx-logo" href="'+home(lang)+'"><img src="/dsig-mark.svg" width="88" height="32" alt="DSIG"><span>Consulting</span></a>'+
  '<button id="menu" type="button" aria-controls="links" aria-expanded="false">'+icon('grid')+'<span>'+t.menu+'</span></button>'+
  '<nav id="links" aria-label="'+t.label+'"><a href="'+home(lang)+'"'+here('home')+'>'+t.home+'</a>'+
  panel(t.expertise,'expertise',[...x.map(([,name,,href])=>[href,name]),[offersPath(lang),t.offers],[p.expertise,t.allExpertise,true]])+
  panel(t.software,'software',[[p.catalogue,t.catalogue,true],[solutionsPath(lang),t.solutions]])+
  panel(t.sectors,'sectors',[...sectors,[sectorPath(lang),t.allSectors,true]])+
  '<a href="'+p.about+'"'+here('about')+'>'+t.about+'</a><a href="'+p.contact+'"'+here('contact')+'>'+t.contact+'</a>'+
  '<a class="cx-lang" href="'+alternate+'" hreflang="'+other(lang)+'" lang="'+other(lang)+'"><span aria-hidden="true">'+other(lang).toUpperCase()+'</span><span class="cx-sr">'+t.switchTo+'</span></a>'+
  '<a class="cx-btn cx-btn-top" href="'+p.contact+'">'+t.cta+'</a></nav></div></header>';
}
function footer(lang){
 const t=collectionText[lang],f=t.footer,n=t.nav,p=collectionPages[lang];
 const col=(title,links)=>'<div><h2>'+title+'</h2><ul>'+links.map(([href,label])=>'<li><a href="'+href+'">'+esc(label)+'</a></li>').join('')+'</ul></div>';
 return '<footer class="cx-end"><div class="cx-end-in"><div class="cx-end-who"><img src="/dsig-mark.svg" width="110" height="40" alt="DSIG" loading="lazy" decoding="async"><p>'+f.tagline+'</p><p>DataSphere Innovation Guinée<br>DSIG-CONSULTING SARL<br>'+f.where+'</p><a class="cx-end-mail" href="mailto:'+approvedContact+'">'+icon('mail')+approvedContact+'</a></div>'+
  col(n.expertise,[...t.expertise.cards.map(([,name,,href])=>[href,name]),[p.expertise,n.allExpertise]])+
  col(n.software,[[p.catalogue,n.catalogue],[solutionsPath(lang),n.solutions],[offersPath(lang),n.offers]])+
  col(f.useful,[[p.about,n.about],[sectorPath(lang),n.allSectors],[p.contact,n.contact],[legalPaths[lang].legal,f.legal],[legalPaths[lang].privacy,f.privacy],['/credits-photos.html',f.credits]])+
  '<p class="cx-end-small"><span>© 2026 DataSphere Innovation Guinée</span><a href="#page">'+f.top+'</a></p></div></footer>';
}

// Cards shared by the homepage and the catalogue.
function familyCard(lang,family,heading='h3'){
 const c=collectionText[lang],need=needBySector[family.sector]??fail('need '+family.sector),sector=sectorLabel[lang][family.sector]??fail('sector '+family.sector),f=family[lang];
 return '<article class="cx-card cx-solution" data-item data-sector="'+family.sector+'" data-need="'+need+'" data-text="'+esc((f.title+' '+f.audience+' '+f.benefit+' '+sector).toLowerCase())+'">'+
  '<div class="cx-card-head">'+icon(need,' cx-icon-box')+'<span class="cx-chip">'+esc(sector)+'</span></div><p class="cx-overline">'+c.software.family+'</p><'+heading+'>'+esc(f.title)+'</'+heading+'><p>'+esc(f.benefit)+'</p>'+
  '<p class="cx-meta"><strong>'+c.software.forWho+' :</strong> '+esc(f.audience)+'</p><a class="cx-link" href="'+sectorPath(lang,family.sector)+'">'+c.catalogue.discover+'<span class="cx-sr"> : '+esc(f.title)+'</span>'+icon('arrow')+'</a></article>';
}
function productCard(lang,product,records,preview,heading='h3'){
 const c=collectionText[lang],copy=product[lang],need=needBySector[product.sector]??fail('need '+product.sector),status=availabilityLabels[records[product.slug].availability][lang];
 return '<article class="cx-card cx-product" data-item data-sector="'+product.sector+'" data-need="'+need+'" data-text="'+esc((product.name+' '+copy.sector+' '+copy.value+' '+copy.benefits.join(' ')).toLowerCase())+'">'+
  '<div class="cx-card-head">'+icon(need,' cx-icon-box')+'<span class="cx-chip">'+esc(copy.sector)+'</span></div><'+heading+'>'+esc(product.name)+'</'+heading+'><p>'+esc(copy.value)+'</p>'+
  '<ul class="cx-ticks">'+copy.benefits.slice(0,3).map(b=>'<li>'+esc(b)+'</li>').join('')+'</ul>'+
  '<p class="cx-status'+(records[product.slug].approved?'':' is-pending')+'"><span>'+c.catalogue.status+' :</span> '+esc(status)+'</p>'+(preview&&!records[product.slug].approved?'<p class="cx-internal">'+c.catalogue.internal+'</p>':'')+
  '<a class="cx-link" href="'+productPath(lang,product.slug)+'">'+c.catalogue.discover+'<span class="cx-sr"> : '+esc(product.name)+'</span>'+icon('arrow')+'</a></article>';
}

function homeMain(lang,catalogue){
 const t=collectionText[lang],h=t.hero,p=collectionPages[lang];
 const shown=catalogue.products.filter(x=>catalogue.records[x.slug].approved).slice(0,3);
 const families=['mines','education','finance-comptabilite'].map(s=>publicSolutionFamilies.find(f=>f.sector===s)??fail('family '+s));
 return '<main id="main" tabindex="-1">'+
  '<section class="cx-hero" id="accueil" aria-labelledby="hero-title"><div class="cx-hero-in"><div class="cx-hero-text"><p class="cx-eyebrow">'+h.eyebrow+'</p><h1 id="hero-title">'+h.title+'</h1><p class="cx-lead">'+h.lead+'</p>'+
   '<div class="cx-actions"><a class="cx-btn" href="'+p.contact+'">'+h.primary+'</a><a class="cx-btn cx-btn-ghost" href="'+p.catalogue+'">'+h.secondary+'</a></div></div>'+
   (heroArt?'<figure class="cx-hero-media cx-hero-art-box">'+heroIllustration(lang)+'</figure>':'<figure class="cx-hero-media">'+photo(heroPhoto,'(max-width:900px) 100vw,46vw',' fetchpriority="high" decoding="async"')+'</figure>')+'</div></section>'+
  exampleBand(lang)+
  '<section class="cx-section" id="services" aria-labelledby="expertise-title"><div class="cx-in"><div class="cx-head"><h2 id="expertise-title">'+t.expertise.title+'</h2><p>'+t.expertise.lead+'</p></div><div class="cx-grid cx-grid-4">'+
   t.expertise.cards.map(([ic,name,about,href])=>'<article class="cx-card cx-expertise">'+icon(ic,' cx-icon-box')+'<h3>'+esc(name)+'</h3><p>'+esc(about)+'</p><a class="cx-link" href="'+href+'">'+t.expertise.more+'<span class="cx-sr"> : '+esc(name)+'</span>'+icon('arrow')+'</a></article>').join('')+
   '</div><p class="cx-more"><a class="cx-link" href="'+p.expertise+'">'+t.expertise.all+icon('arrow')+'</a></p></div></section>'+
  '<section class="cx-section cx-tint" id="logiciels" aria-labelledby="software-title"><div class="cx-in"><div class="cx-head"><p class="cx-eyebrow">DSIG Software Collection</p><h2 id="software-title">'+t.software.title+'</h2><p>'+t.software.lead+'</p></div><div class="cx-grid cx-grid-3">'+
   (shown.length?shown.map(x=>productCard(lang,x,catalogue.records,false)).join(''):families.map(f=>familyCard(lang,f)).join(''))+
   '</div><p class="cx-more"><a class="cx-btn" href="'+p.catalogue+'">'+t.software.action+'</a></p></div></section>'+
  '<section class="cx-section" id="secteurs" aria-labelledby="difference-title"><div class="cx-in cx-split"><div class="cx-head"><h2 id="difference-title">'+t.difference.title+'</h2><p>'+t.difference.lead+'</p></div><ul class="cx-reasons">'+
   t.difference.items.map(([ic,name,about])=>'<li>'+icon(ic,' cx-icon-box')+'<div><h3>'+name+'</h3><p>'+about+'</p></div></li>').join('')+'</ul></div>'+
   '<div class="cx-in cx-sectors"><h3>'+t.difference.sectorsTitle+'</h3><ul>'+t.sectors.map(([slug,label])=>'<li><a href="'+sectorPath(lang,slug)+'">'+label+'</a></li>').join('')+'<li><a class="cx-sectors-all" href="'+sectorPath(lang)+'">'+t.difference.all+'</a></li></ul></div></section>'+
  ctaBand(lang,'contact')+
 '</main>';
}
// Short case under the first screen: problem, intervention, observable result. Labelled illustrative, as the content says.
function exampleBand(lang){
 const e=collectionText[lang].example;
 return '<section class="cx-section cx-example" id="cas" aria-labelledby="example-title"><div class="cx-in"><div class="cx-head"><p class="cx-eyebrow">'+e.label+'</p><h2 id="example-title">'+e.title+'</h2></div>'+
  '<ol class="cx-grid cx-grid-3 cx-steps">'+e.steps.map(([name,about])=>'<li class="cx-card"><h3>'+name+'</h3><p>'+about+'</p></li>').join('')+'</ol><p class="cx-meta cx-example-note">'+e.note+'</p></div></section>';
}
// The homepage band is the published contact: it keeps the mail-only marker that the container test checks (no form).
function ctaBand(lang,id){
 const c=collectionText[lang].cta,home=id==='contact';
 return (home?'<section class="sig-contact sig-by-mail" id="contact" aria-labelledby="contact-title"><div class="cx-cta">':'<section class="cx-cta" id="'+id+'" aria-labelledby="'+id+'-title">')+'<div class="cx-in"><div><h2 id="'+id+'-title">'+c.title+'</h2><p>'+c.lead+'</p></div><div class="cx-cta-act"><a class="cx-btn cx-btn-light" href="'+collectionPages[lang].contact+'">'+c.action+'</a><p><a href="mailto:'+approvedContact+'">'+approvedContact+'</a></p><p class="cx-note">'+c.note+' <a href="'+legalPaths[lang].privacy+'">'+collectionText[lang].footer.privacy+'</a></p></div></div>'+(home?'</div>':'')+'</section>';
}
// V375: photographs of the dedicated pages, taken in Guinea (About: road of Coyah, Sayd224, CC BY 4.0).
export const pagePhoto=Object.freeze({about:'route'});
function pageHero(lang,key,crumb){
 const pg=collectionText[lang].pages[key],scene=pagePhoto[key];
 return '<section class="cx-page-hero'+(scene?' cx-page-hero-photo':'')+'"><div class="cx-in'+(scene?' cx-page-hero-in':'')+'">'+(scene?'<div>':'')+'<nav class="cx-crumbs" aria-label="'+(lang==='fr'?'Fil d’Ariane':'Breadcrumb')+'"><a href="'+home(lang)+'">'+collectionText[lang].nav.home+'</a><span aria-hidden="true">/</span><span aria-current="page">'+(crumb??pg.kicker)+'</span></nav><p class="cx-eyebrow">'+pg.kicker+'</p><h1>'+pg.h1+'</h1><p class="cx-lead">'+pg.lead+'</p>'+(scene?'</div><figure class="cx-page-media">'+photo(scene,'(max-width:900px) 100vw,44vw',' fetchpriority="high" decoding="async"')+'</figure>':'')+'</div></section>';
}
// Sections of the previous homepage, moved unchanged (wording already approved) to the dedicated pages.
// V375: the imagined example (« exemple fictif ») is no longer published: no fictitious data on the website.
const section=(html,id)=>one(html,new RegExp('<section\\b[^>]*\\bid="'+id+'"[\\s\\S]*?<\\/section>'),'section '+id)[0];
const demote=html=>html.replace(/<h1\b/g,'<h2').replace(/<\/h1>/g,'</h2>');

function cataloguePage(lang,catalogue){
 const c=collectionText[lang].catalogue,items=catalogue.products;
 const famSectors=[...new Set([...publicSolutionFamilies.map(f=>f.sector),...items.map(x=>x.sector)])].filter(s=>sectorLabel[lang][s]);
 const needs=Object.entries(collectionText[lang].needs);
 const select=(id,label,options)=>'<div class="cx-field"><label for="'+id+'">'+label+'</label><select id="'+id+'" name="'+id+'"><option value="">'+c.any+'</option>'+options.map(([v,l])=>'<option value="'+v+'">'+esc(l)+'</option>').join('')+'</select></div>';
 return '<main id="main" tabindex="-1">'+pageHero(lang,'catalogue')+
  '<section class="cx-section cx-catalogue" aria-label="'+esc(c.families)+'"><div class="cx-in">'+
  '<div class="cx-filters" role="search" hidden data-filters><div class="cx-field cx-field-search"><label for="q">'+c.search+'</label><span class="cx-search">'+icon('search')+'<input id="q" type="search" placeholder="'+c.searchHint+'" autocomplete="off"></span></div>'+
   select('sector',c.sector,famSectors.map(s=>[s,sectorLabel[lang][s]]).sort((a,b)=>a[1].localeCompare(b[1],lang)))+select('need',c.need,needs)+
   '<button class="cx-btn cx-btn-ghost" type="button" data-reset>'+c.reset+'</button></div>'+
  '<p class="cx-count" aria-live="polite" data-count data-one="'+c.count[0]+'" data-many="'+c.count[1]+'"></p>'+
  (items.length?'<h2 class="cx-group">'+c.products+'</h2>'+(catalogue.preview?'<p class="cx-internal-banner" role="note">'+c.internal+'</p>':'')+'<div class="cx-grid cx-grid-3" data-list>'+items.map(x=>productCard(lang,x,catalogue.records,catalogue.preview)).join('')+'</div>':'<p class="cx-pending">'+c.pending+'</p>')+
  '<h2 class="cx-group">'+c.families+'</h2><div class="cx-grid cx-grid-3" data-list>'+publicSolutionFamilies.map(f=>familyCard(lang,f)).join('')+'</div>'+
  // A name that is not published (an internal product, for instance) finds nothing: the visitor is offered a conversation,
  // never a hint that the product exists or is available.
  '<div class="cx-empty" hidden data-empty><p>'+c.empty+'</p><p>'+c.emptyHelp+'</p><div class="cx-empty-act"><a class="cx-btn" href="'+collectionPages[lang].contact+'">'+c.emptyContact+'</a><button class="cx-btn cx-btn-ghost" type="button" data-reset>'+c.emptyAction+'</button></div></div>'+
  '</div></section>'+ctaBand(lang,'catalogue-contact')+'</main>';
}
function productSheet(lang,product,records){
 const s=collectionText[lang].sheet,c=collectionText[lang].catalogue,copy=product[lang],need=needBySector[product.sector],status=availabilityLabels[records[product.slug].availability][lang],actions=productActions(product,records[product.slug].availability,lang);
 const list=items=>'<ul class="cx-ticks">'+items.map(i=>'<li>'+esc(i)+'</li>').join('')+'</ul>',block=(title,body,extra='')=>'<section class="cx-sheet-block'+extra+'"><h2>'+title+'</h2>'+body+'</section>';
 return '<main id="main" tabindex="-1"><section class="cx-page-hero cx-sheet-hero"><div class="cx-in cx-sheet-top"><div><nav class="cx-crumbs" aria-label="'+(lang==='fr'?'Fil d’Ariane':'Breadcrumb')+'"><a href="'+home(lang)+'">'+collectionText[lang].nav.home+'</a><span aria-hidden="true">/</span><a href="'+collectionPages[lang].catalogue+'">'+collectionText[lang].nav.software+'</a><span aria-hidden="true">/</span><span aria-current="page">'+esc(product.name)+'</span></nav>'+
  '<div class="cx-sheet-id">'+icon(need,' cx-icon-box cx-icon-lg')+'<div><p class="cx-eyebrow">'+esc(copy.sector)+'</p><h1>'+esc(product.name)+'</h1></div></div><p class="cx-lead">'+esc(copy.value)+'</p>'+
  '<p class="cx-status'+(records[product.slug].approved?'':' is-pending')+'"><span>'+c.status+' :</span> '+esc(status)+'</p><div class="cx-actions">'+actions.map(([label,href],i)=>'<a class="cx-btn'+(i?' cx-btn-ghost':'')+'" href="'+href+'">'+esc(label)+'</a>').join('')+'<a class="cx-btn cx-btn-ghost" href="'+collectionPages[lang].catalogue+'">'+s.back+'</a></div></div>'+
  '<div class="cx-shot" role="note"><div class="cx-shot-bar" aria-hidden="true"><i></i><i></i><i></i></div><p>'+icon('grid')+s.galleryNote+'</p></div></div></section>'+
  '<div class="cx-section"><div class="cx-in cx-sheet-grid">'+
  block(s.problems,list(copy.problems.slice(0,3)))+block(s.scope,'<p class="cx-meta">'+s.scopeNote+'</p>'+list(copy.scope.slice(0,6)))+block(s.benefits,'<p class="cx-meta">'+s.benefitsNote+'</p>'+list(copy.benefits))+block(s.users,list(copy.users))+
  block(s.gallery,'<p>'+s.galleryNote+'</p>')+block(s.availability,'<p><strong>'+esc(status)+'</strong></p><h3>'+s.hosting+'</h3><p>'+esc(copy.hosting)+'</p>')+
  '</div></div>'+'<section class="cx-cta" id="presentation" aria-labelledby="presentation-title"><div class="cx-in"><div><h2 id="presentation-title">'+s.contact+'</h2><p>'+s.contactNote+'</p></div><div class="cx-cta-act"><a class="cx-btn cx-btn-light" href="'+actions[0][1]+'">'+esc(actions[0][0])+'</a><p class="cx-note">'+collectionText[lang].cta.note+'</p></div></div></section></main>';
}

// Head of a new page, derived from the homepage head (same assets, organisation data), with its own address.
function newHead(homeHead,lang,page,alternate,preview){
 const url=origin+page.path,alt=origin+alternate,fr=lang==='fr'?url:alt,en=lang==='fr'?alt:url;
 let head=homeHead.replace(/<title>[^<]*<\/title>/,'<title>'+esc(page.title)+'</title>')
  .replace(/<meta name="description" content="[^"]*">/,'<meta name="description" content="'+esc(page.description)+'">')
  .replace(/<link rel="canonical" href="[^"]*">/,'<link rel="canonical" href="'+url+'">')
  .replace(/<link rel="alternate" hreflang="fr" href="[^"]*">/,'<link rel="alternate" hreflang="fr" href="'+fr+'">')
  .replace(/<link rel="alternate" hreflang="en" href="[^"]*">/,'<link rel="alternate" hreflang="en" href="'+en+'">')
  .replace(/<link rel="alternate" hreflang="x-default" href="[^"]*">/,'<link rel="alternate" hreflang="x-default" href="'+fr+'">')
  .replace(/<meta property="og:title" content="[^"]*">/,'<meta property="og:title" content="'+esc(page.title)+'">')
  .replace(/<meta property="og:description" content="[^"]*">/,'<meta property="og:description" content="'+esc(page.description)+'">')
  .replace(/<meta property="og:url" content="[^"]*">/,'<meta property="og:url" content="'+url+'">');
 const ld=one(head,/<script type="application\/ld\+json">([\s\S]*?)<\/script>/,'structured data');
 const data=JSON.parse(ld[1]),webpage=data['@graph'].find(x=>x['@type']==='WebPage')??fail('web page data');
 Object.assign(webpage,{'@id':url+'#webpage',url,name:page.title,description:page.description,breadcrumb:{'@id':url+'#breadcrumb'}});
 data['@graph']=data['@graph'].filter(x=>x['@type']!=='BreadcrumbList');
 data['@graph'].push({'@type':'BreadcrumbList','@id':url+'#breadcrumb',itemListElement:[{'@type':'ListItem',position:1,name:lang==='fr'?'Accueil':'Home',item:origin+home(lang)},{'@type':'ListItem',position:2,name:page.kicker,item:url}]});
 head=head.replace(ld[0],()=>'<script type="application/ld+json">'+JSON.stringify(data).replaceAll('<','\\u003c')+'</script>');
 if(preview)head=head.replace(/<meta name="robots" content="[^"]*">/,'<meta name="robots" content="noindex,nofollow">');
 return head;
}

export function collectionCss(variant='final'){
 if(!variants.includes(variant))fail('unknown variant');
 const css=fs.readFileSync(new URL('./public-collection.css',import.meta.url),'utf8');
 // Variant blocks are marked /*@variant x*/ ... /*@end*/: only the selected one is kept.
 return css.replace(/\/\*@variant ([a-z]+)\*\/([\s\S]*?)\/\*@end\*\//g,(_,v,body)=>v===variant?body:'').replace(/\/\*[\s\S]*?\*\//g,'').replace(/\n\s*/g,'\n').trim()+'\n';
}
export const collectionScript=`(()=>{const lang=document.documentElement.lang==='en'?'en':'fr',moved=${JSON.stringify(movedAnchors)}[lang];
if(document.body.classList.contains('cx-home')&&location.hash.slice(1) in moved){location.replace(moved[location.hash.slice(1)]+location.hash);return}
const box=document.querySelector('[data-filters]');if(!box)return;box.hidden=false;
const q=document.getElementById('q'),sector=document.getElementById('sector'),need=document.getElementById('need');
const items=[...document.querySelectorAll('[data-item]')],count=document.querySelector('[data-count]'),empty=document.querySelector('[data-empty]'),lists=[...document.querySelectorAll('[data-list]')];
const norm=s=>s.normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').toLowerCase().trim();
function apply(){const t=norm(q.value),s=sector.value,n=need.value;let shown=0;
for(const el of items){const ok=(!t||norm(el.dataset.text).includes(t))&&(!s||el.dataset.sector===s)&&(!n||el.dataset.need===n);el.hidden=!ok;if(ok)shown++}
for(const l of lists){const any=[...l.children].some(c=>!c.hidden);l.hidden=!any;let h=l.previousElementSibling;while(h&&h.matches('h2,.cx-internal-banner')){h.hidden=!any;if(h.matches('h2'))break;h=h.previousElementSibling}}
count.textContent=shown+' '+(shown>1?count.dataset.many:count.dataset.one);empty.hidden=shown>0}
function reset(){q.value='';sector.value='';need.value='';apply();q.focus()}
for(const el of [q,sector,need])el.addEventListener('input',apply);
for(const b of document.querySelectorAll('[data-reset]'))b.addEventListener('click',reset);
// A shared link (LinkedIn post) may open the catalogue on one sector: ?secteur= or ?sector=, known values only.
const wanted=new URLSearchParams(location.search),preset=wanted.get('secteur')??wanted.get('sector');
if(preset&&[...sector.options].some(o=>o.value&&o.value===preset))sector.value=preset;
apply()})();
`;

// catalogue: {preview, records, products} as computed by build-public-site.mjs (approved products only, unless preview).
export function applyCollection(out,catalogue,{variant='final',contactForm=null}={}){
 // contactForm: lang=>markup of the V175 public form, given only when the build passed the legal gate (--form).
 if(contactForm!==null&&typeof contactForm!=='function')fail('contact form');
 const read=name=>fs.readFileSync(path.join(out,name),'utf8'),write=(name,body)=>fs.writeFileSync(path.join(out,name),body);
 if(fs.existsSync(path.join(out,'logiciels.html')))fail('already applied');
 if(!fs.existsSync(path.join(out,'credits-photos.html')))fail('requires the premium design');
 if(!catalogue||typeof catalogue!=='object'||!Array.isArray(catalogue.products)||typeof catalogue.preview!=='boolean'||!catalogue.records)fail('catalogue');
 for(const x of catalogue.products)if(!catalogue.preview&&!catalogue.records[x.slug]?.approved)fail('unapproved product in public catalogue: '+x.slug);
 const css=collectionCss(variant);
 const names=fs.readdirSync(out).filter(f=>f.endsWith('.html')).sort();
 const premiumSheet=one(read('index.html'),/<link rel="stylesheet" href="\/(public-[a-f0-9]{16}\.css)">/,'premium sheet')[1];
 const bundle=read(premiumSheet)+css,sheet='public-'+createHash('sha256').update(bundle).digest('hex').slice(0,16)+'.css';
 const added=[];
 // 1. New pages, built from the homepage before it is rewritten.
 for(const lang of ['fr','en']){
  const file=lang==='fr'?'index.html':'en.html',html=read(file),c=collectionText[lang],pg=c.pages,alt=key=>collectionText[other(lang)].pages[key].path;
  const head=html.slice(0,html.indexOf('<body')),skip=one(html,/<a class="skip-link"[\s\S]*?<\/a>/,'skip link')[0];
  const make=(key,main,current,scripts='')=>{const page=pg[key];write(page.path.slice(1),newHead(head,lang,page,alt(key),key==='catalogue'&&catalogue.preview)+'<body id="page">'+skip+'<!--cx-header:'+current+'-->'+main+'<footer class="end"></footer><script defer src="/public-menu.js"></script>'+scripts+'</body></html>\n');added.push(page.path);};
  make('expertise','<main id="main" tabindex="-1">'+pageHero(lang,'expertise')+'<div class="cx-moved">'+section(html,'services')+section(html,'offres')+'</div>'+ctaBand(lang,'expertise-contact')+'</main>','expertise');
  make('about','<main id="main" tabindex="-1">'+pageHero(lang,'about')+'<div class="cx-moved">'+['apropos','approche','institutions','references','carriere'].map(id=>section(html,id)).join('')+'</div>'+ctaBand(lang,'about-contact')+'</main>','about');
  let contactSection=section(html,'contact').replace(/<h2 id="contact-title">[\s\S]*?<\/h2>/,'<h2 id="contact-title">'+c.nav.contact+'</h2>');
  // With the form, the email block of the contact page gives way to the form, which keeps the mailbox as a fallback.
  // On a phone the form comes right under the page title: no second heading or introduction repeating it.
  let contactHero=pageHero(lang,'contact');
  if(contactForm){
   const [,place]=one(contactSection,/<div class="sig-contact-text">[\s\S]*<p>([^<]*)<\/p><\/div>/,'contact location');
   contactSection='<section class="sig-contact cx-with-form" id="contact" aria-labelledby="contact-title"><div class="cx-form">'+contactForm(lang)+'<p>'+place+'</p></div></section>';
   if(!contactHero.startsWith('<section class="cx-page-hero"'))fail('contact hero');
   contactHero=contactHero.replace('<section class="cx-page-hero"','<section class="cx-page-hero cx-page-hero-form"').replace('<h1>','<h1 id="contact-title">');
  }
  make('contact','<main id="main" tabindex="-1">'+contactHero+'<div class="cx-moved cx-contact">'+contactSection+'</div></main>','contact',contactForm?'<script defer src="/public-contact.js"></script>':'');
  make('catalogue',cataloguePage(lang,catalogue),'software');
  // Homepage in five sections.
  write(file,head+'<body id="page" class="home cx-home">'+skip+'<!--cx-header:home-->'+homeMain(lang,catalogue)+'<footer class="end"></footer><script defer src="/public-menu.js"></script></body></html>\n');
 }
 // 2. Product sheets (only those exported by the publication gate) get the reusable sheet template.
 for(const x of catalogue.products)for(const lang of ['fr','en']){
  const file=productPath(lang,x.slug).slice(1);if(!fs.existsSync(path.join(out,file)))fail('missing product sheet '+file);
  const html=read(file);write(file,html.replace(/<main\b[\s\S]*<\/main>(?:<section class="ask"[\s\S]*?<\/section>)?/,()=>productSheet(lang,x,catalogue.records)).replace(/<header class="top">[\s\S]*?<\/header>/,'<!--cx-header:software-->'));
 }
 // 3. Same header, footer, fonts and stylesheet on every page; links to moved anchors point to their new page.
 for(const name of fs.readdirSync(out).filter(f=>f.endsWith('.html')).sort()){
  let html=read(name);const lang=html.match(/<html lang="(fr|en)"/)?.[1]??fail('language '+name);
  const kind=Object.keys(legalPaths[lang]).find(k=>legalPaths[lang][k]==='/'+name);
  const alternate=kind?legalPaths[other(lang)][kind]:(html.match(new RegExp('<link rel="alternate" hreflang="'+other(lang)+'" href="'+origin+'([^"]+)"'))?.[1]??home(other(lang)));
  const marker=html.match(/<!--cx-header:([a-z]+)-->/);
  const current=marker?marker[1]:/^(secteurs|sectors)/.test(name)?'sectors':/^(expertise-|offres|offers)/.test(name)?'expertise':/^(produits|products)/.test(name)?'software':'';
  const top=header(lang,alternate,current);
  if(marker)html=html.replace(marker[0],()=>top);
  else if(html.includes('<header class="top">'))html=html.replace(/<header class="top">[\s\S]*?<\/header>/,()=>top);
  else fail('header '+name);
  html=html.replace(/<footer class="end">[\s\S]*?<\/footer>/,()=>footer(lang));
  // Fragments: links to a moved homepage anchor go to its new page; a local fragment missing from the page goes to the homepage.
  const ids=new Set([...html.matchAll(/\bid="([^"]+)"/g)].map(m=>m[1])),homeIds=['accueil','services','logiciels','secteurs','contact'];
  html=html.replace(/href="(\/|\/en\.html)?#([a-z-]+)"/g,(whole,base,id)=>{
   const target=base===undefined?(ids.has(id)?null:home(lang)):base;
   if(target===null||id==='page'||id==='main')return whole;
   if(Object.hasOwn(movedAnchors[lang],id))return 'href="'+movedAnchors[lang][id]+'#'+id+'"';
   return homeIds.includes(id)?'href="'+home(lang)+'#'+id+'"':whole;
  });
  html=html.replace(/<link rel="preload" href="\/archivo\.woff2"[^>]*>/,'').replace(/<link rel="stylesheet" href="\/public-[a-f0-9]{16}\.css">/,'<link rel="preload" href="/manrope.woff2" as="font" type="font/woff2" crossorigin><link rel="preload" href="/inter.woff2" as="font" type="font/woff2" crossorigin><link rel="stylesheet" href="/'+sheet+'">');
  if(!html.includes('/'+sheet))fail('stylesheet '+name);
  html=html.replace(/<body id="page"( class="([^"]*)")?>/,(_,__,cls)=>'<body id="page" class="'+[...new Set(((cls??'')+' cx v-'+variant).trim().split(/\s+/))].join(' ')+'">');
  if(!html.includes('/public-collection.js'))html=html.replace('</body>','<script defer src="/public-collection.js"></script></body>');
  write(name,html);
 }
 write(sheet,bundle);write('public-collection.js',collectionScript);
 for(const [from,to] of [['fonts/manrope-latin-wght.woff2','manrope.woff2'],['fonts/inter-latin-wght.woff2','inter.woff2'],['fonts/OFL-manrope.txt','manrope-licence.txt'],['fonts/OFL-inter.txt','inter-licence.txt']])fs.copyFileSync(new URL('../deploy/public/assets/'+from,import.meta.url),path.join(out,to));
 for(const f of fs.readdirSync(out).filter(f=>/^public-[a-f0-9]{16}\.css$/.test(f)&&f!==sheet))fs.unlinkSync(path.join(out,f));
 return added.filter(p=>!(catalogue.preview&&Object.values(collectionPages).some(x=>x.catalogue===p)));
}
