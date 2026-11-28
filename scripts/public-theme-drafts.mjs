// Standalone public theme draft records. No application database or publication access.
import {createHash} from 'node:crypto';
import {validateCustomPalette} from './public-palettes.mjs';

export function createThemeDraft(colors){
 const result=validateCustomPalette(colors);
 if(!result.valid)throw Error('Theme contrast checks failed');
 const payload={schema_version:1,colors:result.colors};
 const id=createHash('sha256').update(JSON.stringify(payload)).digest('hex');
 return Object.freeze({...payload,id,status:'DRAFT',publication_authorized:false});
}

export function verifyThemeDraft(record){
 if(!record||typeof record!=='object'||Array.isArray(record))throw Error('Invalid draft record');
 const keys=['schema_version','colors','id','status','publication_authorized'];
 if(Object.keys(record).length!==keys.length||!keys.every(k=>Object.hasOwn(record,k))||record.schema_version!==1||record.status!=='DRAFT'||record.publication_authorized!==false)throw Error('Invalid draft metadata');
 const expected=createThemeDraft(record.colors);
 if(record.id!==expected.id)throw Error('Draft integrity mismatch');
 return expected;
}
