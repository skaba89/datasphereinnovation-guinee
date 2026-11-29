import assert from 'node:assert/strict';
import fs from 'node:fs';import os from 'node:os';import path from 'node:path';
import {createMfaEnvelope} from './public-cms-mfa-envelope.mjs';
import {createMfaRegistry} from './public-cms-mfa-registry.mjs';
const root=fs.mkdtempSync(path.join(os.tmpdir(),'cms-mfa-registry-')),vault=createMfaEnvelope(Buffer.alloc(32,1),'v1'),secret=Buffer.alloc(20,2);
try{
 const registry=createMfaRegistry(root,vault);
 assert.equal(registry.lookup('alice'),null);registry.enroll('alice',secret);
 assert.deepEqual(createMfaRegistry(root,vault).lookup('alice'),secret);
 assert.throws(()=>registry.enroll('alice',Buffer.alloc(20,3)));
 const file=path.join(root,'alice.json');assert.equal(fs.statSync(file).mode&0o077,0);
 assert.ok(!fs.readFileSync(file,'utf8').includes(secret.toString('hex')));
 fs.copyFileSync(file,path.join(root,'bob.json'));assert.throws(()=>registry.lookup('bob'));
 fs.symlinkSync(file,path.join(root,'charlie.json'));assert.throws(()=>registry.lookup('charlie'));
 assert.throws(()=>registry.lookup('../escape'));
}finally{fs.rmSync(root,{recursive:true,force:true});}
