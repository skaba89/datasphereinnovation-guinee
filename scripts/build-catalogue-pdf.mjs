// V365: institutional PDF catalogue (A4 portrait), French and English, digital (clickable links) and print versions.
// One source of truth: the texts come from the public export built by build-public-site.mjs (--collection) and from
// the same modules (product-content, product-approvals, public-solution-families). Nothing is written here by hand.
// "public": approved products only. "internal": every product, each page marked "Brouillon confidentiel".
// Usage: node scripts/build-catalogue-pdf.mjs OUTPUT_DIRECTORY [public|internal] [--html-only]
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {build} from './build-public-site.mjs';
import {approvedContact} from './legal-content.mjs';
import {products} from './product-content.mjs';
import {productApprovals,availabilityLabels} from './product-approvals.mjs';
import {publicSolutionFamilies} from './public-solution-families.mjs';
import {collectionText,needBySector,sectorLabel} from './public-collection-content.mjs';

const esc=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const plain=html=>html.replace(/<[^>]*>/g,' ').replace(/\s+/g,' ').trim().replaceAll('&quot;','"').replaceAll('&lt;','<').replaceAll('&gt;','>').replaceAll('&amp;','&');
const one=(html,re,label)=>{const m=html.match(re);if(!m)throw Error('Catalogue PDF: missing '+label);return m;};
const all=(html,re)=>[...html.matchAll(new RegExp(re.source,'g'))];
const origin='https://dsig-consulting.com';
// Verified QR codes (V370): generated from the URLs below, decoded back and checked live (manifest.json).
const qrDir=new URL('./catalogue-qr/',import.meta.url);
export const qrManifest=JSON.parse(fs.readFileSync(new URL('manifest.json',qrDir),'utf8'));
const qr=(key,label)=>{const m=qrManifest[key];if(!m?.ok)throw Error('Catalogue PDF: unverified QR '+key);
 const svg=fs.readFileSync(new URL(key+'.svg',qrDir),'utf8').replace(/width="(\d+)" height="(\d+)"/,'viewBox="0 0 $1 $2"');
 return '<figure class="qr">'+svg+'<figcaption><strong>'+esc(label)+'</strong><br>'+esc(m.url.replace('https://',''))+'</figcaption></figure>';};
export const draftNotice={fr:'Brouillon confidentiel — non destiné à diffusion',en:'Confidential draft — not for distribution'};

