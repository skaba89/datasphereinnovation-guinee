// Read-only: compares the email provider published in the privacy notice with the live MX records.
// It only reads DNS: the recipients listed in the notice are confirmed by management before publication.
import dns from 'node:dns/promises';
import {pathToFileURL} from 'node:url';
import {legalFields} from './legal-content.mjs';

export const providers=Object.freeze({IONOS:/(?:^|\.)ionos\.(?:fr|com|de|es|it|co\.uk)$/,LWS:/(?:^|\.)(?:lwspanel|lws-hosting)\.com$/});
export function compareMailProvider(declared,records){
 const exchanges=records.map(r=>r.exchange.toLowerCase().replace(/\.$/,'')).sort(),pattern=Object.hasOwn(providers,declared)?providers[declared]:null;
 return {declared,exchanges,status:pattern&&exchanges.length>0&&exchanges.every(e=>pattern.test(e))?'PASS':'FAIL'};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 let report;
 try{report=compareMailProvider(legalFields.find(f=>f.id==='email_provider').value,await dns.resolveMx('dsig-consulting.com'));}
 catch(error){report={status:'FAIL',reason:error.code??'dns_error'};}
 console.log(JSON.stringify(report));
 if(report.status!=='PASS')process.exitCode=1;
}
