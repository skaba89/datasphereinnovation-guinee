// Files of the private preview with the four-field form: node scripts/preview-public-signature.mjs NEW_DIRECTORY
// Never a publishable export: every page is noindex and carries a banner. scripts/preview_public_signature.py
// serves it on the loopback address with the real contact service code and throwaway data.
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {build} from './build-public-site.mjs';
import {approvedContact} from './legal-content.mjs';
import {publicCaddyfile} from './public-caddyfile.mjs';
import {applySignature} from './public-signature.mjs';
import {applyPremium} from './public-premium.mjs';

const bannerText={fr:'Aperçu privé : données fictives uniquement (adresse en @example.com), effacées à l’arrêt. Aucun e-mail n’est envoyé.',en:'Private preview: fictitious data only (@example.com address), deleted on exit. No email is sent.'};
export function buildPreview(out){
 build(out,approvedContact,{publishBlog:false});
 const changed=applySignature(out,{form:true});
 applyPremium(out);
 for(const name of fs.readdirSync(out).filter(f=>f.endsWith('.html'))){
  const file=path.join(out,name),html=fs.readFileSync(file,'utf8'),lang=html.match(/<html lang="(fr|en)"/)[1];
  const marked=html.replace('content="index,follow,max-image-preview:large"','content="noindex,nofollow"').replace('</body>','<p class="preview-note" role="note">'+bannerText[lang]+'</p></body>').replace('</head>','<link rel="stylesheet" href="/preview-note.css"></head>');
  if(!marked.includes('noindex,nofollow')||!marked.includes('preview-note"'))throw Error('Unmarked preview page: '+name);
  fs.writeFileSync(file,marked);
 }
 fs.writeFileSync(path.join(out,'preview-note.css'),'.preview-note{margin:0;padding:10px 20px;background:#FFF1C9;color:#3A2A00;font-size:14px;text-align:center}\n');
 fs.writeFileSync(path.join(out,'robots.txt'),'User-agent: *\nDisallow: /\n');
 return changed;
}
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 if(process.argv.length!==3)throw Error('Usage: node scripts/preview-public-signature.mjs NEW_DIRECTORY');
 buildPreview(path.resolve(process.argv[2]));
 // Same policy as the public image with a form enabled.
 console.log(publicCaddyfile(fs.readFileSync(new URL('../deploy/public/Caddyfile',import.meta.url),'utf8'),'enabled').match(/Content-Security-Policy "([^"]+)"/)[1]);
}
