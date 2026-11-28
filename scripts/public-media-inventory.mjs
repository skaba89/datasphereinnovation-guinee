// Public media draft inventory. No network, publication or application dependencies.
import {createHash} from 'node:crypto';
export const mediaKinds=Object.freeze(['photo','illustration','sector','hero','logo']);
export function validateMediaDraft(input){
 const keys=['id','kind','sourceUrl','rights','altFr','altEn','sha256'];
 if(!input||typeof input!=='object'||Array.isArray(input)||Object.keys(input).length!==keys.length||!keys.every(k=>Object.hasOwn(input,k)&&typeof input[k]==='string'))throw Error('Invalid media metadata');
 if(!/^[a-z0-9][a-z0-9-]{0,63}$/.test(input.id)||!mediaKinds.includes(input.kind))throw Error('Invalid media identity');
 const url=new URL(input.sourceUrl);
 if(url.protocol!=='https:'||url.username||url.password||input.sourceUrl.length>2048)throw Error('Invalid media provenance');
 if(!['owned','licensed','permission-granted','public-domain'].includes(input.rights))throw Error('Missing rights declaration');
 for(const key of ['altFr','altEn'])if(!input[key].trim()||input[key].length>250||/[\u0000-\u001f\u007f]/.test(input[key]))throw Error('Invalid bilingual alternative text');
 if(!/^[a-f0-9]{64}$/.test(input.sha256))throw Error('Invalid media checksum');
 return Object.freeze({...Object.fromEntries(keys.map(k=>[k,input[k]])),status:'DRAFT',rights_review:'PENDING',publication_authorized:false});
}
export function verifyMediaBytes(draft,bytes){
 if(!Buffer.isBuffer(bytes)||bytes.length<24||bytes.length>2*1024*1024)throw Error('Invalid media size');
 if(createHash('sha256').update(bytes).digest('hex')!==draft.sha256)throw Error('Media checksum mismatch');
 // Initial inventory recognizes PNG and WebP signatures; decoding is a separate mandatory gate.
 const png=bytes.subarray(0,8).toString('hex')==='89504e470d0a1a0a'&&bytes.toString('ascii',12,16)==='IHDR';
 const webp=bytes.toString('ascii',0,4)==='RIFF'&&bytes.toString('ascii',8,12)==='WEBP';
 if(!png&&!webp)throw Error('Unsupported media signature');
 return {format:png?'png':'webp',size:bytes.length,decode_review:'PENDING',publication_authorized:false};
}
