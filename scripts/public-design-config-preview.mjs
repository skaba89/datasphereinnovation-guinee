// Local operator bridge from the atelier JSON to a real static preview.
import {designFromConfig} from './public-design-config.mjs';
import {listMedia} from './public-media-store.mjs';
import {previewDesign} from './public-design-preview.mjs';
export function previewConfig(inventory,processed,config,out){
 return previewDesign(inventory,processed,designFromConfig(config,listMedia(inventory)),out);
}
