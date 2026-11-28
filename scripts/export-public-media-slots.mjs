import fs from 'node:fs';
import {mediaSlots} from './public-media-slots.mjs';
const [out,...extra]=process.argv.slice(2);
if(!out||extra.length)throw Error('Usage: node scripts/export-public-media-slots.mjs NEW_REGISTRY.json');
fs.writeFileSync(out,JSON.stringify({schema_version:1,publication_authorized:false,slots:Object.entries(mediaSlots).map(([slot,v])=>({slot,kind:v.kind}))},null,2)+'\n',{flag:'wx',mode:0o600});
