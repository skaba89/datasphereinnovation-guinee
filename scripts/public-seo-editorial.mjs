// Only existing indexable public routes; no changes to routing, robots or legal pages.
const limits=Object.freeze({title:140,description:320,shareTitle:140,shareDescription:320});
export function requireSeoEditorial(input,routes){
 if(!input||typeof input!=='object'||Array.isArray(input)||Object.keys(input).some(k=>!routes.includes(k)))throw Error('Unknown SEO route');
 return Object.freeze(Object.fromEntries(routes.filter(k=>Object.hasOwn(input,k)).map(route=>{
  const v=input[route];
  if(!v||typeof v!=='object'||Array.isArray(v)||!Object.keys(v).length||Object.keys(v).some(k=>!Object.hasOwn(limits,k)))throw Error('Invalid SEO fields: '+route);
  return [route,Object.freeze(Object.fromEntries(Object.keys(limits).filter(k=>Object.hasOwn(v,k)).map(k=>{
   const s=v[k];
   if(typeof s!=='string'||!s.trim()||s!==s.trim()||Array.from(s).length>limits[k]||/[\p{Cc}\p{Cf}<>]/u.test(s))throw Error('Invalid SEO text: '+route+' '+k);
   return [k,s];
  })))];
 })));
}
const esc=s=>s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
export function applySeoEditorial(html,copy){
 const replace=(pattern,value)=>{
  if([...html.matchAll(pattern)].length!==1)throw Error('Unexpected SEO metadata structure');
  html=html.replace(pattern,(_,prefix,suffix)=>prefix+esc(value)+suffix);
 };
 if(copy.title!==undefined)replace(/(<title>)[^<]*(<\/title>)/g,copy.title);
 if(copy.description!==undefined)replace(/(<meta name="description" content=")[^"]*(">)/g,copy.description);
 if(copy.shareTitle!==undefined||copy.title!==undefined)replace(/(<meta property="og:title" content=")[^"]*(">)/g,copy.shareTitle??copy.title);
 if(copy.shareDescription!==undefined||copy.description!==undefined)replace(/(<meta property="og:description" content=")[^"]*(">)/g,copy.shareDescription??copy.description);
 // Keep Service names and Article headlines factual and identical to the visible content.
 if(copy.title!==undefined||copy.description!==undefined){
  const pattern=/(<script type="application\/ld\+json">)([\s\S]*?)(<\/script>)/g;
  if([...html.matchAll(pattern)].length!==1)throw Error('Unexpected SEO structured data');
  html=html.replace(pattern,(_,prefix,json,suffix)=>{
   const data=JSON.parse(json),pages=data['@graph'].filter(n=>n['@type']==='WebPage');
   if(pages.length!==1)throw Error('Unexpected WebPage schema');
   if(copy.title!==undefined)pages[0].name=copy.title;
   if(copy.description!==undefined)pages[0].description=copy.description;
   return prefix+JSON.stringify(data).replaceAll('<','\\u003c')+suffix;
  });
 }
 return html;
}
