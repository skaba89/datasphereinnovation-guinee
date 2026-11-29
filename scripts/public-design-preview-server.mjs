import {posts} from './blog-content.mjs';
import {sectorEditorialSlugs} from './public-sector-editorial.mjs';
import {solutionEditorialSlugs} from './public-solution-editorial.mjs';
import {designByteLimit,editorialRoutes} from './public-editorial-contract.mjs';
// Separate local-only preview service. Never mount the repository or private inventory.
import {compareEditorialDrafts} from './public-editorial-comparison.mjs';
import {designFromConfig} from './public-design-config.mjs';
import {verifyDesignDraft} from './public-design-draft.mjs';
import {listMedia} from './public-media-store.mjs';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {randomBytes} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {previewConfig} from './public-design-config-preview.mjs';
const root=fileURLToPath(new URL('../',import.meta.url));
const assets=new Map([['/public-design-editor/comparison.mjs','public-design-editor/comparison.mjs'],['/public-design-editor/','public-design-editor/index.html'],['/public-design-editor/editor.css','public-design-editor/editor.css'],['/public-design-editor/editor.mjs','public-design-editor/editor.mjs'],['/scripts/public-palettes.mjs','scripts/public-palettes.mjs'],['/scripts/public-typography.mjs','scripts/public-typography.mjs'],['/scripts/public-spacing.mjs','scripts/public-spacing.mjs'],['/scripts/public-home-layout.mjs','scripts/public-home-layout.mjs'],['/scripts/public-navigation.mjs','scripts/public-navigation.mjs'],['/scripts/public-submenus.mjs','scripts/public-submenus.mjs']]);
const types={'.html':'text/html; charset=utf-8','.css':'text/css; charset=utf-8','.mjs':'text/javascript; charset=utf-8','.js':'text/javascript; charset=utf-8','.svg':'image/svg+xml','.webp':'image/webp','.png':'image/png','.woff2':'font/woff2','.woff':'font/woff','.ico':'image/x-icon','.txt':'text/plain; charset=utf-8'};
export function createPreviewServer(inventory,processed){
 const workspace=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-local-preview-'));
 const token=randomBytes(32).toString('hex');
 let active=null;
 const server=http.createServer(async(req,res)=>{
  res.setHeader('Cache-Control','no-store');res.setHeader('X-Content-Type-Options','nosniff');res.setHeader('Referrer-Policy','no-referrer');res.setHeader('X-Robots-Tag','noindex, nofollow');
  const host='127.0.0.1:'+server.address().port,origin='http://'+host;
  const json=(code,value)=>{res.writeHead(code,{'Content-Type':'application/json'});res.end(JSON.stringify(value));};
  try{
   if(req.headers.host!==host||!req.url.startsWith('/')||req.url.startsWith('//'))return json(403,{error:'Local access only'});
   const url=new URL(req.url,origin);
   if(req.method==='GET'&&url.pathname==='/api/editorial-catalogues')return json(200,{sectorEditorial:sectorEditorialSlugs,solutionEditorial:solutionEditorialSlugs,blogEditorial:posts.map(p=>({slug:p.slug,fr:p.fr.sections.length,en:p.en.sections.length})),publication_authorized:false});
   if(req.method==='GET'&&url.pathname==='/api/editorial-routes')return json(200,{routes:editorialRoutes,publication_authorized:false});
   if(req.method==='GET'&&url.pathname==='/api/preview-session')return json(200,{token});
   if(req.method==='POST'&&url.pathname==='/api/design-validate'){
    if(req.headers.origin!==origin||req.headers['x-dsig-preview-token']!==token||req.headers['content-type']!=='application/json')return json(403,{error:'Invalid local session'});
    const chunks=[];let size=0;
    for await(const chunk of req){size+=chunk.length;if(size>designByteLimit)return json(413,{error:'Configuration too large'});chunks.push(chunk);}
    const input=JSON.parse(Buffer.concat(chunks).toString('utf8')),items=listMedia(inventory);
    const draft=input?.schema_version===6?verifyDesignDraft(input,items):designFromConfig(input,items);
    if(draft.schema_version!==6)return json(400,{error:'Expected V6'});
    return json(200,draft);
   }
   if(req.method==='POST'&&url.pathname==='/api/editorial-comparison'){
    if(req.headers.origin!==origin||req.headers['x-dsig-preview-token']!==token||req.headers['content-type']!=='application/json')return json(403,{error:'Invalid local session'});
    const chunks=[];let size=0;
    for await(const chunk of req){size+=chunk.length;if(size>2*designByteLimit+1024)return json(413,{error:'Comparison too large'});chunks.push(chunk);}
    const input=JSON.parse(Buffer.concat(chunks).toString('utf8'));
    if(!input||Object.keys(input).length!==2||!Object.hasOwn(input,'before')||!Object.hasOwn(input,'after'))return json(400,{error:'Invalid comparison'});
    for(const draft of [input.before,input.after])if(Buffer.byteLength(JSON.stringify(draft))>designByteLimit)return json(413,{error:'Draft too large'});
    return json(200,compareEditorialDrafts(input.before,input.after,listMedia(inventory)));
   }
   if(req.method==='POST'&&url.pathname==='/api/preview'){
    if(req.headers.origin!==origin||req.headers['x-dsig-preview-token']!==token||req.headers['content-type']!=='application/json')return json(403,{error:'Invalid local session'});
    const chunks=[];let size=0;
    for await(const chunk of req){size+=chunk.length;if(size>designByteLimit){json(413,{error:'Configuration too large'});return;}chunks.push(chunk);}
    const output=path.join(workspace,randomBytes(16).toString('hex'));
    try{
     const report=previewConfig(inventory,processed,JSON.parse(Buffer.concat(chunks).toString('utf8')),output);
     const previous=active;active=output;if(previous)fs.rmSync(previous,{recursive:true,force:true});
     return json(200,{url:'/',design_id:report.design_id,publication_authorized:false});
    }catch{fs.rmSync(output,{recursive:true,force:true});return json(400,{error:'Configuration or media invalid'});}
   }
   if(req.method!=='GET')return json(405,{error:'Method not allowed'});
   let file;
   if(assets.has(url.pathname))file=path.join(root,assets.get(url.pathname));
   else if(active){
    const name=url.pathname==='/'?'index.html':url.pathname.slice(1);
    if(!/^[a-zA-Z0-9_-]+(?:\/[a-zA-Z0-9_-]+)*\.[a-zA-Z0-9]+$/.test(name)||!types[path.extname(name)])return json(404,{error:'Not found'});
    file=path.join(active,name);
   }else return json(404,{error:'Not found'});
   if(!fs.existsSync(file)||!fs.statSync(file).isFile())return json(404,{error:'Not found'});
   res.writeHead(200,{'Content-Type':types[path.extname(file)],'Content-Security-Policy':"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; form-action 'none'; base-uri 'none'"});
   res.end(fs.readFileSync(file));
  }catch{if(!res.headersSent)json(400,{error:'Invalid request'});else res.end();}
 });
 server.on('close',()=>fs.rmSync(workspace,{recursive:true,force:true}));
 return server;
}
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const [inventory,processed,...extra]=process.argv.slice(2);
 if(!inventory||!processed||extra.length)throw Error('Usage: node scripts/public-design-preview-server.mjs PRIVATE_MEDIA_STORE PRIVATE_PROCESSED_ROOT');
 const server=createPreviewServer(inventory,processed);
 server.listen(8516,'127.0.0.1',()=>console.log('http://127.0.0.1:8516/public-design-editor/'));
 for(const signal of ['SIGINT','SIGTERM'])process.once(signal,()=>server.close());
}
