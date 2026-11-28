import fs from 'node:fs';
import {exportMediaCatalog} from './public-media-catalog.mjs';
const [root,out,...extra]=process.argv.slice(2);
if(!root||!out||extra.length)throw Error('Usage: node scripts/export-public-media-catalog.mjs PRIVATE_STORE NEW_CATALOG.json');
fs.writeFileSync(out,JSON.stringify(exportMediaCatalog(root),null,2)+'\n',{flag:'wx',mode:0o600});
