import assert from 'node:assert/strict';
import {palettes,defaultPalette,getPalette,paletteCss} from './public-palettes.mjs';
assert.equal(defaultPalette,'corporate');
assert.equal(getPalette().night,'#08182F');
for(const id of Object.keys(palettes)){
 const p=getPalette(id);
 assert.equal(Object.keys(p).length,5);
 assert(Object.values(p).every(v=>/^#[0-9A-F]{6}$/.test(v)));
 assert(Object.isFrozen(p));
 assert(paletteCss(id).startsWith(':root{'));
}
for(const id of ['__proto__','constructor','unknown','</style>',null,{}])assert.throws(()=>getPalette(id));
console.log('Public palette registry PASS');
