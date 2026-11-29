import https from 'node:https';
import {createPrivateCmsAuthRuntime} from './public-cms-private-auth-runtime.mjs';
const routes=new Set(['/api/cms/login','/api/cms/logout','/api/cms/session']);
export async function startPrivateCmsHttps({tls,port=0,...config}){
 const origin=new URL(config.origin);
 if(origin.protocol!=='https:'||origin.hostname!=='127.0.0.1'||origin.origin!==config.origin||!Number.isSafeInteger(port)||port<1||port>65535||Number(origin.port||443)!==port)throw Error('Explicit loopback HTTPS origin required');
 const handle=await createPrivateCmsAuthRuntime(config);
 const server=https.createServer({key:tls.key,cert:tls.cert,minVersion:'TLSv1.2',maxHeaderSize:8192,requestTimeout:10000,headersTimeout:5000},async(req,res)=>{
 const send=(status,body,headers={})=>{if(res.destroyed||res.writableEnded)return;res.writeHead(status,{'Content-Type':'application/json','Cache-Control':'no-store','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY',...headers});res.end(JSON.stringify(body));};
 try{
 if(req.headers.host!==origin.host){send(403,{error:'Access denied'});return;}
 if(!routes.has(req.url)){send(404,{error:'Not found'});return;}
 if(!['GET','POST'].includes(req.method)){send(405,{error:'Method denied'});return;}
 const chunks=[];let size=0;
 for await(const chunk of req){size+=chunk.length;if(size>4096){send(413,{error:'Invalid body'},{Connection:'close'});return;}chunks.push(chunk);}
 if(req.method==='GET'&&size){send(400,{error:'Invalid body'});return;}
 const result=await handle({path:req.url,method:req.method,headers:req.headers,body:Buffer.concat(chunks).toString('utf8'),source:req.socket.remoteAddress});
 send(result.status,result.body,result.headers);
 }catch{send(503,{error:'Service unavailable'});}
 });
 server.maxConnections=64;server.keepAliveTimeout=3000;
 await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(port,'127.0.0.1',()=>{server.removeListener('error',reject);resolve();});});
 return server;
}
