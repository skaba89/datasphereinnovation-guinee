// Test-only helper (V368): a fully qualified, traced and approved record for a fictitious approver.
// Never imported by the site build.
import {publicationCriteria} from './product-approvals.mjs';
export const fixtureApprover='Fixture approver';
export function approvedFixture(slug,{availability='private-acceptance',date='2026-01-15',by='Fixture reviewer'}={}){
 const checks={},history=[];
 for(const {id} of publicationCriteria){
  checks[id]={by,date,evidence:'Fixture evidence for '+id};
  if(id==='authentic_screenshots')checks[id].files=['assets/products/'+slug+'/fixture-1.png'];
  if(id==='commercial_status')checks[id].status=availability;
  history.push({date,by,event:id,detail:'Fixture step '+id});
 }
 history.push({date,by:fixtureApprover,event:'approval',detail:'Fixture approval'});
 return {approved:true,approver:fixtureApprover,date,availability,checks,history};
}
export const pendingFixture=()=>({approved:false,approver:'',date:'',availability:'unverified',checks:Object.fromEntries(publicationCriteria.map(c=>[c.id,null])),history:[]});
