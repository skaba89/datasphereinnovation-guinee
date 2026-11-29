// Public institutional editorial copy; never modify legal status, leaders or links.
export const defaultInstitutionContent=Object.freeze({
 fr:Object.freeze({tag:'NOTRE VISION',title:'Une technologie au service des besoins réels',missionTitle:'Notre mission',mission:'Accompagner les organisations dans la conception, la réalisation et l’exploitation de solutions numériques fiables, adaptées à leurs moyens et à leurs objectifs.',ambitionTitle:'Notre ambition',ambition:'Construire un cabinet technologique guinéen à vocation internationale, reliant les besoins locaux aux expertises d’ingénierie.',commitmentsTitle:'Nos engagements',commitments:'Privilégier un cadrage transparent, la protection des données, le transfert de compétences et des critères de recette mesurables.'}),
 en:Object.freeze({tag:'OUR VISION',title:'Technology that serves real needs',missionTitle:'Our mission',mission:'Support organisations in designing, implementing and operating reliable digital solutions, adapted to their resources and objectives.',ambitionTitle:'Our ambition',ambition:'Build a Guinean technology consultancy with an international outlook, connecting local needs with engineering expertise.',commitmentsTitle:'Our commitments',commitments:'Prioritise transparent scoping, data protection, knowledge transfer and measurable acceptance criteria.'})
});
const limits=Object.freeze({tag:80,title:120,missionTitle:60,mission:280,ambitionTitle:60,ambition:280,commitmentsTitle:60,commitments:280});
const exact=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
export function requireInstitutionContent(input){
 if(!exact(input,['fr','en']))throw Error('Expected bilingual institutional content');
 return Object.freeze(Object.fromEntries(['fr','en'].map(lang=>{
  if(!exact(input[lang],Object.keys(limits)))throw Error('Invalid institution fields: '+lang);
  return [lang,Object.freeze(Object.fromEntries(Object.entries(limits).map(([key,max])=>{
   const value=input[lang][key];
   if(typeof value!=='string'||!value.trim()||value!==value.trim()||Array.from(value).length>max||/[\p{Cc}\p{Cf}<>]/u.test(value))throw Error('Invalid institution text: '+lang+'.'+key);
   return [key,value];
  })))];
 })));
}
const esc=s=>s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
export function applyInstitutionContent(html,input,lang){
 const content=requireInstitutionContent(input);
 if(!['fr','en'].includes(lang))throw Error('Invalid institution language');
 const c=content[lang];
 const pattern=/(<div class="corporate-institution"><div class="tag">)[^<]*(<\/div><h3>)[^<]*(<\/h3><div class="corporate-institution-grid"><article><h4>)[^<]*(<\/h4><p>)[^<]*(<\/p><\/article><article><h4>)[^<]*(<\/h4><p>)[^<]*(<\/p><\/article><article><h4>)[^<]*(<\/h4><p>)[^<]*(<\/p><\/article><\/div>)/g;
 const matches=[...html.matchAll(pattern)];
 if(matches.length!==1)throw Error('Unexpected institution structure');
 const keys=Object.keys(limits);
 const [, ...parts]=matches[0];
 return html.replace(pattern,()=>keys.map((k,i)=>parts[i]+esc(c[k])).join('')+parts[8]);
}
