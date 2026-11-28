import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {saveMedia,listMedia} from './public-media-store.mjs';
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-media-store-'));
try{
 const root=path.join(tmp,'private'),source=path.join(tmp,'source.png');
 const bytes=Buffer.alloc(33);Buffer.from('89504e470d0a1a0a','hex').copy(bytes);bytes.write('IHDR',12);fs.writeFileSync(source,bytes);
 const input={id:'transport',kind:'sector',sourceUrl:'https://example.com/photo.png',rights:'licensed',altFr:'Camion',altEn:'Truck',sha256:createHash('sha256').update(bytes).digest('hex')};
 const saved=saveMedia(root,input,source);
 assert.deepEqual(listMedia(root),[saved]);assert.equal(saved.publication_authorized,false);
 assert.throws(()=>saveMedia(root,input,source),/identifier/);
 assert.throws(()=>saveMedia(root,{...input,id:'another'},source),/Duplicate/);
 assert.equal(listMedia(root).length,1);
 fs.writeFileSync(path.join(root,'transport','source.bin'),Buffer.alloc(33));
 assert.throws(()=>listMedia(root),/checksum/);
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Public media draft store PASS');
