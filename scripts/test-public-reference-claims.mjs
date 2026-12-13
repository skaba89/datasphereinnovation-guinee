import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {build} from './build-public-site.mjs';
import {referenceClaims,requireReferenceClaims} from './reference-claims.mjs';
const email='contact@dsig-consulting.com',claim={name:'Organisation fictive',fr:'Mission fictive',en:'Fictitious assignment',approver:'Validateur fictif',date:'2026-01-15',evidence:'PIECE-FICTIVE-1'};
requireReferenceClaims(referenceClaims);
for(const bad of [null,{},{dsig:[]},{dsig:[claim],partner:[],other:[]},{dsig:{},partner:[]},
 ...[{approver:''},{evidence:'à confirmer'},{date:'2999-01-01'},{date:'15/01/2026'},{name:'<b>x</b>'},{logo:'x.png'}].map(patch=>({dsig:[{...claim,...patch}],partner:[]}))])assert.throws(()=>requireReferenceClaims(bad));
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'dsig-claims-'));
try{
 assert.throws(()=>build(path.join(tmp,'refused'),email,{referenceClaims:{dsig:[{...claim,approver:''}],partner:[]}}));
 assert(!fs.existsSync(path.join(tmp,'refused')),'a refused claim must not leave an export');
 const out=path.join(tmp,'site');
 build(out,email,{referenceClaims:{dsig:[claim],partner:[{...claim,name:'Autre organisation fictive'}]}});
 for(const [file,titles] of [['index.html',['Réalisations DSIG','Missions réalisées via un partenaire']],['en.html',['DSIG projects','Assignments delivered through a partner']]]){
  const html=fs.readFileSync(path.join(out,file),'utf8');
  for(const title of titles){const at=html.indexOf('<h2 class="ref-heading">'+title+'</h2>');assert(at>0&&at<html.indexOf('class="public-reference-intro"'),file+' '+title);}
  assert(!/PIECE-FICTIVE|Validateur fictif/.test(html),'approval details stay private');
 }
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('PASS: DSIG and partner references separated from the founder’s career and gated by approval');
