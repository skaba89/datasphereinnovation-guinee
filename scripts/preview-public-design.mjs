import {designByteLimit} from './public-editorial-contract.mjs';
import {previewDesign} from './public-design-preview.mjs';
import {readBounded} from './public-media-pipeline.mjs';
const [root,processed,draft,out,...extra]=process.argv.slice(2);
if(!root||!processed||!draft||!out||extra.length)throw Error('Usage: node scripts/preview-public-design.mjs PRIVATE_STORE PRIVATE_PROCESSED_ROOT DESIGN.json NEW_PREVIEW_DIR');
console.log(JSON.stringify(previewDesign(root,processed,JSON.parse(readBounded(draft,designByteLimit).toString('utf8')),out),null,2));
