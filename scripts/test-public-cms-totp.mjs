import assert from 'node:assert/strict';
import {createCmsTotpVerifier} from './public-cms-totp.mjs';
const secret=Buffer.from('12345678901234567890');let time=59000;
const verifier=createCmsTotpVerifier({clock:()=>time,maxActors:2});
assert.equal(verifier.verify('alice',secret,'287082'),true);
assert.equal(verifier.verify('alice',secret,'287082'),false);
assert.equal(verifier.verify('bob',secret,'287082'),true);
assert.equal(verifier.verify('charlie',secret,'287082'),false);
assert.equal(verifier.verify('alice',secret,'000000'),false);
time=1111111109000;
assert.equal(verifier.verify('alice',secret,'081804'),true);
assert.equal(verifier.verify('alice',secret,'081804'),false);
assert.equal(verifier.verify('alice',Buffer.alloc(5),'081804'),false);

import fs from 'node:fs';import os from 'node:os';import path from 'node:path';
import {reserveMfaCounter} from './public-cms-mfa-replay-ledger.mjs';
const root=fs.mkdtempSync(path.join(os.tmpdir(),'cms-totp-durable-'));
try{
 const make=()=>createCmsTotpVerifier({clock:()=>59000,reserveCounter:(actor,counter)=>reserveMfaCounter(root,actor,counter)});
 assert.equal(make().verify('alice',secret,'287082'),true);
 assert.equal(make().verify('alice',secret,'287082'),false);
 assert.equal(make().verify('bob',secret,'287082'),true);
 assert.equal(createCmsTotpVerifier({clock:()=>59000,reserveCounter:()=>false}).verify('alice',secret,'287082'),false);
}finally{fs.rmSync(root,{recursive:true,force:true});}
