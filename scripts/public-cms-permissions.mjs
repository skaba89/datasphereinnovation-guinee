// Pure policy foundation. Not authentication, session enforcement or publication authority.
const policy=Object.freeze({
 viewer:Object.freeze(['draft:read','draft:compare']),
 editor:Object.freeze(['draft:read','draft:compare','draft:edit','draft:preview','draft:submit']),
 reviewer:Object.freeze(['draft:read','draft:compare','draft:preview','draft:review']),
 administrator:Object.freeze(['draft:read','draft:compare','draft:preview','draft:restore-plan','release:export','audit:read','users:manage'])
});
export function hasCmsPermission(role,action){
 return typeof role==='string'&&typeof action==='string'&&Object.hasOwn(policy,role)&&policy[role].includes(action);
}
export function requireCmsPermission(role,action){
 if(!hasCmsPermission(role,action))throw Error('CMS permission denied');
}
export function cmsPermissions(role){
 return typeof role==='string'&&Object.hasOwn(policy,role)?[...policy[role]]:[];
}
