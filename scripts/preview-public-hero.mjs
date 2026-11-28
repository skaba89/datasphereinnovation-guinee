import {previewHero} from './public-hero-preview.mjs';
const [root,processed,id,out,...extra]=process.argv.slice(2);
if(!root||!processed||!id||!out||extra.length)throw Error('Usage: node scripts/preview-public-hero.mjs PRIVATE_STORE PRIVATE_PROCESSED_DIR MEDIA_ID NEW_PREVIEW_DIR');
console.log(JSON.stringify(previewHero(root,processed,id,out),null,2));
