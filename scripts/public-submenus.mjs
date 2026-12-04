// Move whole existing mega-menu groups; preserve every label and destination.
export const defaultSubmenuOrder=Object.freeze({expertises:Object.freeze(['consulting','technology','projects']),secteurs:Object.freeze(['operations','business','institutions'])});
export function requireSubmenuOrder(input){
 const keys=Object.keys(defaultSubmenuOrder);
 if(!input||typeof input!=='object'||Array.isArray(input)||Object.keys(input).length!==2||!keys.every(k=>Object.hasOwn(input,k)))throw Error('Invalid submenu configuration');
 return Object.freeze(Object.fromEntries(keys.map(k=>{
  const order=input[k],expected=defaultSubmenuOrder[k];
  if(!Array.isArray(order)||order.length!==expected.length||new Set(order).size!==order.length||!Array.from(order).every(id=>expected.includes(id)))throw Error('Invalid submenu order: '+k);
  return [k,Object.freeze([...order])];
 })));
}
export function reorderSubmenus(html,input){
 const order=requireSubmenuOrder(input);
 for(const key of Object.keys(defaultSubmenuOrder)){
  const marker=key==='expertises'?'<details class="corporate-mega">':'<details class="corporate-mega public-sector-mega">';
  const start=html.indexOf(marker),end=html.indexOf('</details>',start);
  if(start<0||end<0||html.indexOf(marker,start+marker.length)!==-1)throw Error('Unexpected mega menu: '+key);
  const block=html.slice(start,end+10),panel='<div class="corporate-mega-panel">';
  const offset=block.indexOf(panel);
  if(offset<0||!block.endsWith('</div></details>'))throw Error('Unexpected mega panel');
  const prefix=block.slice(0,offset+panel.length),body=block.slice(prefix.length,-16);
  const pattern=/<div><strong>[^<]+<\/strong>(?:<a href="[^"]+">[^<]+<\/a>)+<\/div>/g;
  const groups=[...body.matchAll(pattern)].map(m=>m[0]);
  if(groups.length!==(key==='expertises'?3:4)||body.replace(pattern,'').trim())throw Error('Unexpected mega menu groups');
  const links=g=>[...g.matchAll(/href="([^"]+)"/g)].map(m=>m[1]);
  const expected=key==='expertises'?[['#offres','#references'],['#services','#technologies'],['#secteurs','#contact']]:[['transport','logistique','transport-logistique','mines','industrie','btp-infrastructures','energie-environnement','agriculture'],['commerce-distribution','finance-comptabilite','banques','immobilier','services-entreprises','telecoms'],['administrations','education','sante','culture'],['']];
  for(let i=0;i<groups.length;i++){
   const actual=links(groups[i]);
   const valid=key==='expertises'?JSON.stringify(actual)===JSON.stringify(expected[i]):actual.length===expected[i].length&&actual.every((url,j)=>new RegExp('^/(?:secteurs|sectors)'+(expected[i][j]?'-'+expected[i][j]:'')+'\\.html$').test(url));
   if(!valid)throw Error('Unexpected submenu destinations');
  }
  if(order[key].every((id,i)=>id===defaultSubmenuOrder[key][i]))continue;
  const next=order[key].map(id=>groups[defaultSubmenuOrder[key].indexOf(id)]);
  if(key==='secteurs')next.push(groups[3]);
  let i=0;
  html=html.slice(0,start)+prefix+body.replace(pattern,()=>next[i++])+'</div></details>'+html.slice(end+10);
 }
 return html;
}
