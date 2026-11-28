// Public theme registry. No secrets, network calls or application dependencies.
export const defaultPalette='corporate';
export const palettes=Object.freeze(Object.fromEntries(Object.entries({
 corporate:{night:'#08182F',primary:'#1249A0',accent:'#008F8A',gold:'#C6A467',surface:'#F3F6FA'},
 ocean:{night:'#092638',primary:'#145A86',accent:'#007A85',gold:'#C6A467',surface:'#F0F6F9'},
 forest:{night:'#102C26',primary:'#245B43',accent:'#087C69',gold:'#C6A467',surface:'#F1F6F2'},
 graphite:{night:'#172333',primary:'#354E70',accent:'#087B80',gold:'#C6A467',surface:'#F2F4F7'}
}).map(([id,p])=>[id,Object.freeze(p)])));
export function getPalette(id=defaultPalette){
 if(typeof id!=='string'||!Object.hasOwn(palettes,id))throw Error('Unknown public palette');
 return palettes[id];
}
export function paletteCss(id=defaultPalette){
 const p=getPalette(id);
 return ':root{'+Object.entries(p).map(([key,value])=>'--dsig-theme-'+key+':'+value).join(';')+'}';
}

// Replace only complete semantic brand color tokens; preserve default output exactly.
export function applyPalette(css,id=defaultPalette){
 const selected=getPalette(id);
 if(id===defaultPalette)return css;
 const lookup=Object.fromEntries(Object.entries(getPalette()).map(([role,color])=>[color.toLowerCase(),selected[role]]));
 return paletteCss(id)+'\n'+css.replace(/#[0-9a-f]{6}(?![0-9a-z_-])/gi,token=>lookup[token.toLowerCase()]??token);
}
