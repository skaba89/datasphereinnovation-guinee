import assert from 'node:assert/strict';
import {validateMediaAssignments,mediaSlots} from './public-media-slots.mjs';
const item={id:'hero-photo',kind:'hero',status:'DRAFT',rights_review:'PENDING',publication_authorized:false,sha256:'a'.repeat(64)};
const entry={slot:'home-hero',mediaId:item.id};
assert.deepEqual(validateMediaAssignments([entry],[item])[0].pages,['index.html','en.html']);
assert.equal(validateMediaAssignments([entry],[item])[0].publication_authorized,false);
assert.equal(mediaSlots['home-hero'].current,'digital-mockup.svg');
assert.deepEqual(validateMediaAssignments([],[]),[]);
for(const bad of [{...entry,slot:'../index.html'},{...entry,mediaId:'missing'},{...entry,publication_authorized:true}])assert.throws(()=>validateMediaAssignments([bad],[item]));
assert.throws(()=>validateMediaAssignments([entry,entry],[item]));
assert.throws(()=>validateMediaAssignments([entry],[{...item,kind:'logo'}]));
assert.throws(()=>validateMediaAssignments([entry],[{...item,publication_authorized:true}]));
console.log('Public media slot contract PASS');

const sectorEntries=Object.entries(mediaSlots).filter(([key])=>key.startsWith('sector-'));
assert.equal(sectorEntries.length,18);
assert.equal(new Set(sectorEntries.flatMap(([,slot])=>slot.pages)).size,36);
for(const [slot,config] of sectorEntries){
 const draft={...item,id:'sector-photo',kind:'sector'};
 const result=validateMediaAssignments([{slot,mediaId:draft.id}],[draft])[0];
 assert.deepEqual(result.pages,config.pages);
 assert.equal(result.publication_authorized,false);
 assert.throws(()=>validateMediaAssignments([{slot,mediaId:item.id}],[item]));
}
assert.throws(()=>validateMediaAssignments([{slot:'sector-unknown',mediaId:item.id}],[item]));
console.log('Sector media slots PASS');

const expertiseEntries=Object.entries(mediaSlots).filter(([key])=>key.startsWith('expertise-'));
assert.equal(expertiseEntries.length,29);
assert.equal(new Set(expertiseEntries.flatMap(([,slot])=>slot.pages)).size,58);
for(const [slot,config] of expertiseEntries){
 const draft={...item,id:'expertise-photo',kind:'photo'};
 const result=validateMediaAssignments([{slot,mediaId:draft.id}],[draft])[0];
 assert.deepEqual(result.pages,config.pages);
 assert.equal(result.publication_authorized,false);
 assert.throws(()=>validateMediaAssignments([{slot,mediaId:item.id}],[item]));
}
assert.throws(()=>validateMediaAssignments([{slot:'expertise-unknown',mediaId:item.id}],[item]));
console.log('Expertise media slots PASS');
