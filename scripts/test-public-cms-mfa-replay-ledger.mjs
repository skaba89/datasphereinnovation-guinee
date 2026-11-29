import assert from 'node:assert/strict';
import fs from 'node:fs';import os from 'node:os';import path from 'node:path';
import {reserveMfaCounter} from './public-cms-mfa-replay-ledger.mjs';
const root=fs.mkdtempSync(path.join(os.tmpdir(),'cms-replay-'));
try{
 assert.equal(reserveMfaCounter(root,'alice',10),true);
 assert.equal(reserveMfaCounter(root,'alice',10),false);
 assert.equal(reserveMfaCounter(root,'alice',9),false);
 assert.equal(reserveMfaCounter(root,'bob',10),true);
 assert.equal(reserveMfaCounter(root,'alice',11),true);
 assert.throws(()=>reserveMfaCounter(root,'../escape',12));
 fs.writeFileSync(path.join(root,'alice.lock'),'',{mode:0o600});
 assert.equal(reserveMfaCounter(root,'alice',12),false);
 fs.unlinkSync(path.join(root,'alice.lock'));
 fs.writeFileSync(path.join(root,'alice.counter'),'broken');
 assert.throws(()=>reserveMfaCounter(root,'alice',12));
}finally{fs.rmSync(root,{recursive:true,force:true});}
