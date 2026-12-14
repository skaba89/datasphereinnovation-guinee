// Private preview of the V360 redesign: node scripts/preview-public-signature.mjs [--port 8096]
// Loopback only. Sending is SIMULATED: nothing is stored, logged, emailed or passed to a CRM, and only
// reserved test addresses (example.com, .test, .invalid…) are accepted. Files are deleted on exit.
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {randomBytes} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {build} from './build-public-site.mjs';
import {approvedContact} from './legal-content.mjs';
import {publicCaddyfile} from './public-caddyfile.mjs';
import {applySignature,limits} from './public-signature.mjs';

const bannerText={fr:'Aperçu privé : envoi simulé, données fictives uniquement (adresse en @example.com). Le site en ligne n’a pas de formulaire.',en:'Private preview: simulated sending, fictitious data only (@example.com address). The live website has no form.'};
export function buildPreview(out){
 build(out,approvedContact,{publishBlog:false});
 const changed=applySignature(out,{form:true});
 for(const name of fs.readdirSync(out).filter(f=>f.endsWith('.html'))){
  const file=path.join(out,name),html=fs.readFileSync(file,'utf8'),lang=html.match(/<html lang="(fr|en)"/)[1];
  const marked=html.replace('content="index,follow,max-image-preview:large"','content="noindex,nofollow"').replace('</body>','<p class="preview-note" role="note">'+bannerText[lang]+'</p></body>').replace('</head>','<link rel="stylesheet" href="/preview-note.css"></head>');
  if(!marked.includes('noindex,nofollow')||!marked.includes('preview-note"'))throw Error('Unmarked preview page: '+name);
  fs.writeFileSync(file,marked);
 }
 fs.writeFileSync(path.join(out,'preview-note.css'),'.preview-note{margin:0;padding:10px 20px;background:#FFF1C9;color:#3A2A00;font-size:14px;text-align:center}\n');
 fs.writeFileSync(path.join(out,'robots.txt'),'User-agent: *\nDisallow: /\n');
 return changed;
}
const fictitious=/^[^\s@]+@(?:[a-z0-9-]+\.)*(?:example\.(?:com|org|net)|example|test|invalid)$/i;
// Simulated service. panne@example.com and limite@example.com rehearse an outage and the rate limit.
export function simulate(text){
 let data;try{data=JSON.parse(text);}catch{data=null;}
 const en=data?.language==='en',bad=error=>({status:400,body:{error}});
 if(!data||typeof data!=='object'||Object.entries(limits).some(([k,max])=>typeof data[k]!=='string'||!data[k].trim()||data[k].length>max)||data.website)return bad(en?'Please check the four fields.':'Vérifiez les quatre champs.');
 if(!fictitious.test(data.email))return bad(en?'Preview: use a fictitious address such as name@example.com.':'Aperçu : utilisez une adresse fictive, par exemple nom@example.com.');
 if(/^panne@/i.test(data.email))return {status:503,body:{}};
 if(/^limite@/i.test(data.email))return {status:429,body:{error:'rate'}};
 const id='APERCU-'+randomBytes(4).toString('hex').toUpperCase();
 return {status:201,body:{id,simulated:true,message:en?'Simulation complete, reference '+id+'. No message was sent or stored.':'Simulation réussie, référence '+id+'. Aucun message n’a été envoyé ni conservé.'}};
}
const types={'.html':'text/html; charset=utf-8','.css':'text/css; charset=utf-8','.js':'text/javascript; charset=utf-8','.svg':'image/svg+xml','.woff':'font/woff','.webp':'image/webp','.png':'image/png','.xml':'text/xml; charset=utf-8','.txt':'text/plain; charset=utf-8'};
export function serve(root,{port=0,delay=600}={}){
 const csp=publicCaddyfile(fs.readFileSync(new URL('../deploy/public/Caddyfile',import.meta.url),'utf8'),'enabled').match(/Content-Security-Policy "([^"]+)"/)[1];
 const stats={accepted:0,requests:0};
 const server=http.createServer((req,res)=>{
  const headers={'Content-Security-Policy':csp,'X-Robots-Tag':'noindex','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'};
  const reply=(status,type,body)=>{res.writeHead(status,{...headers,'Content-Type':type});res.end(body);};
  const url=new URL(req.url,'http://127.0.0.1');
  if(url.pathname==='/api/contact'&&req.method==='POST'){
   let text='';req.setEncoding('utf8');
   req.on('data',chunk=>{text+=chunk;if(text.length>16384)req.destroy();});
   req.on('end',()=>{stats.requests++;const {status,body}=simulate(text);if(status===201)stats.accepted++;setTimeout(()=>reply(status,'application/json',JSON.stringify(body)),delay);});
   return;
  }
  let name;try{name=decodeURIComponent(url.pathname);}catch{return reply(400,'text/plain','Bad request');}
  const file=path.join(root,name==='/'?'index.html':name);
  if(!['GET','HEAD'].includes(req.method)||!file.startsWith(root+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile()){
   // Same proposal as deploy/public/Caddyfile: an address without .html leads to its canonical page.
   if(/^\/[a-z0-9-]+$/.test(name)&&fs.existsSync(file+'.html')){res.writeHead(301,{...headers,Location:name+'.html'+url.search});return res.end();}
   return reply(404,'text/plain','Not found');
  }
  reply(200,types[path.extname(file)]??'application/octet-stream',fs.readFileSync(file));
 });
 return new Promise((resolve,reject)=>{server.on('error',reject);server.listen(port,'127.0.0.1',()=>resolve({server,stats,url:'http://127.0.0.1:'+server.address().port+'/'}));});
}
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const args=process.argv.slice(2),port=args.length===0?8096:args.length===2&&args[0]==='--port'?Number(args[1]):NaN;
 if(!Number.isInteger(port)||port<0||port>65535)throw Error('Usage: node scripts/preview-public-signature.mjs [--port 8096]');
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-signature-')),clean=()=>fs.rmSync(tmp,{recursive:true,force:true});
 process.on('exit',clean);for(const signal of ['SIGINT','SIGTERM','SIGHUP'])process.on(signal,()=>process.exit(0));
 const root=path.join(tmp,'site');buildPreview(root);
 const {url}=await serve(root,{port});
 console.log('Aperçu privé : '+url+'  (Ctrl+C pour arrêter et tout effacer)\nEnvoi simulé. Adresses de test : nom@example.com (confirmation), panne@example.com (échec), limite@example.com (trop de demandes).');
}
