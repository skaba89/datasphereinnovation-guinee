// Public theme registry. No secrets, network calls or application dependencies.
// violet: official DSIG violet and gold identity (#437), default again by decision of 13 Dec 2026. It is the family served by
// production e9cfe4a7 (#350950 header, violet buttons), measured on the live site. origine (navy and teal, #745) stays selectable.
export const defaultPalette='violet';
export const palettes=Object.freeze(Object.fromEntries(Object.entries({
 origine:{night:'#101F36',primary:'#0F776B',accent:'#087F79',gold:'#56E2BE',surface:'#F5F4EF'},
 violet:{night:'#350950',primary:'#4A1590',accent:'#622A96',gold:'#C6A467',surface:'#F3EFFB'},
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
 const selected=typeof id==='string'?getPalette(id):requireCustomPalette(id);
 if(id==='corporate')return css;
 const lookup=Object.fromEntries(Object.entries(getPalette('corporate')).map(([role,color])=>[color.toLowerCase(),selected[role]]));
 const variables=':root{'+Object.entries(selected).map(([key,value])=>'--dsig-theme-'+key+':'+value).join(';')+'}';
 let mapped=css.replace(/#[0-9a-f]{6}(?![0-9a-z_-])/gi,token=>lookup[token.toLowerCase()]??token);
 const official=id==='violet'||(typeof id==='object'&&Object.keys(palettes.violet).every(k=>selected[k]===palettes.violet[k]));
 if(official){
  // Substitute existing declarations rather than append duplicate selectors.
  mapped=mapped.replace(/#[0-9a-f]{6}(?![0-9a-z_-])/gi,token=>VIOLET_TONES[token.toLowerCase()]??token);
  mapped=mapped.replaceAll('#83e4d8','#D1C6FF').replaceAll('#83E4D8','#D1C6FF');
  mapped=mapped.replace('.corporate-premium .hero{background:var(--dsig-night);','.corporate-premium .hero{background:linear-gradient(145deg,#350950,#4A1590 58%,#622A96);');
  mapped=mapped.replace('radial-gradient(ellipse at 90% 25%,#12496c55,transparent 65%)','radial-gradient(ellipse at 15% 95%,#2C3F80,transparent 65%)');
  mapped=mapped.replace('.corporate-premium .hero .btn{background:#fff;','.corporate-premium .hero .btn{background:#D1C6FF;');
  mapped=mapped.replace('.corporate-premium .nav .top-cta{background:#fff;color:#350950;','.corporate-premium .nav .top-cta{background:#622A96;color:#fff;');
  mapped=mapped.replace('.corporate-premium .hero .eyebrow i{background:#D1C6FF}', '.corporate-premium .hero .eyebrow i{background:#C6A467}');
 }
 if(id==='origine')mapped=heritage(mapped);
 return variables+'\n'+mapped;
}

// Secondary tones of the corporate design, mapped to the violet family: no navy or teal left beside the violet.
const VIOLET_TONES=Object.freeze({
 '#102b49':'#41106b','#24415a':'#5a2a8c','#0b3477':'#350950','#006e69':'#622a96','#42566e':'#5b5072',
 '#dce5ef':'#e6dff1','#d4dfec':'#ded4ef','#eaf1fa':'#eee8ff','#e5eff9':'#eee8ff','#dbe9f8':'#e5dcfb'
});
// Secondary tones of the corporate design, mapped to the historical navy/teal family.
const HERITAGE_TONES=Object.freeze({
 '#102b49':'#192d43','#dce5ef':'#dce3de','#42566e':'#4c5f70','#d4dfec':'#c3cfda','#83e4d8':'#56e2be',
 '#0b3477':'#0a5f56','#eaf1fa':'#e1f5ee','#e5eff9':'#e9f4ef','#dbe9f8':'#8af2d7','#9bb2c8':'#7b909f',
 '#24415a':'#24415a','#006e69':'#0a6b5e'
});
// The CSS gzip budget (test-public-site.mjs) leaves little room: declarations are substituted in place
// and only a motionless card hover is appended (nothing to disable for reduced-motion users).
const HERITAGE_FINISH='.corporate-premium article:hover{box-shadow:0 18px 40px #101F3620;border-color:#56E2BE}';
function heritage(css){
 let out=css.replace(/#[0-9a-f]{6}(?![0-9a-z_-])/gi,token=>HERITAGE_TONES[token.toLowerCase()]??token);
 out=out.replaceAll('#12496c55','#294a59a0');
 // Light buttons of the corporate design become the historical teal call to action.
 out=out.replace('.corporate-premium .offer-grid article:nth-child(2) .btn{background:#fff;','.corporate-premium .offer-grid article:nth-child(2) .btn{background:#56E2BE;');
 return out+HERITAGE_FINISH;
}

const roles=['night','primary','accent','gold','surface'];
const hex=/^#[0-9a-f]{6}$/i;
export function contrastRatio(a,b){
 if(typeof a!=='string'||typeof b!=='string'||!hex.test(a)||!hex.test(b))throw Error('Invalid HEX color');
 const luminance=c=>{
  const rgb=[1,3,5].map(i=>parseInt(c.slice(i,i+2),16)/255).map(v=>v<=0.04045?v/12.92:((v+0.055)/1.055)**2.4);
  return 0.2126*rgb[0]+0.7152*rgb[1]+0.0722*rgb[2];
 };
 const x=luminance(a),y=luminance(b);
 return (Math.max(x,y)+0.05)/(Math.min(x,y)+0.05);
}
// Custom colors are drafts until the actual rendered pages have been reviewed.
export function validateCustomPalette(input){
 if(!input||typeof input!=='object'||Array.isArray(input)||Object.keys(input).length!==roles.length||!roles.every(k=>Object.hasOwn(input,k)&&typeof input[k]==='string'&&hex.test(input[k])))throw Error('Expected exactly five HEX theme colors');
 const colors=Object.freeze(Object.fromEntries(roles.map(k=>[k,input[k].toUpperCase()])));
 const pairs=[['white/night','#FFFFFF',colors.night,4.5],['primary/surface',colors.primary,colors.surface,4.5],['night/surface',colors.night,colors.surface,4.5],['white/accent','#FFFFFF',colors.accent,4.5],['gold/night',colors.gold,colors.night,3]];
 const checks=pairs.map(([pair,a,b,minimum])=>({pair,ratio:contrastRatio(a,b),minimum,pass:contrastRatio(a,b)>=minimum}));
 return {colors,checks,valid:checks.every(c=>c.pass),publication_authorized:false};
}

export function requireCustomPalette(input){
 const result=validateCustomPalette(input);
 if(!result.valid)throw Error('Custom public palette contrast checks failed');
 return result.colors;
}
