import assert from 'node:assert/strict';
import fs from 'node:fs';import os from 'node:os';import path from 'node:path';
import {createMfaEnvelope} from './public-cms-mfa-envelope.mjs';
import {createMfaRegistry} from './public-cms-mfa-registry.mjs';
import {createPersistentCmsMfa} from './public-cms-mfa-composed.mjs';
const root=fs.mkdtempSync(path.join(os.tmpdir(),'cms-mfa-composed-'));
try{
 const registryRoot=path.join(root,'registry'),replayRoot=path.join(root,'replay');for(const p of [registryRoot,replayRoot])fs.mkdirSync(p,{mode:0o700});
 const key=Buffer.alloc(32,7),keyId='v1',secret=Buffer.from('12345678901234567890');
 createMfaRegistry(registryRoot,createMfaEnvelope(key,keyId)).enroll('alice',secret);
 const make=()=>createPersistentCmsMfa({registryRoot,replayRoot,key,keyId,clock:()=>59000});
 assert.equal(make().verify('missing','287082'),false);assert.equal(make().verify('alice','000000'),false);
 assert.equal(make().verify('alice','287082'),true);assert.equal(make().verify('alice','287082'),false);
 assert.throws(()=>createPersistentCmsMfa({registryRoot,replayRoot:registryRoot,key,keyId}));
}finally{fs.rmSync(root,{recursive:true,force:true});}
