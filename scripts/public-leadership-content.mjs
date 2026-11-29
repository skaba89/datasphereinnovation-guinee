// Optional, human-reviewed biographies. Names, roles, monograms and legal data are immutable.
export const defaultLeadershipContent=Object.freeze({fr:Object.freeze({tag:'DIRECTION',title:'Les cofondateurs de DSIG',moussaBio:'',sekounaBio:''}),en:Object.freeze({tag:'LEADERSHIP',title:'The co-founders behind DSIG',moussaBio:'',sekounaBio:''})});
const limits=Object.freeze({tag:80,title:120,moussaBio:400,sekounaBio:400});
const exact=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
export function requireLeadershipContent(input){
 if(!exact(input,['fr','en']))throw Error('Expected bilingual leadership content');
 const result=Object.fromEntries(['fr','en'].map(lang=>{
  if(!exact(input[lang],Object.keys(limits)))throw Error('Invalid leadership fields: '+lang);
  return [lang,Object.freeze(Object.fromEntries(Object.entries(limits).map(([key,max])=>{
   const value=input[lang][key];
   if(typeof value!=='string'||(!key.endsWith('Bio')&&!value.trim())||value!==value.trim()||Array.from(value).length>max||/[\p{Cc}\p{Cf}<>]/u.test(value))throw Error('Invalid leadership text: '+lang+'.'+key);
   return [key,value];
  })))];
 }));
 for(const key of ['moussaBio','sekounaBio'])if(Boolean(result.fr[key])!==Boolean(result.en[key]))throw Error('Biography requires both languages');
 return Object.freeze(result);
}
const esc=s=>s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
export function applyLeadershipContent(html,input,lang){
 const content=requireLeadershipContent(input);
 if(!['fr','en'].includes(lang))throw Error('Invalid leadership language');
 const c=content[lang];
 const pattern=/(<div class="corporate-leadership" aria-labelledby="leadership-title"><div class="tag">)[^<]*(<\/div><h3 id="leadership-title">)[^<]*(<\/h3><div class="corporate-leadership-grid"><article><span class="leadership-monogram" aria-hidden="true">MK<\/span><div><h4>Moussa KABA<\/h4><p>[^<]*<\/p>)(<\/div><\/article><article><span class="leadership-monogram" aria-hidden="true">SK<\/span><div><h4>Sekouna KABA<\/h4><p>[^<]*<\/p>)(<\/div><\/article><\/div><\/div>)/g;
 if([...html.matchAll(pattern)].length!==1)throw Error('Unexpected leadership structure');
 const bio=value=>value?'<p class="public-leadership-bio">'+esc(value)+'</p>':'';
 return html.replace(pattern,(_,a,b,d,e,f)=>a+esc(c.tag)+b+esc(c.title)+d+bio(c.moussaBio)+e+bio(c.sekounaBio)+f);
}
