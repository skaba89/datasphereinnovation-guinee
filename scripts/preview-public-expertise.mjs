import {previewExpertise} from './public-expertise-preview.mjs';
import {readBounded} from './public-media-pipeline.mjs';
const [root,processed,assignments,out,...extra]=process.argv.slice(2);
if(!root||!processed||!assignments||!out||extra.length)throw Error('Usage: node scripts/preview-public-expertise.mjs PRIVATE_STORE PRIVATE_PROCESSED_ROOT ASSIGNMENTS.json NEW_PREVIEW_DIR');
console.log(JSON.stringify(previewExpertise(root,processed,JSON.parse(readBounded(assignments,8192).toString('utf8')),out),null,2));
