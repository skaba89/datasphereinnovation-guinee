// V365 DSIG Software Collection: same addresses plus eight pages, five homepage sections, the product gate untouched,
// no third party, no form unless the legal gate passed (then on the contact pages only), every internal link resolves, design tokens meet WCAG AA contrast.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {gzipSync} from 'node:zlib';
import {build} from './build-public-site.mjs';
import {approvedContact,legalFields,legalReadiness} from './legal-content.mjs';
import {products} from './product-content.mjs';
import {productApprovals} from './product-approvals.mjs';
import {approvedFixture,fixtureApprover} from './product-approval-fixture.mjs';
import {contrastRatio} from './public-palettes.mjs';
import {collectionCss,collectionPages,variants,productActions} from './public-collection.mjs';
import {collectionText,movedAnchors,needBySector} from './public-collection-content.mjs';
import {publicSolutionFamilies} from './public-solution-families.mjs';
import {catalogueHtml,draftNotice,qrManifest} from './build-catalogue-pdf.mjs';

const root=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-collection-test-'));
const read=(dir,name)=>fs.readFileSync(path.join(dir,name),'utf8'),pages=dir=>fs.readdirSync(dir).filter(f=>f.endsWith('.html')).sort();
const locs=xml=>[...xml.matchAll(/<loc>https:\/\/dsig-consulting\.com([^<]+)<\/loc>/g)].map(m=>m[1]);
try{
 const options={publishBlog:false,signature:true,design:true};
 const before=path.join(root,'before'),after=path.join(root,'after');
 build(before,approvedContact,options);build(after,approvedContact,{...options,collection:true});
 // The option needs the premium design, and only known variants.
 assert.throws(()=>build(path.join(root,'r1'),approvedContact,{publishBlog:false,signature:true,collection:true}),/requires the website design/);
 assert.throws(()=>build(path.join(root,'r2'),approvedContact,{...options,collection:true,collectionVariant:'z'}),/requires the website design/);
 // Enabled by the owner (V365): the published build uses the collection, never with a preview, and the image holds its stylesheet.
 {const docker=read('.', 'Dockerfile.public'),builds=docker.split('\n').filter(l=>l.includes('build-public-site.mjs /public'));
  assert.equal(builds.filter(l=>l.includes('--collection')&&!l.includes('--form')).length,1,'the default published build enables the collection once');
  assert.equal(builds.filter(l=>l.includes('--collection')&&l.includes('--form')).length,1,'the form build (legal gate) uses the collection too');
  assert(builds.every(l=>l.includes('--collection')&&l.includes('--design')&&!l.includes('--catalogue-preview')),'every published build: collection and design, never a preview');
  assert(/^COPY [^\n]*scripts\/public-collection\.css/m.test(docker),'the image must copy the collection stylesheet');}

 // 1. Addresses: every page kept, eight new indexable pages, nothing else.
 const added=Object.values(collectionPages).flatMap(p=>[p.expertise,p.about,p.contact,p.catalogue]);
 assert.equal(added.length,8);
 assert.deepEqual(pages(after),[...pages(before),...added.map(p=>p.slice(1))].sort());
 assert.deepEqual(locs(read(after,'sitemap.xml')).sort(),[...locs(read(before,'sitemap.xml')),...added].sort());
 assert.equal(read(after,'robots.txt'),read(before,'robots.txt'));

 // 2. Product gate: no unapproved product anywhere in the public export.
 const unapproved=products.filter(p=>!productApprovals[p.slug].approved);
 const all=fs.readdirSync(after).filter(f=>/\.(html|xml|js|css|txt)$/.test(f)).map(f=>[f,read(after,f)]);
 assert(!pages(after).some(f=>/^(produits|products)/.test(f)),'no product sheet without approval');
 for(const p of unapproved)for(const [f,body] of all){
  assert(!body.includes('/produits-'+p.slug+'.html')&&!body.includes('/products-'+p.slug+'.html'),f+' links '+p.slug);
  assert(!body.includes('>'+p.name+'<')&&!body.includes(p[f.includes('en')?'en':'fr'].value),f+' shows '+p.name);
 }
 for(const lang of ['fr','en']){
  const cat=read(after,collectionPages[lang].catalogue.slice(1));
  assert(cat.includes(collectionText[lang].catalogue.pending),'catalogue explains why no product is listed');
  assert.equal((cat.match(/class="cx-card cx-solution"/g)??[]).length,publicSolutionFamilies.length);
  assert(!cat.includes('cx-product'));
 }

 // 3. Homepage: six sections in the expected order (the illustrative case follows the first screen), one h1, the brief's wording, no more than three solution cards.
 for(const lang of ['fr','en']){
  const html=read(after,lang==='fr'?'index.html':'en.html'),main=html.match(/<main id="main"[^>]*>([\s\S]*)<\/main>/)[1],t=collectionText[lang];
  assert.deepEqual([...main.matchAll(/<section\b[^>]*\bid="([^"]+)"/g)].map(m=>m[1]),['accueil','cas','services','logiciels','secteurs','contact']);
  assert.equal((main.match(/<section\b/g)??[]).length,6);
  // The case is labelled illustrative and carries no figure: no client, no measured result.
  const example=main.match(/<section class="cx-section cx-example" id="cas"[\s\S]*?<\/section>/)[0];
  assert(example.includes('<p class="cx-eyebrow">'+t.example.label+'</p>')&&/Exemple illustratif|Illustrative example/.test(example),lang+': case labelled illustrative');
  assert.equal((example.match(/<li class="cx-card">/g)??[]).length,3);
  assert(!/\d/.test(example.replace(/<[^>]+>/g,'')),lang+': no figure in the illustrative case');
  // The container test (ci.yml) checks the published home page keeps the mail-only contact marker.
  assert(main.includes('<section class="sig-contact sig-by-mail" id="contact"'),'home contact keeps the mail-only marker');
  assert(html.includes('<h1 id="hero-title">'+t.hero.title+'</h1>'));
  for(const text of [t.hero.eyebrow,t.hero.primary,t.hero.secondary,t.expertise.title,t.software.title,t.software.action,t.cta.title,t.cta.action])assert(html.includes(text),lang+': '+text);
  assert.equal((main.match(/class="cx-card cx-expertise"/g)??[]).length,4);
  assert((main.match(/class="cx-card cx-(?:solution|product)"/g)??[]).length<=3);
  assert(!/Ils nous font confiance|They trust us/i.test(html));
  assert(html.includes('<figure class="cx-hero-media cx-hero-art-box"><svg class="cx-hero-art"')&&!html.includes('photo-tableau-1600.webp'),'hero shows the brand illustration (V385)');assert(!/<figcaption/.test(html),'hero photograph carries no place caption');
  // Old anchors moved to dedicated pages keep a destination.
  for(const [id,page] of Object.entries(movedAnchors[lang]))assert(new RegExp('\\bid="'+id+'"').test(read(after,page.slice(1))),id+' moved to '+page);
 }

 // 4. Every page: the new header and footer, legal links, no third party, no form, links resolve.
 const files=new Set(fs.readdirSync(after,{recursive:true}).map(f=>'/'+f.split(path.sep).join('/'))),ids=new Map();
 for(const name of pages(after))ids.set('/'+name,new Set([...read(after,name).matchAll(/ id="([^"]+)"/g)].map(m=>m[1])));
 for(const name of pages(after)){
  const html=read(after,name),lang=html.match(/<html lang="(fr|en)"/)[1];
  assert.equal((html.match(/<header class="cx-top">/g)??[]).length,1,name+': header');
  assert.equal((html.match(/<footer class="cx-end">/g)??[]).length,1,name+': footer');
  assert(!/<header class="top">|<footer class="end">/.test(html),name+': old chrome left');
  assert.equal((html.match(/<h1[ >]/g)??[]).length,1,name+': one h1');
  const list=[...html.matchAll(/ id="([^"]+)"/g)].map(m=>m[1]);assert.equal(new Set(list).size,list.length,name+': duplicate id');
  assert(!/ style="|<style|<script>|javascript:/.test(html),name+': refused by the CSP');
  assert(!/<(?:form|textarea)\b/.test(html),name+': no form may be published');
  if(!added.includes('/'+name)||!/logiciels|software/.test(name))assert(!/<(?:input|select)\b/.test(html),name+': inputs only in the catalogue filters');
  assert(!/(?:src|href)="(?:https?:)?\/\/(?!dsig-consulting\.com)/.test(html.replace(/<main id="main" tabindex="-1" class="in credits"[\s\S]*?<\/main>/,'').replace(/<main class="policy"[\s\S]*?<\/main>/,'')),name+': third-party resource');
  assert(html.includes('href="/mentions-legales.html"')||html.includes('href="/legal-en.html"'),name+': legal notice link');
  assert(/<script defer src="\/public-collection\.js"><\/script>/.test(html));
  for(const [,href] of html.matchAll(/href="(\/[^"#?]*)(?:#([^"]*))?"/g)){
   const target=href==='/'?'/index.html':href;
   assert(files.has(target),name+': dead link '+href);
  }
  for(const [,href,frag] of html.matchAll(/href="(\/[^"#?]*)#([^"]+)"/g)){if(frag==='page')continue;const t=href==='/'?'/index.html':href;assert(ids.get(t)?.has(frag),name+': missing anchor '+href+'#'+frag);}
  for(const [,frag] of html.matchAll(/href="#([^"]+)"/g))assert(ids.get('/'+name).has(frag),name+': missing local anchor #'+frag);
  assert(!/accounts\.html|connexion\.html|admin\.html|rec\.dsig-consulting\.com/.test(html),name+': private interface exposed');
  if(added.includes('/'+name)){
   assert(html.includes('<link rel="canonical" href="https://dsig-consulting.com/'+name+'">'),name+': canonical');
   assert(/hreflang="fr"[\s\S]*hreflang="en"[\s\S]*hreflang="x-default"/.test(html),name+': hreflang');
   assert(html.includes('content="index,follow,max-image-preview:large"'),name+': indexable');
   JSON.parse(html.match(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/)[1]);
  }
  assert(gzipSync(html).length<=16*1024,name+' HTML budget');
  void lang;
 }
 // Fonts are self-hosted, licensed, and the stylesheet stays light for slow connections.
 for(const f of ['manrope.woff2','inter.woff2','manrope-licence.txt','inter-licence.txt','public-collection.js'])assert(files.has('/'+f),f);
 const sheet=pages(after).map(n=>read(after,n).match(/href="\/(public-[a-f0-9]{16}\.css)"/)[1]);
 assert.equal(new Set(sheet).size,1,'one stylesheet');
 assert(gzipSync(read(after,sheet[0])).length<=16*1024,'CSS gzip budget');
 assert(!/@import|url\((?:https?:)?\/\//.test(read(after,sheet[0])),'no remote CSS');

 // 5. Design tokens: AA contrast for text (4.5) and large text or UI (3).
 for(const [a,b,min,label] of [['#180B35','#FFFFFF',4.5,'night/white'],['#7025B5','#FFFFFF',4.5,'primary/white'],['#7025B5','#F6F4FA',4.5,'primary/surface'],['#5A5068','#FFFFFF',4.5,'muted/white'],['#5A5068','#F6F4FA',4.5,'muted/surface'],
  ['#A78BFA','#180B35',4.5,'lavender/night'],['#D9D0EC','#180B35',4.5,'cta text'],['#C9BEE0','#180B35',4.5,'cta note'],['#CFC6E2','#10072A',4.5,'footer'],['#FFFFFF','#5A1A96',4.5,'button hover'],['#5C3D00','#FFF6E5',4.5,'pending status'],['#7A1111','#FDECEC',4.5,'internal banner'],['#8A5300','#F8F4EC',4.5,'variant C eyebrow'],['#CFC6E0','#FFFFFF',1.4,'input border (with label)']])
  assert(contrastRatio(a,b)>=min,label+' '+contrastRatio(a,b).toFixed(2));
 for(const v of variants)assert(collectionCss(v).length>1000);
 assert(!collectionCss('final').includes('Corporate Minimal'));
 for(const f of publicSolutionFamilies)assert(needBySector[f.sector],f.sector);

 // 6. An approved product (test record only) appears on the homepage, in the catalogue and in the sitemap, with its sheet.
 const approved=structuredClone(productApprovals);approved['kora-finance']=approvedFixture('kora-finance');
 const withProduct=path.join(root,'product');build(withProduct,approvedContact,{...options,collection:true,productApprovals:approved,authorisedApprovers:[fixtureApprover]});
 const home=read(withProduct,'index.html');
 assert(home.includes('>Kora Finance<')&&home.includes('En recette privée'));
 assert.equal((home.match(/class="cx-card cx-(?:solution|product)"/g)??[]).length,1);
 assert(read(withProduct,'logiciels.html').includes('href="/produits-kora-finance.html"'));
 assert(locs(read(withProduct,'sitemap.xml')).includes('/produits-kora-finance.html'));
 const sheetHtml=read(withProduct,'produits-kora-finance.html');
 assert(sheetHtml.includes('Périmètre à présenter')&&sheetHtml.includes('Aucune capture d’écran')&&!sheetHtml.includes('class="ask"'));
 // V373: the call to action follows the status (private acceptance here); never a quote before availability.
 assert(sheetHtml.includes('Demander un accès à la recette privée')&&!sheetHtml.includes('Demander un devis')&&!sheetHtml.includes('Candidater au pilote'));
 for(const [availability,label] of [['authorised-pilot','Candidater au pilote'],['available','Demander un devis']]){
  const acts=productActions({name:'X'},availability,'fr');assert.equal(acts[0][0],label);
  assert(acts.every(([,href])=>href.startsWith('mailto:contact@dsig-consulting.com?subject=')));
 }
 assert.equal(productActions({name:'X'},'available','en')[1][0],'Book a meeting');
 assert.equal(productActions({name:'X'},'development','fr')[0][0],'Demander une présentation privée');
 for(const p of unapproved.filter(p=>p.slug!=='kora-finance'))assert(!fs.existsSync(path.join(withProduct,'produits-'+p.slug+'.html')));

 // V375: About page opens on a photograph taken in Guinea; the imagined example is no longer published anywhere.
 for(const name of ['a-propos.html','about.html']){const h=read(withProduct,name);assert(h.includes('<figure class="cx-page-media"><img src="/photo-route-1600.webp"'),name+' photo');assert(!h.includes('id="exemple"'),name+' example');}
 for(const name of fs.readdirSync(withProduct).filter(f=>f.endsWith('.html')))assert(!/V-012|Exemple fictif|Fictitious example/.test(read(withProduct,name)),'fictitious example on '+name);
 // The home page photograph is the Palais du Peuple, Conakry (V374, kept by the LinkedIn showcase brief), credited on the credits page.
 for(const name of ['index.html','en.html'])assert(/<figure class="cx-hero-media cx-hero-art-box"><svg class="cx-hero-art"/.test(read(withProduct,name)),name+' hero illustration');assert(read(withProduct,'en.html').includes('>Data platform<')&&read(withProduct,'index.html').includes('>Plateforme data<'),'illustration in the page language');
 // 7. The internal preview keeps every sheet out of the index.
 const preview=path.join(root,'preview');build(preview,approvedContact,{...options,collection:true,cataloguePreview:true});
 for(const name of ['logiciels.html','software.html','produits-minefleet-360.html'])assert(read(preview,name).includes('content="noindex,nofollow"'),name);
 assert(!locs(read(preview,'sitemap.xml')).some(u=>/produits|products|logiciels|software/.test(u)));
 assert(read(preview,'logiciels.html').includes(collectionText.fr.catalogue.internal));
 // 8. PDF catalogue, same sources: the public version lists approved products only; the internal one is marked on every page.
 for(const lang of ['fr','en'])for(const print of [false,true]){
  const pub=catalogueHtml(after,lang,{mode:'public',print}),internal=catalogueHtml(after,lang,{mode:'internal',print});
  for(const p of unapproved)assert(!pub.includes('>'+p.name+'<'),'public PDF shows '+p.name);
  assert(!pub.includes(draftNotice[lang]));
  const pagesCount=(internal.match(/<section class="page /g)??[]).length;
  assert.equal(pagesCount,9+products.length,'internal PDF: '+pagesCount+' pages');
  // V370: strategy and architecture pages, texts read from the published expertise pages; three verified QR codes.
  for(const cls of ['strategy','architecture'])assert(pub.includes('<section class="page '+cls+'"'),cls);
  assert.equal((pub.match(/<figure class="qr">/g)??[]).length,3);
  const sitemap=locs(read(after,'sitemap.xml'));
  for(const key of lang==='en'?['site-en','contact-en','catalogue-en']:['site-fr','contact-fr','catalogue-fr']){
   const m=qrManifest[key];assert(m.ok&&m.decoded===m.url&&pub.includes(m.url.replace('https://','')),key);
   assert(sitemap.includes(m.url.replace('https://dsig-consulting.com','')),key+' is a published page');
  }
  assert.equal((internal.match(new RegExp(draftNotice[lang],'g'))??[]).length,pagesCount+1,'draft mark on every page');
  assert(!/&amp;amp;|\bundefined\b|NaN/.test(pub+internal));
  assert(!/(?:src|href)="(?!https:\/\/dsig-consulting\.com|mailto:contact@dsig-consulting\.com|[a-z0-9-]+\.(?:webp|svg))/.test(pub+internal),'PDF links');
  for(const p of products)assert(internal.includes('>'+p.name+'<'));
 }
 const approvedPdf=catalogueHtml(after,'fr',{mode:'public',records:approved});
 assert(approvedPdf.includes('>Kora Finance<')&&!approvedPdf.includes('>MineFleet360<'));
 // 9. Contact form (V175) with the collection: refused while the real legal data is incomplete;
 //    with test-only validated data, rendered on the two contact pages only, the home pages keep the email contact.
 if(!legalReadiness().complete)assert.throws(()=>build(path.join(root,'form-refused'),approvedContact,{...options,collection:true,form:true}),/legal information is incomplete/);
 assert.throws(()=>build(path.join(root,'form-no-collection'),approvedContact,{...options,form:true,fields:legalFields.map(f=>({...f,value:'Valeur de recette '+f.id,confirmed:true,source:'Pièce de recette',validatedBy:'Validateur de recette'}))}),/no public contact form/);
 {
  const validated=legalFields.map(f=>({...f,value:'Valeur de recette '+f.id,confirmed:true,source:'Pièce de recette',validatedBy:'Validateur de recette'}));
  const withForm=path.join(root,'form');
  build(withForm,approvedContact,{...options,collection:true,form:true,fields:validated});
  assert.deepEqual(pages(withForm),pages(after),'same pages with the form');
  const formPages=pages(withForm).filter(name=>/<form\b|<textarea\b|public-contact\.js/.test(read(withForm,name)));
  assert.deepEqual(formPages,[collectionPages.en.contact.slice(1),collectionPages.fr.contact.slice(1)].sort(),'form on the contact pages only');
  for(const lang of ['fr','en']){
   const html=read(withForm,collectionPages[lang].contact.slice(1)),form=(html.match(/<form id="request"[\s\S]*?<\/form>/)??assert.fail(lang+': form'))[0];
   assert.equal((html.match(/<form\b/g)??[]).length,1);
   assert(html.includes('<section class="sig-contact cx-with-form" id="contact" aria-labelledby="contact-title">'));
   assert(form.includes('action="/api/contact"')&&form.includes('method="post"'));
   for(const name of ['nom','org','email','besoin','solution','message','consent','website'])assert(form.includes('name="'+name+'"'),lang+': '+name);
   assert(!/type="(?:file|tel)"|WhatsApp/i.test(form),lang+': no file or phone field');
   assert(form.includes('class="request-honeypot" aria-hidden="true"')&&/<button class="btn" type="submit" disabled>/.test(form));
   assert(form.includes('href="'+(lang==='en'?'/privacy-en.html':'/confidentialite.html')+'"'),lang+': privacy notice link');
   assert(html.includes('href="mailto:'+approvedContact+'"'),lang+': email fallback');
   assert(html.includes('<script defer src="/public-contact.js"></script>'));
   assert(!/ on[a-z]+=|style="|<script>/.test(html),lang+': CSP-safe page');
   // On a phone the form follows the page title: no second heading or introduction in between.
   assert(html.includes('<h1 id="contact-title">'+collectionText[lang].pages.contact.h1+'</h1>'),lang+': the page title names the form section');
   assert(/<\/section><div class="cx-moved cx-contact"><section class="sig-contact cx-with-form" id="contact" aria-labelledby="contact-title"><div class="cx-form"><form id="request"/.test(html),lang+': form right under the title');
   assert(!/<h2 id="contact-title">|sig-contact-text/.test(html),lang+': no repeated contact introduction');
   assert(/<select name="besoin" required><option value="">[^<]+<\/option>/.test(form),lang+': no request type preselected');
   assert(html.includes('<p>'+collectionText[lang].footer.where+'</p></div></section>'),lang+': location kept');
   const home=read(withForm,lang==='fr'?'index.html':'en.html');
   assert(!/<form\b|public-contact\.js/.test(home)&&home.includes('<section class="sig-contact sig-by-mail" id="contact"'),lang+': home keeps the email contact');
  }
  const script=read(withForm,'public-contact.js');
  assert(script.includes("fetch('/api/contact'")&&script.includes("credentials:'omit'")&&!/https?:\/\//.test(script));
  assert(read(withForm,'confidentialite.html').includes('Formulaire de contact')&&read(withForm,'privacy-en.html').includes('Contact form'));
  assert(!read(after,'confidentialite.html').includes('Formulaire de contact')&&!fs.existsSync(path.join(after,'public-contact.js')),'default build: no form, no script');
  // Offer pages open the form on the contact page with their request type (no form on the home page any more),
  // and keep the prefilled email as a fallback. Every link to the form anchor targets a page that has the form.
  const formLinks=pages(withForm).flatMap(n=>[...read(withForm,n).matchAll(/href="([^"#?]*)(?:\?[^"#]*)?#request"/g)].map(m=>m[1]));
  assert(formLinks.length>=12,'offer buttons lead to the form');
  for(const target of new Set(formLinks))assert(['/contact.html','/contact-us.html'].includes(target)&&read(withForm,target.slice(1)).includes('<form id="request"'),'no link to a missing form anchor: '+target);
  const regie=read(withForm,'offres-regie.html');
  assert(regie.includes('href="/contact.html?offre=regie&amp;demande=devis#request"')&&regie.includes('mailto:contact@dsig-consulting.com?subject=Demande%20de%20devis'),'offer: form with its request type, email kept');
 }
 console.log('Public collection design: '+pages(after).length+' pages, '+added.length+' new, product gate and links verified.');
}finally{fs.rmSync(root,{recursive:true,force:true});}
