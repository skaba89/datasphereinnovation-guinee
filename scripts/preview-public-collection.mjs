// V365 local preview of the DSIG Software Collection redesign. Never deployed: it serves a temporary export on 127.0.0.1.
// Usage: node scripts/preview-public-collection.mjs [final|a|b|c] [--catalogue-preview] [--port=8765] [--build-only=DIRECTORY]
// Variants: a Corporate Minimal, b Purple Premium, c African Tech Premium, final (combination proposed for approval).
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {build} from './build-public-site.mjs';
import {approvedContact} from './legal-content.mjs';
import {variants} from './public-collection.mjs';

const args=process.argv.slice(2),variant=args.find(a=>!a.startsWith('--'))??'final';
if(!variants.includes(variant))throw Error('Unknown variant: '+variant);
const only=args.find(a=>a.startsWith('--build-only='))?.slice(13),port=Number(args.find(a=>a.startsWith('--port='))?.slice(7)??8765);
const dir=only?path.resolve(only):fs.mkdtempSync(path.join(os.tmpdir(),'dsig-collection-preview-'));
const count=build(dir,approvedContact,{publishBlog:false,signature:true,design:true,collection:true,collectionVariant:variant,cataloguePreview:args.includes('--catalogue-preview')});
console.log('Variant '+variant+': '+count+' indexable pages in '+dir);
if(!only){
 const types={'.html':'text/html; charset=utf-8','.css':'text/css','.js':'text/javascript','.svg':'image/svg+xml','.webp':'image/webp','.png':'image/png','.woff2':'font/woff2','.txt':'text/plain; charset=utf-8','.xml':'application/xml'};
 http.createServer((req,res)=>{
  let route=decodeURIComponent(new URL(req.url,'http://x').pathname);if(route.endsWith('/'))route+='index.html';
  if(!path.extname(route)&&fs.existsSync(path.join(dir,route+'.html')))route+='.html';
  const file=path.join(dir,path.normalize(route));
  const found=file.startsWith(dir+path.sep)&&fs.existsSync(file)&&fs.statSync(file).isFile();
  res.writeHead(found?200:404,{'content-type':types[path.extname(found?file:'x.html')]??'application/octet-stream'});
  fs.createReadStream(found?file:path.join(dir,'404.html')).pipe(res);
 }).listen(port,'127.0.0.1',()=>console.log('Preview: http://127.0.0.1:'+port+'/ (Ctrl+C to stop)'));
}
