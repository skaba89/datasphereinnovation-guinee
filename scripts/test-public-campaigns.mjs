import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {build} from './build-public-site.mjs';
import {campaigns,campaignLink,campaignLinks,utmAllowlist} from './public-campaigns.mjs';
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-campaign-test-'));
try{
 // Same options as the publication image: campaign routes must exist there.
 const site=path.join(tmp,'site');build(site,'contact@dsig-consulting.com',{publishBlog:false});
 const sitemap=fs.readFileSync(path.join(site,'sitemap.xml'),'utf8');
 assert.deepEqual(campaigns.map(c=>c.campaign),[...utmAllowlist.campaign]);
 for(const lang of ['fr','en'])for(const item of campaignLinks(lang)){
  const url=new URL(item.url);
  assert.equal(url.origin,'https://dsig-consulting.com');
  assert.deepEqual([...url.searchParams],[['utm_source','linkedin'],['utm_medium','social'],['utm_campaign',item.campaign]]);
  assert(sitemap.includes('<loc>'+url.origin+url.pathname+'</loc>'),'campaign route not exported: '+url.pathname);
  const html=fs.readFileSync(path.join(site,url.pathname.slice(1)),'utf8');
  assert(html.includes('<html lang="'+lang+'"'));
  assert(html.includes('rel="canonical" href="'+url.origin+url.pathname+'"'));
  for(const key of ['og:title','og:description','og:image'])assert(html.includes('property="'+key+'"'));
  assert(item.title&&item.description);
 }
 const route='/offres-saas.html',campaign='solutions-metiers';
 assert(campaignLink(route,{campaign}).endsWith('utm_campaign=solutions-metiers'));
 for(const options of [undefined,{},{campaign:'autre'},{campaign,source:'facebook'},{campaign,medium:'cpc'},{campaign,source:''},{campaign:'toString'},{campaign:campaign+'&x=1'}])assert.throws(()=>campaignLink(route,options),/Unauthorised/);
 for(const other of ['/offres.html','/inconnu.html','//evil.example/','https://evil.example/',route+'?x=1'])assert.throws(()=>campaignLink(other,{campaign}),/Route/);
 assert.throws(()=>campaignLinks('de'));
 const script=fileURLToPath(new URL('./public-campaigns.mjs',import.meta.url));
 const output=execFileSync(process.execPath,[script,'en'],{encoding:'utf8'});
 for(const item of campaignLinks('en'))assert(output.includes(item.url+'\n'));
 assert.throws(()=>execFileSync(process.execPath,[script,'fr','extra'],{stdio:'pipe'}));
 // The links carry parameters, but the site itself stores and reads nothing.
 for(const name of fs.readdirSync(site).filter(n=>/\.(?:html|js)$/.test(n)))assert(!/document\.cookie|localStorage|sessionStorage|utm_|sendBeacon|googletagmanager|google-analytics|licdn|px\.ads/.test(fs.readFileSync(path.join(site,name),'utf8')),name+' tracking');
 console.log('PASS: '+campaigns.length+' LinkedIn campaigns, controlled UTM links to exported FR/EN routes, no tracker');
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
