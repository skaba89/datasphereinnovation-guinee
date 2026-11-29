import assert from 'node:assert/strict';import fs from 'node:fs';import os from 'node:os';import path from 'node:path';import {createHash} from 'node:crypto';
import {verifyOfficialPhotoFile} from './public-cms-photo-integrity.mjs';
const root=fs.mkdtempSync(path.join(os.tmpdir(),'cms-photo-'));
try{
 const bytes=Buffer.from('89504e470d0a1a0a00000000','hex'),sha256=createHash('sha256').update(bytes).digest('hex'),input={media_id:'photo1',sha256,category:'team',alt:{fr:'Équipe',en:'Team'},credit:'DSIG',rights_reference:'À vérifier'};
 fs.writeFileSync(path.join(root,'photo1'),bytes,{mode:0o600});
 const result=verifyOfficialPhotoFile(root,input);assert.equal(result.format,'png');assert.equal(result.decode_verified,false);assert.equal(result.publication_authorized,false);
 assert.throws(()=>verifyOfficialPhotoFile(root,{...input,sha256:'0'.repeat(64)}));
 fs.symlinkSync(path.join(root,'photo1'),path.join(root,'photo2'));assert.throws(()=>verifyOfficialPhotoFile(root,{...input,media_id:'photo2'}));
 fs.chmodSync(path.join(root,'photo1'),0o644);assert.throws(()=>verifyOfficialPhotoFile(root,input));
}finally{fs.rmSync(root,{recursive:true,force:true});}
