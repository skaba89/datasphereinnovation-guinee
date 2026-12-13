import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {gzipSync} from 'node:zlib';
import {build} from './build-public-site.mjs';
import {products,requireProducts} from './product-content.mjs';
import {productApprovals,requireProductApprovals,availabilityLabels} from './product-approvals.mjs';
import {sectors} from './sector-content.mjs';
import {tenderMatrix} from './tender-matrix.mjs';

const email='contact@dsig-consulting.com',origin='https://dsig-consulting.com';
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-catalogue-test-'));
const reader=dir=>name=>fs.readFileSync(path.join(dir,name),'utf8');
const productFile=/^(?:produits|products)(?:-|\.)/;
const esc=value=>value.replaceAll('&','&amp;').replaceAll('"','&quot;');
// Every internal link of an export must point to an exported file.
function assertLinks(dir){
 const read=reader(dir);
 for(const name of fs.readdirSync(dir).filter(n=>n.endsWith('.html')))for(const [,href] of read(name).matchAll(/\shref="([^"]+)"/g)){
  if(/^(?:mailto:|#)/.test(href)||(/^https:/.test(href)&&!href.startsWith(origin+'/')))continue;
  const target=href.replace(origin,'').split(/[?#]/)[0].replace(/^\//,'')||'index.html';
  assert(fs.existsSync(path.join(dir,target)),name+' broken link '+href);
 }
}
try{
 // Content contract.
 assert.equal(products.length,11);
 assert.equal(new Set(products.map(p=>p.name)).size,11);
 for(const product of products)for(const lang of ['fr','en']){
  assert(sectors.some(s=>s.slug===product.sector),product.slug);
  const copy=JSON.stringify(product[lang]);
  assert(!/\d\s?%|€|\$|\bGNF\b|\bEUR\b|\bUSD\b|https?:|www\.|certifié|certified|\bISO\b|garanti|guarantee|nos clients|our clients|leader|n°\s?1/i.test(copy),product.slug+' '+lang+' unsupported claim');
 }
 // Commercial names of 13 Dec 2026, without renaming any slug.
 assert.deepEqual(products.slice(0,5).map(p=>[p.slug,p.name]),[['gestion-scolaire-pro','Académie Guinéenne'],['kora-finance','Kora Finance'],['minefleet-360','MineFleet360'],['logistiq-360-africa','FretSignal'],['tender360-africa','DossierGO']]);
 const sheet=structuredClone(products);
 for(const mutate of [c=>{c[0].price='10';},c=>{c[0].fr.clients=['X'];},c=>{delete c[0].en.hosting;},c=>{c[0].en.scope.pop();},c=>{c[0].fr.value=' ';},c=>{c[1].slug=c[0].slug;},c=>{c[0].slug='../x';}]){
  const copy=structuredClone(sheet);mutate(copy);assert.throws(()=>requireProducts(copy));
 }

 // Approval gate: strict records.
 const slug='makitiplus',approval={approved:true,approver:'Fixture approver',date:'2026-01-15',availability:'unverified'};
 const withRecord=record=>({...productApprovals,[slug]:record});
 assert.equal(requireProductApprovals(withRecord(approval))[slug].approved,true);
 const invalid=[
  {approver:''},{approver:'  '},{approver:'TODO'},{approver:'à confirmer'},{approver:null},
  {date:''},{date:'2026-02-30'},{date:'15/01/2026'},{date:'2999-01-01'},{date:null},
  {approved:'true'},{approved:1},{approved:false},{availability:'live'},{availability:'toString'},{note:'extra'}
 ].map(patch=>({...approval,...patch}));
 invalid.push(null,[],{},{approved:true},{approved:false,approver:'',date:'',availability:'available'});
 for(const record of invalid){
  assert.throws(()=>requireProductApprovals(withRecord(record)),JSON.stringify(record));
  const refused=path.join(tmp,'refused');
  assert.throws(()=>build(refused,email,{productApprovals:withRecord(record)}));
  assert(!fs.existsSync(refused),'a refused approval must not leave an export');
 }
 for(const records of [null,[],{},{...productApprovals,unknown:approval}])assert.throws(()=>requireProductApprovals(records));
 assert.throws(()=>build(path.join(tmp,'refused'),email,{cataloguePreview:'true'}));

 // Standard export: no unapproved product page, name or link.
 const pending=Object.fromEntries(products.map(p=>[p.slug,{approved:false,approver:'',date:'',availability:'unverified'}]));
 const standard=path.join(tmp,'standard'),baseline=build(standard,email,{productApprovals:pending}),standardRead=reader(standard);
 assert(!fs.readdirSync(standard).some(n=>productFile.test(n)));
 assertLinks(standard);
 for(const name of fs.readdirSync(standard).filter(n=>/\.(?:html|xml|txt)$/.test(n))){
  const text=standardRead(name);
  assert(!/\/(?:produits|products)[.-]/.test(text),name+' dangling product link');
  for(const product of products)assert(!text.includes(product.name),name+' exposes '+product.name);
 }
 assert(standardRead('robots.txt').includes('Allow: /'));

 // Preview through the CLI: every sheet, noindex, banner, outside the sitemap.
 const script=fileURLToPath(new URL('./build-public-site.mjs',import.meta.url)),preview=path.join(tmp,'preview'),read=reader(preview);
 const log=execFileSync(process.execPath,[script,preview,email,'--catalogue-preview'],{encoding:'utf8'});
 assert(log.includes('Indexable public pages: '+baseline+'\n'));assert(log.includes('PREVIEW ONLY'));
 assert.throws(()=>execFileSync(process.execPath,[script,path.join(tmp,'unknown'),email,'--catalogue'],{stdio:'pipe'}));
 const files=fs.readdirSync(preview).filter(n=>productFile.test(n));
 assert.equal(files.length,2*(products.length+1));
 assert(!/\/(?:produits|products)[.-]/.test(read('sitemap.xml')));
 assert(read('robots.txt').includes('Disallow: /'));
 assertLinks(preview);
 const titles=new Set();
 for(const name of files){
  const html=read(name),en=name.startsWith('products'),route='/'+name,other='/'+name.replace(en?'products':'produits',en?'produits':'products');
  assert.equal(html.split('content="noindex,nofollow"').length,2,name);assert(!html.includes('index,follow,max'),name);
  assert(html.includes(en?'Internal preview, not published':'Aperçu interne, non publié'),name);
  assert(html.includes('rel="canonical" href="'+origin+route+'"'));
  assert(html.includes('hreflang="'+(en?'fr':'en')+'" href="'+origin+other+'"'));
  assert(html.includes('<a href="'+other+'" hreflang="'+(en?'fr':'en')+'">'),name+' language switch');
  for(const key of ['og:title','og:description','og:url','og:image'])assert(html.includes('property="'+key+'"'),name+' '+key);
  assert.equal([...html.matchAll(/<h1\b/g)].length,1);
  assert(!/<form|<iframe|<video|\/api\//.test(html));
  const title=(en?'en:':'fr:')+html.match(/<title>([^<]+)</)[1];assert(!titles.has(title),'duplicate title '+title);titles.add(title);
  const css=read(html.match(/href="\/(public-[a-f0-9]+\.css)"/)[1]);
  assert(gzipSync(css).length<=14*1024,name+' CSS budget');assert(gzipSync(html).length<=12*1024,name+' HTML budget');
  const json=html.match(/<script type="application\/ld\+json">([^<]+)</)[1],graph=JSON.parse(json)['@graph'];
  assert(!/"(?:Offer|offers|price|priceCurrency|availability|aggregateRating|review)"/i.test(json),name+' commercial structured data');
  const trail=graph.find(n=>n['@type']==='BreadcrumbList').itemListElement;
  assert.equal(trail.at(-1).item,origin+route);
  assert(html.includes('aria-current="page"'));
 }
 for(const lang of ['fr','en']){
  const en=lang==='en',prefix=en?'products':'produits',index=read(prefix+'.html'),saas=read(en?'offers-saas.html':'offres-saas.html');
  assert(saas.includes('href="/'+prefix+'.html"'));
  for(const product of products){
   const route='/'+prefix+'-'+product.slug+'.html',html=read(route.slice(1)),copy=product[lang];
   assert(index.includes('href="'+route+'"'));assert(saas.includes('href="'+route+'"'));
   for(const value of [copy.value,copy.hosting,...copy.users,...copy.problems,...copy.scope,...copy.benefits])assert(html.includes(esc(value)),route+' '+value);
   assert(html.includes('href="/'+(en?'sectors':'secteurs')+'-'+product.sector+'.html"'));
   assert(html.includes(en?'They are not a list of verified features.':'Ils ne constituent pas une liste de fonctionnalités vérifiées.'));
   assert(html.includes('mailto:'+email+'?subject='+encodeURIComponent(en?'Private presentation: ':'Présentation privée : ')));
   if(!productApprovals[product.slug].approved)assert(html.includes(availabilityLabels.unverified[lang]));
  }
 }

 // Internal observations and former names: preview only, and never as an availability statement.
 assert(read('produits-kora-finance.html').includes('class="product-observation"'));
 for(const name of fs.readdirSync(standard).filter(n=>n.endsWith('.html')))assert(!/product-observation|Constat technique/.test(standardRead(name)),name+' internal observation');
 for(const name of files)assert(!/Gestion Scolaire Pro|LogistiQ 360|Tender360/.test(read(name)),name+' former name');

 // One approved product: only its pages and the index are published, indexable and in the sitemap.
 const approved=path.join(tmp,'approved'),approvedRead=reader(approved);
 assert.equal(build(approved,email,{productApprovals:{...pending,[slug]:approval}}),baseline+4);
 assert.deepEqual(fs.readdirSync(approved).filter(n=>productFile.test(n)).sort(),['products-'+slug+'.html','products.html','produits-'+slug+'.html','produits.html']);
 assertLinks(approved);
 for(const name of ['produits.html','products.html','produits-'+slug+'.html','products-'+slug+'.html']){
  const html=approvedRead(name);
  assert(approvedRead('sitemap.xml').includes('<loc>'+origin+'/'+name+'</loc>'));
  assert(html.includes('content="index,follow,max-image-preview:large"'));assert(!html.includes('public-preview-banner"'));
  assert(!html.includes('product-observation'));
 }
 for(const name of fs.readdirSync(approved).filter(n=>n.endsWith('.html')))for(const product of products)if(product.slug!==slug)assert(!approvedRead(name).includes(product.name),name+' exposes '+product.name);

 // Tender page: five columns, fictional label, owners and gaps, in both languages.
 for(const [lang,name] of [['fr','expertise-appels-d-offres-marches.html'],['en','expertise-en-appels-d-offres-marches.html']]){
  const html=standardRead(name),matrix=tenderMatrix[lang],table=html.match(/<table [^>]*>[\s\S]*?<\/table>/)?.[0];
  assert(table,name+' missing matrix');
  assert.deepEqual([...table.matchAll(/<th scope="col">([^<]+)</g)].map(m=>m[1]),matrix.columns);
  assert.equal(matrix.columns.length,5);
  assert.equal([...table.matchAll(/<th scope="row">/g)].length,matrix.rows.length);
  assert.equal([...table.matchAll(/<td>[^<]+<\/td>/g)].length,matrix.rows.length*4);
  assert(html.includes('<h2><span id="tender-matrix-title">'+matrix.title+'</span></h2>'));assert.equal(html.split(matrix.cta).length,2);
  assert(html.includes('role="region" aria-labelledby="tender-matrix-title" tabindex="0"'));
  assert(html.includes(lang==='fr'?'entièrement fictif':'entirely fictional'));
  assert(reader(standard)(html.match(/href="\/(public-[a-f0-9]+\.css)"/)[1]).includes('.tender-matrix-scroll{max-width:100%;overflow-x:auto'));
  assert.equal(matrix.rows.length,tenderMatrix.fr.rows.length);
  for(const row of matrix.rows)assert.equal(row.length,6);
 }

 // The published image must never be built from a preview (checked from the repository only).
 const dockerfile=new URL('../Dockerfile.public',import.meta.url);
 if(fs.existsSync(dockerfile))assert(!fs.readFileSync(dockerfile,'utf8').includes('--catalogue-preview'));
 console.log('PASS: product catalogue, '+products.length+' sheets gated by named approval, preview noindex, fictional tender matrix');
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
