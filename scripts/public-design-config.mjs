import {createDesignDraft} from './public-design-draft.mjs';
import {createThemeDraft} from './public-theme-drafts.mjs';
export function designFromConfig(config,items){
 if(!config||typeof config!=='object'||Array.isArray(config)||!Object.hasOwn(config,'colors')||!Object.hasOwn(config,'assignments')||Object.keys(config).some(k=>!['colors','assignments','typography','spacing','homeOrder','navigationOrder','submenuOrder','editorial'].includes(k)))throw Error('Invalid design configuration');
 return createDesignDraft(config.colors===null?null:createThemeDraft(config.colors),config.assignments,items,config.typography,config.spacing,config.homeOrder,config.navigationOrder,config.submenuOrder,config.editorial);
}
