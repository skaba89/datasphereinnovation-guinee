// Immutable local design manifest: no publication authority.
import {createHash} from 'node:crypto';
import {requireEditorial} from './public-editorial-contract.mjs';
import {verifyThemeDraft} from './public-theme-drafts.mjs';
import {validateMediaAssignments} from './public-media-slots.mjs';
import {defaultNavigationOrder,requireNavigationOrder} from './public-navigation.mjs';
import {defaultSubmenuOrder,requireSubmenuOrder} from './public-submenus.mjs';
import {defaultHomeOrder,requireHomeOrder} from './public-home-layout.mjs';
import {requireSpacing} from './public-spacing.mjs';
import {defaultTypography,requireTypography} from './public-typography.mjs';
export function createDesignDraft(theme,assignments,items,typography=undefined,spacing=undefined,homeOrder=undefined,navigationOrder=undefined,submenuOrder=undefined,editorial=undefined){
 const v6=editorial!==undefined;
 const v5=navigationOrder!==undefined||submenuOrder!==undefined||v6;
 const verifiedTheme=theme===null?null:verifyThemeDraft(theme);
 const media=validateMediaAssignments(assignments,items).map(a=>Object.freeze({slot:a.slot,mediaId:a.mediaId,source_sha256:a.source_sha256})).sort((a,b)=>a.slot<b.slot?-1:a.slot>b.slot?1:0);
 const payload={schema_version:1,theme:verifiedTheme,media:Object.freeze(media)};
 if(typography!==undefined){payload.schema_version=2;payload.typography=requireTypography(typography);}
 if(spacing!==undefined&&!((homeOrder!==undefined||v5)&&spacing===null)){payload.schema_version=3;payload.typography=requireTypography(typography??defaultTypography);payload.spacing=requireSpacing(spacing);}
 if(homeOrder!==undefined){payload.schema_version=4;payload.typography=requireTypography(typography??defaultTypography);payload.spacing=spacing===undefined||spacing===null?null:requireSpacing(spacing);payload.homeOrder=requireHomeOrder(homeOrder);}
 if(v5){payload.schema_version=5;payload.typography=requireTypography(typography??defaultTypography);payload.spacing=spacing===undefined||spacing===null?null:requireSpacing(spacing);payload.homeOrder=requireHomeOrder(homeOrder===undefined?defaultHomeOrder:homeOrder);payload.navigationOrder=requireNavigationOrder(navigationOrder===undefined?defaultNavigationOrder:navigationOrder);payload.submenuOrder=requireSubmenuOrder(submenuOrder===undefined?defaultSubmenuOrder:submenuOrder);}
 if(v6){payload.schema_version=6;payload.editorial=requireEditorial(editorial);}
 const id=createHash('sha256').update(JSON.stringify(payload)).digest('hex');
 return Object.freeze({...payload,id,status:'DRAFT',publication_authorized:false});
}
export function verifyDesignDraft(record,items){
 const keys=['schema_version','theme','media','id','status','publication_authorized'];
 if([2,3,4,5,6].includes(record?.schema_version))keys.push('typography');
 if([3,4,5,6].includes(record?.schema_version))keys.push('spacing');
 if([4,5,6].includes(record?.schema_version))keys.push('homeOrder');
 if(record?.schema_version>=5)keys.push('navigationOrder','submenuOrder');
 if(record?.schema_version===6)keys.push('editorial');
 if(!record||typeof record!=='object'||Array.isArray(record)||Object.keys(record).length!==keys.length||!keys.every(k=>Object.hasOwn(record,k))||![1,2,3,4,5,6].includes(record.schema_version)||record.status!=='DRAFT'||record.publication_authorized!==false||!Array.isArray(record.media))throw Error('Invalid design draft');
 const expected=createDesignDraft(record.theme,record.media.map(m=>{
  if(!m||typeof m!=='object'||Object.keys(m).length!==3||!Object.hasOwn(m,'slot')||!Object.hasOwn(m,'mediaId')||!Object.hasOwn(m,'source_sha256'))throw Error('Invalid design media record');
  return {slot:m.slot,mediaId:m.mediaId};
 }),items,record.schema_version>=2?record.typography:undefined,record.schema_version>=3?record.spacing:undefined,record.schema_version>=4?record.homeOrder:undefined,record.schema_version>=5?record.navigationOrder:undefined,record.schema_version>=5?record.submenuOrder:undefined,record.schema_version===6?record.editorial:undefined);
 if(record.schema_version!==expected.schema_version||record.id!==expected.id||JSON.stringify(record.media)!==JSON.stringify(expected.media))throw Error('Design draft integrity mismatch');
 return expected;
}
