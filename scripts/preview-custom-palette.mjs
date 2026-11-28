// Local draft export only. This command never publishes a theme.
import fs from 'node:fs';
import path from 'node:path';
import {build} from './build-public-site.mjs';
import {validateCustomPalette} from './public-palettes.mjs';
if(process.argv.length!==4)throw Error('Usage: node scripts/preview-custom-palette.mjs PALETTE.json NEW_DIRECTORY');
const file=path.resolve(process.argv[2]);
if(fs.statSync(file).size>4096)throw Error('Palette file too large');
const input=JSON.parse(fs.readFileSync(file,'utf8'));
const result=validateCustomPalette(input);
if(!result.valid){console.log(JSON.stringify(result,null,2));throw Error('Palette contrast checks failed');}
const out=path.resolve(process.argv[3]);
const count=build(out,'contact@dsig-consulting.com',{customPalette:result.colors});
console.log(JSON.stringify({...result,indexable_pages:count,human_review:'PENDING',mode:'LOCAL_DRAFT'},null,2));
