// V363, V364: one design for the whole public website (home, expertise, sectors, offers, legal pages, 404).
// Applied last (build option "design"), on an export that already went through applySignature(). It keeps the addresses, the search
// data, the legal texts and the wording already approved: it changes the layout, and the few texts listed in `texts`.
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {approvedContact,legalPaths} from './legal-content.mjs';
import {copy} from './public-signature.mjs';
import {expertisePhoto,licences,offerPhoto,photo,photos,sectorPhoto} from './public-photos.mjs';
import {products} from './product-content.mjs';

const origin='https://dsig-consulting.com';
const esc=value=>String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const text=html=>html.replace(/<[^>]*>/g,' ').replace(/\s+/g,' ').trim();
const fail=label=>{throw Error('Premium design: '+label);};
const one=(html,pattern,label)=>{const found=[...html.matchAll(new RegExp(pattern.source,'g'))];if(found.length!==1)fail('expected one '+label+', found '+found.length);return found[0];};
const all=(html,pattern)=>[...html.matchAll(new RegExp(pattern.source,'g'))];
const swap=(html,before,after,label)=>html.includes(before)?html.replaceAll(before,()=>after):fail('text not found: '+label);

export const texts=Object.freeze({
 fr:{title:'DSIG | Data & IA, architecture SI et logiciels métiers en Guinée',description:'Conseil Data & IA, architecture SI et logiciels métiers pour les entreprises et les institutions en Guinée. Basés à Conakry, en lien avec la France.',
  // The company is registered: it is no longer described as a project.
  company:['est un projet d’entreprise technologique fondé sur une conviction','est une entreprise technologique fondée sur une conviction'],
  menu:'Menu',services:'Offres',allServices:'Toutes les offres',sectors:'Secteurs',allSectors:'Tous les secteurs',expertise:'Expertises',about:'À propos',contact:'Parlons de votre projet',main:'Navigation principale',crumbs:'Fil d’Ariane',
  scene:'Exemple fictif : le même camion porte trois identifiants différents, un par service, reliés au seul numéro V-012.',caption:'Exemple fictif : un camion, trois identifiants',credits:'Photos d’illustration et crédits',seeExample:'Voir l’exemple',
  board:['Ce que l’équipe verrait','Coût par véhicule, réparti par poste. Longueurs fictives, pour illustrer.',['Carburant','Entretien','Amortissement'],'V-012 ressort : son entretien pèse plus que celui des autres véhicules.','Diagramme fictif : coût de cinq véhicules réparti entre carburant, entretien et amortissement. V-012 est le plus coûteux, surtout en entretien.'],
  sectorsTitle:'Votre secteur, ses contraintes réelles',sectorsText:'Connectivité limitée, sites éloignés, outils qui ne se parlent pas : nous partons du terrain.',
  method:'Comment nous travaillons',index:'Toutes nos expertises',techs:'Technologies que nous utilisons',modes:'Trois façons de travailler ensemble',
  people:'Qui vous répond',detail:'En détail',near:'Dans le même domaine',where:'Secteurs où cette expertise intervient',related:'Expertises associées',others:'Autres offres',
  band:['Parlons de votre projet','Présentez votre organisation et votre besoin en quelques lignes.','Écrire à DSIG'],legal:'Mentions légales',privacy:'Confidentialité',company2:'Entreprise',founder:'Parcours du fondateur',approach:'Méthode',careers:'Carrières',top:'Retour en haut',tagline:'Conakry, Guinée · France',
  lost:['Page introuvable','Cette page n’existe pas ou a changé d’adresse.','Retour à l’accueil','Voir les secteurs','Écrire à DSIG']},
 en:{title:'DSIG | Data & AI, systems architecture and software in Guinea',description:'Data & AI consulting, systems architecture and business software for companies and institutions in Guinea. Based in Conakry, connected with France.',
  company:['is a technology company project founded on the belief','is a technology company founded on the belief'],
  menu:'Menu',services:'Services',allServices:'All services',sectors:'Industries',allSectors:'All industries',expertise:'Expertise',about:'About',contact:'Discuss your project',main:'Main navigation',crumbs:'Breadcrumb',
  scene:'Fictitious example: the same truck carries three different identifiers, one per department, connected to the single number V-012.',caption:'Fictitious example: one truck, three identifiers',credits:'Illustrative photos and credits',seeExample:'See the example',
  board:['What the team would see','Cost per vehicle, split by item. Fictitious lengths, for illustration.',['Fuel','Maintenance','Depreciation'],'V-012 stands out: its maintenance weighs more than on the other vehicles.','Fictitious chart: cost of five vehicles split between fuel, maintenance and depreciation. V-012 costs the most, mainly in maintenance.'],
  sectorsTitle:'Your industry, its real constraints',sectorsText:'Limited connectivity, remote sites, tools that do not talk to each other: we start from the field.',
  method:'How we work',index:'All our expertise',techs:'Technologies we use',modes:'Three ways to work together',
  people:'Who answers you',detail:'In detail',near:'In the same field',where:'Industries where this expertise applies',related:'Related expertise',others:'Other services',
  band:['Discuss your project','Tell us about your organisation and your needs in a few lines.','Email DSIG'],legal:'Legal notice',privacy:'Privacy',company2:'Company',founder:'Founder’s experience',approach:'Method',careers:'Careers',top:'Back to top',tagline:'Conakry, Guinea · France',
  lost:['Page not found','This page does not exist or its address has changed.','Back to home','See industries','Email DSIG']}
});
const tile='(max-width:560px) 112px,(max-width:1020px) 50vw,430px';

