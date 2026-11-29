import assert from 'node:assert/strict';
import {createCmsCsrfProtection} from './public-cms-csrf.mjs';
const a='a'.repeat(64),b='b'.repeat(64),guard=createCmsCsrfProtection(Buffer.alloc(32,1));
const token=guard.issue(a);
assert.match(token,/^[a-f0-9]{64}$/);assert.equal(guard.verify(a,token),true);assert.equal(guard.verify(b,token),false);assert.equal(guard.verify(a,'bad'),false);assert.equal(createCmsCsrfProtection(Buffer.alloc(32,2)).verify(a,token),false);
assert.throws(()=>guard.issue('bad'));assert.throws(()=>createCmsCsrfProtection(Buffer.alloc(12)));
console.log('CMS CSRF PASS');
