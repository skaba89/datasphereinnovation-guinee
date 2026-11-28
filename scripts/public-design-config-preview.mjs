// Local operator bridge from the atelier JSON to a real static preview.
import {createDesignDraft} from './public-design-draft.mjs';
import {createThemeDraft} from './public-theme-drafts.mjs';
import {listMedia} from './public-media-store.mjs';
import {previewDesign} from './public-design-preview.mjs';
export function previewConfig(inventory,processed,config,out){
 if(!config||typeof config!=='object'||Array.isArray(config)||Object.keys(config).length!==2||!Object.hasOwn(config,'colors')||!Object.hasOwn(config,'assignments'))throw Error('Expected colors and assignments');
 const draft=createDesignDraft(config.colors===null?null:createThemeDraft(config.colors),config.assignments,listMedia(inventory));
 return previewDesign(inventory,processed,draft,out);
}
