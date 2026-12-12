// LinkedIn campaign links (V282/V294). Prints controlled links only: nothing is posted, and the public
// site sets no cookie or tracker, so it never reads these parameters itself.
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const origin='https://dsig-consulting.com';
export const utmAllowlist=Object.freeze({
 source:Object.freeze(['linkedin']),
 medium:Object.freeze(['social']),
 campaign:Object.freeze(['appels-d-offres','data-engineering','solutions-metiers'])
});
export const campaigns=Object.freeze([
 {campaign:'appels-d-offres',routes:{fr:'/expertise-appels-d-offres-marches.html',en:'/expertise-en-appels-d-offres-marches.html'},
  fr:['Appels d’offres : structurez votre dossier avec DSIG','Analyse des exigences, matrice de conformité et préparation des livrables.'],
  en:['Tenders: structure your bid with DSIG','Requirement review, compliance matrix and preparation of deliverables.']},
 {campaign:'data-engineering',routes:{fr:'/expertise-data-engineering.html',en:'/expertise-en-data-engineering.html'},
  fr:['Des données fiables pour vos décisions','Architecture, intégration et qualité des données.'],
  en:['Reliable data for your decisions','Data architecture, integration and quality.']},
 {campaign:'solutions-metiers',routes:{fr:'/offres-saas.html',en:'/offers-saas.html'},
  fr:['Des logiciels adaptés à vos métiers','Étudions vos besoins de digitalisation et les solutions envisageables.'],
  en:['Software suited to your business','Let us review your digital needs and the possible solutions.']}
].map(Object.freeze));
export function campaignLink(route,{source='linkedin',medium='social',campaign}={}){
 for(const [key,value] of Object.entries({source,medium,campaign}))if(!utmAllowlist[key].includes(value))throw Error('Unauthorised utm_'+key+': '+value);
 const entry=campaigns.find(item=>item.campaign===campaign);
 if(!Object.values(entry.routes).includes(route))throw Error('Route not planned for this campaign: '+route);
 return origin+route+'?'+new URLSearchParams({utm_source:source,utm_medium:medium,utm_campaign:campaign});
}
export function campaignLinks(lang){
 if(!['fr','en'].includes(lang))throw Error('Language must be fr or en');
 return campaigns.map(item=>({campaign:item.campaign,title:item[lang][0],description:item[lang][1],url:campaignLink(item.routes[lang],{campaign:item.campaign})}));
}
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 if(process.argv.length>3)throw Error('Usage: node scripts/public-campaigns.mjs [fr|en]');
 for(const item of campaignLinks(process.argv[2]??'fr'))console.log(item.title+'\n'+item.description+'\n'+item.url+'\n');
 console.log('Brouillons : aucune publication automatique, validation humaine requise avant tout envoi.');
}
