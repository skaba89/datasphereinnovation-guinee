import assert from 'node:assert/strict';
import {requireOfficialPhotoDraft} from './public-cms-official-photo.mjs';
const input={media_id:'photo-team-1',sha256:'a'.repeat(64),category:'team',alt:{fr:'Équipe DSIG',en:'DSIG team'},credit:'Photographe autorisé',rights_reference:'Consentement interne à vérifier'};
const draft=requireOfficialPhotoDraft(input);assert.equal(draft.rights_status,'PENDING_REVIEW');assert.equal(draft.publication_authorized,false);assert.deepEqual(draft.alt,input.alt);
for(const invalid of [{...input,media_id:'../x'},{...input,sha256:'bad'},{...input,category:'unknown'},{...input,alt:{fr:'Photo'}},{...input,credit:'<script>'},{...input,rights_reference:''},{...input,publication_authorized:true},{...input,rights_status:'APPROVED'}])assert.throws(()=>requireOfficialPhotoDraft(invalid));