// Texts read from the export, exactly as published.
function readExport(site,lang){
 const r=name=>fs.readFileSync(path.join(site,name),'utf8'),p=collectionText[lang].pages;
 const about=r(p.about.path.slice(1)),expertise=r(p.expertise.path.slice(1));
 const a=one(about,/<section class="night" id="apropos">([\s\S]*?)<\/section>/,'about');
 // Description of a published page, read from its own meta description (V370).
 const describe=href=>{const f=path.join(site,href.replace(/^\//,''));return fs.existsSync(f)?plain(one(fs.readFileSync(f,'utf8'),/<meta name="description" content="([^"]*)"/,'description of '+href)[1]):'';};
 return {
  aboutTitle:plain(one(a[1],/<h2>([\s\S]*?)<\/h2>/,'about title')[1]),aboutText:plain(one(a[1],/<p class="sub">([\s\S]*?)<\/p>/,'about text')[1]),
  principles:all(a[1],/<ul class="principles">([\s\S]*?)<\/ul>/).flatMap(([,ul])=>all(ul,/<li>([\s\S]*?)<\/li>/).map(m=>plain(m[1]))),
  mission:all(a[1],/<dt>([\s\S]*?)<\/dt><dd>([\s\S]*?)<\/dd>/).map(([,t,d])=>[plain(t),plain(d)]),
  steps:all(one(about,/id="approche"[\s\S]*?<\/section>/,'method')[0],/<h3>([\s\S]*?)<\/h3><p>([\s\S]*?)<\/p>/).map(([,t,d])=>[plain(t),plain(d)]),
  methodTitle:plain(one(about,/id="approche"><h2>([\s\S]*?)<\/h2>/,'method title')[1]),
  groups:all(expertise,/<details class="fold"[^>]*><summary><h3>([\s\S]*?)<\/h3><\/summary><ul>([\s\S]*?)<\/ul>/).slice(0,6).map(([,g,ul])=>[plain(g),all(ul,/<a href="([^"]+)">([\s\S]*?)<\/a>/).map(([,h,l])=>[h,plain(l),describe(h)])])
 };
}

const icon=name=>({operations:'M3 16V8l6-3 6 3 6-3v8l-6 3-6-3zM9 5v8M15 8v8',finance:'M4 19h16M6 15l4-4 3 3 5-6M15 8h3v3',administration:'M5 4h10l4 4v12H5zM9 12h6M9 16h6M9 8h3',commerce:'M4 6h2l2 10h10l2-7H7.2',public:'M3 9l9-5 9 5M5 9v9M10 9v9M14 9v9M19 9v9M3 20h18'}[name]);
const svg=name=>'<svg viewBox="0 0 24 24" class="ic"><path d="'+icon(name)+'"/></svg>';

export function catalogueHtml(site,lang,{mode='public',print=false,records=productApprovals}={}){
 if(!['public','internal'].includes(mode))throw Error('Catalogue PDF: unknown mode');
 const t=collectionText[lang],x=readExport(site,lang),en=lang==='en',T=(fr,e)=>en?e:fr,url=p=>origin+p;
 const list=mode==='internal'?products:products.filter(p=>records[p.slug].approved);
 const link=(href,label)=>'<a href="'+esc(href)+'">'+esc(label)+'</a>'+(print&&/^https?:/.test(href)?' <span class="url">('+esc(href.replace(origin,'dsig-consulting.com'))+')</span>':'');
 const draft=mode==='internal'?'<div class="draft">'+draftNotice[lang]+'</div>':'';
 const foot=(n)=>'<footer><span>DSIG Consulting · DSIG Software Collection</span><span>'+n+'</span></footer>';
 let n=0;const page=(cls,body)=>'<section class="page '+cls+'">'+draft+body+(cls==='cover'?'':foot(++n+1))+'</section>';
 const pages=[];
 pages.push('<section class="page cover">'+draft+'<div class="cover-photo"><img src="photo-palais-1600.webp" alt=""></div><div class="cover-in"><img class="logo" src="dsig-mark.svg" alt="DSIG"><p class="eyebrow">'+t.hero.eyebrow+'</p><h1>DSIG Software Collection</h1><p class="lead">'+T('Catalogue institutionnel','Institutional catalogue')+' · 2026</p><p class="cover-text">'+esc(t.hero.lead)+'</p><p class="cover-credit">'+T('Photo : Palais du Peuple, Conakry — Soman, CC BY 2.5','Photo: Palais du Peuple, Conakry — Soman, CC BY 2.5')+'</p></div></section>');
 pages.push(page('about','<p class="eyebrow">'+t.nav.about+'</p><h2>'+esc(x.aboutTitle)+'</h2><p class="lead">'+esc(x.aboutText)+'</p><ul class="pills">'+x.principles.map(p=>'<li>'+esc(p)+'</li>').join('')+'</ul><div class="cols3">'+x.mission.map(([a,b])=>'<div class="card"><h3>'+esc(a)+'</h3><p>'+esc(b)+'</p></div>').join('')+'</div>'));
 pages.push(page('expertise','<p class="eyebrow">'+t.nav.expertise+'</p><h2>'+esc(t.expertise.title)+'</h2><p class="lead">'+esc(t.expertise.lead)+'</p><div class="cols2">'+t.expertise.cards.map(([,name,about,href])=>'<div class="card"><h3>'+esc(name)+'</h3><p>'+esc(about)+'</p><p class="more">'+link(url(href),T('En savoir plus','Learn more'))+'</p></div>').join('')+'</div><h3 class="sub">'+t.nav.allExpertise+'</h3><div class="cols3 small">'+x.groups.map(([g,items])=>'<div><h4>'+esc(g)+'</h4><ul>'+items.map(([,l])=>'<li>'+esc(l)+'</li>').join('')+'</ul></div>').join('')+'</div>'));
 // V370: Data, AI and digital transformation strategy, from the published Data & AI and consulting domains.
 const domain=(g,max)=>'<div class="card"><h3>'+esc(g[0])+'</h3><ul class="defs">'+g[1].slice(0,max).map(([h,l,d])=>'<li><strong>'+link(url(h),l)+'</strong>'+(d?'<span>'+esc(d)+'</span>':'')+'</li>').join('')+'</ul></div>';
 pages.push(page('strategy','<p class="eyebrow">'+T('Stratégie','Strategy')+'</p><h2>'+T('Data, intelligence artificielle et transformation digitale','Data, artificial intelligence and digital transformation')+'</h2><p class="lead">'+esc(t.expertise.cards[0][2])+' '+esc(t.expertise.cards[1][2])+'</p><div class="cols2">'+domain(x.groups[0],5)+domain(x.groups[3],5)+'</div>'));
 pages.push(page('difference','<p class="eyebrow">'+t.difference.title+'</p><h2>'+esc(t.difference.lead)+'</h2><div class="rows">'+t.difference.items.map(([,a,b])=>'<div class="row"><h3>'+esc(a)+'</h3><p>'+esc(b)+'</p></div>').join('')+'</div><h3 class="sub">'+t.difference.sectorsTitle+'</h3><ul class="pills">'+t.sectors.map(([,l])=>'<li>'+esc(l)+'</li>').join('')+'</ul>'));
 pages.push(page('families','<p class="eyebrow">DSIG Software Collection</p><h2>'+esc(t.pages.catalogue.h1)+'</h2><p class="lead">'+esc(t.pages.catalogue.lead)+'</p>'+(list.length?'':'<p class="note">'+esc(t.catalogue.pending)+'</p>')+'<div class="cols3 fam">'+publicSolutionFamilies.map(f=>'<div class="card">'+svg(needBySector[f.sector])+'<p class="chip">'+esc(sectorLabel[lang][f.sector])+'</p><h3>'+esc(f[lang].title)+'</h3><p>'+esc(f[lang].benefit)+'</p></div>').join('')+'</div>'));
 for(const p of list){
  const c=p[lang],status=availabilityLabels[records[p.slug].availability][lang],s=t.sheet;
  pages.push(page('product','<div class="ph">'+svg(needBySector[p.sector])+'<div><p class="eyebrow">'+esc(c.sector)+'</p><h2>'+esc(p.name)+'</h2></div></div><p class="lead">'+esc(c.value)+'</p><p class="status'+(records[p.slug].approved?'':' pending')+'">'+t.catalogue.status+' : '+esc(status)+'</p>'+
   '<div class="cols2"><div class="card"><h3>'+s.problems+'</h3><ul class="ticks">'+c.problems.slice(0,3).map(i=>'<li>'+esc(i)+'</li>').join('')+'</ul></div><div class="card"><h3>'+s.scope+'</h3><p class="fine">'+s.scopeNote+'</p><ul class="ticks">'+c.scope.slice(0,6).map(i=>'<li>'+esc(i)+'</li>').join('')+'</ul></div>'+
   '<div class="card"><h3>'+s.benefits+'</h3><p class="fine">'+s.benefitsNote+'</p><ul class="ticks">'+c.benefits.map(i=>'<li>'+esc(i)+'</li>').join('')+'</ul></div><div class="card"><h3>'+s.users+'</h3><ul class="ticks">'+c.users.map(i=>'<li>'+esc(i)+'</li>').join('')+'</ul></div></div>'+
   '<div class="card wide"><h3>'+s.hosting+'</h3><p>'+esc(c.hosting)+'</p><p class="fine">'+s.galleryNote+'</p></div><p class="more">'+link('mailto:'+approvedContact+'?subject='+encodeURIComponent(T('Présentation privée : ','Private presentation: ')+p.name),s.contact)+'</p>'));
 }
 pages.push(page('architecture','<p class="eyebrow">'+T('Architecture et technologies','Architecture and technology')+'</p><h2>'+T('Architecture et engagements technologiques','Architecture and technology commitments')+'</h2><p class="lead">'+esc(x.mission[2][1])+'</p><div class="cols2">'+domain(x.groups[1],5)+domain(x.groups[4],5)+'</div>'));
 pages.push(page('method','<p class="eyebrow">'+t.nav.method+'</p><h2>'+esc(x.methodTitle)+'</h2><ol class="steps">'+x.steps.map(([a,b],i)=>'<li><span>'+(i+1)+'</span><h3>'+esc(a)+'</h3><p>'+esc(b)+'</p></li>').join('')+'</ol><div class="card wide"><h3>'+esc(t.difference.items[2][1])+'</h3><p>'+esc(t.difference.items[2][2])+'</p></div>'));
 pages.push(page('contact','<p class="eyebrow">'+t.nav.contact+'</p><h2>'+esc(t.cta.title)+'</h2><p class="lead">'+esc(t.cta.lead)+'</p><div class="card wide contact"><p><strong>DataSphere Innovation Guinée</strong><br>DSIG-CONSULTING SARL<br>'+esc(t.footer.where)+'</p><p>'+link('mailto:'+approvedContact,approvedContact)+'<br>'+link(origin+'/'+(en?'en.html':''),'dsig-consulting.com')+'</p><p class="fine">'+esc(t.cta.note)+'</p></div><div class="qrs">'+(en?qr('site-en','Website')+qr('contact-en','Contact')+qr('catalogue-en','Business software'):qr('site-fr','Site')+qr('contact-fr','Contact')+qr('catalogue-fr','Logiciels métiers'))+'</div><p class="fine">'+T('Mentions légales et notice de confidentialité','Legal notice and privacy notice')+' : '+link(origin+(en?'/legal-en.html':'/mentions-legales.html'),en?'dsig-consulting.com/legal-en.html':'dsig-consulting.com/mentions-legales.html')+'</p><p class="fine">'+T('Les solutions présentées sont confirmées, avec leur disponibilité et leurs conditions, lors d’une présentation privée. Ce document ne contient ni prix, ni référence client, ni engagement de résultat.','The solutions presented are confirmed, with their availability and terms, during a private presentation. This document contains no price, no client reference and no commitment on results.')+'</p>'));
 const css=fs.readFileSync(new URL('./catalogue-pdf.css',import.meta.url),'utf8');
 return '<!doctype html><html lang="'+lang+'"><head><meta charset="utf-8"><title>DSIG Software Collection — '+T('Catalogue','Catalogue')+(mode==='internal'?' ('+draftNotice[lang]+')':'')+'</title><style>'+css+'</style></head><body class="'+(print?'print':'digital')+' '+mode+'">'+pages.join('')+'</body></html>';
}

if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const [outArg,modeArg='public',...flags]=process.argv.slice(2);
 if(!outArg||!['public','internal'].includes(modeArg)||flags.some(f=>f!=='--html-only'))throw Error('Usage: node scripts/build-catalogue-pdf.mjs OUTPUT_DIRECTORY [public|internal] [--html-only]');
 const out=path.resolve(outArg),site=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-catalogue-'));
 fs.mkdirSync(out,{recursive:true});
 build(path.join(site,'s'),approvedContact,{publishBlog:false,signature:true,design:true,collection:true});
 const dir=path.join(site,'s'),files=[];
 for(const lang of ['fr','en'])for(const print of [false,true]){
  const name='dsig-software-collection-'+lang+'-'+modeArg+'-'+(print?'impression':'numerique')+'.html';
  fs.writeFileSync(path.join(dir,name),catalogueHtml(dir,lang,{mode:modeArg,print}));files.push(name);
 }
 if(flags.includes('--html-only')){for(const f of files)fs.copyFileSync(path.join(dir,f),path.join(out,f));console.log('HTML written: '+files.length);}
 else{
  const {chromium}=createRequire(import.meta.url)('playwright');
  const browser=await chromium.launch(process.env.DSIG_CHROMIUM?{executablePath:process.env.DSIG_CHROMIUM}:{});
  for(const f of files){
   const page=await browser.newPage();await page.goto(pathToFileURL(path.join(dir,f)).href,{waitUntil:'networkidle'});
   await page.pdf({path:path.join(out,f.replace('.html','.pdf')),format:'A4',printBackground:true,preferCSSPageSize:true,tagged:true,outline:true});await page.close();
  }
  await browser.close();console.log('PDF written: '+files.length+' in '+out);
 }
 fs.rmSync(site,{recursive:true,force:true});
}
