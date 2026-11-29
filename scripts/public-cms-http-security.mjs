const name='__Host-dsig_cms';
const valid=t=>typeof t==='string'&&/^[a-f0-9]{64}$/.test(t);
export function sessionCookie(token,maxAge=28800){
 if(!valid(token)||!Number.isSafeInteger(maxAge)||maxAge<1||maxAge>86400)throw Error('Invalid session cookie');
 return name+'='+token+'; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age='+maxAge;
}
export function clearSessionCookie(){return name+'=; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=0';}
export function readSessionCookie(header){
 if(typeof header!=='string'||header.length>8192)return null;
 const entries=header.split(';').map(s=>s.trim()).filter(s=>s.split('=',1)[0]===name);
 if(entries.length!==1)return null;
 const token=entries[0].slice(name.length+1);
 return valid(token)?token:null;
}
// Trusted configured HTTPS origin only, never derive from Host or forwarded headers.
export function requireCmsMutationOrigin(headers,expectedOrigin){
 const url=new URL(expectedOrigin);
 if(url.protocol!=='https:'||url.origin!==expectedOrigin||headers?.origin!==expectedOrigin)throw Error('CMS origin denied');
 if(headers['sec-fetch-site']!==undefined&&headers['sec-fetch-site']!=='same-origin')throw Error('CMS cross-site denied');
 if(headers['content-type']!=='application/json')throw Error('CMS content type denied');
}
