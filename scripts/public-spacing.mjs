// Optional bounded spacing overrides for public exports; absent means original CSS.
export const spacingPresets=Object.freeze(['original','compact','comfortable']);
const presets=Object.freeze({compact:Object.freeze({sectionMobile:24,sectionDesktop:40,gap:12,cardPadding:16}),comfortable:Object.freeze({sectionMobile:40,sectionDesktop:72,gap:24,cardPadding:24})});
export function requireSpacing(input){
 const keys=['sectionMobile','sectionDesktop','gap','cardPadding'];
 const bounds=[[20,48],[32,88],[10,28],[12,28]];
 if(!input||typeof input!=='object'||Array.isArray(input)||Object.keys(input).length!==4||!keys.every((k,i)=>Object.hasOwn(input,k)&&Number.isInteger(input[k])&&input[k]>=bounds[i][0]&&input[k]<=bounds[i][1])||input.sectionMobile>input.sectionDesktop)throw Error('Invalid public spacing');
 return Object.freeze(Object.fromEntries(keys.map(k=>[k,input[k]])));
}
export function getSpacingPreset(id){
 if(typeof id!=='string')throw Error('Invalid spacing preset identifier');
 if(id==='original')return null;
 if(!Object.hasOwn(presets,id))throw Error('Unknown spacing preset');
 return presets[id];
}
export function spacingCss(input){
 if(input===null)return '';
 const s=requireSpacing(input);
 return 'body.corporate-premium main .section,body.corporate-premium main .about{padding-block:clamp('+s.sectionMobile+'px,5vw,'+s.sectionDesktop+'px)}body .sector-insight,body.corporate-premium .corporate-institution-grid article,body.corporate-premium .corporate-leadership-grid article,body.corporate-premium .references .ref-grid article{padding:'+s.cardPadding+'px}body .expertise-grid,body.corporate-premium .corporate-institution-grid,body.corporate-premium .corporate-leadership-grid,body.corporate-premium .references .ref-grid{gap:'+s.gap+'px}';
}