// Content read from the export, so that this design never duplicates it.
function readModel(html,lang){
 const groups=all(html,/<details class="expertise-group[\s\S]*?<\/details>/).map(([g])=>({name:one(g,/<h3>([\s\S]*?)<\/h3>/,'group name')[1],
  items:all(g,/<h4>([\s\S]*?)<\/h4><p>([\s\S]*?)<\/p><a class="service-link" href="([^"]+)"/).map(([,name,about,href])=>({name,about,href}))}));
 const families=all(one(html,/<details class="corporate-mega public-sector-mega">([\s\S]*?)<\/details>/,'sector menu')[1],/<div><strong>([\s\S]*?)<\/strong>([\s\S]*?)<\/div>/).map(([,name,links])=>({name,items:all(links,/<a href="([^"]+)">([\s\S]*?)<\/a>/).map(([,href,label])=>({href,label}))}));
 if(groups.length!==6||groups.reduce((s,g)=>s+g.items.length,0)!==29||families.length!==4)fail('unexpected menu content ('+lang+')');
 return {groups,families:families.slice(0,3),allSectors:families[3].items[0].href};
}
function header(t,lang,m,alternate){
 const home=lang==='fr'?'/':'/en.html';
 const column=(name,links)=>'<div><strong>'+name+'</strong>'+links.map(([href,label])=>'<a href="'+href+'">'+label+'</a>').join('')+'</div>';
 const mega=(label,body,wide='')=>'<details class="corporate-mega'+wide+'"><summary>'+label+'</summary><div class="corporate-mega-panel">'+body+'</div></details>';
 return '<header class="top"><a class="logo" href="'+home+'"><img src="/dsig-mark.svg" width="100" height="40" alt="DSIG"><span>DataSphere Innovation Guinée</span></a><button id="menu" type="button" aria-controls="links" aria-expanded="false">'+t.menu+'</button>'+
  '<nav id="links" aria-label="'+t.main+'">'+mega(t.expertise,m.groups.map(g=>column(g.name,g.items.map(i=>[i.href,i.name]))).join(''),' three')+
  mega(t.sectors,m.families.map(f=>column(f.name,f.items.map(i=>[i.href,i.label]))).join('')+'<a class="all" href="'+m.allSectors+'">'+t.allSectors+'</a>',' three')+
  mega(t.services,column(t.services,[...m.offers.map(o=>[o.href,o.name]),[m.offersPage,t.allServices]]))+
  '<a href="'+home+'#apropos">'+t.about+'</a><a href="'+alternate+'" hreflang="'+(lang==='fr'?'en':'fr')+'">'+(lang==='fr'?'English':'Français')+'</a><a class="btn" href="'+home+'#contact">'+t.contact+'</a></nav></header>';
}
function footer(t,lang,m,isHome){
 const home=lang==='fr'?'/':'/en.html',list=(name,links)=>'<div><h2>'+name+'</h2>'+links.map(([href,label])=>'<a href="'+href+'">'+label+'</a>').join('')+'</div>',at=id=>(isHome?'':home)+'#'+id;
 return '<footer class="end"><div class="end-in"><div class="who"><img src="/dsig-mark.svg" width="124" height="50" alt="DSIG" loading="lazy"><p>DataSphere Innovation Guinée<br>DSIG-CONSULTING SARL</p><p>'+t.tagline+'</p><a href="mailto:'+approvedContact+'">'+approvedContact+'</a></div>'+
  list(t.expertise,m.groups.map(g=>[at('services'),g.name]))+list(t.sectors,[['mines'],['transport'],['logistique'],['energie-environnement'],['administrations'],['banques']].map(([slug])=>{const i=m.families.flatMap(f=>f.items).find(x=>x.href.endsWith('-'+slug+'.html'));return [i.href,i.label];}).concat([[m.allSectors,t.allSectors]]))+
  list(t.services,[...m.offers.map(o=>[o.href,o.name])])+list(t.company2,[[at('apropos'),t.about],[at('approche'),t.approach],[at('references'),t.founder],[at('carriere'),t.careers],[at('contact'),'Contact']])+
  '<p class="small">© 2026 DataSphere Innovation Guinée <a href="'+legalPaths[lang].legal+'">'+t.legal+'</a> <a href="'+legalPaths[lang].privacy+'">'+t.privacy+'</a> <a href="/credits-photos.html">'+t.credits+'</a> <a href="#page">'+t.top+'</a></p></div></footer>';
}
// Open by default; the script folds these lists on small screens only.
const fold=(name,body)=>'<details class="fold" open><summary><h3>'+name+'</h3></summary>'+body+'</details>';
const contactBand=(t,subject)=>'<section class="ask" aria-labelledby="ask-title"><div class="in"><h2 id="ask-title">'+t.band[0]+'</h2><p>'+t.band[1]+'</p><a class="btn dark" href="mailto:'+approvedContact+'?subject='+encodeURIComponent(subject)+'">'+t.band[2]+'</a></div></section>';
const pageHero=(t,{crumbs,kicker,title,lead,scene,action='',attrs=''})=>'<section class="lead"'+attrs+'>'+photo(scene,'(max-width:760px) 100vw,62vw',' fetchpriority="high"')+'<div class="in">'+(crumbs?'<nav class="crumbs" aria-label="'+t.crumbs+'">'+crumbs+'</nav>':'')+'<div class="lead-text">'+(kicker?'<p class="kicker">'+kicker+'</p>':'')+title+lead+action+'</div></div></section>';

// Fictitious chart: lengths only, no amount.
function board(t){
 const [title,lead,names,finding,label]=t.board,rows=[['V-003',150,60,70],['V-007',168,74,62],['V-012',182,190,66],['V-015',140,52,88],['V-021',160,82,58]],tones=['#E9D2A0','#C6A467','#8F6BB0'];
 return '<figure class="board"><figcaption><strong>'+title+'</strong><span>'+lead+'</span></figcaption><ul class="key">'+names.map((name,i)=>'<li class="k'+i+'">'+name+'</li>').join('')+'</ul><div class="bars" role="img" aria-label="'+esc(label)+'">'+
  rows.map(([id,...parts])=>{let x=0;return '<div'+(id==='V-012'?' class="hot"':'')+'><span>'+id+'</span><svg viewBox="0 0 440 26" preserveAspectRatio="none">'+parts.map((w,i)=>{const bar='<rect x="'+x+'" width="'+(w-2)+'" height="26" fill="'+tones[i]+'"/>';x+=w;return bar;}).join('')+'</svg></div>';}).join('')+
  '</div><p>'+finding+'</p></figure>';
}
function home(html,lang,m){
 const t=texts[lang],s=copy[lang],part=id=>one(html,new RegExp('<section class="[^"]*" id="'+id+'"[\\s\\S]*?<\\/section>'),'section '+id)[0];
 const contact=part('contact'),form=contact.includes('<form');
 const e=s.example,o=s.offer,p=s.institutions,offers=part('offres'),about=part('apropos'),refs=part('references'),careers=part('carriere'),method=part('approche'),tech=part('technologies'),guide=part('accompagnement');
 const aboutText=swap(one(about,/<\/h2><p>([\s\S]*?)<\/p>/,'company text')[1],...t.company,'company');
 const link=(href,label)=>'<a href="'+href+'">'+label+'</a>',subject=value=>form?' data-subject="'+esc(value)+'"':'';
 const sector=slug=>m.families.flatMap(f=>f.items).find(i=>i.href.endsWith('-'+slug+'.html'))??fail('sector '+slug);
 const buttons=all(careers,/<h3>([\s\S]*?)<\/h3><p>([\s\S]*?)<\/p>(<a [\s\S]*?<\/a>)/);if(buttons.length!==4)fail('careers');
 const refList=(block)=>all(block,/<article><strong>([\s\S]*?)<\/strong><span>([\s\S]*?)<\/span><\/article>/).map(([,who,what])=>'<li><strong>'+who+'</strong><span>'+what+'</span></li>').join('');
 const [recent,older]=all(refs,/<h3 class="ref-heading">([\s\S]*?)<\/h3><div class="ref-grid[^"]*">([\s\S]*?)<\/div>/);
 return '<main id="main" tabindex="-1">'+
 '<section class="hero" id="accueil">'+photo('accueil','(max-width:1020px) 100vw,68vw',' fetchpriority="high"')+'<div class="in"><h1>'+s.title.map(l=>'<span>'+esc(l)+'</span>').join(' ')+'</h1><p>'+esc(s.intro)+'</p><div class="go"><a class="btn" href="#contact" data-contact>'+esc(s.action)+'</a><a class="ghost" href="#exemple">'+t.seeExample+'</a></div></div><figure class="tags" role="img" aria-label="'+esc(t.scene)+'"><figcaption>'+t.caption+'</figcaption><ul>'+e.sources.map(([who,id])=>'<li><span>'+esc(who)+'</span>'+esc(id)+'</li>').join('')+'</ul><strong>'+esc(e.one[1])+'</strong></figure></section>'+
 contact+
 '<section class="in do" aria-labelledby="pillars-title"><h2 id="pillars-title">'+esc(o.title)+'</h2><div class="do-grid">'+o.entries.map(([name,about2,result,links],i)=>'<article>'+photo(['analyse','tableau','code'][i],'(max-width:760px) 90vw,430px')+'<h3>'+esc(name)+'</h3><p>'+esc(about2)+'</p><p><strong>'+esc(o.result)+'</strong> '+esc(result)+'</p><ul>'+links.map(([label,href])=>'<li>'+link('/'+href+'.html',esc(label))+'</li>').join('')+'</ul></article>').join('')+'</div></section>'+
 '<section class="night" id="exemple" aria-labelledby="example-title"><div class="in"><p class="flag">'+esc(e.flag)+'</p><h2 id="example-title">'+esc(e.title)+'</h2><p class="sub">'+esc(e.lead)+'</p><div class="case"><div class="match"><dl>'+e.sources.map(([who,id])=>'<div><dt>'+esc(who)+'</dt><dd>'+esc(id)+'</dd></div>').join('')+'</dl><p class="same"><span>'+esc(e.one[0])+'</span><strong>'+esc(e.one[1])+'</strong><span>'+esc(e.one[2])+'</span></p></div>'+board(t)+'</div>'+
  '<ol class="steps">'+e.steps.map(([name,about2])=>'<li><h3>'+esc(name)+'</h3><p>'+esc(about2)+'</p></li>').join('')+'</ol><a class="ghost" href="#contact"'+subject(e.subject)+'>'+esc(e.action)+'</a></div></section>'+
 '<section class="in places" id="secteurs"><div class="two"><h2>'+t.sectorsTitle+'</h2><p>'+t.sectorsText+'</p></div><div class="tiles">'+['mines','logistique','energie-environnement','agriculture'].map(slug=>{const i=sector(slug);return '<a href="'+i.href+'">'+photo(sectorPhoto[slug],'(max-width:1020px) 50vw,340px')+'<strong>'+i.label+'</strong></a>';}).join('')+'</div><div class="lists">'+m.families.map(f=>fold(f.name,'<ul>'+f.items.map(i=>'<li>'+link(i.href,i.label)+'</li>').join('')+'</ul>')).join('')+'</div><p>'+link(m.allSectors,t.allSectors)+'</p></section>'+
 '<section class="public" id="institutions" aria-labelledby="public-title">'+photo('palais','(max-width:1020px) 100vw,50vw')+'<div class="in"><h2 id="public-title">'+esc(p.title)+'</h2><p>'+esc(p.text)+'</p><ul>'+p.needs.map(([need,answer])=>'<li><strong>'+esc(need)+'</strong><span>'+esc(answer)+'</span></li>').join('')+'</ul><a class="btn dark" href="/'+p.page+'.html">'+esc(p.action)+'</a></div></section>'+
 '<section class="in" id="approche"><h2>'+t.method+'</h2><ol class="path">'+all(method,/<h3>([\s\S]*?)<\/h3><p>([\s\S]*?)<\/p>/).map(([,name,about2])=>'<li><h3>'+name+'</h3><p>'+about2+'</p></li>').join('')+'</ol></section>'+
 '<section class="pale" id="services"><div class="in"><h2>'+t.index+'</h2><div class="index" id="expertise-groups">'+m.groups.map(g=>fold(g.name,'<ul>'+g.items.map(i=>'<li>'+link(i.href,i.name)+'</li>').join('')+'</ul>')).join('')+'</div>'+
  '<details class="tech" id="technologies"><summary>'+t.techs+'</summary><dl>'+all(tech,/<h3>([\s\S]*?)<\/h3><p class="public-tech-benefit">([\s\S]*?)<\/p><p>([\s\S]*?)<\/p>/).map(([,name,why,list])=>'<div><dt>'+name+'</dt><dd>'+why+'<br>'+list+'</dd></div>').join('')+'</dl><p>'+one(tech,/<p class="footnote">([\s\S]*?)<\/p>/,'technology note')[1]+'</p></details></div></section>'+
 '<section class="in" id="offres"><h2>'+t.modes+'</h2><div class="modes">'+all(offers,/<article><span class="offer-label">([\s\S]*?)<\/span><h3>([\s\S]*?)<\/h3><p>([\s\S]*?)<\/p>(<ul>[\s\S]*?<\/ul>)/).map(([,,name,about2,list],i)=>'<article><h3><a href="'+m.offers[[1,2,0][i]].href+'">'+name+'</a></h3><p>'+about2+'</p>'+fold(t.detail,list)+'</article>').join('')+'</div>'+
  '<div id="accompagnement"><h3>'+text(one(guide,/<h2>([\s\S]*?)<\/h2>/,'guide title')[1])+'</h3><ul class="guide">'+all(guide,/<article><h3>([\s\S]*?)<\/h3><p>([\s\S]*?)<\/p><a class="service-link" href="([^"]+)"/).map(([,name,about2,href])=>'<li><a href="'+href+'">'+name+'</a><span>'+about2+'</span></li>').join('')+'</ul></div></section>'+
 '<section class="night" id="apropos"><div class="in"><h2>'+text(one(about,/<h2>([\s\S]*?)<\/h2>/,'about title')[1])+'</h2><p class="sub">'+aboutText+'</p><ul class="principles">'+all(about,/<span data-icon="check"><\/span>([\s\S]*?)<\/p>/).map(([,x])=>'<li>'+x.trim()+'</li>').join('')+'</ul>'+
  '<h3 id="leadership-title">'+one(about,/<h3 id="leadership-title">([\s\S]*?)<\/h3>/,'leadership')[1]+'</h3><div class="people">'+all(about,/aria-hidden="true">([A-Z]{2})<\/span><div><h4>([\s\S]*?)<\/h4><p>([\s\S]*?)<\/p>/).map(([,mono,name,role])=>'<div><span aria-hidden="true">'+mono+'</span><p><strong>'+name+'</strong>'+role+'</p></div>').join('')+'</div>'+
  '<dl class="mission">'+all(about,/<article><h4>([\s\S]*?)<\/h4><p>([\s\S]*?)<\/p><\/article>/).map(([,name,about2])=>'<div><dt>'+name+'</dt><dd>'+about2+'</dd></div>').join('')+'</dl></div></section>'+
 '<section class="in" id="references"><div class="two"><h2>'+t.founder+'</h2><p>'+one(refs,/<p class="public-reference-intro">([\s\S]*?)<\/p>/,'founder intro')[1]+'</p></div>'+fold(recent[1],'<ul class="past">'+refList(recent[2])+'</ul>')+fold(older[1],'<ul class="past">'+refList(older[2])+'</ul>')+'<p class="fine">'+one(refs,/<p class="footnote">([\s\S]*?)<\/p>/,'founder note')[1]+'</p></section>'+
 '<section class="pale" id="carriere"><div class="in"><div class="two"><h2>'+text(one(careers,/<h2>([\s\S]*?)<\/h2>/,'careers title')[1])+'</h2><p>'+one(careers,/<\/div><p>([\s\S]*?)<\/p><\/div>/,'careers intro')[1]+'</p></div><ul class="jobs">'+buttons.map(([,name,about2,a])=>'<li><h3>'+name+'</h3><p>'+about2+'</p>'+a.replace('class="btn"','class="go-link"')+'</li>').join('')+'</ul><p class="fine">'+one(careers,/<p class="career-note">([\s\S]*?)<\/p>/,'careers note')[1]+'</p></div></section></main>';
}
function expertise(html,t,lang,m,name){
 const href='/'+name,g=m.groups.findIndex(x=>x.items.some(i=>i.href===href));if(g<0)fail('unknown expertise '+name);
 const main=one(html,/<main[\s\S]*<\/main>/,'main')[0],get=id=>one(main,new RegExp('<p id="'+id+'">([\\s\\S]*?)<\\/p>'),id)[1];
 const heads=all(main,/<h2>([\s\S]*?)<\/h2><p id/).map(x=>x[1]),title=one(main,/<h1 id="name">([\s\S]*?)<\/h1>/,'title')[1],notes=all(main,/<p class="career-note">([\s\S]*?)<\/p>/).map(x=>x[1]);
 const button=one(main,/<a class="btn" id="expertise-contact" href="([^"]+)"/,'contact link')[1];
 const rest=main.slice(main.indexOf('</p>',main.lastIndexOf('<p><a href="mailto:'))+4,main.lastIndexOf('</main>')),where=m.links.get(href)??[],home2=lang==='fr'?'/':'/en.html';
 if(heads.length!==3||notes.length!==2)fail('expertise layout '+name);
 return '<main id="expertise-detail" tabindex="-1">'+pageHero(t,{crumbs:'<a href="'+home2+'">'+(lang==='fr'?'Accueil':'Home')+'</a> / <a href="'+home2+'#services">'+t.expertise+'</a> / <span aria-current="page">'+title+'</span>',kicker:m.groups[g].name,title:'<h1 id="name">'+title+'</h1>',lead:'<p id="description">'+get('description')+'</p>',scene:expertisePhoto[name.replace(/^expertise-(?:en-)?|\.html$/g,'')]??fail('no photograph for '+name),action:'<a class="btn" id="expertise-contact" href="'+button+'">'+t.contact+'</a>'})+
  '<section class="in goal"><div><h2>'+heads[0]+'</h2><p id="benefit">'+get('benefit')+'</p></div><div><h2>'+heads[1]+'</h2><p id="scope">'+get('scope')+'</p></div><div><h2>'+heads[2]+'</h2><p id="deliverables">'+get('deliverables')+'</p></div><p class="fine">'+notes.join('<br>')+'</p></section>'+
  (rest.trim()?'<div class="in body">'+rest+'</div>':'')+
  '<section class="pale"><div class="in near"><div><h2>'+t.near+'</h2><ul>'+m.groups[g].items.filter(i=>i.href!==href).map(i=>'<li><a href="'+i.href+'">'+i.name+'</a><span>'+i.about+'</span></li>').join('')+'</ul></div>'+(where.length?'<div><h2>'+t.where+'</h2><ul>'+where.map(i=>'<li><a href="'+i.href+'">'+i.label+'</a></li>').join('')+'</ul></div>':'')+'</div></section></main>';
}
// Sector, service and directory pages: the introduction opens on a photograph, the rest keeps its markup.
function editorial(html,t,lang,m,name){
 const main=one(html,/<main[\s\S]*<\/main>/,'main')[0],intro=one(main,/<div class="sector-intro">(?:<span class="tag">([\s\S]*?)<\/span>)?(<h1[\s\S]*?<\/h1>)(<p>[\s\S]*?<\/p>)<\/div>/,'introduction '+name);
 const crumbs=main.match(/<nav class="sector-breadcrumb"[^>]*>([\s\S]*?)<\/nav>/),slug=name.replace(/^(?:secteurs|sectors|offres|offers)-?/,'').replace('.html',''),offer=/^off/.test(name);
 // V365: a product sheet (exported once approved, or in the private preview) opens on the photograph of its industry.
 const product=/^(?:produits|products)(?:-|\.)/.test(name)?name.replace(/^(?:produits|products)-?/,'').replace('.html',''):null;
 const scene=product!==null?(product?sectorPhoto[products.find(x=>x.slug===product)?.sector]??fail('no photograph for '+name):'analyse'):slug?(offer?offerPhoto:sectorPhoto)[slug]??fail('no photograph for '+name):offer?'conference':'marche';
 let rest=main.slice(main.indexOf('>')+1,main.lastIndexOf('</main>')).replace(intro[0],'').replace(crumbs?.[0]??'','').replaceAll(/<span class="tag">0\d<\/span>/g,'');
 // Each industry card opens on its own photograph.
 if(!slug&&!offer)rest=rest.replace(/<article><h3><a href="\/(?:secteurs|sectors)-([a-z-]+)\.html">/g,(a,x)=>a.replace('<h3>',photo(sectorPhoto[x]??fail('no photograph for '+x),tile)+'<h3>'));
 if(!slug&&offer)rest=rest.replace(/<article>(<h2><a href="\/(?:offres|offers)-([a-z-]+)\.html">)/g,(a,b,x)=>'<article>'+photo(offerPhoto[x]??fail('no photograph for '+x),tile)+b);
 // Industry pages end on the same contact band as the others, in place of their single email button.
 if(slug&&!offer)rest=rest.replace(/<p><a class="btn" href="mailto:[^"]*">[^<]*<\/a><\/p>/,'');
 const subject=text(intro[2]).replaceAll('&amp;','&');
 return '<main id="main" tabindex="-1">'+pageHero(t,{crumbs:crumbs?.[1],title:intro[2],lead:intro[3],scene})+'<div class="in body'+(slug?' detail':' directory')+'">'+rest+'</div></main>'+(/<a class="btn"[^>]*href="mailto/.test(rest)?'':contactBand(t,subject));
}
const shell=(t,m,title,alternate,main)=>'<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+title+' | DSIG</title><meta name="robots" content="noindex,nofollow"><link rel="icon" href="/favicon.svg"><link rel="stylesheet" href="/premium"></head><body id="page"><a class="skip-link" href="#main">Aller au contenu</a>'+header(t,'fr',m,alternate)+main+footer(t,'fr',m,false)+'<script defer src="/public-menu.js"></script></body></html>';
function page404(t,m){
 const en=texts.en,[title,about,back,sectors]=t.lost;
 return shell(t,m,title,'/en.html','<main id="main" tabindex="-1"><section class="lead lost">'+photo('route','(max-width:760px) 100vw,62vw',' fetchpriority="high"')+'<div class="in"><div class="lead-text"><h1>'+title+'</h1><p>'+about+'</p><div class="go"><a class="btn" href="/">'+back+'</a><a class="ghost" href="'+m.allSectors+'">'+sectors+'</a></div><p lang="en">'+en.lost[1]+' <a href="/en.html">'+en.lost[2]+'</a></p></div></div></section></main>');
}
// Attribution required by several licences, and a plain statement of what these photographs are not. Not indexed.
function creditsPage(t,m){
 const link=(href,label)=>href?'<a href="'+esc(href)+'">'+esc(label)+'</a>':esc(label);
 return shell(t,m,'Photos d’illustration et crédits','/en.html','<main id="main" tabindex="-1" class="in credits"><h1>Photos d’illustration et crédits</h1><p>Les photographies de ce site illustrent des sujets. Elles ne montrent ni des clients, ni des réalisations, ni l’équipe de DSIG. Les personnes, entreprises et institutions visibles ne sont pas associées à DSIG. Les images ont été recadrées et leurs couleurs ajustées ; les marques visibles sur la photo du camion minier ont été effacées.</p>'+
  '<p lang="en">The photographs on this website illustrate subjects. They do not show clients, projects or the team of DSIG. The people, companies and institutions shown are not associated with DSIG. The images were cropped and toned; the marks visible on the photograph of the mining truck were removed.</p><ul>'+
  Object.entries(photos).map(([name,[,author,licence,source,page,title]])=>'<li>'+photo(name,'112px')+'<p><strong>'+esc(author)+'</strong>'+(title?'<span>'+esc(title)+'</span>':'')+link(page,source)+', '+link(licences[licence][1],licences[licence][0])+'</p></li>').join('')+'</ul></main>');
}
export function applyPremium(out){
 const read=name=>fs.readFileSync(path.join(out,name),'utf8'),write=(name,body)=>fs.writeFileSync(path.join(out,name),body),models={};
 if(fs.existsSync(path.join(out,'404.html')))fail('already applied');
 const names=fs.readdirSync(out).filter(f=>f.endsWith('.html')).sort();
 for(const lang of ['fr','en']){
  const m=readModel(read(lang==='fr'?'index.html':'en.html'),lang);m.offersPage=lang==='fr'?'/offres.html':'/offers.html';
  m.offers=all(read(m.offersPage.slice(1)),/<h2><a href="([^"]+)">([\s\S]*?)<\/a><\/h2>/).map(([,href,name])=>({href,name}));if(m.offers.length!==5)fail('services');
  // Reverse links: which industries mention an expertise.
  m.links=new Map();for(const i of m.families.flatMap(f=>f.items))for(const [,href] of all(read(i.href.slice(1)),/<li><a href="(\/expertise-[^"]+)"/))m.links.set(href,[...(m.links.get(href)??[]),i]);
  models[lang]=m;
 }
 const css=fs.readFileSync(new URL('./public-premium.css',import.meta.url),'utf8').replace(/\/\*[\s\S]*?\*\//g,'').replace(/\n\s*/g,'\n').trim()+'\n',sheet='public-'+createHash('sha256').update(css).digest('hex').slice(0,16)+'.css';
 for(const name of names){
  let html=read(name);const lang=html.match(/<html lang="(fr|en)"/)[1],t=texts[lang],m=models[lang],isHome=name==='index.html'||name==='en.html',legal=html.includes('<main class="policy"');
  // Legal pages are not indexed and declare no alternate: their pair comes from the approved paths.
  const other=lang==='fr'?'en':'fr',kind=Object.keys(legalPaths[lang]).find(k=>legalPaths[lang][k]==='/'+name);
  const alternate=kind?legalPaths[other][kind]:one(html,new RegExp('<link rel="alternate" hreflang="'+other+'" href="'+origin+'([^"]+)"'),'language link '+name)[1];
  const main=isHome?home(html,lang,m):/^expertise-/.test(name)?expertise(html,t,lang,m,name):legal?'<div class="legal">'+one(html,/<main[\s\S]*<\/main>/,'main')[0]+'</div>':editorial(html,t,lang,m,name);
  let head=html.slice(0,html.indexOf('<body')),skip=one(html,/<a class="skip-link"[\s\S]*?<\/a>/,'skip link')[0];
  const form=html.includes('<form id="demande"');
  head=head.replace(/<link rel="stylesheet" href="\/public-[a-f0-9]{16}\.css">/,'<link rel="preload" href="/archivo.woff2" as="font" type="font/woff2" crossorigin><link rel="stylesheet" href="/'+sheet+'">');
  const title=head.match(/<title>([^<]*)<\/title>/)[1],description=head.match(/<meta name="description" content="([^"]*)"/)?.[1];
  const json=value=>JSON.stringify(value.replaceAll('&amp;','&').replaceAll('&quot;','"')).slice(1,-1).replaceAll('<','\\u003c');
  const rename=(before,after)=>{head=head.replaceAll('>'+before+'<','>'+after+'<').replaceAll('content="'+before+'"','content="'+after+'"').replaceAll('"name":"'+json(before)+'"','"name":"'+json(after)+'"').replaceAll('"description":"'+json(before)+'"','"description":"'+json(after)+'"');};
  if(isHome){rename(title,esc(t.title));rename(description,esc(t.description));}
  else if(lang==='en'&&title.endsWith('| DSIG Guinée'))rename(title,title.replace('DSIG Guinée','DSIG Guinea'));
  head=head.replace(origin+'/hero-image.webp',origin+'/partage.png');
  const body=header(t,lang,m,alternate)+main+(/^expertise-/.test(name)?contactBand(t,text(one(main,/<h1[^>]*>([\s\S]*?)<\/h1>/,'title')[1]).replaceAll('&amp;','&')):'')+footer(t,lang,m,isHome);
  write(name,head+'<body id="page"'+(isHome?' class="home"':'')+'>'+skip+body+'<script defer src="/public-menu.js"></script>'+(isHome?'<script defer src="/public-premium.js"></script>':'')+(form?'<script defer src="/public-signature.js"></script>':'')+'</body></html>\n');
 }
 write(sheet,css);write('public-premium.js','if(matchMedia("(max-width:760px)").matches)for(const d of document.querySelectorAll(".fold"))d.open=false;\n');for(const [name,page] of [['404.html',page404],['credits-photos.html',creditsPage]])write(name,page(texts.fr,models.fr).replace('href="/premium"','href="/'+sheet+'"'));
 for(const name of Object.keys(photos))for(const width of [1600,800])fs.copyFileSync(new URL('../deploy/public/assets/photos/'+name+'-'+width+'.webp',import.meta.url),path.join(out,'photo-'+name+'-'+width+'.webp'));
 for(const name of ['archivo.woff2','archivo-licence.txt','partage.png'])fs.copyFileSync(new URL('../deploy/public/assets/'+name,import.meta.url),path.join(out,name));
 // Files that no page requests any more.
 for(const name of fs.readdirSync(out).filter(f=>/^public-[a-f0-9]{16}\.css$/.test(f)&&f!==sheet))fs.unlinkSync(path.join(out,name));
 return names;
}
