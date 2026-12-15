// Private preview of the public contact form, with fictitious legal data. Never a publishable export:
// every page is noindex and carries a banner. The real build stays refused while a legal field is missing.
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {build} from './build-public-site.mjs';
import {legalFields,approvedContact} from './legal-content.mjs';
import {publicCaddyfile} from './public-caddyfile.mjs';

// collection:true builds the V365 design (form on the contact pages), as the image built with DSIG_PUBLIC_FORM=enabled.
export function previewContact(out,{collection=false}={}){
 const fields=legalFields.map(field=>({...field,value:'Donnée fictive de recette ('+field.id+')',valueEn:'Fictitious test data ('+field.id+')',confirmed:true,source:'Aperçu privé, aucune valeur juridique',validatedBy:'Aperçu automatique'}));
 build(out,approvedContact,{form:true,fields,publishBlog:false,...(collection?{signature:true,design:true,collection:true}:{})});
 for(const name of fs.readdirSync(out).filter(file=>file.endsWith('.html'))){
  const file=path.join(out,name),html=fs.readFileSync(file,'utf8');
  const marked=html.replace('content="index,follow,max-image-preview:large"','content="noindex,nofollow"')
   .replace(/<body([^>]*)>/,'<body$1><p class="contact-preview-banner" role="note">Aperçu privé — données juridiques fictives, ne pas publier. Utilisez uniquement des données fictives.</p>');
  if(!marked.includes('noindex,nofollow')||!marked.includes('contact-preview-banner'))throw Error('Unmarked preview page: '+name);
  fs.writeFileSync(file,marked);
 }
 fs.writeFileSync(path.join(out,'robots.txt'),'User-agent: *\nDisallow: /\n');
 fs.rmSync(path.join(out,'sitemap.xml'));
 // Same policy as the public image with the form enabled.
 const caddy=publicCaddyfile(fs.readFileSync(new URL('../deploy/public/Caddyfile',import.meta.url),'utf8'),'enabled');
 return caddy.match(/Content-Security-Policy "([^"]+)"/)[1];
}
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const flags=process.argv.slice(3);
 if(process.argv.length<3||flags.some(f=>f!=='--collection'))throw Error('Usage: node scripts/preview-public-contact.mjs NEW_DIRECTORY [--collection]');
 console.log(previewContact(path.resolve(process.argv[2]),{collection:flags.includes('--collection')}));
}
