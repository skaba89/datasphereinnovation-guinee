// Reorder existing homepage navigation only; preserve links, labels and mega menus.
export const defaultNavigationOrder=Object.freeze(['expertises','offres','references','carriere','apropos','solutions','secteurs','blog']);
export function requireNavigationOrder(order){
 if(!Array.isArray(order)||order.length!==defaultNavigationOrder.length||new Set(order).size!==order.length||!Array.from(order).every(x=>typeof x==='string'&&defaultNavigationOrder.includes(x)))throw Error('Invalid navigation order');
 return Object.freeze([...order]);
}
export function reorderNavigation(html,input){
 const order=requireNavigationOrder(input);
 const matches=[...html.matchAll(/(<nav id="links"[^>]*>)([\s\S]*?)(<\/nav>)/g)];
 if(matches.length!==1)throw Error('Unexpected homepage navigation');
 const [whole,open,body,close]=matches[0];
 const pattern=/<details\b[^>]*>[\s\S]*?<\/details>|<a\b[^>]*>[\s\S]*?<\/a>/g;
 const tokens=[...body.matchAll(pattern)].map(m=>m[0]);
 if(tokens.length!==9||body.replace(pattern,'').trim())throw Error('Unexpected navigation elements');
 const expected=[/^<details class="corporate-mega">/,/^<a href="\/(?:offres|offers)\.html">/,/^<a href="#references">/,/^<a href="#carriere">/,/^<a href="#apropos">/,/^<a href="\/(?:offres|offers)-saas\.html">/,/^<details class="corporate-mega public-sector-mega">/,/^<a href="\/(?:blog|blog-en)\.html">/,/^<a href="\/(?:en\.html)?" hreflang="(?:fr|en)">/];
 if(expected.some((r,i)=>!r.test(tokens[i])))throw Error('Unexpected navigation destinations');
 if(order.every((x,i)=>x===defaultNavigationOrder[i]))return html;
 const map=new Map(defaultNavigationOrder.map((x,i)=>[x,tokens[i]]));
 const replacement=[...order.map(x=>map.get(x)),tokens[8]];
 let i=0;
 return html.replace(whole,()=>open+body.replace(pattern,()=>replacement[i++])+close);
}
