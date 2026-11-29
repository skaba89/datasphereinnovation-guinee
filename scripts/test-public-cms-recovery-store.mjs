import assert from 'node:assert/strict';
import fs from 'node:fs';import os from 'node:os';import path from 'node:path';
import {createMfaRecoveryCodes} from './public-cms-mfa-recovery.mjs';
import {createCmsRecoveryStore} from './public-cms-recovery-store.mjs';
const root=fs.mkdtempSync(path.join(os.tmpdir(),'cms-recovery-store-'));
try{
 const recovery=createMfaRecoveryCodes(Buffer.alloc(32,3)),make=()=>createCmsRecoveryStore(root,recovery),codes=make().initialize('alice');
 assert.throws(()=>make().initialize('alice'));assert.equal(make().consume('bob',codes[0]),false);
 assert.equal(make().consume('alice',codes[0]),true);assert.equal(make().consume('alice',codes[0]),false);
 fs.writeFileSync(path.join(root,'alice.lock'),'',{mode:0o600});assert.equal(make().consume('alice',codes[1]),false);
 fs.unlinkSync(path.join(root,'alice.lock'));assert.equal(make().consume('alice',codes[1]),true);
 assert.equal(fs.statSync(path.join(root,'alice.json')).mode&0o077,0);
 assert.ok(!fs.readFileSync(path.join(root,'alice.json'),'utf8').includes(codes[2]));
}finally{fs.rmSync(root,{recursive:true,force:true});}
