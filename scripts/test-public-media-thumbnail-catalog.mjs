import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {importProcessedMedia} from './public-media-pipeline.mjs';
import {exportThumbnailCatalog} from './public-media-thumbnail-catalog.mjs';
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-gallery-test-'));
try{
 const root=path.join(tmp,'store'),processed=path.join(tmp,'processed'),source=path.join(tmp,'source.png');
 fs.mkdirSync(processed);
 assert.equal(spawnSync('python3',['-c','from PIL import Image; import sys; Image.new("RGB",(64,48),"navy").save(sys.argv[1])',source]).status,0);
 const meta={id:'transport',kind:'sector',sourceUrl:'https://example.com/photo.png',rights:'licensed',altFr:'Camion',altEn:'Truck',sha256:createHash('sha256').update(fs.readFileSync(source)).digest('hex')};
 const out=path.join(processed,meta.id);
 importProcessedMedia(root,meta,source,out);
 const catalog=exportThumbnailCatalog(root,processed);
 assert.equal(catalog.publication_authorized,false);
 assert.equal(catalog.items.length,1);
 const thumbnail=catalog.items[0].thumbnail;
 assert.equal(thumbnail.width,64);
 assert.equal(thumbnail.height,48);
 assert.deepEqual(Buffer.from(thumbnail.base64,'base64'),fs.readFileSync(path.join(out,'thumbnail.webp')));
 fs.writeFileSync(path.join(out,'thumbnail.webp'),Buffer.alloc(32));
 assert.throws(()=>exportThumbnailCatalog(root,processed),/Invalid thumbnail/);
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Thumbnail catalog PASS');
