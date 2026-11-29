import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {createCmsAccountRegistry,readCmsAccountRegistry} from './public-cms-account-registry.mjs';
const a={id:'alice',role:'editor',active:true,password_hash:'scrypt-v1$'+'a'.repeat(64)+'$'+'b'.repeat(64)};
const registry=createCmsAccountRegistry([a,{...a,id:'bob',active:false}]);
assert.equal(registry.count(),2);assert.equal(registry.lookup('bob').active,false);assert.equal(registry.lookup('missing'),null);
assert.throws(()=>createCmsAccountRegistry([a,a]));
for(const record of [{...a,role:'root'},{...a,password_hash:'plaintext'},{...a,extra:true},{...a,id:'../x'}])assert.throws(()=>createCmsAccountRegistry([record]));
const root=fs.mkdtempSync(path.join(os.tmpdir(),'cms-accounts-'));
try{const file=path.join(root,'accounts.json');fs.writeFileSync(file,JSON.stringify([a]),{mode:0o600});assert.equal(readCmsAccountRegistry(file).count(),1);fs.symlinkSync(file,path.join(root,'link'));assert.throws(()=>readCmsAccountRegistry(path.join(root,'link')));fs.chmodSync(file,0o644);assert.throws(()=>readCmsAccountRegistry(file));}finally{fs.rmSync(root,{recursive:true,force:true});}
console.log('CMS account registry PASS');
