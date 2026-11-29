import assert from 'node:assert/strict';
import fs from 'node:fs';import os from 'node:os';import path from 'node:path';import https from 'node:https';import net from 'node:net';
import {execFileSync} from 'node:child_process';
import {startPrivateCmsHttps} from './public-cms-loopback-https.mjs';
import {hashCmsPassword} from './public-cms-password.mjs';
import {createMfaEnvelope} from './public-cms-mfa-envelope.mjs';
import {createMfaRegistry} from './public-cms-mfa-registry.mjs';
const root=fs.mkdtempSync(path.join(os.tmpdir(),'cms-tls-'));
let server;
try{
 const probe=net.createServer();await new Promise((resolve,reject)=>{probe.once('error',reject);probe.listen(0,'127.0.0.1',resolve);});
 const port=probe.address().port;await new Promise(resolve=>probe.close(resolve));
 const origin='https://127.0.0.1:'+port,keyFile=path.join(root,'tls.key'),certFile=path.join(root,'tls.crt');
 execFileSync('openssl',['req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=127.0.0.1','-addext','subjectAltName=IP:127.0.0.1','-keyout',keyFile,'-out',certFile],{stdio:'ignore'});
 const cert=fs.readFileSync(certFile),key=fs.readFileSync(keyFile),accountFile=path.join(root,'accounts.json'),registryRoot=path.join(root,'registry'),replayRoot=path.join(root,'replay');
 for(const p of [registryRoot,replayRoot])fs.mkdirSync(p,{mode:0o700});
 const password='qualification-only-password',password_hash=await hashCmsPassword(password),mfaKey=Buffer.alloc(32,1),csrfKey=Buffer.alloc(32,2),keyId='v1';
 fs.writeFileSync(accountFile,JSON.stringify([{id:'alice',role:'editor',active:true,password_hash}]),{mode:0o600});
 createMfaRegistry(registryRoot,createMfaEnvelope(mfaKey,keyId)).enroll('alice',Buffer.from('12345678901234567890'));
 server=await startPrivateCmsHttps({tls:{key,cert},port,origin,enableLoginUi:true,accountFile,registryRoot,replayRoot,mfaKey,keyId,csrfKey,clock:()=>59000});
 assert.equal(server.address().address,'127.0.0.1');
 const page=await new Promise((resolve,reject)=>https.get(origin+'/cms/login',{ca:cert,agent:false},res=>{let body='';res.setEncoding('utf8');res.on('data',s=>body+=s);res.on('end',()=>resolve({body,headers:res.headers,status:res.statusCode}));}).on('error',reject));
 assert.equal(page.status,200);assert.match(page.body,/name="dsig-private-mfa" content="required"/);assert.match(page.headers['content-security-policy'],/frame-ancestors 'none'/);

 function call(route,method='GET',payload,headers={}){
 return new Promise((resolve,reject)=>{const body=payload===undefined?null:JSON.stringify(payload);
 const req=https.request(origin+route,{method,ca:cert,agent:false,headers:{...(body!==null?{'Content-Type':'application/json','Content-Length':Buffer.byteLength(body),Origin:origin}:{}),...headers}},res=>{let raw='';res.setEncoding('utf8');res.on('data',c=>raw+=c);res.on('end',()=>{try{resolve({status:res.statusCode,body:JSON.parse(raw),headers:res.headers});}catch(e){reject(e);}});});
 req.on('error',reject);req.setTimeout(15000,()=>req.destroy(Error('Timeout')));req.end(body);
 });}
 assert.equal((await call('/api/cms/session')).status,401);
 assert.equal((await call('/api/cms/login','POST',{id:'alice',password})).status,401);
 assert.equal((await call('/api/cms/login','POST',{id:'alice',password,otp:'287082'},{Origin:'https://evil.test'})).status,403);
 const login=await call('/api/cms/login','POST',{id:'alice',password,otp:'287082'});
 assert.equal(login.status,200);assert.equal(login.body.publication_authorized,false);
 const cookie=login.headers['set-cookie'][0];assert.match(cookie,/Secure/);assert.match(cookie,/HttpOnly/);
 const headers={Cookie:cookie.split(';')[0],'X-DSIG-CSRF':login.body.csrf};
 assert.equal((await call('/api/cms/session','GET',undefined,headers)).status,200);
 assert.equal((await call('/api/cms/login','POST',{id:'alice',password,otp:'287082'})).status,401);
 assert.equal((await call('/api/cms/logout','POST',{},headers)).status,200);
 assert.equal((await call('/api/cms/session','GET',undefined,headers)).status,401);
 assert.equal((await call('/api/cms/publish','POST',{},headers)).status,404);
}finally{if(server)await new Promise(resolve=>server.close(resolve));fs.rmSync(root,{recursive:true,force:true});}
