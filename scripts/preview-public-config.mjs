import {designByteLimit} from './public-editorial-contract.mjs';
import {previewConfig} from './public-design-config-preview.mjs';
import {readBounded} from './public-media-pipeline.mjs';
const [inventory,processed,config,out,...extra]=process.argv.slice(2);
if(!inventory||!processed||!config||!out||extra.length)throw Error('Usage: node scripts/preview-public-config.mjs PRIVATE_MEDIA_STORE PRIVATE_PROCESSED_ROOT CONFIG.json NEW_PREVIEW_DIR');
console.log(JSON.stringify(previewConfig(inventory,processed,JSON.parse(readBounded(config,designByteLimit).toString('utf8')),out),null,2));
