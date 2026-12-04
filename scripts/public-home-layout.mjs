// Public homepage DOM order only. No hidden content, arbitrary markup or URL changes.
export const defaultHomeOrder=Object.freeze(['offres','services','technologies','references','secteurs','approche','apropos','carriere']);
export function requireHomeOrder(order){
 if(!Array.isArray(order)||order.length!==defaultHomeOrder.length||new Set(order).size!==order.length||!Array.from(order).every(id=>typeof id==='string'&&defaultHomeOrder.includes(id)))throw Error('Invalid public home section order');
 return Object.freeze([...order]);
}
export function reorderHome(html,input){
 const order=requireHomeOrder(input);
 const main=html.match(/<main\b[^>]*>([\s\S]*?)<\/main>/g);
 if(!main||main.length!==1)throw Error('Expected one homepage main');
 const original=main[0],opening=original.match(/^<main\b[^>]*>/)[0],body=original.slice(opening.length,-7);
 const matches=[...body.matchAll(/<section\b([^>]*)>[\s\S]*?<\/section>/g)];
 if(matches.length!==12||body.replace(/<section\b[^>]*>[\s\S]*?<\/section>/g,'').trim())throw Error('Unexpected homepage structure');
 const ids=matches.map(m=>m[1].match(/\bid="([^"]+)"/)?.[1]??null);
 if(ids[0]!=='accueil'||ids[1]!==null||ids[2]!==null||!matches[1][1].includes('class="entry-band"')||!matches[2][1].includes('class="section corporate-pillars"')||ids[11]!=='contact'||defaultHomeOrder.some((id,i)=>ids[i+3]!==id))throw Error('Unexpected homepage section identities');
 if(order.every((id,i)=>id===defaultHomeOrder[i]))return html;
 const sections=new Map(defaultHomeOrder.map((id,i)=>[id,matches[i+3][0]]));
 const reordered=[...matches.slice(0,3).map(m=>m[0]),...order.map(id=>sections.get(id)),matches[11][0]];
 let index=0;
 const next=body.replace(/<section\b[^>]*>[\s\S]*?<\/section>/g,()=>reordered[index++]);
 return html.replace(original,()=>opening+next+'</main>');
}
