import fs from 'node:fs';
import {exportThumbnailCatalog} from './public-media-thumbnail-catalog.mjs';
const [root,processed,out,...extra]=process.argv.slice(2);
if(!root||!processed||!out||extra.length)throw Error('Usage: node scripts/export-public-media-thumbnails.mjs PRIVATE_STORE PRIVATE_PROCESSED_ROOT NEW_CATALOG.json');
fs.writeFileSync(out,JSON.stringify(exportThumbnailCatalog(root,processed)),{flag:'wx',mode:0o600});
