import {createWorkflowHttpHandler} from './public-cms-workflow-http.mjs';
import {createAuthorizedArticleHandler} from './public-cms-authorized-articles.mjs';
import {readCmsAccountRegistry} from './public-cms-account-registry.mjs';
import {createCmsLoginThrottle} from './public-cms-login-throttle.mjs';
import {createCmsSessionStore} from './public-cms-session-store.mjs';
import {createCmsCsrfProtection} from './public-cms-csrf.mjs';
import {createPersistentCmsMfa} from './public-cms-mfa-composed.mjs';
import {createCmsAuthService} from './public-cms-auth-service.mjs';
import {createCmsAuthHttpHandler} from './public-cms-auth-http.mjs';
export async function createPrivateCmsAuthRuntime({accountFile,registryRoot,replayRoot,mfaKey,keyId,csrfKey,origin,articleRoot=null,workflow=null,clock=Date.now}){
 if(!Buffer.isBuffer(mfaKey)||!Buffer.isBuffer(csrfKey)||mfaKey.length!==32||csrfKey.length!==32||mfaKey.equals(csrfKey))throw Error('Distinct private keys required');
 const accounts=readCmsAccountRegistry(accountFile),throttle=createCmsLoginThrottle({clock}),sessions=createCmsSessionStore({clock}),csrf=createCmsCsrfProtection(csrfKey);
 const mfa=createPersistentCmsMfa({registryRoot,replayRoot,key:mfaKey,keyId,clock});
 const service=await createCmsAuthService({accounts,throttle,sessions,csrf,mfa});
 const auth=createCmsAuthHttpHandler({service,sessions,accounts,csrf,origin});
 if(articleRoot===null)return auth;
 if(typeof articleRoot!=='string'||!articleRoot)throw Error('Invalid article root');
 const articles=createAuthorizedArticleHandler({root:articleRoot,sessions,accounts,csrf,origin});
 if(workflow!==null){
  // With the workflow, drafts are only written through it: author, version check and audit.
  const steps=createWorkflowHttpHandler({workflow,sessions,accounts,csrf,origin});
  return request=>request.path.startsWith('/api/cms/workflow')?steps(request):/^\/api\/cms\/articles\/[a-f0-9]{64}$/.test(request.path)?articles(request):auth(request);
 }
 return request=>request.path==='/api/cms/articles'||/^\/api\/cms\/articles\/[a-f0-9]{64}$/.test(request.path)?articles(request):auth(request);
}
