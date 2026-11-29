import assert from 'node:assert/strict';
import fs from 'node:fs';import os from 'node:os';import path from 'node:path';
import {createPrivateCmsAuthRuntime} from './public-cms-private-auth-runtime.mjs';
import {hashCmsPassword} from './public-cms-password.mjs';
import {createMfaEnvelope} from './public-cms-mfa-envelope.mjs';
import {createMfaRegistry} from './public-cms-mfa-registry.mjs';
const root=fs.mkdtempSync(path.join(os.tmpdir(),'cms-runtime-'));
try{
 const accountFile=path.join(root,'accounts.json'),registryRoot=path.join(root,'registry'),replayRoot=path.join(root,'replay');
 for(const p of [registryRoot,replayRoot])fs.mkdirSync(p,{mode:0o700});
 const password='qualification-only-password',password_hash=await hashCmsPassword(password),mfaKey=Buffer.alloc(32,1),csrfKey=Buffer.alloc(32,2),keyId='v1',origin='https://cms.example.test';
 fs.writeFileSync(accountFile,JSON.stringify([{id:'alice',role:'editor',active:true,password_hash}]),{mode:0o600});
 createMfaRegistry(registryRoot,createMfaEnvelope(mfaKey,keyId)).enroll('alice',Buffer.from('12345678901234567890'));
 const handle=await createPrivateCmsAuthRuntime({accountFile,registryRoot,replayRoot,mfaKey,keyId,csrfKey,origin,clock:()=>59000});
 const headers={origin,'content-type':'application/json'},login=otp=>handle({path:'/api/cms/login',method:'POST',headers,source:'trusted',body:JSON.stringify({id:'alice',password,...(otp?{otp}:{})})});
 assert.equal((await login()).status,401);assert.equal((await login('000000')).status,401);
 const result=await login('287082');assert.equal(result.status,200);assert.equal(result.body.publication_authorized,false);
 assert.equal((await login('287082')).status,401);
 const authHeaders={...headers,cookie:result.headers['Set-Cookie'].split(';')[0],'x-dsig-csrf':result.body.csrf};
 assert.equal((await handle({path:'/api/cms/session',method:'GET',headers:authHeaders})).status,200);
 assert.equal((await handle({path:'/api/cms/logout',method:'POST',headers:authHeaders,body:'{}'})).status,200);
 assert.equal((await handle({path:'/api/cms/session',method:'GET',headers:authHeaders})).status,401);
}finally{fs.rmSync(root,{recursive:true,force:true});}
