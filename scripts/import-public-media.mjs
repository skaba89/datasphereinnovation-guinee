import {importProcessedMedia,readBounded} from './public-media-pipeline.mjs';
const [root,meta,source,output,...extra]=process.argv.slice(2);
if(!root||!meta||!source||!output||extra.length)throw Error('Usage: node scripts/import-public-media.mjs PRIVATE_STORE METADATA.json SOURCE NEW_PRIVATE_OUTPUT');
console.log(JSON.stringify(importProcessedMedia(root,JSON.parse(readBounded(meta,8192).toString('utf8')),source,output),null,2));
