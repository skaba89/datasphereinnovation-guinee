// Canonical V6 editorial overrides. No publication authority.
import {requireHeroContent} from './public-hero-content.mjs';
import {requireHomeEditorial} from './public-home-editorial.mjs';
import {requireInstitutionContent} from './public-institution-content.mjs';
import {requireLeadershipContent} from './public-leadership-content.mjs';
import {requireOfferEditorial} from './public-offer-editorial.mjs';
import {requireExpertiseEditorial} from './public-expertise-editorial.mjs';
import {requireSectorEditorial} from './public-sector-editorial.mjs';
import {requireSolutionEditorial} from './public-solution-editorial.mjs';
import {requireBlogEditorial} from './public-blog-editorial.mjs';
import {requireSeoEditorial} from './public-seo-editorial.mjs';
import {mediaSlots} from './public-media-slots.mjs';
import {posts} from './blog-content.mjs';
import {sectors} from './sector-content.mjs';
import {offers} from './offer-content.mjs';
export const designByteLimit=2*1024*1024;
const slugs=Object.keys(mediaSlots).filter(k=>k.startsWith('expertise-')).map(k=>k.slice(10));
export const editorialRoutes=Object.freeze(['/',
 '/en.html',
 ...slugs.flatMap(slug=>['/expertise-'+slug+'.html','/expertise-en-'+slug+'.html']),
 ...['fr','en'].flatMap(lang=>{
  const blog=lang==='en'?'/blog-en':'/blog',sector=lang==='en'?'/sectors':'/secteurs',offer=lang==='en'?'/offers':'/offres';
  return [blog+'.html',sector+'.html',offer+'.html',...posts.map(p=>blog+'-'+p.slug+'.html'),...sectors.map(p=>sector+'-'+p.slug+'.html'),...offers.map(p=>offer+'-'+p.slug+'.html')];
 })]);
if(new Set(editorialRoutes).size!==editorialRoutes.length)throw Error('Duplicate editorial route');
const validators=Object.freeze({heroContent:requireHeroContent,homeEditorial:requireHomeEditorial,institutionContent:requireInstitutionContent,leadershipContent:requireLeadershipContent,offerEditorial:requireOfferEditorial,expertiseEditorial:v=>requireExpertiseEditorial(v,slugs),sectorEditorial:requireSectorEditorial,solutionEditorial:requireSolutionEditorial,blogEditorial:requireBlogEditorial,seoEditorial:v=>requireSeoEditorial(v,editorialRoutes)});
export function requireEditorial(input){
 if(!input||typeof input!=='object'||Array.isArray(input)||Object.keys(input).some(k=>!Object.hasOwn(validators,k)))throw Error('Invalid editorial configuration');
 return Object.freeze(Object.fromEntries(Object.entries(validators).filter(([k])=>Object.hasOwn(input,k)).map(([k,validate])=>[k,validate(input[k])])));
}
