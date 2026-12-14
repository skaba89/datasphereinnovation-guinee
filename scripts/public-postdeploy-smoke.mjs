// Observations only: no admission, deployment, rollback or private REC access.
import {pathToFileURL} from 'node:url';
export const routes=Object.freeze([['/',200],['/api/contact',404],['/en.html',200],['/healthz',200],['/sitemap.xml',200],['/mentions-legales.html',200],['/confidentialite.html',200],['/legal-en.html',200],['/privacy-en.html',200],
 ['/blog.html',301,'/'],
 ['/blog-en.html',301,'/en.html'],
 ['/blog-data-engineering-guinee.html',301,'/expertise-data-engineering.html'],
 ['/blog-en-data-engineering-guinee.html',301,'/expertise-en-data-engineering.html'],
 ['/blog-ia-entreprises-afrique.html',301,'/expertise-intelligence-artificielle-data-science.html'],
 ['/blog-en-ia-entreprises-afrique.html',301,'/expertise-en-intelligence-artificielle-data-science.html'],
 ['/blog-cybersecurite-pme-guinee.html',301,'/expertise-cybersecurite-devsecops.html'],
 ['/blog-en-cybersecurite-pme-guinee.html',301,'/expertise-en-cybersecurite-devsecops.html'],
 ['/blog-transformation-digitale-guinee.html',301,'/expertise-transformation-digitale-strategie.html'],
 ['/blog-en-transformation-digitale-guinee.html',301,'/expertise-en-transformation-digitale-strategie.html']]);
// Headers set by deploy/public/Caddyfile: their absence means that an older image is still served.
export const securityHeaders=Object.freeze([['content-security-policy',"connect-src 'none'"],['permissions-policy','geolocation=()'],['cross-origin-opener-policy','same-origin'],['x-content-type-options','nosniff'],['x-frame-options','DENY']]);
export function inspectHome(headers,html){
 return [...securityHeaders.map(([name,value])=>({route:'/',check:name,pass:(headers.get(name)??'').includes(value)})),
  {route:'/',check:'home page without form',pass:html.includes('rel="canonical" href="https://dsig-consulting.com/"')&&!/<(?:form|input|textarea)\b/i.test(html)}];
}
export async function inspectPublic(request=fetch){
 const checks=[];
 for(const [route,expected,location] of routes){
  try{
   const response=await request('https://dsig-consulting.com'+route,{redirect:'manual',signal:AbortSignal.timeout(10000)});
   const status=response.status;
   const pass=status===expected&&(location===undefined||response.headers.get('location')===location);
   const home=route==='/'&&pass?inspectHome(response.headers,await response.text()):[];
   if(response.body&&!response.bodyUsed)await response.body.cancel();
   checks.push({route,expected,status,pass},...home);
  }catch{checks.push({route,expected,status:null,pass:false});}
 }
 return {scope:'public_https_observation',utc:new Date().toISOString(),status:checks.every(x=>x.pass)?'PASS':'FAIL',checks,revision_verified:false,production_authorized:false,deployment_executed:false};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const report=await inspectPublic();
 console.log(JSON.stringify(report,null,2));
 if(report.status!=='PASS')process.exitCode=1;
}
