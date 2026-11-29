import assert from 'node:assert/strict';
import {hasCmsPermission,requireCmsPermission,cmsPermissions} from './public-cms-permissions.mjs';
assert.equal(hasCmsPermission('editor','draft:edit'),true);
assert.equal(hasCmsPermission('viewer','draft:edit'),false);
assert.equal(hasCmsPermission('editor','draft:review'),false);
assert.equal(hasCmsPermission('reviewer','draft:submit'),false);
assert.equal(hasCmsPermission('administrator','audit:read'),true);
for(const role of ['viewer','editor','reviewer','administrator','__proto__','constructor',null]){
 assert.equal(hasCmsPermission(role,'publish'),false);
 assert.equal(hasCmsPermission(role,'unknown'),false);
 assert.throws(()=>requireCmsPermission(role,'publish'));
}
const copy=cmsPermissions('viewer');copy.push('publish');assert.equal(hasCmsPermission('viewer','publish'),false);
assert.deepEqual(cmsPermissions('unknown'),[]);
console.log('CMS permissions PASS');
