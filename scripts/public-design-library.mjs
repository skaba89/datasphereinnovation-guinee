// Read-only private design library. All records are revalidated against the inventory.
import fs from 'node:fs';
import {readDesign} from './public-design-store.mjs';
import {verifyDesignDraft} from './public-design-draft.mjs';
import {defaultNavigationOrder} from './public-navigation.mjs';
import {defaultSubmenuOrder} from './public-submenus.mjs';
import {defaultHomeOrder} from './public-home-layout.mjs';
import {defaultTypography} from './public-typography.mjs';
import {getPalette} from './public-palettes.mjs';
export function listDesigns(root,items){
 const st=fs.lstatSync(root);
 if(!st.isDirectory()||(st.mode&0o077)!==0)throw Error('Expected a private design directory');
 const names=fs.readdirSync(root).filter(n=>/^[a-f0-9]{64}\.json$/.test(n)).sort();
 if(names.length>2000)throw Error('Design library limit exceeded');
 return names.map(n=>readDesign(root,n.slice(0,-5),items));
}
export function compareDesigns(left,right,items){
 const a=verifyDesignDraft(left,items),b=verifyDesignDraft(right,items);
 const before=a.theme?.colors??getPalette(),after=b.theme?.colors??getPalette();
 const colors=Object.keys(before).map(role=>({role,before:before[role],after:after[role],changed:before[role]!==after[role]}));
 const x=new Map(a.media.map(m=>[m.slot,m])),y=new Map(b.media.map(m=>[m.slot,m]));
 const media=[...new Set([...x.keys(),...y.keys()])].sort().map(slot=>{
  const before=x.get(slot)??null,after=y.get(slot)??null;
  const change=!before?'added':!after?'removed':before.mediaId!==after.mediaId||before.source_sha256!==after.source_sha256?'changed':'unchanged';
  return {slot,before,after,change};
 });
 const typography=Object.keys(defaultTypography).map(role=>({role,before:(a.typography??defaultTypography)[role],after:(b.typography??defaultTypography)[role],changed:(a.typography??defaultTypography)[role]!==(b.typography??defaultTypography)[role]}));
 const spacing=['sectionMobile','sectionDesktop','gap','cardPadding'].map(role=>({role,before:a.spacing?.[role]??null,after:b.spacing?.[role]??null,changed:(a.spacing?.[role]??null)!==(b.spacing?.[role]??null)}));
 const beforeOrder=a.homeOrder??defaultHomeOrder,afterOrder=b.homeOrder??defaultHomeOrder;
 const homeOrder=beforeOrder.map(section=>({section,before:beforeOrder.indexOf(section)+1,after:afterOrder.indexOf(section)+1,changed:beforeOrder.indexOf(section)!==afterOrder.indexOf(section)}));
 const positions=(x,y)=>x.map(id=>({id,before:x.indexOf(id)+1,after:y.indexOf(id)+1,changed:x.indexOf(id)!==y.indexOf(id)}));
 const navigationOrder=positions(a.navigationOrder??defaultNavigationOrder,b.navigationOrder??defaultNavigationOrder);
 const submenuOrder=Object.fromEntries(Object.keys(defaultSubmenuOrder).map(k=>[k,positions((a.submenuOrder??defaultSubmenuOrder)[k],(b.submenuOrder??defaultSubmenuOrder)[k])]));
 return {navigationOrder,submenuOrder,homeOrder,spacing,typography,left:a.id,right:b.id,theme_changed:a.theme?.id!==b.theme?.id,colors,media,publication_authorized:false};
}
