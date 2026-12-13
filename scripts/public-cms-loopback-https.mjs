import https from 'node:https';
import {readFileSync} from 'node:fs';
import {createPrivateCmsAuthRuntime} from './public-cms-private-auth-runtime.mjs';
import {WORKFLOW_ROUTES} from './public-cms-workflow-http.mjs';
const routes=new Set(['/api/cms/login','/api/cms/logout','/api/cms/session']);
export async function startPrivateCmsHttps({tls,port=0,enableLoginUi=false,...config}){
 const origin=new URL(config.origin);
 if(origin.protocol!=='https:'||origin.hostname!=='127.0.0.1'||origin.origin!==config.origin||!Number.isSafeInteger(port)||port<1||port>65535||Number(origin.port||443)!==port)throw Error('Explicit loopback HTTPS origin required');
 if(typeof enableLoginUi!=='boolean')throw Error('Invalid UI flag');
 const assets=new Map();
 if(enableLoginUi){
 for(const [url,file,type] of [['/cms/login','index.html','text/html; charset=utf-8'],['/cms/login.css','login.css','text/css; charset=utf-8'],['/cms/login.mjs','login.mjs','text/javascript; charset=utf-8']]){
 let content=readFileSync(new URL('../public-cms-login/'+file,import.meta.url),'utf8');
 if(file==='index.html'){if(!content.includes('</head>'))throw Error('Invalid login template');content=content.replace('</head>','<meta name="dsig-private-mfa" content="required"></head>');}
 if(file==='index.html'&&config.workflow)content=content.replace('<button id="logout"','<a class="open-studio" href="/cms/articles">Ouvrir l’atelier des articles</a>\n   <button id="logout"');
 assets.set(url,{content,type});
 }
 if(config.workflow)for(const [url,file,type] of [['/cms/articles','workspace.html','text/html; charset=utf-8'],['/cms/workspace.css','workspace.css','text/css; charset=utf-8'],['/cms/workspace.mjs','workspace.mjs','text/javascript; charset=utf-8']])assets.set(url,{content:readFileSync(new URL('../public-cms-articles/'+file,import.meta.url),'utf8'),type});
 }
 const handle=await createPrivateCmsAuthRuntime(config);
 const server=https.createServer({key:tls.key,cert:tls.cert,minVersion:'TLSv1.2',maxHeaderSize:8192,requestTimeout:10000,headersTimeout:5000},async(req,res)=>{
 const send=(status,body,headers={})=>{if(res.destroyed||res.writableEnded)return;res.writeHead(status,{'Content-Type':'application/json','Cache-Control':'no-store','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY',...headers});res.end(JSON.stringify(body));};
 try{
 if(req.headers.host!==origin.host){send(403,{error:'Access denied'});return;}
 if(assets.has(req.url)){
 if(req.method!=='GET'){send(405,{error:'Method denied'});return;}
 const asset=assets.get(req.url);
 res.writeHead(200,{'Content-Type':asset.type,'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','X-Robots-Tag':'noindex, nofollow','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'"});res.end(asset.content);return;
 }
 const articleRoute=config.articleRoot!=null&&(req.url==='/api/cms/articles'||/^\/api\/cms\/articles\/[a-f0-9]{64}$/.test(req.url)||Boolean(config.workflow)&&WORKFLOW_ROUTES.has(req.url));
 if(!routes.has(req.url)&&!articleRoute){send(404,{error:'Not found'});return;}
 if(!['GET','POST'].includes(req.method)){send(405,{error:'Method denied'});return;}
 const chunks=[];let size=0;
 for await(const chunk of req){size+=chunk.length;if(size>(articleRoute?128*1024:4096)){send(413,{error:'Invalid body'},{Connection:'close'});return;}chunks.push(chunk);}
 if(req.method==='GET'&&size){send(400,{error:'Invalid body'});return;}
 const result=await handle({path:req.url,method:req.method,headers:req.headers,body:Buffer.concat(chunks).toString('utf8'),source:req.socket.remoteAddress});
 send(result.status,result.body,result.headers);
 }catch{send(503,{error:'Service unavailable'});}
 });
 server.maxConnections=64;server.keepAliveTimeout=3000;
 await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(port,'127.0.0.1',()=>{server.removeListener('error',reject);resolve();});});
 return server;
}
